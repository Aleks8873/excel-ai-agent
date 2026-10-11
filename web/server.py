"""FastAPI-сервер для агента."""

import os
import json
import asyncio

from fastapi.responses import StreamingResponse
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from agent.providers.base import Message
from agent.providers.ollama import OllamaProvider
from agent.providers.openrouter import OpenRouterProvider
from agent.router import Router
from agent.vault import ObsidianVault
from agent.tools import get_default_tools
from agent.react.loop import ReActLoop


app = FastAPI(title="AI Agent Web")

# --- Глобальные объекты ---
_VAULT = ObsidianVault(root="vault")

_LOCAL = OllamaProvider(
    model=os.getenv("LOCAL_MODEL", "qwen2.5-coder:7b-instruct"),
    timeout=float(os.getenv("OLLAMA_TIMEOUT", "300")),
)
_CLOUD = OpenRouterProvider(model=os.getenv("CLOUD_MODEL", "openrouter/free"))

_ROUTER = Router(_LOCAL, _CLOUD, config_path="config.yaml", vault=_VAULT)

_SKILLS = _VAULT.read_skills()


# --- Схемы ---
class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    content: str
    provider: str
    model: str
    choice: str
    elapsed: float
    input_tokens: int
    output_tokens: int
    cost_usd: float


class AgentRequest(BaseModel):
    task: str
    apply: bool = False  # разрешить write_file


class AgentResponse(BaseModel):
    final_answer: str
    iterations: int
    stopped_reason: str
    total_prompt_tokens: int
    total_completion_tokens: int


class StatusResponse(BaseModel):
    local_ok: bool
    cloud_ok: bool
    spent_today_usd: float
    daily_limit_usd: float
    skills: list[str]


# --- Endpoints ---
@app.get("/api/status", response_model=StatusResponse)
async def status():
    return StatusResponse(
        local_ok=_LOCAL.is_available(),
        cloud_ok=_CLOUD.is_available(),
        spent_today_usd=_ROUTER.spent_today_usd,
        daily_limit_usd=_ROUTER.daily_limit_usd,
        skills=list(_SKILLS.keys()),
    )


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    # Подбираем активные навыки по триггерам
    selected = _VAULT.select_skills(req.message, _SKILLS)
    active = selected["active"]

    # Собираем system-промпт
    from agent.react.loop import REACT_SYSTEM_PROMPT  # только для базового
    # Базовый системный промпт — простой
    base_prompt = (
        "Ты — полезный ассистент-программист. Отвечай на русском, кратко и по делу."
    )
    if active:
        extra = "\n\n".join(f"## Навык: {s['name']}\n\n{s['body']}" for s in active)
        base_prompt += "\n\n# Активные навыки\n\n" + extra

    history = [
        Message(role="system", content=base_prompt),
        Message(role="user", content=req.message),
    ]
    choice, response = _ROUTER.route_and_chat(history)
    return ChatResponse(
        content=response.content,
        provider=response.provider,
        model=response.model,
        choice=choice,
        elapsed=response.elapsed,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        cost_usd=response.cost_usd,
    )


@app.post("/api/agent", response_model=AgentResponse)
async def agent(req: AgentRequest):
    tools = get_default_tools(allow_write=req.apply)

    # Активные навыки
    selected = _VAULT.select_skills(req.task, _SKILLS)
    extra_context = "\n\n".join(
        f"## Навык: {s['name']}\n\n{s['body']}" for s in selected["active"]
    )

    react = ReActLoop(
        provider=_LOCAL,
        tools=tools,
        max_steps=8,
        verbose=False,  # в вебе не пишем в stdout
        extra_context=extra_context,
    )
    result = react.run(req.task)
    return AgentResponse(
        final_answer=result.final_answer,
        iterations=result.iterations,
        stopped_reason=result.stopped_reason,
        total_prompt_tokens=result.total_prompt_tokens,
        total_completion_tokens=result.total_completion_tokens,
    )

@app.get("/api/agent/stream")
async def agent_stream(task: str, apply: bool = False):
    """SSE-стриминг ReAct-лога."""

    tools = get_default_tools(allow_write=apply)

    selected = _VAULT.select_skills(task, _SKILLS)
    extra_context = "\n\n".join(
        f"## Навык: {s['name']}\n\n{s['body']}" for s in selected["active"]
    )

    # Очередь событий
    event_queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_event_loop()

    def on_step(event_type: str, data: dict):
        # Колбэк вызывается из синхронного кода — кладём в очередь через
        # call_soon_threadsafe, чтобы работать с async-циклом
        loop.call_soon_threadsafe(event_queue.put_nowait, {"type": event_type, **data})

    react = ReActLoop(
        provider=_LOCAL,
        tools=tools,
        max_steps=8,
        verbose=False,
        extra_context=extra_context,
        on_step=on_step,
    )

    async def event_generator():
        # Запускаем ReAct в отдельном потоке, чтобы не блокировать event loop
        react_task = loop.run_in_executor(None, react.run, task)

        try:
            while True:
                try:
                    evt = await asyncio.wait_for(event_queue.get(), timeout=0.5)
                    yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    # Проверяем, не завершился ли react
                    if react_task.done():
                        # Забираем оставшиеся события
                        while not event_queue.empty():
                            evt = event_queue.get_nowait()
                            yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"
                        break
                    # Heartbeat
                    yield ": keep-alive\n\n"

            # Финальный результат
            result = react_task.result()
            final_evt = {
                "type": "done",
                "iterations": result.iterations,
                "stopped_reason": result.stopped_reason,
                "total_prompt_tokens": result.total_prompt_tokens,
                "total_completion_tokens": result.total_completion_tokens,
                "final_answer": result.final_answer,
            }
            yield f"data: {json.dumps(final_evt, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

