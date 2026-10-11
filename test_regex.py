import re

raw = '{"path": "output/test.bas", "content": "Sub Test()\\nEnd Sub"}'
m = re.search('"content"\\s*:\\s*"(.+?)"\\s*\\}?\\s*$', raw, re.DOTALL)
if m:
    content = (
        m.group(1)
        .replace("\\n", "\n")
        .replace('\\"', '"')
        .replace("\\'", "'")
        .replace("\\\\", "\\")
    )
    print("OK, content:")
    print(content)
else:
    print("FAIL: не найдено")