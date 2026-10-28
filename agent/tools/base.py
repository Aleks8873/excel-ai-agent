"""Базовый класс для инструментов агента."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ToolResult:
    """Результат вызова инструмента."""
    ok: bool
    content: str
    error: str | None = None
    # pending=True: инструмент не завершил работу, а просит ввод пользователя
    # (например, ask_user). ReAct-цикл должен остановиться с
    # stopped_reason="need_info" и ждать resume(answer).
    pending: bool = False

    def __str__(self) -> str:
        if self.ok:
            return self.content
        return f"Ошибка: {self.error}"


class BaseTool(ABC):
    """Абстрактный инструмент.

    Каждый инструмент:
    - имеет имя и описание (для LLM);
    - умеет вызываться с аргументами;
    - возвращает ToolResult.
    """

    name: str = "base"
    description: str = "Базовый инструмент"

    @abstractmethod
    def run(self, **kwargs) -> ToolResult:
        """Выполнить инструмент. Принимает именованные аргументы."""
        ...