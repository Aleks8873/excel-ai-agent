import httpx
import time

def ask_ollama(prompt: str, model: str = "qwen2.5-coder:7b") -> str:
    """Отправляет запрос в Ollama и возвращает ответ."""
    t0 = time.time()

    # trust_env=False — игнорировать HTTP_PROXY / HTTPS_PROXY из окружения.
    # Для localhost прокси не нужен и только мешает.
    with httpx.Client(timeout=300, trust_env=False) as client:
        resp = client.post(
            "http://127.0.0.1:11434/api/chat",
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    elapsed = time.time() - t0
    print(f"[{elapsed:.1f}s] Модель: {data.get('model')}")
    return data["message"]["content"]


if __name__ == "__main__":
    answer = ask_ollama("Объясни в двух предложениях, что такое HTTP.")
    print(answer)