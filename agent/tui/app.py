"""TUI-панель для ReAct-агента на Textual."""
from __future__ import annotations

import re
import threading
from functools import partial
from pathlib import Path

from textual import events
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Footer, Header, Input, RichLog, Static
from textual_filelink import FileLink

from agent.react.loop import ReActLoop


RE_OUTPUT = re.compile(r"output[\\/][\w\-.]+\.(?:xlsx|xlsm|csv|md|txt|png)", re.IGNORECASE)


class StatusBar(Static):
    """Строка статуса: модель, шаг, токены, cost, elapsed."""
    def update_status(self, text: str) -> None:
        self.update(text)


class AgentApp(App):
    """Textual App: панель ReAct-агента."""

    CSS = """
    #status { dock: top; height: 1; background: $panel; color: $text; padding: 0 1; }
    #main { height: 1fr; }
    #chat { width: 2fr; border: solid $primary; padding: 1 2; }
    #log { width: 1fr; border: solid $secondary; padding: 1 2; }
    #input { dock: bottom; height: 3; }
    """
    BINDINGS = [("ctrl+q", "quit", "Quit")]

    def __init__(
        self,
        react: ReActLoop,
        task: str | None = None,
        *,
        allow_write: bool = False,
        cloud_key: str | None = None,
    ) -> None:
        super().__init__()
        self.react = react
        self.initial_task = task
        self.allow_write = allow_write
        self.cloud_key = cloud_key
        self._current_step = 0
        self._total_cost = 0.0
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._thread_id = threading.get_ident()
        self._last_output_path = None

    def compose(self) -> ComposeResult:
        yield Header()
        yield StatusBar("готов", id="status")
        with Horizontal(id="main"):
            with Vertical(id="chat-col"):
                yield RichLog(id="chat", markup=True, wrap=True)
                yield Horizontal(id="actions")
            yield RichLog(id="log", markup=True, wrap=True)
        yield Input(placeholder="Задача (Enter — запуск, Ctrl+Q — выход)", id="input")
        yield Footer()

    def on_mount(self) -> None:
        self.theme = "nord"
        self.query_one("#chat", RichLog).write("[bold cyan]Панель агента готова.[/]")
        self.query_one("#log", RichLog).write("[dim]События ReAct появятся здесь.[/]")
        self.react.on_step = self._on_step
        if self.initial_task:
            self.query_one("#chat", RichLog).write("[bold cyan]Ты:[/] " + self.initial_task)
            self.run_worker(partial(self._run_react, self.initial_task), thread=True, exclusive=True)

    # --- события ReAct (из потока) ---
    def _on_step(self, event_type: str, data: dict) -> None:
        handler = {
            "run_start": self._handle_run_start,
            "step": self._handle_step,
            "observation": self._handle_observation,
            "expense": self._handle_expense,
            "error": self._handle_error,
            "final": self._handle_final,
            "run_end": self._handle_run_end,
        }.get(event_type)
        if handler is None:
            return
        if threading.get_ident() == self._thread_id:
            handler(data)
        else:
            self.call_from_thread(handler, data)

    # --- UI-обработчики (в главном потоке) ---
    def _handle_run_start(self, data: dict) -> None:
        model = data.get("model") or "?"
        provider = data.get("provider") or "?"
        self._set_status(f"run_start: {provider}/{model}, max_steps={data.get('max_steps')}")

    def _handle_step(self, data: dict) -> None:
        self._current_step = data.get("iteration", 0)
        thought = (data.get("thought") or "")[:200]
        action = data.get("action") or "(final)"
        self._set_status(f"шаг {self._current_step}: {action}")
        self._log_write(f"[bold]шаг {self._current_step}[/] Thought: {thought}")
        if data.get("action"):
            self._log_write(f"[yellow]Action:[/] {data['action']}")

    def _handle_observation(self, data: dict) -> None:
        out = (data.get("output") or "")[:500]
        self._log_write(f"[dim]Observation ({data.get('tool')}):[/] {out}")

    def _handle_expense(self, data: dict) -> None:
        self._total_cost = data.get("cost_usd", 0.0)
        self._prompt_tokens = data.get("prompt_tokens", 0)
        self._completion_tokens = data.get("completion_tokens", 0)
        self._refresh_status()

    def _handle_error(self, data: dict) -> None:
        self._log_write(f"[red]ERROR:[/] {data.get('message', '')}")

    def _handle_final(self, data: dict) -> None:
        answer = data.get("answer") or ""
        chat = self.query_one("#chat", RichLog)
        chat.write("[bold green]Final Answer:[/]")
        chat.write(answer)
        found_path = None
        for m in RE_OUTPUT.findall(answer):
            p = Path(m)
            if p.exists():
                chat.write(FileLink(str(p), name=p.name))
                if found_path is None:
                    found_path = p
        if found_path is not None:
            self._last_output_path = found_path
            btn = Button("📥 Скачать файл", id="download-btn")
            self.query_one("#actions", Horizontal).mount(btn)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "download-btn" and self._last_output_path:
            self.deliver_binary(self._last_output_path, open_method="download")

    def _handle_run_end(self, data: dict) -> None:
        reason = data.get("stopped_reason") or "?"
        iters = data.get("iterations", 0)
        elapsed = data.get("elapsed_total", 0.0)
        self._set_status(
            f"конец: {reason}, шагов={iters}, "
            f"токенов={self._prompt_tokens}↑{self._completion_tokens}↓, "
            f"${self._total_cost:.4f}, {elapsed:.1f}s"
        )
        self._log_write(f"[bold]run_end:[/] {reason} ({iters} шагов, {elapsed:.1f}s)")

    # --- утилиты ---
    def _set_status(self, text: str) -> None:
        self.query_one("#status", StatusBar).update_status(text)

    def _refresh_status(self) -> None:
        self._set_status(
            f"шаг {self._current_step} | "
            f"{self._prompt_tokens}↑{self._completion_tokens}↓ | ${self._total_cost:.4f}"
        )

    def _log_write(self, text: str) -> None:
        self.query_one("#log", RichLog).write(text)

    # --- input ---
    def on_input_submitted(self, event: Input.Submitted) -> None:
        task = event.value.strip()
        if not task:
            return
        self.query_one("#input", Input).clear()
        self.query_one("#chat", RichLog).write(f"[bold cyan]Ты:[/] {task}")
        self._log_write(f"[dim]Запуск: {task}[/]")
        self.run_worker(partial(self._run_react, task), thread=True, exclusive=True)

    def _run_react(self, task: str) -> None:
        try:
            self.react.run(task)
        except Exception as e:
            self.call_from_thread(self._log_write, f"[red]Исключение: {type(e).__name__}: {e}[/]")

    def on_paste(self, event: events.Paste) -> None:
        text = (event.text or "").strip()
        if not text:
            return
        p = Path(text)
        if p.suffix.lower() in {".xlsm", ".xlsb", ".xls", ".csv"} and p.exists():
            inp = self.query_one("#input", Input)
            inp.value = text
            inp.focus()
            event.stop()
