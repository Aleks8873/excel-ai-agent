# COMMANDS.md — стандартные команды (ноут D:\Агент, стационар C:\Агент)

Обновлено: 2026-10-25. HEAD: e065830 (ноут = стационар).
Правила: по одному файлу, ast.parse до write_text, .py-патчи (не -c с JSON), here-string → перекодировка.

---

## 0. venv (не activate — Store-alias перебивает)

Ноут:
  D:\Агент\.venv\Scripts\python.exe

Стационар:
  C:\Агент\.venv\Scripts\python.exe

Проверка версий:
  D:\Агент\.venv\Scripts\python.exe -c "import pandas, bizpack, pyopenvba; print(pandas.__version__, bizpack.__version__, pyopenvba.__version__)"

Ожидается: 3.0.6 0.1.3 6.5.0 (или совместимые).

---

## 1. Git — состояние, коммит, bundle

Состояние:
  cd D:\Агент
  git status
  git --no-pager log --oneline -5

Коммит (после логического блока):
  git add <файл>
  git commit -m "fix(scope): что и почему"
  git status

Bundle (перенос стационар -> ноут):
  cd C:\Агент
  git bundle create C:\Агент\agent_YYYY-MM-DD.bundle --all
  git bundle verify C:\Агент\agent_YYYY-MM-DD.bundle

На ноуте:
  cd D:\Агент
  git pull D:\Агент\agent_YYYY-MM-DD.bundle master
  git --no-pager log --oneline -5
  Remove-Item D:\Агент\agent_YYYY-MM-DD.bundle

.gitignore: *.bundle (артефакт переноса, не в git).

---

## 2. Патч .py-файла — шаблон (3 шага)

Шаг 1 — создать патч-скрипт (here-string):
  @'
  import ast
  from pathlib import Path

  path = Path(r"D:\Агент\agent\react\parser.py")
  src = path.read_text(encoding="utf-8")

  old = 'СТАРЫЙ ФРАГМЕНТ (точно из src)'
  new = 'НОВЫЙ ФРАГМЕНТ'
  assert src.count(old) == 1, "old: " + str(src.count(old))
  src = src.replace(old, new)

  ast.parse(src)
  path.write_text(src, encoding="utf-8", newline="\n")
  print("OK: пропатчен")
  '@ | Set-Content -Encoding UTF8 D:\Агент\_patch_XXX.py

Шаг 2 — перекодировка (BOM -> utf-8, newline=lf):
  D:\Агент\.venv\Scripts\python.exe -c "s=open('D:/Агент/_patch_XXX.py', encoding='utf-8-sig').read(); open('D:/Агент/_patch_XXX.py','w',encoding='utf-8',newline='\n').write(s)"

Шаг 3 — запуск:
  D:\Агент\.venv\Scripts\python.exe D:\Агент\_patch_XXX.py

Если AssertionError: old: 0 — старый фрагмент не совпал. СТОП, пришли:
  Get-Content D:\Агент\<файл> -Encoding UTF8 | Select-Object -Skip N -First 20

---

## 3. Тест .py-файла — шаблон (2 шага)

Шаг 1 — создать тест:
  @'
  import sys
  sys.path.insert(0, r"D:\Агент")
  from agent.tools.data import RunPythonTool
  t = RunPythonTool()
  print("timeout =", t.timeout)
  assert t.timeout == 60, "timeout != 60: " + str(t.timeout)
  print("OK")
  '@ | Set-Content -Encoding UTF8 D:\Агент\_test_XXX.py

Шаг 2 — перекодировка + запуск:
  D:\Агент\.venv\Scripts\python.exe -c "s=open('D:/Агент/_test_XXX.py', encoding='utf-8-sig').read(); open('D:/Агент/_test_XXX.py','w',encoding='utf-8',newline='\n').write(s)"
  $env:PYTHONIOENCODING="utf-8"; $env:PYTHONUTF8="1"
  D:\Агент\.venv\Scripts\python.exe D:\Агент\_test_XXX.py
  Remove-Item Env:PYTHONIOENCODING, Env:PYTHONUTF8

---

## 4. Боевой прогон (main.py, verbose=True, лог в файл)

  cd D:\Агент
  $env:PYTHONIOENCODING="utf-8"; $env:PYTHONUTF8="1"
  " /agent --cloud D:\Агент\output\<файл> <задача>`n/exit" | D:\Агент\.venv\Scripts\python.exe D:\Агент\main.py 2>&1 | Out-File -FilePath D:\Агент\_run_YYYY-MM-DD.log -Encoding UTF8
  Remove-Item Env:PYTHONIOENCODING, Env:PYTHONUTF8

Просмотр:
  Get-Content D:\Агент\_run_YYYY-MM-DD.log -Encoding UTF8 | Select-String -Pattern "OBSERVATION|ERROR|Traceback|Dumont|dropna|\[STOP\]|\[FINAL\]" -Context 2,5
  Get-Content D:\Агент\_run_YYYY-MM-DD.log -Encoding UTF8 | Select-Object -Last 50

Смотрим: [OBSERVATION] после create_report (ERROR), [OBSERVATION] после run_python (Таймаут/bizpack), [STOP]/[FINAL].

---

