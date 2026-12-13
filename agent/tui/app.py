"""TUI-панель для ReAct-агента на Textual."""
from __future__ import annotations

import os
import re
import threading
from functools import partial
from pathlib import Path

from textual import events
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Footer, Header, Input, ListItem, ListView, Static, TextArea

from agent.react.loop import ReActLoop


# Кириллица в \w уже входит (Python 3, Unicode), а вот ПРОБЕЛ в имени файла
# («output/сводная 2026.xlsx») раньше не ловился — добавили пробел в класс.
RE_OUTPUT = re.compile(
    r"output[\\/][\w\-. ]+\.(?:xlsx|xlsm|xlsb|xls|csv|md|txt|png|json)",
    re.IGNORECASE,
)
# Только известные Rich-теги. Раньше шаблон \[/?[^\]]+\] резал ЛЮБЫЕ скобки:
# "Значения [1, 2] и [Sheet1]" -> "Значения  и ", т.е. портил данные в чате.
RE_MARKUP = re.compile(
    r"\[/\]"
    r"|\[/?(?:bold|dim|italic|underline|reverse|strike|red|green|yellow|blue"
    r"|magenta|cyan|white|black)(?:\s+[a-z]+)*\s*\]",
    re.IGNORECASE,
)


class StatusBar(Static):
    """Строка статуса: модель, шаг, токены, cost, elapsed."""
    def update_status(self, text: str) -> None:
        self.update(text)


