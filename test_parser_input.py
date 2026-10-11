import sys
sys.stdout.reconfigure(encoding="utf-8")

from agent.react.parser import _parse_action_input


tests = [
    ('{"path": "x"}',                              {"path": "x"}),
    ('"{\\"path\\": \\"x\\"}"',                    {"path": "x"}),
    ("'{\"path\": \"x\"}'",                        {"path": "x"}),
    ('```json\n{"path": "x"}\n```',                {"path": "x"}),
    ("{'path': 'x'}",                              {"path": "x"}),
    ('{"path": "x", "content": "hi"}',             {"path": "x", "content": "hi"}),
]

for raw, expected in tests:
    result = _parse_action_input(raw)
    ok = result == expected
    print(f"{'OK ' if ok else 'FAIL'} | raw={raw!r}")
    print(f"      got:      {result}")
    print(f"      expected: {expected}")
    print()