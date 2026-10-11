"""Запуск ReAct с полным traceback."""

import sys
sys.stdout.reconfigure(encoding="utf-8")

import os
import traceback
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

from agent.providers.ollama import OllamaProvider
from agent.tools import get_default_tools
from agent.react.loop import ReActLoop


def main():
    provider = OllamaProvider(
        model=os.getenv("LOCAL_MODEL", "qwen2.5-coder:7b-instruct"),
        timeout=300.0,
    )
    tools = get_default_tools(allow_write=True)
    loop = ReActLoop(provider=provider, tools=tools, max_steps=8, verbose=True)

    try:
        result = loop.run(
            "Прочитай test_macro.bas, найди ошибки, сохрани в output/test_macro_fixed.bas"
        )
        print("\n=== OK ===")
        print(result.final_answer[:500])
    except Exception:
        print("\n=== EXCEPTION ===")
        traceback.print_exc()


if __name__ == "__main__":
    main()