class AgentApp(App):
    """Textual App: панель ReAct-агента."""

    CSS = """
    #status { dock: top; height: 1; background: $panel; color: $text; padding: 0 1; }
    #main { height: 1fr; }
    #chat { width: 2fr; border: solid $primary; }
    #log { width: 1fr; border: solid $secondary; }
    #files-col { width: 1fr; border: solid $accent; padding: 1 1; }
    #files { height: 1fr; }
    #input { dock: bottom; height: 3; }
    #new-task { dock: bottom; height: 3; width: 20; }
    """
    BINDINGS = [("ctrl+q", "quit", "Quit"), ("ctrl+insert", "copy", "Copy")]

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
        self._output_paths: list[Path] = []
        self._chat_lines: list[str] = []
        self._log_lines: list[str] = []
        # Пауза ask_user: задача и результат, на котором остановились.
        self._pending_task: str | None = None
        self._pending_result = None

    def compose(self) -> ComposeResult:
        yield Header()
        yield StatusBar("готов", id="status")
        with Horizontal(id="main"):
            with Vertical(id="chat-col"):
                yield TextArea(id="chat", read_only=True)
            with Vertical(id="log-col"):
                yield Static("📁", id="files-toggle")
                yield TextArea(id="log", read_only=True)
            with Vertical(id="files-col"):
                yield Static("📁 Файлы", id="files-title")
                yield ListView(id="files")
        yield Button("Новая задача", id="new-task", disabled=True)
        yield Input(placeholder="Задача (Enter — запуск, Ctrl+Q — выход)", id="input")
        yield Footer()

    def on_mount(self) -> None:
        self.theme = "nord"
        self._write_chat("[bold cyan]Панель агента готова.[/]")
        self._log_write("[dim]События ReAct появятся здесь.[/]")
        self.react.on_step = self._on_step
        if self.initial_task:
            self._write_chat("[bold cyan]Ты:[/] " + self.initial_task)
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
            "need_info": self._handle_need_info,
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

    def _handle_need_info(self, data: dict) -> None:
        question = data.get('question') or ''
        self._write_chat("[bold yellow]❓ Вопрос:[/] " + question)
        self._write_chat("[dim]Ответь в поле ввода (Enter). Новая задача — кнопка «Новая задача» или /new <задача>.[/]")
        self._log_write(f"[yellow]need_info:[/] {question}")
        self._enable_new_task(True)
        self._set_status("ждёт ответа на вопрос")

    def _handle_final(self, data: dict) -> None:
        answer = data.get("answer") or ""
        self._write_chat("[bold green]Final Answer:[/]")
        self._write_chat(answer)
        for m in RE_OUTPUT.findall(answer):
            p = Path(m)
            if p.exists():
                self._add_output(p)

    def _add_output(self, p: Path) -> None:
        if p in self._output_paths:
            return
        self._output_paths.append(p)
        lv = self.query_one("#files", ListView)
        lv.append(ListItem(Static(p.name)))
        lv.index = len(self._output_paths) - 1

    def on_click(self, event: events.Click) -> None:
        try:
            widget = event.widget
        except Exception:
            return
        if widget is not None and widget.id == "files-toggle":
            col = self.query_one("#files-col")
            col.display = not col.display

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        idx = event.list_view.index
        if idx is None or idx < 0 or idx >= len(self._output_paths):
            return
        target = self._output_paths[idx]
        if not target.exists():
            self._log_write(f"[red]файл исчез:[/] {target}")
            return
        try:
            os.startfile(str(target))
        except OSError as e:
            self._log_write(f"[red]не открыть {target}:[/] {e}")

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

    def action_copy(self) -> None:
        for ta in (self.query_one("#chat", TextArea), self.query_one("#log", TextArea)):
            selected = ta.selected_text
            if selected:
                self.copy_to_clipboard(selected)
                return

    def _write_chat(self, text: str) -> None:
        self._chat_lines.append(RE_MARKUP.sub("", text))
        ta = self.query_one("#chat", TextArea)
        ta.load_text("\n".join(self._chat_lines))
        ta.scroll_end(animate=False)

    def _log_write(self, text: str) -> None:
        self._log_lines.append(RE_MARKUP.sub("", text))
        ta = self.query_one("#log", TextArea)
        ta.load_text("\n".join(self._log_lines))
        ta.scroll_end(animate=False)

    # --- input ---
    def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if not text:
            return
        self.query_one("#input", Input).clear()

        # Запасной путь к новой задаче при активной паузе.
        if self._pending_result is not None and text.startswith("/new "):
            text = text[len("/new "):].strip()
            self._clear_pending()
            if not text:
                self._write_chat("[dim]Вопрос отменён. Жду новую задачу.[/]")
                return

        if self._pending_result is not None:
            # Пауза активна -> это ответ, продолжаем тот же прогон.
            self._write_chat(f"[bold cyan]Ответ:[/] {text}")
            self._log_write(f"[dim]resume: {text}[/]")
            self.run_worker(partial(self._resume_react, text), thread=True, exclusive=True)
            return

        self._write_chat(f"[bold cyan]Ты:[/] {text}")
        self._log_write(f"[dim]Запуск: {text}[/]")
        self.run_worker(partial(self._run_react, text), thread=True, exclusive=True)

    def _run_react(self, task: str) -> None:
        try:
            r = self.react.run(task)
            self._after_run(task, r)
        except Exception as e:
            self.call_from_thread(self._log_write, f"[red]Исключение: {type(e).__name__}: {e}[/]")

    def _resume_react(self, answer: str) -> None:
        try:
            task = self._pending_task or ""
            r = self._pending_result
            self._clear_pending()
            r = self.react.resume(task, r, answer)
            self._after_run(task, r)
        except Exception as e:
            self.call_from_thread(self._log_write, f"[red]Ошибка resume: {type(e).__name__}: {e}[/]")

    def _after_run(self, task: str, r) -> None:
        if getattr(r, "stopped_reason", "") == "need_info":
            self._pending_task = task
            self._pending_result = r
            self.call_from_thread(self._enable_new_task, True)
        else:
            self._clear_pending()

    def _clear_pending(self) -> None:
        self._pending_task = None
        self._pending_result = None
        try:
            if threading.get_ident() == self._thread_id:
                self._enable_new_task(False)
            else:
                self.call_from_thread(self._enable_new_task, False)
        except Exception:
            pass

    def _enable_new_task(self, enabled: bool) -> None:
        try:
            self.query_one("#new-task", Button).disabled = not enabled
        except Exception:
            pass

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "new-task":
            self._clear_pending()
            self._write_chat("[dim]Вопрос отменён. Жду новую задачу.[/]")
            self._set_status("готов")

    def on_paste(self, event: events.Paste) -> None:
        text = (event.text or "").strip()
        if not text:
            return
        p = Path(text)
        if p.suffix.lower() in {".xlsx", ".xlsm", ".xlsb", ".xls", ".csv"} and p.exists():
            inp = self.query_one("#input", Input)
            inp.value = text
            inp.focus()
            event.stop()
