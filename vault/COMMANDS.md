# COMMANDS — быстрый доступ

Обновлено: 2026-10-25. HEAD: d80db37 (ноут = стационар).
Ноут: D:\Агент. Стационар: C:\Агент.

---

## venv (не activate — Store-alias перебивает)

Ноут:
  D:\Агент\.venv\Scripts\python.exe

Стационар:
  C:\Агент\.venv\Scripts\python.exe

Проверка:
  D:\Агент\.venv\Scripts\python.exe --version
  D:\Агент\.venv\Scripts\python.exe -c "import pandas, bizpack, pyopenvba; print(pandas.__version__, bizpack.__version__, pyopenvba.__version__)"

---

## Git — состояние, коммит, перенос

Состояние:
  cd D:\Агент
  git status
  git --no-pager log --oneline -5

Коммит:
  git add <файл>
  git commit -m "fix(scope): что и почему"
  git status

Перенос стационар -> ноут (bundle):
  # стационар
  cd C:\Агент
  git bundle create C:\Агент\agent_YYYY-MM-DD.bundle --all
  git bundle verify C:\Агент\agent_YYYY-MM-DD.bundle

  # ноут (bundle скопировать на D:\Агент)
  cd D:\Агент
  git pull D:\Агент\agent_YYYY-MM-DD.bundle master
  git --no-pager log --oneline -5
  Remove-Item D:\Агент\agent_YYYY-MM-DD.bundle

---

## Запуск панели — веб (браузер, localhost:8000)

  cd D:\Агент
  D:\Агент\.venv\Scripts\python.exe D:\Агент\run_web.py
  # открыть http://localhost:8000

Остановка: Ctrl+C в консоли.

---

## Запуск панели — терминал (TUI, textual)

  cd D:\Агент

  # Super (active, стабильнее) — Excel, данные, отчёты, формулы
  D:\Агент\.venv\Scripts\python.exe -m agent.tui --cloud-nemotron-super

  # Ultra (status: risk, free; fallback -> super)
  D:\Агент\.venv\Scripts\python.exe -m agent.tui --cloud-nemotron-ultra

  # DeepSeek (active)
  D:\Агент\.venv\Scripts\python.exe -m agent.tui --cloud-deepseek

  # Good (alias на Super?)
  D:\Агент\.venv\Scripts\python.exe -m agent.tui --cloud-good

  # Локально (Ollama) — по умолчанию БЕЗ флага; нужен запущенный Ollama + модель
  D:\Агент\.venv\Scripts\python.exe -m agent.tui

  # С задачей сразу (без ввода в панели)
  D:\Агент\.venv\Scripts\python.exe -m agent.tui --cloud-nemotron-super "Очисти файл, проанализируй и сделай сводную"

ВАЖНО: без --cloud-* TUI уходит в Ollama (127.0.0.1:11434). Если Ollama не отвечает — HTTP 404 на /api/chat. Для Excel-задач — --cloud-nemotron-super (active), не --cloud-nemotron-ultra (risk).

Выход: Ctrl+Q.

---

## Флаги моделей (по config/models.yaml, 2026-10-25)

  --cloud-nemotron-super   super     active
  --cloud-nemotron-ultra   ultra     risk  (fallback: super)
  --cloud-north            north             (fallback: super)
  --cloud-lightning        lightning         (fallback: super, не для боевых)
  --cloud-good             good              (fallback: super)
  --cloud-deepseek         deepseek  active
  --cloud-big              big               (fallback: super)
  --cloud-opus             opus              (fallback: super)
  --cloud                  (мёртвая, history)

  local_3b (ноут), local_7b (стационар) — flag: null, запуск без флага.

---

## Запуск моделей — CLI (main.py)

Интерактивный CLI:
  cd D:\Агент
  D:\Агент\.venv\Scripts\python.exe D:\Агент\main.py

Внутри:
  /agent --cloud-nemotron-super <задача>    # Super (active) — для Excel
  /agent --cloud-nemotron-ultra <задача>    # Ultra (risk, fallback super)
  /agent --cloud-deepseek <задача>          # DeepSeek (active)
  /agent <задача>                           # локально (Ollama)
  /cost                                     # расходы
  /exit

Одна задача без интерактива (stdin):
  " /agent --cloud-nemotron-super <задача>`n/exit" | D:\Агент\.venv\Scripts\python.exe D:\Агент\main.py

