from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class Message:
    """Одно сообщение в диалоге."""
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class LLMResponse:
    """Ответ от модели.

    Поля finish_reason / reasoning_tokens / reasoning_chars / empty_reason
    добавлены для диагностики reasoning-моделей: пустой content при
    finish_reason=stop/length может означать «модель подумала, но не ответила»,
    а не «сломалась». empty_reason принимает:
      - "reasoning_exhausted" — бюджет ушёл в reasoning, content пуст
      - "content_filter"      — finish_reason=content_filter
      - "broken"              — пустой content без объяснения
      - None                  — content непустой (норма)
    """
    content: str
    model: str
    provider: str
    elapsed: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    finish_reason: str | None = None
    reasoning_tokens: int = 0
    reasoning_chars: int = 0
    empty_reason: str | None = None


class BaseProvider(ABC):
    """Абстрактный провайдер LLM.

    Конкретные реализации: OllamaProvider (локально), OpenRouterProvider (облако).
    """

    name: str = "base"

    @abstractmethod
    def chat(self, messages: list[Message]) -> LLMResponse:
        """Отправить список сообщений и получить ответ."""
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """Проверить, доступен ли провайдер сейчас."""
        ...