# --- Простой HTML-фронт (заглушка) ---
@app.get("/", response_class=HTMLResponse)
async def index():
    return """
<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>AI Agent</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 900px; margin: 20px auto; padding: 0 16px; }
  #log { border: 1px solid #ccc; border-radius: 6px; padding: 12px; min-height: 300px; background: #fafafa; }
  .msg { margin: 8px 0; padding: 8px; border-radius: 4px; }
  .user { background: #e3f2fd; }
  .agent { background: #f1f8e9; }
  .meta { color: #666; font-size: 12px; }
  textarea { width: 100%; min-height: 60px; font-family: monospace; }
  button { padding: 8px 16px; margin: 4px; }
  .row { display: flex; gap: 4px; }
</style>
</head>
<body>
<h1>AI Agent — Web</h1>
<div id="status">Загрузка статуса...</div>
<hr>
<div id="log"></div>
<hr>
<textarea id="input" placeholder="Запрос..."></textarea>
<div class="row">
  <button onclick="sendChat()">Отправить (чат)</button>
  <button onclick="sendAgent(false)">/agent (read-only)</button>
  <button onclick="sendAgent(true)">/agent --apply</button>
  <button onclick="refreshStatus()">Обновить статус</button>
</div>

<script>
const log = document.getElementById('log');

function addMsg(cls, text, meta) {
  const div = document.createElement('div');
  div.className = 'msg ' + cls;
  div.textContent = text;
  if (meta) {
    const m = document.createElement('div');
    m.className = 'meta';
    m.textContent = meta;
    div.appendChild(m);
  }
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
}

async function refreshStatus() {
  const r = await fetch('/api/status');
  const s = await r.json();
  document.getElementById('status').textContent =
    `local: ${s.local_ok ? 'OK' : 'нет'} | cloud: ${s.cloud_ok ? 'OK' : 'нет'} ` +
    `| потрачено: $${s.spent_today_usd.toFixed(4)} / $${s.daily_limit_usd} ` +
    `| навыки: ${s.skills.join(', ')}`;
}

async function sendChat() {
  const text = document.getElementById('input').value.trim();
  if (!text) return;
  addMsg('user', text);
  document.getElementById('input').value = '';
  try {
    const r = await fetch('/api/chat', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({message: text}),
    });
    const j = await r.json();
    addMsg('agent', j.content,
      `${j.choice} | ${j.provider}/${j.model} | ${j.elapsed.toFixed(1)}s | ` +
      `${j.input_tokens}↑ ${j.output_tokens}↓ | $${j.cost_usd.toFixed(4)}`);
  } catch (e) {
    addMsg('agent', 'Ошибка: ' + e);
  }
  refreshStatus();
}

function sendAgent(apply) {
  const text = document.getElementById('input').value.trim();
  if (!text) return;
  addMsg('user', (apply ? '/agent --apply: ' : '/agent: ') + text);
  document.getElementById('input').value = '';

  const url = `/api/agent/stream?task=${encodeURIComponent(text)}&apply=${apply}`;
  const evtSource = new EventSource(url);

  // Текущий блок шага в UI
  let currentStepBlock = null;

  evtSource.onmessage = (e) => {
    let evt;
    try {
      evt = JSON.parse(e.data);
    } catch (err) {
      return;
    }

    if (evt.type === 'step') {
      // Новый Thought
      const div = document.createElement('div');
      div.className = 'msg agent';
      div.style.background = '#fff8e1';
      div.innerHTML = `<b>Шаг ${evt.iteration}</b><br>` +
                      `<i>Thought:</i> ${escapeHtml(evt.thought || '(нет)')}`;
      document.getElementById('log').appendChild(div);
      currentStepBlock = div;
      scrollLog();
    } else if (evt.type === 'observation') {
      const div = document.createElement('div');
      div.className = 'msg agent';
      div.style.background = '#e8f5e9';
      div.style.marginLeft = '20px';
      div.innerHTML = `<b>→ ${escapeHtml(evt.tool)}</b>` +
                      `<pre style="white-space:pre-wrap;margin:4px 0;font-size:12px;">${escapeHtml(evt.output.slice(0, 500))}</pre>`;
      document.getElementById('log').appendChild(div);
      scrollLog();
    } else if (evt.type === 'final') {
      addMsg('agent', evt.answer, '');
    } else if (evt.type === 'done') {
      addMsg('agent', '✓ Готово',
        `шагов: ${evt.iterations} | ${evt.total_prompt_tokens}↑ ${evt.total_completion_tokens}↓ | ${evt.stopped_reason}`);
      evtSource.close();
      refreshStatus();
    } else if (evt.type === 'error') {
      addMsg('agent', 'Ошибка: ' + evt.error);
      evtSource.close();
    }
  };

  evtSource.onerror = () => {
    addMsg('agent', 'Соединение прервано');
    evtSource.close();
  };
}

function escapeHtml(s) {
  if (!s) return '';
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function scrollLog() {
  const log = document.getElementById('log');
  log.scrollTop = log.scrollHeight;
}

refreshStatus();
</script>
</body>
</html>
"""