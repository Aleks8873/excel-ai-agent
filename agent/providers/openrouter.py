import os
import time
import httpx
from .base import BaseProvider, Message, LLMResponse


class OpenRouterProvider(BaseProvider):
    """Провайдер для облачных моделей через OpenRouter."""

    name = "openrouter"

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "openrouter/free",
        timeout: float = 120.0,
    ):
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY", "")
        self.model = model
        self.timeout = timeout
        self.base_url = "https://openrouter.ai/api/v1"

    def is_available(self) -> bool:
        if not self.api_key:
            return False
        try:
            with httpx.Client(timeout=15, trust_env=False) as client:
                r = client.get(
                    f"{self.base_url}/models",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                return r.status_code == 200
        except Exception as e:
            print(f"[openrouter] is_available упал: {type(e).__name__}: {e}")
            return False

    def chat(
        self,
        messages: list[Message],
        on_token=None,
    ) -> LLMResponse:
        if not self.api_key:
            raise RuntimeError("OPENROUTER_API_KEY не задан")

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            # OpenRouter просит указывать источник — необязательно, но вежливо
            "HTTP-Referer": "http://localhost",
            "X-Title": "Local Agent",
        }
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }

        t0 = time.time()
        with httpx.Client(timeout=self.timeout, trust_env=False) as client:
            resp = client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        elapsed = time.time() - t0

        usage = data.get("usage", {}) or {}
        content = data["choices"][0]["message"]["content"]
        if on_token is not None and content:
            try:
                on_token(content)
            except Exception:
                pass

        return LLMResponse(
            content=content,
            model=data.get("model", self.model),
            provider=self.name,
            elapsed=elapsed,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            cost_usd=float(usage.get("cost", 0.0) or 0.0),
        )