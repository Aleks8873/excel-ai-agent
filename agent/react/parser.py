"""Парсер ReAct-формата.

Модель отвечает текстом в формате:

    Thought: <размышление>
    Action: <имя_инструмента>
    Action Input: <JSON>

или

    Thought: <размышление>
    Final Answer: <финальный ответ>

Парсер вытаскивает эти блоки из сырого текста.
"""

import json
import re
from dataclasses import dataclass, field


@dataclass
class ReActStep:
    """Один шаг ReAct."""
    thought: str = ""
    action: str | None = None
    action_input: dict = field(default_factory=dict)
    final_answer: str | None = None
    raw: str = ""

    @property
    def is_final(self) -> bool:
        return self.final_answer is not None

    @property
    def is_action(self) -> bool:
        return self.action is not None

    def __str__(self) -> str:
        parts = []
        if self.thought:
            parts.append(f"Thought: {self.thought}")
        if self.action:
            parts.append(f"Action: {self.action}")
        if self.action_input:
            parts.append(f"Action Input: {json.dumps(self.action_input, ensure_ascii=False)}")
        if self.final_answer:
            parts.append(f"Final Answer: {self.final_answer}")
        return "\n".join(parts) if parts else "(пустой шаг)"


# Регулярки. Работают и с \n, и с \r\n.
RE_THOUGHT = re.compile(
    r"Thought:\s*(.+?)(?=\n\s*(?:Action|Final Answer|Observation):|\Z)",
    re.DOTALL | re.IGNORECASE,
)
RE_ACTION = re.compile(
    r"Action:\s*([a-zA-Z_][a-zA-Z0-9_]*)",
    re.IGNORECASE,
)
RE_ACTION_INPUT = re.compile(
    r"Action Input:\s*(.+?)(?=\n\s*(?:Thought|Observation|Final Answer):|\Z)",
    re.DOTALL | re.IGNORECASE,
)
RE_FINAL = re.compile(
    r"Final Answer:\s*(.+?)\Z",
    re.DOTALL | re.IGNORECASE,
)

def _clean_keys(d: dict) -> dict:
    """Убирает лишние кавычки у ключей.

    Бывает, 7B возвращает {"\"path\"": "x"} → ключ '"path"'.
    Приводим к {'path': 'x'}.
    """
    result = {}
    for k, v in d.items():
        if isinstance(k, str):
            k = k.strip().strip('"').strip("'")
        result[k] = v
    return result

def _parse_action_input(raw: str) -> dict:
    """Пытается распарсить Action Input как JSON.
    Обрабатывает:
    - обычный JSON: {"path": "x"}
    - markdown-обёртку: ```json ... ```
    - двойную обёртку в кавычки: "{\"path\": \"x\"}"
    - одинарные кавычки вместо двойных
    - невалидный JSON (возвращает {'_raw': raw})
    """
    print(f"[PARSE_DEBUG] raw={raw!r}", flush=True)
    raw = raw.strip()
    if not raw:
        return {}

    # Убираем markdown-обёртку ```json ... ```
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        raw = raw.strip()

    # Если вся строка обёрнута в кавычки — снимаем одну пару
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
        inner = raw[1:-1]

        # Попытка 1: обычный JSON из inner
        try:
            parsed = json.loads(inner)
            if isinstance(parsed, dict):
                return _clean_keys(parsed)
            if isinstance(parsed, str):
                inner = parsed
        except json.JSONDecodeError:
            pass

        # Попытка 2: раскрыть escape-последовательности вручную
        # \\" → ", \\n → \n, \\\\ → \\
        if "\\" in inner:
            try:
                unescaped = inner.encode("utf-8").decode("unicode_escape")
                # unicode_escape может испортить кириллицу — если что, откатим
                try:
                    unescaped.encode("utf-8")
                except UnicodeEncodeError:
                    unescaped = None
                if unescaped:
                    inner = unescaped
            except Exception:
                pass

        # Попытка 3: обычный JSON из inner после unescape
        try:
            parsed = json.loads(inner)
            if isinstance(parsed, dict):
                return _clean_keys(parsed)
        except json.JSONDecodeError:
            pass

        raw = inner

    # Обычный JSON
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return _clean_keys(parsed)
    except json.JSONDecodeError:
        pass

    # Заменяем одинарные кавычки на двойные (грубо, для простых случаев)
    if "'" in raw and '"' not in raw:
        fixed = raw.replace("'", '"')
        try:
            parsed = json.loads(fixed)
            if isinstance(parsed, dict):
                return _clean_keys(parsed)
        except json.JSONDecodeError:
            pass
        # Попытка: заменить \' на ' (Python json этого не принимает)
    if "\\'" in raw:
        fixed = raw.replace("\\'", "'")
        try:
            parsed = json.loads(fixed)
            if isinstance(parsed, dict):
                return _clean_keys(parsed)
        except json.JSONDecodeError:
            pass

    # Попытка: если content огромный — обрезать и вернуть как _raw с path
    if len(raw) > 5000:
        # Пытаемся вытащить path через regex
        import re as _re
        m = _re.search(r'"path"\s*:\s*"([^"]+)"', raw)
        if m:
            return {"path": m.group(1), "_raw_content": raw}
    # Совсем не получилось
    return {"_raw": raw}


def parse_react(text: str) -> ReActStep:
    """Парсит ответ модели в ReActStep."""
    step = ReActStep(raw=text)

    if not text or not text.strip():
        return step

    # Thought
    m = RE_THOUGHT.search(text)
    if m:
        step.thought = m.group(1).strip()

    # Action — приоритет над Final Answer.
    # Если модель выдала ОБА, сначала выполняем Action.
    m = RE_ACTION.search(text)
    if m:
        step.action = m.group(1).strip()
        m_in = RE_ACTION_INPUT.search(text)
        if m_in:
            step.action_input = _parse_action_input(m_in.group(1))
        return step

    # Final Answer — только если Action нет
    m = RE_FINAL.search(text)
    if m:
        step.final_answer = m.group(1).strip()

    return step

    # Action Input
    m = RE_ACTION_INPUT.search(text)
    if m:
        step.action_input = _parse_action_input(m.group(1))

    return step