Лог в файл (verbose=True, Observation в stdout):
  $env:PYTHONIOENCODING="utf-8"; $env:PYTHONUTF8="1"
  " /agent --cloud-nemotron-super <задача>`n/exit" | D:\Агент\.venv\Scripts\python.exe D:\Агент\main.py 2>&1 | Out-File -FilePath D:\Агент\_run.log -Encoding UTF8
  Remove-Item Env:PYTHONIOENCODING, Env:PYTHONUTF8

---

## Боевой прогон — пример (kaggle_cafe_dirty.xlsm)

  cd D:\Агент
  $env:PYTHONIOENCODING="utf-8"; $env:PYTHONUTF8="1"
  " /agent --cloud-nemotron-ultra 
  **Очисти файл, проанализируй и сделай сводную на своё усмотрение, все расчеты которые сделаны должны быть с формулами, в ячейках сохрани формулы где они должны быть `D:\Агент\output\dirty_cafe_sales.csv`**`n/exit" | D:\Агент\.venv\Scripts\python.exe D:\Агент\main.py 2>&1 | Out-File -FilePath D:\Агент\_run.log -Encoding UTF8
  Remove-Item Env:PYTHONIOENCODING, Env:PYTHONUTF8

Просмотр лога:
  Get-Content D:\Агент\_run.log -Encoding UTF8 | Select-String -Pattern "OBSERVATION|ERROR|Traceback|\[STOP\]|\[FINAL\]" -Context 2,5
  Get-Content D:\Агент\_run.log -Encoding UTF8 | Select-Object -Last 50

---

## Ollama (локальная модель)

Проверка:
  ollama --version
  ollama list
  ollama ps

Ручной тест /api/chat:
  $body = '{"model":"qwen2.5-coder:3b-instruct","messages":[{"role":"user","content":"test"}],"stream":false}'
  Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/chat" -Method Post -Body $body -ContentType "application/json"

Если 404:
  - ollama --version < 0.1.24 -> обновить Ollama
  - ollama list не содержит LOCAL_MODEL -> ollama pull qwen2.5-coder:3b-instruct (ноут) / :7b-instruct (стационар)
  - .env: LOCAL_MODEL должен совпадать с ollama list

Локальная модель в реестре: local_3b (ноут), local_7b (стационар) — config/models.yaml

---

## Eval (run_evals.py)

  cd D:\Агент
  $env:PYTHONIOENCODING="utf-8"; $env:PYTHONUTF8="1"
  D:\Агент\.venv\Scripts\python.exe D:\Агент\tests\evals\run_evals.py --task <task> --model <model>
  Remove-Item Env:PYTHONIOENCODING, Env:PYTHONUTF8

Список задач:
  Get-ChildItem D:\Агент\tests\evals\tasks\*.json | Select-Object Name

---

## Сессия ReAct (vault/memory/sessions)

  $f = Get-ChildItem D:\Агент\vault\memory\sessions\*.md | Sort-Object LastWriteTime -Descending | Select-Object -First 1
  Get-Content $f.FullName -Encoding UTF8

В сессии НЕТ Observation — только Thought/Action/Action Input/Final Answer. Observation — в _run.log (verbose=True).

---

## Obsidian (vault)

Открыть vault: File -> Open folder as vault -> D:\Агент\vault
Перезагрузить: Ctrl+R
Заметки: vault/COMMANDS.md, vault/skills/*.md, vault/memory/sessions/*.md

---

## Чистка временных

  Remove-Item D:\Агент\_patch_*.py, D:\Агент\_test_*.py, D:\Агент\_run*.log, D:\Агент\_inspect_*.py, D:\Агент\_gen_*.py -ErrorAction SilentlyContinue
  Remove-Item D:\Агент\output\test_*.xlsx, D:\Агент\output\test_*.csv -ErrorAction SilentlyContinue

---

## Правила (коротко)

- PowerShell 5.1: команды по одной. Многострочное — через .py, не -c "..." с вложенными кавычками.
- here-string @'...'@ ломается на backtick'ах и \n. В Python-патчах \n писать chr(10).
- Set-Content -Encoding UTF8 в PS 5.1 даёт BOM -> перекодировать через python (utf-8-sig -> utf-8, newline="\n").
- run_python: пути в raw-строках (r"c:\Агент\..."), не \\\\.
- create_report / write_excel / write_vba: путь обязательно output/.
- TUI без --cloud-* уходит в Ollama (404, если Ollama не отвечает). Для Excel — --cloud-nemotron-super (active), не --cloud-nemotron-ultra (risk).
