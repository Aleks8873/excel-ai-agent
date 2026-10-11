"""Отладка парсера Action Input."""

import sys
sys.stdout.reconfigure(encoding="utf-8")

from agent.react.parser import _parse_action_input


cases = [
    '{"path": "test.bas"}',
    '{"\\"path\\"": "test.bas"}',
    '{"\\"path\\"": "output/test_macro_fixed.bas", "\\"content\\"": "Sub Test()"}',
    '"{\\"path\\": \\"test.bas\\"}"',
    '{"path": "output/test_macro_fixed.bas", "content": "Sub ProcessData()\\n    Dim ws As Worksheet"}',
]

for c in cases:
    print("=" * 60)
    print(f"IN:  {c!r}")
    result = _parse_action_input(c)
    print(f"OUT: {result}")