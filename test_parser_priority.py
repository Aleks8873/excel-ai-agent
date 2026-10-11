"""Тест: приоритет Action над Final Answer."""

import sys
sys.stdout.reconfigure(encoding="utf-8")

from agent.react.parser import parse_react


# Случай 1: Action + Final Answer в одном ответе → должен выбраться Action
text1 = """Thought: test
Action: read_file
Action Input: {"path": "x"}
Final Answer: foo"""

s1 = parse_react(text1)
print("Тест 1 (Action + Final Answer):")
print(f"  action:       {s1.action!r}")
print(f"  action_input: {s1.action_input!r}")
print(f"  final_answer: {s1.final_answer!r}")
print(f"  is_action:    {s1.is_action}")
print(f"  is_final:     {s1.is_final}")
print()

# Случай 2: только Final Answer → должен выбраться Final Answer
text2 = """Thought: всё понял.
Final Answer: код исправлен."""

s2 = parse_react(text2)
print("Тест 2 (только Final Answer):")
print(f"  action:       {s2.action!r}")
print(f"  final_answer: {s2.final_answer!r}")
print(f"  is_final:     {s2.is_final}")
print()

# Случай 3: только Action
text3 = """Thought: читаю.
Action: read_file
Action Input: {"path": "y"}"""

s3 = parse_react(text3)
print("Тест 3 (только Action):")
print(f"  action:       {s3.action!r}")
print(f"  is_action:    {s3.is_action}")
print()

print("Ожидаемо:")
print("  Тест 1: action='read_file', final_answer=None")
print("  Тест 2: action=None, final_answer='код исправлен.'")
print("  Тест 3: action='read_file'")