import time
import httpx
from .base import BaseProvider, Message, LLMResponse


class OllamaProvider(BaseProvider):
    """Провайдер для локальной Ollama."""

    name = "ollama"

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "qwen2.5-coder:3b-instruct",
        timeout: float = 180.0,
        keep_alive: str = "30m",
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.keep_alive = keep_alive

    def is_available(self) -> bool:
        try:
            with httpx.Client(timeout=3, trust_env=False) as client:
                r = client.get(f"{self.base_url}/api/tags")
                return r.status_code == 200
        except Exception:
            return False

    def chat(self, messages: list[Message]) -> LLMResponse:
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "keep_alive": self.keep_alive,
        }

        t0 = time.time()
        with httpx.Client(timeout=self.timeout, trust_env=False) as client:
            resp = client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
        elapsed = time.time() - t0

        return LLMResponse(
            content=data["message"]["content"],
            model=data.get("model", self.model),
            provider=self.name,
            elapsed=elapsed,
            input_tokens=data.get("prompt_eval_count", 0),
            output_tokens=data.get("eval_count", 0),
            cost_usd=0.0,   # локально бесплатно
        )
        
