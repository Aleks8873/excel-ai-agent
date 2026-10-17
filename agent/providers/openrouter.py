import json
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

    # ---------- Retry-логика (429, 5xx) ----------

    RETRYABLE_STATUS = {429, 500, 502, 503, 504}
    MAX_ATTEMPTS = 3

    @staticmethod
    def _retry_after(resp: httpx.Response) -> float | None:
        """Парсит Retry-After (секунды) из заголовков. None если нет."""
        raw = resp.headers.get("retry-after") or resp.headers.get("Retry-After")
        if not raw:
            return None
        try:
            return float(raw.strip())
        except (TypeError, ValueError):
            return None

    def chat(
        self,
        messages: list[Message],
        on_token=None,
    ) -> LLMResponse:
        """Отправляет запрос с retry на 429/5xx. 3 попытки, backoff 1s→2s→4s."""
        last_exc: Exception | None = None
        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            try:
                return self._chat_once(messages, on_token=on_token)
            except httpx.HTTPStatusError as e:
                status = e.response.status_code
                if status not in self.RETRYABLE_STATUS or attempt == self.MAX_ATTEMPTS:
                    raise
                wait = self._retry_after(e.response) or (2 ** (attempt - 1))
                print(
                    f"[openrouter] {status} на попытке {attempt}/{self.MAX_ATTEMPTS}, "
                    f"жду {wait:.1f}s",
                    flush=True,
                )
                last_exc = e
                time.sleep(wait)

        # Теоретически недостижимо: либо вернули, либо raise внутри цикла
        if last_exc is not None:
            raise last_exc
        raise RuntimeError("retry loop exhausted без исключения")

    def _chat_once(
        self,
        messages: list[Message],
        on_token=None,
    ) -> LLMResponse:
        """Одна попытка запроса (без retry)."""
        if not self.api_key:
            raise RuntimeError("OPENROUTER_API_KEY не задан")

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost",
            "X-Title": "Local Agent",
        }
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
        }

        t0 = time.time()
        chunks: list[str] = []
        reasoning_chunks: list[str] = []
        input_tokens = 0
        output_tokens = 0
        cost_usd = 0.0
        model_name = self.model

        timeout = httpx.Timeout(
            connect=15.0,
            read=self.timeout,
            write=30.0,
            pool=10.0,
        )

        with httpx.Client(timeout=timeout, trust_env=False) as client:
            with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    if line.startswith(":"):
                        continue
                    if line.startswith("data: "):
                        line = line[6:]
                    if line.strip() == "[DONE]":
                        break
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    # model name (приходит в каждом чанке)
                    if data.get("model"):
                        model_name = data["model"]

                    # usage (приходит в последнем чанке)
                    usage = data.get("usage") or {}
                    if usage:
                        input_tokens = usage.get("prompt_tokens", input_tokens)
                        output_tokens = usage.get("completion_tokens", output_tokens)
                        cost_usd = float(usage.get("cost", cost_usd) or 0.0)

                    # delta.content + delta.reasoning
                    choices = data.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    chunk = delta.get("content") or ""
                    if chunk:
                        chunks.append(chunk)
                        if on_token is not None:
                            try:
                                on_token(chunk)
                            except Exception:
                                pass
                    # Reasoning-модели (Ultra, North) отдают текст в отдельном поле
                    reasoning = (
                        delta.get("reasoning")
                        or delta.get("reasoning_content")
                        or ""
                    )
                    if reasoning:
                        reasoning_chunks.append(reasoning)

        elapsed = time.time() - t0
        content = "".join(chunks)

        # Reasoning-модели: content пустой, но reasoning есть → использовать reasoning
        if not content and reasoning_chunks:
            content = "".join(reasoning_chunks)
            print(
                f"[openrouter] content пуст, использую reasoning "
                f"({len(content)} символов)",
                flush=True,
            )

        return LLMResponse(
            content=content,
            model=model_name,
            provider=self.name,
            elapsed=elapsed,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd,
        )