import json
import os
import time
import httpx
from typing import Callable
from .base import BaseProvider, Message, LLMResponse


class OllamaProvider(BaseProvider):
    """Провайдер для локальной Ollama."""

    name = "ollama"

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "qwen2.5-coder:3b-instruct",
        timeout: float | None = None,
        keep_alive: str = "30m",
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        # REACT_STEP_TIMEOUT — единый таймаут шага (0 = выключено).
        # Если передан явно — приоритет, иначе из env, иначе 180.0.
        if timeout is not None:
            self.timeout = timeout
        else:
            _env = os.getenv("REACT_STEP_TIMEOUT")
            try:
                _v = float(_env) if _env else 180.0
            except ValueError:
                _v = 180.0
            self.timeout = _v if _v > 0 else 180.0
        self.keep_alive = keep_alive

    def is_available(self) -> bool:
        try:
            with httpx.Client(timeout=3, trust_env=False) as client:
                r = client.get(f"{self.base_url}/api/tags")
                return r.status_code == 200
        except Exception:
            return False

    def chat(
        self,
        messages: list[Message],
        on_token: Callable[[str], None] | None = None,
    ) -> LLMResponse:
        """Отправляет запрос через стриминг.

        on_token(chunk: str) — опциональный колбэк: вызывается на каждый чанк.
        """
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "keep_alive": self.keep_alive,
        }

        t0 = time.time()
        chunks: list[str] = []
        input_tokens = 0
        output_tokens = 0
        model_name = self.model

        # Таймаут: connect/pool — быстро; read — большой, но не сработает
        # на потоке, потому что httpx читает чанки и обновляет read-таймер.
        timeout = httpx.Timeout(
            connect=10.0,
            read=self.timeout,
            write=30.0,
            pool=10.0,
        )

        with httpx.Client(timeout=timeout, trust_env=False) as client:
            with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    msg = data.get("message", {})
                    chunk = msg.get("content", "")
                    if chunk:
                        chunks.append(chunk)
                        if on_token is not None:
                            try:
                                on_token(chunk)
                            except Exception:
                                pass

                    if data.get("done"):
                        input_tokens = data.get("prompt_eval_count", 0)
                        output_tokens = data.get("eval_count", 0)
                        model_name = data.get("model", self.model)
                        break

        elapsed = time.time() - t0
        content = "".join(chunks)

        return LLMResponse(
            content=content,
            model=model_name,
            provider=self.name,
            elapsed=elapsed,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=0.0,
        )
