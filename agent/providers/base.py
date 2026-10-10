from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class Message:
    """Одно сообщение в диалоге."""
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class LLMResponse:
    """Ответ от модели."""
    content: str
    model: str
    provider: str
    elapsed: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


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