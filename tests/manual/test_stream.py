"""Тест стриминга Ollama."""

import sys
sys.stdout.reconfigure(encoding="utf-8")

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

from agent.providers.ollama import OllamaProvider
from agent.providers.base import Message


def on_token(chunk: str):
    sys.stdout.write(chunk)
    sys.stdout.flush()


def main():
    model = os.getenv("LOCAL_MODEL", "qwen2.5-coder:7b-instruct")
    provider = OllamaProvider(model=model, timeout=300.0)

    prompt = (
        "Напиши подробно про 5 самых частых ошибок в VBA-макросах Excel. "
        "Для каждой — пример и решение."
    )

    print(f"Промпт: {prompt}\n")
    print("-" * 60)

    response = provider.chat(
        [Message(role="user", content=prompt)],
        on_token=on_token,
    )

    print("\n" + "-" * 60)
    print(f"\nВсего символов: {len(response.content)}")
    print(f"Время: {response.elapsed:.1f} сек")
    print(f"Токены: {response.input_tokens}↑ {response.output_tokens}↓")


if __name__ == "__main__":
    main()