## 5. Сессия ReAct (vault/memory/sessions)

  $f = Get-ChildItem D:\Агент\vault\memory\sessions\*.md | Sort-Object LastWriteTime -Descending | Select-Object -First 1
  Get-Content $f.FullName -Encoding UTF8

В сессии НЕТ Observation (loop.py:_save_session) — только Thought/Action/Action Input/Final Answer. Observation — в stdout (_run_*.log при verbose=True).

---

## 6. run_python — timeout 60 (фикс 1)

  @'
  import sys
  sys.path.insert(0, r"D:\Агент")
  from agent.tools.data import RunPythonTool
  t = RunPythonTool()
  code = "import pandas as pd" + chr(10) + "df = pd.read_excel(r'output/<файл>.xlsm', sheet_name='Data')" + chr(10) + "print(df.shape)"
  r = t.run(code=code)
  print("OK =", r.ok)
  print("CONTENT:", r.content[:500])
  print("ERROR:", r.error)
  '@ | Set-Content -Encoding UTF8 D:\Агент\_test_runpython.py

Ожидается: OK = True, CONTENT содержит (10000, 8), ERROR: None.

---

## 7. create_report — тест (фикс 3a)

  @'
  import sys
  sys.path.insert(0, r"D:\Агент")
  from agent.tools.dumont_report import CreateReportTool
  t = CreateReportTool()
  r = t.run(csv_path="<csv>", xlsx_path="test_cr.xlsx", pivot_values="<val>", pivot_index="<idx>", pivot_columns="<col>", aggfunc="sum", chart="bar")
  print("OK =", r.ok)
  print("CONTENT:", r.content[:1000])
  print("ERROR:", r.error)
  '@ | Set-Content -Encoding UTF8 D:\Агент\_test_cr.py

Пришли ERROR полностью — по факту фикс.

---

## 8. Чистка временных

  Remove-Item D:\Агент\_patch_*.py, D:\Агент\_test_*.py, D:\Агент\_run_*.log, D:\Агент\_inspect_*.py, D:\Агент\_gen_*.py -ErrorAction SilentlyContinue
  Remove-Item D:\Агент\output\test_*.xlsx, D:\Агент\output\test_*.csv -ErrorAction SilentlyContinue

Временные (_patch_*, _test_*, _gen_*, _inspect_*, _dump_*, _fix_*, _restore_*) — удалять после использования.

---

## 9. Кодировка — правила (PowerShell 5.1)

- Set-Content -Encoding UTF8 в PS 5.1 даёт BOM -> перекодировать через python (utf-8-sig -> utf-8, newline="\n").
- here-string @'...'@ ломается на backtick'ах и \n. В Python-патчах \n писать chr(10).
- Для .md — notepad / .py-патч, не консоль (кириллица в PS 5.1 — кракозябры).
- PowerShell 5.1: команды по одной. Многострочное — через .py, не через python -c "..." с вложенными кавычками.
- run_python: пути в raw-строках (r"c:\Агент\..."), не \\\\.
- create_report / write_excel / write_vba: путь обязательно output/.

---

## 10. Модели и eval

REACT_SYSTEM_PROMPT — правила 1-25 (один Action, JSON, output/, SUMIFS-ссылки, не объединять фамилии, run_python для Data 100+ строк, timeout 60).
parser.py — без unicode_escape (ломал кириллицу). Только re.sub для \n\r\t\"\\.
loop.py — final_answer приоритетнее action (правило 8, is_final первым).

Eval:
  cd D:\Агент
  $env:PYTHONIOENCODING="utf-8"; $env:PYTHONUTF8="1"
  D:\Агент\.venv\Scripts\python.exe D:\Агент\tests\evals\run_evals.py --task <task> --model <model>
  Remove-Item Env:PYTHONIOENCODING, Env:PYTHONUTF8

---

## 11. TUI (textual-serve, localhost:8000)

  cd D:\Агент
  D:\Агент\.venv\Scripts\python.exe D:\Агент\run_web.py
  # открыть http://localhost:8000

textual 8.2.8, textual-filelink 0.10.1, textual-serve 1.1.3.
textual-filedrop / textual-terminal — НЕ ставить (конфликт с textual 8.x).
FileDrop — on_paste (путь .xlsm/.csv -> Input). on_button_pressed — не btn.on_click.
_on_step — threading.get_ident() == self._thread_id -> напрямую, иначе call_from_thread.
run_worker(partial(self._run_react, task), thread=True).

---

## 12. Открытые фиксы (2026-10-25)

1. create_report падает (шаги 11/13/16/19 боевого прогона). Observation НЕ в сессии. Нужен _run_*.log (verbose=True) -> ERROR -> фикс 3c.
2. loop.py:_save_session НЕ сохраняет Observation (слепая зона). Фикс 4: ReActStep.observation + _save_session (обрезать 500 символов).
3. parser.py: шаг 3 дал {"_raw": "..."} (двойное экранирование) — модель исправилась сама. Фикс 6.
4. output/ забит старыми .xlsm (16 штук на стационаре) — почистить.

Закрыто (коммиты): 9c39424 (timeout 60), ea1b676 (normalize_df snake_case), 5332014 (parser Action+Final), 657e987 (dropna из pivot_table+stack), e065830 (description pivot_columns без NaN).
