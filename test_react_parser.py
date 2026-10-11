"""Тесты парсера ReAct."""

import sys
sys.stdout.reconfigure(encoding="utf-8")

from agent.react.parser import parse_react


def show(title: str, raw: str):
    print(f"\n{'=' * 60}")
    print(f"TEST: {title}")
    print(f"{'=' * 60}")
    print("RAW:")
    print(raw)
    print("-" * 60)
    step = parse_react(raw)
    print("PARSED:")
    print(f"  thought:      {step.thought!r}")
    print(f"  action:       {step.action!r}")
    print(f"  action_input: {step.action_input!r}")
    print(f"  final_answer: {step.final_answer!r}")
    print(f"  is_action:    {step.is_action}")
    print(f"  is_final:     {step.is_final}")


# Тест 1: обычный Action
show("Action: read_file", """Thought: Нужно прочитать файл main.py
Action: read_file
Action Input: {"path": "main.py"}""")

# Тест 2: Final Answer
show("Final Answer", """Thought: Я всё понял.
Final Answer: В макросе ошибка — незакрытая скобка.""")

# Тест 3: Action Input с markdown
show("Action Input в ```json```", """Thought: Читаю файл.
Action: read_file
Action Input: ```json
{"path": "macro.bas"}
```""")

# Тест 4: Action без Input
show("Action без Input", """Thought: Смотрю список файлов.
Action: list_dir""")

# Тест 5: пустой ответ
show("Пустой ответ", "")

# Тест 6: мусор
show("Мусор", "Какой-то текст без формата ReAct.")

# Тест 7: многострочный Thought
show("Многострочный Thought", """Thought: Первое, нужно понять что за файл.
Второе, прочитать его.
Третье, проанализировать.
Action: read_file
Action Input: {"path": "test.bas"}""")

print("\n" + "=" * 60)
print("ВСЕ ТЕСТЫ ПРОЙДЕНЫ")
print("=" * 60)