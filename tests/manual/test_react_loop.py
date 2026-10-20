"""Тест ReAct-цикла на локальной модели."""

import sys
sys.stdout.reconfigure(encoding="utf-8")

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

from agent.providers.ollama import OllamaProvider
from agent.tools import get_default_tools
from agent.react.loop import ReActLoop


def main():
    model = os.getenv("LOCAL_MODEL", "qwen2.5-coder:7b-instruct")
    timeout = float(os.getenv("OLLAMA_TIMEOUT", "180"))

    provider = OllamaProvider(model=model, timeout=timeout)
    tools = get_default_tools()

    loop = ReActLoop(
        provider=provider,
        tools=tools,
        max_steps=8,
        verbose=True,
    )

    task = (
        "Проверь файл test_macro.bas на ошибки и дай решение. "
        "Прочитай файл, найди проблемы, дай финальный ответ."
    )

    result = loop.run(task)

    print("\n" + "=" * 60)
    print("РЕЗУЛЬТАТ:")
    print("=" * 60)
    print(f"stopped_reason: {result.stopped_reason}")
    print(f"iterations: {result.iterations}")
    print(f"prompt_tokens: {result.total_prompt_tokens}")
    print(f"completion_tokens: {result.total_completion_tokens}")
    print(f"\nFINAL ANSWER:\n{result.final_answer}")


if __name__ == "__main__":
    main()
