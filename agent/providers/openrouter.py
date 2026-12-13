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
        timeout: float | None = None,
        max_tokens: int = 16384,
    ):
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY", "")
        self.model = model
        # REACT_STEP_TIMEOUT — единый таймаут шага (0 = выключено).
        # Если передан явно — приоритет, иначе из env, иначе 120.0.
        if timeout is not None:
            self.timeout = timeout
        else:
            _env = os.getenv("REACT_STEP_TIMEOUT")
            try:
                _v = float(_env) if _env else 120.0
            except ValueError:
                _v = 120.0
            self.timeout = _v if _v > 0 else 120.0
        self.max_tokens = max_tokens
        self.base_url = "https://openrouter.ai/api/v1"

    def is_available(self) -> bool:
        if not self.api_key:
            return False
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            with httpx.Client(timeout=15, trust_env=False) as client:
                # /key требует авторизацию. Раньше проверялся публичный
                # /models — он отдаёт 200 даже с битым ключом, поэтому
                # агент бодро писал «cloud OK», а первый же chat падал 401.
                r = client.get(f"{self.base_url}/key", headers=headers)
                if r.status_code == 200:
                    return True
                if r.status_code in (401, 403):
                    print(
                        f"[openrouter] ключ отклонён (HTTP {r.status_code}): "
                        f"{(r.text or '')[:120].strip()}"
                    )
                    return False
                # Эндпоинт мог измениться — падаем на старую проверку.
                r2 = client.get(f"{self.base_url}/models", headers=headers)
                return r2.status_code == 200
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
        reasoning_effort: str | None = None,
    ) -> LLMResponse:
        """Отправляет запрос с retry на 429/5xx и обрыв стрима. 3 попытки, backoff 1s→2s→4s."""
        last_exc: Exception | None = None
        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            try:
                return self._chat_once(messages, on_token=on_token, reasoning_effort=reasoning_effort)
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
            except httpx.RemoteProtocolError as e:
                # Обрыв стрима: соединение закрыто до/во время чтения.
                # Ретраим всегда (статуса нет), после MAX_ATTEMPTS — raise.
                if attempt == self.MAX_ATTEMPTS:
                    raise
                wait = 2 ** (attempt - 1)
                print(
                    f"[openrouter] RemoteProtocolError на попытке "
                    f"{attempt}/{self.MAX_ATTEMPTS}, жду {wait:.1f}s: {e}",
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
        reasoning_effort: str | None = None,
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
            "max_tokens": self.max_tokens,
        }
        if reasoning_effort:
            payload["reasoning"] = {"effort": reasoning_effort}

        t0 = time.time()
        chunks: list[str] = []
        input_tokens = 0
        output_tokens = 0
        cost_usd = 0.0
        model_name = self.model
        finish_reason: str | None = None
        reasoning_chars = 0
        reasoning_tokens = 0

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
                        ctd = usage.get("completion_tokens_details") or {}
                        rt = ctd.get("reasoning_tokens")
                        if isinstance(rt, int):
                            reasoning_tokens = rt

                    # delta.content
                    choices = data.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    fr = choice.get("finish_reason")
                    if fr:
                        finish_reason = fr
                    delta = choice.get("delta") or {}
                    rc = delta.get("reasoning")
                    if rc:
                        reasoning_chars += len(rc)
                    rcc = delta.get("reasoning_content")
                    if rcc:
                        reasoning_chars += len(rcc)
                    chunk = delta.get("content") or ""
                    if chunk:
                        chunks.append(chunk)
                        if on_token is not None:
                            try:
                                on_token(chunk)
                            except Exception:
                                pass

        elapsed = time.time() - t0
        content = "".join(chunks)

        empty_reason: str | None = None
        if not content:
            if finish_reason == "content_filter":
                empty_reason = "content_filter"
            elif finish_reason == "length" or reasoning_tokens > 0 or reasoning_chars > 0:
                empty_reason = "reasoning_exhausted"
            else:
                empty_reason = "broken"
            print(
                f"[openrouter] пустой content: model={model_name}, "
                f"finish_reason={finish_reason}, "
                f"reasoning_tokens={reasoning_tokens}, "
                f"reasoning_chars={reasoning_chars}, "
                f"empty_reason={empty_reason}",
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
            finish_reason=finish_reason,
            reasoning_tokens=reasoning_tokens,
            reasoning_chars=reasoning_chars,
            empty_reason=empty_reason,
        )
