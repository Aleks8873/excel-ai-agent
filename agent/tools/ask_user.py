"""Инструмент ask_user: остановить цикл и спросить пользователя.

Возвращает ToolResult(pending=True). ReAct-цикл по pending:
- не пишет Observation,
- ставит stopped_reason="need_info",
- сохраняет messages и возвращает управление,
- resume(answer) продолжает с того же места.
"""

from .base import BaseTool, ToolResult


class AskUserTool(BaseTool):
    """Задать пользователю один конкретный вопрос и дождаться ответа."""

    name = "ask_user"
    description = (
        "Задать пользователю ОДИН конкретный вопрос и дождаться ответа. "
        "Используй ТОЛЬКО если в задаче реально не хватает критичных данных: "
        "не указан путь к файлу, неясно, какую колонку суммировать, куда "
        "сохранять результат, что считать. НЕ используй для косметики "
        "(формат даты, ширина колонок, стиль) — такие решения принимай сам. "
        "НЕ переспрашивай то, что уже есть в задаче или в файлах. "
        "Один вопрос за раз."
    )

    MAX_LEN = 1000

    def run(self, question: str = "") -> ToolResult:
        q = (question or "").strip()
        if not q:
            return ToolResult(
                ok=False,
                content="",
                error="ask_user: пустой question. Передай один конкретный вопрос.",
            )
        if len(q) > self.MAX_LEN:
            return ToolResult(
                ok=False,
                content="",
                error=f"ask_user: question слишком длинный ({len(q)} > {self.MAX_LEN}).",
            )
        return ToolResult(ok=True, content=q, pending=True)
