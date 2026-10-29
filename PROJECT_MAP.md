# 📋 Карта проекта: AI-агент с роутером

**Обновлено:** 2026-10-30
**Машина:** Ноут (D:\Агент) — основной, Стационар (C:\Агент) — синхронизирован (bundle)
**Среда:** PowerShell 7.6.9 (`pwsh`), кириллица UTF-8 читается штатно. Старая 5.1 — только запасной вариант.
**Git:** HEAD = `52a248c` (эталон для отката до сессии: `a8a5898`)
**Remote:** не настроен (перенос через git bundle)
**Состояние:** рабочий инструмент; ядро устойчиво (10 патчей, регресс 3/3 eval зелёный); можно брать заказы

---

## 🆕 Сессия 2026-10-29/30 (Блоки 1–2: разбор багов, 10 патчей) — HEAD `52a248c`

**Сделано (закрыто):**
- **Блок 1 (критическое, `data.py` + `loop.py`):** #70 (отказ, если лист задан и в `data`, и в `data_from_file`); #13/#14 (`_apply_formulas` через `_is_dynamic_array`/`ArrayFormula`/`_normalize_xlfn` — `XLOOKUP` в `values` даёт число, не `#NAME?`); #15 (`run_python` удаляет новые `.xlsm/.xlsb`, `.csv` не трогает); #11 (`data_from_file` sandbox — только внутри `Path.cwd()`, выход → отказ); #1/#55 (`_new_files_in_output` — только `.xlsx/.xlsm/.xlsb`, промежуточные `.py/.csv` не результат).
- **#20 (TUI, `app.py`):** `_clear_pending` — в главном потоке прямой `_enable_new_task`, `call_from_thread` только из чужого (был `RuntimeError` после `resume`).
- **Блок 2 (серьёзное):** #3 (`loop.py` — разделены `_verify_no_write`/`_verify_missing`, лимит одного не блокирует другой); #9 (`parser.py` — `Action:` только в начале строки, не ловить внутри `Action Input`/VBA); #7 (`parser.py` — незакрытая кавычка не превращает хвост JSON в `\n`); #38 (`_is_dynamic_array` ловит `_xlfn.FILTER`); #66/#67 (`data_from_file`: cp1251/`;`, strip, пустые строки и NaN → пусто).
- **`normalize_df` strip имён колонок** (`52a248c`). Корень `excel_report_live` 0/5: `pd.read_excel` вернул `'Категория '` (пробел) → модель `KeyError` → битый JSON → `_raw`-петля 20 шагов. После strip — 5/5.

**Факты прогонов:**
- **TUI (боевой, `--apply --cloud-nemotron-ultra`):** «Сделай отчёт по продажам» → 8 шагов, 85s, `final_answer`, `Total sales = 3 964 406` (эталон), `sales_report.xlsx` (Data/Pivot/Charts). Регресса от 10 патчей нет.
- **`vba_refactor` (Ultra):** 4/4, 3 шага, 93s.
- **`excel_report_formulas_real` (Ultra):** 5/5, 8 шагов, 132s, `Pivot!F6 = 3 905 785` (±2%), 25 `SUMIFS(Data!...)`, `no_formula_errors` чисто.
- **`excel_report_live` (Ultra):** до strip — 0/5 (`max_steps`, 20 шагов, 254k↑); после — **5/5**, 12 шагов, 219s, `Pivot!F6 = 3 905 785`.
- **`sb_33722` (Ultra):** 2/3 (`golden_match` 0/5, `#VALUE!`) — **не регресс ядра**: модель не заполнила `H2` (границы перцентилей), формула ссылается на пустой `H2`. Нестабилен, для регресса ядра не использовать.

**Коммиты (10):** `a8a5898` (карта), `d84dbf9` (Блок 1), `fa8ef1b` (#20 TUI), `010f4a3` (#3), `b7233c2` (#9/#7), `ca83c57` (#38/#66/67), `52a248c` (strip колонок).

**Осталось (Блок 3, доки):** `COMMANDS.md` — TUI = `python -m agent.tui --apply --cloud-nemotron-ultra`, без `--cloud-*` = `ultra` (Super 404); `PROJECT_MAP.md` — сжатие старых блоков (дубли #42/#57). Из статьи — правила в конце промпта, `<data>…</data>`, JSON-трейс (следующая сессия).

---

## 🆕 Сессия 2026-10-28 (ask_user: вопрос → ответ → продолжение) — HEAD `73afcb7`

**Сделано (закрыто навсегда):**
- **Ядро.** `ask_user` → `ToolResult(pending=True)` → цикл останавливается с `stopped_reason="need_info"`, `pending_question`, сохранённым `messages`. `resume(task, result, answer)` дописывает ответ и продолжает **с того же шага** (не с нуля). `loop.py`: `run()` → подготовка + `_loop()`; `resume()` рядом.
- **Лимит вопросов.** `max_ask=3` (параметр `ReActLoop`), `_ask_count` сбрасывается в `run()`. На 4-й попытке `ask_user` не останавливает цикл, а возвращает модели отказ «лимит исчерпан, решай сам / давай финал».
- **`[VERIFY]` не бесконечный.** Не больше 2 предупреждений за прогон (`_verify_count`). После исчерпания — финал принимается, но **честно**: если файла нет, в `final_answer` добавляется «⚠️ ВНИМАНИЕ: модель не вызвала ни одного пишущего инструмента и файл не создан» (`_no_write_warned`).
- **Промпт — правило 27.** `ask_user` только для критичных данных (путь, целевая колонка, куда сохранять, что считать). Не для косметики (формат даты, ширина, стиль). Не переспрашивать то, что уже есть. Не давать `final_answer` с вопросом вместо `ask_user`.
- **TUI (`agent/tui/app.py`).** Событие `need_info` → вопрос в чате (`❓ Вопрос: ...` + подсказка), кнопка **«Новая задача»** становится активной. Enter при активной паузе = ответ → `resume`. Кнопка или `/new <задача>` — отмена вопроса и новая задача.
- **eval (`scripts/run_evals.py`).** `task["answers"]` — список ответов; при `need_info` берётся следующий, вызывается `resume`. Если ответов нет — `[eval] need_info без ответа (task=...)` и критерии проверяются как есть (без зависания). `format_report` уже пишет `stopped_reason`.
- **CLI (`main.py`).** При `need_info` — `❓ Вопрос: ...` и `input("Ответ (/cancel — отменить): ")`. Ответ → `resume`. `/cancel` или пусто → вопрос отменён, возврат в REPL.

**Попутно (найдено боевыми прогонами):**
- **`run_python` не удаляет существующие `output/*.xlsx`** (`4802fe1`). Раньше при попытке модели дописать `.xlsx` через `openpyxl` валидатор удалял готовый файл (боевой прогон: шаг 13 удалил `sales_report.xlsx`, 2 лишних шага). Теперь: **новые** `.xlsx` удаляются (обход валидатора), **существующие** — не трогаются, возвращается отказ «НЕ изменены через run_python (файл сохранён)».
- **Парсер чинит «живые» `\n` внутри JSON-строк** (`f94d6fb`). Ultra регулярно отдаёт `Action Input: {"code": "...<живой перенос>..."}` — это невалидный JSON, `json.loads` падал, Action Input уходил в `{"_raw": ...}`, модель тратила шаги на «try differently». Функция `_fix_control_chars_in_strings` заменяет `\n`/`\r`/`\t` **внутри** строк на `\\n`/`\\r`/`\\t`. Корректные входы не ломаются (регресс-тест 5/5: корректный `\\n`, простой JSON, markdown-обёртка, живые `\n`, экранированная кавычка).

**Коммиты:** `9d19a19` (ядро ask_user + pending), `1c21a9c` (resume), `0931017` (лимит вопросов), `a589bd2` (лимит [VERIFY] + честный финал), `7bb79f6` (TUI), `ee0b8b9` (eval answers/resume), `73afcb7` (CLI), `4802fe1` (run_python keep xlsx), `f94d6fb` (parser multiline).

**Факты прогонов:**
- **TUI (боевой).** «Сделай отчёт по продажам» → шаг 4 `ask_user` → `run_end: need_info` → ответ пользователя → шаги 5–18 → `final_answer`, `output/sales_report.xlsx` (Data/Pivot/Charts/Formulas). `stopped_reason` первого этапа `need_info`, второго — `final_answer`.
- **CLI (боевой).** `/agent --apply --cloud-nemotron-ultra Сделай отчёт по продажам.` → модель не спросила (данные нашла сама), 9 шагов, 173.3s, 60 085↑ / 2 294↓, `Total sales: 3 964 406` (эталон ±2%), `output/sales_report.xlsx`. Правило 27 не сработало зря.
- **eval `sb_38537` (Ultra).** 2/3: `file_exists` ✅, `no_formula_errors` ✅, `golden_match` ❌ 15/34 (`A8: ours=ABC123-02-015 gold=ABC123-02-010` — модель сдвинула нумерацию). `need_info` не появился, `stopped_reason=final_answer`. Это **не регресс `ask_user`**, а известная проблема `sb_38537`.
- **Мок-тесты (все зелёные).** `ask_user → need_info`; `resume → продолжение с шага 2`; лимит (3 → `need_info`, 4-й → отказ → финал); `[VERIFY]` (2 предупреждения → 3-й шаг финал, а не 10); честный финал (`⚠️ файл не создан`); eval `resume` (answers → файл создан); `run_python` keep xlsx (файл не удалён, отказ); parser regression 5/5.

**Хвосты (в очередь, не блокеры):**
- `sb_38537` `golden_match` 15/34 — сдвиг нумерации. Отдельная задача.
- `sb_*.json` — битая кириллица в `description`/`prompt` (UTF-8, прочитанный как cp1251). Чинить отдельно.
- **PowerShell 7.6.9 установлен** (через `.msi` с GitHub Releases; `winget` дал `0x80070422` — служба). `pwsh` в PATH, кириллица UTF-8 читается штатно. Запуск: Пуск → «PowerShell 7». 5.1 — запасной.

---
## 🎯 Эталонные точки отката

При регрессе — откат на одну из этих точек (`git reset --hard <sha>` или `git revert`), не «чинить вслепую».

| Правило 22 уточнено: Data-лист 100+ строк — через `run_python`, не `write_excel` | (коммит) | Ultra 5/5, 17→10 шагов, −65% токенов |

- `3542744` — сессия 2026-10-24 (боевой VBA): `cafe_report_with_macro` — Ultra **8/8**, 20 шагов, 278s. `write_vba` in-place + description «целевой файл, openpyxl не VBA».

## 🆕 Сессия 2026-10-25 (TUI + ревью) — HEAD `cc30e4a`

**Сделано (закрыто):**
- **#31** (deps): `textual-serve==1.1.3` в `requirements.txt` — `013cce2`.
- **#29 + #27** (TUI): `TextArea(read_only=True)` для чата/лога (выделение мышью, копирование `Ctrl+Insert` — не `Ctrl+C`, чтобы не конфликтовать с терминалом); панель «📁 Файлы» на `ListView` (клик = открыть через `os.startfile`), toggle панели по клику на `📁` (вверху лога, скрывает `#files-col` полностью); `.xlsx` добавлен в `on_paste` — `45ad71f`.
- **⚠️ гипотеза Z (файлы НЕ найдены) — ЗАКРЫТА**. Факт: TUI был запущен до патча 7, старый `loop.py` в памяти. После перезапуска — прогон Ultra 20:53, `final_answer` без ⚠️, отчёт 441.6 KB / 9 960 строк, формулы. Все 7 фиксов работают вместе.

**Факты:**
- Запуск TUI — **всегда `--cloud-nemotron-ultra`** (Super — 404, серверно сломан).
- Копирование из чата/лога — **`Ctrl+Insert`** (выделить мышью → `Ctrl+Insert` → вставить). `Ctrl+C` — терминал.
- SNAPSHOT_2026-10-25.md — **заморожен** (история). Вся актуальная информация — здесь.

**Закрыто (продолжение сессии):**
- **#13** (`loop.py`) — `d80db37`: в начале `run()` сбрасываются `_fallback_used = False` и `provider = _original_provider` (TUI переиспользует `react`, флаг/провайдер не «протекают» между прогонами). Тест доказан: 1-й прогон → fallback, 2-й прогон начинается с `_original_provider` (`CALLS[0] == 'fake-broken'` на обоих).

**Открыто (следующее):**
- **#20** (`main.py`): дефолт `good -> ultra -> next` (Super 404).
- **#2** (`data.py`): `normalize_df` на пустом df (0 строк — не raise).
- **#15** (`test_parser_priority.py`): обновить (final приоритетнее action — правильное поведение).
- Задача `dirty_cafe_sales.csv` — отложена, ждёт ТЗ (срезы, `formulas_mode="keep"`, `Data` значениями).
---
- `f130c9e` — сессия 2026-10-24 (Kaggle fix): `cafe_report` — путь в fixtures + требование A (ERROR/UNKNOWN). Ultra 5/5, 16 шагов, 295s (ноут).
- `b339943` — сессия 2026-10-24 (Kaggle): eval `cafe_report` (10k грязных строк, `.xlsm` из CSV), `no_error_values` в `run_evals.py`. Ultra 5/5 и 4/5 (нестабильность free-пула).
- `361ba23` — сессия 2026-10-24 (VBA): `write_vba(create_new=True)` + eval `vba_create_macro` (Ultra 4/4, 3 шага, 55s).
- `0bc5af9` — сессия 2026-10-24 (VBA): E1 в `write_excel` (append видит листы файла) + eval `vba_report_clean` (Ultra 6/6, 7 шагов, 96s).
- `95fe9d6` — сессия 2026-10-24 (VBA): `read_vba` / `write_vba` + eval `vba_refactor` (Ultra 4/4, 3 шага, 41s).
- `7cc4c66` — сессия 2026-10-24 (VBA): `read_vba` / `write_vba` через pyOpenVBA 6.5.0, round-trip 8/8 (без eval).
- `24965ca` — сессия 2026-10-23: правило 25 (SUMIFS-ссылки), валидация `write_excel`, TEMP skill off, `bizpack` в requirements, shim `sheet_name=None`.
- `1604e58` — P2.5: WriteExcelTool multi-sheet + формулы, `excel_report_formulas_real` 5/5 (Super).
- `e6f8f82` — `bizpack` встроен: Ultra + bizpack 5/5, 10 шагов, 120s, 82k↑.

## 🆕 Сессия 2026-10-24 (HEAD после правила 22)

**Сделано:**
- **Правило 22 уточнено** в `REACT_SYSTEM_PROMPT`: Data-лист отчёта (100+ строк) — через `run_python` + `pandas.to_excel`/`openpyxl`, не через `write_excel` (там — только агрегаты 5–20 строк и Pivot с формулами). Причина: Ultra обходила `write_excel` через openpyxl — 17 шагов, 225k↑.
- **Эффект:** Ultra 5/5, **10 шагов** (было 17), **154s** (было 267s), **78k↑** (было 225k↑). `Pivot!F6 = 3 905 785` (эталон ±2%).
- **Сжатие skill — не приоритет:** `excel_processing.md` имеет `triggers: []` (отключён), `active: []`, `extra_context: 0` — в прогоне не участвует. Раздутие было не от skill, а от правила 22.

**Открыто:** #9 (`empty_reason`), баг Ultra (нестабильная потеря строк), #7/#20-24 (отложено).
---

## 🆕 Сессия 2026-10-24 (VBA) — HEAD `7cc4c66`

**Сделано:**
- **pyOpenVBA 6.5.0** установлен (`requirements.txt`, фикс версии). Python 3.12.10, чистый Python, без зависимостей, без Excel/COM.
- **`agent/tools/vba.py`** — новый файл:
  - `ReadVbaTool` (`read_vba`): список модулей + превью, или полный исходник по `module`. Файлы `.xlsm`/`.xlsb`/`.xlam`.
  - `WriteVbaTool` (`write_vba`): `set_module` для существующих, `create_if_missing=True` → `add_module` для новых. Всегда пишет в `output/`, исходник не тронут. Параметр `output_path` — перезапись файла в `output/` (не исходника).
- **`__init__.py`**: `read_vba` в базовом списке, `write_vba` при `allow_write=True`.
- **`vba_analysis.md`**: блок «Инструменты» — `.xlsm`/`.xlsb` читать только через `read_vba`, `read_file` вернёт бинарный мусор; `.bas` — через `read_file`.
- **Тест round-trip (8 проверок, `ALL OK`)**: `create_new` → `set_module` (`Module1`, `ThisWorkbook`) → `read_vba` (список, модуль) → `write_vba create_if_missing=True` (`Module2`, нет в шаблоне) → `read_vba` обратно (правки на месте) → `set_module` на существующем (`Module1`, `Total`→`Sum`) → `ThisWorkbook` не тронут → исходник не тронут.
- **Eval `vba_refactor`** (коммит `95fe9d6`): `tests/evals/fixtures/vba_dirty.xlsm` (грязный макрос: `On Error Resume Next`, `Integer`, `Single`, `Cells()` в цикле) + `tests/evals/tasks/vba_refactor.json` + 3 новые проверки в `run_evals.py` (`vba_module_present`, `vba_forbidden_patterns`, `vba_required_patterns`).
  - **Ultra 4/4**, 3 шага, **41s**, 13.7k↑ 1.9k↓. Путь: `read_vba` → `write_vba` → `final_answer`. Все правки на месте (`On Error GoTo`, `As Long`, `As Double`, `ScreenUpdating`), грязный код убран.

**Факт API pyOpenVBA 6.5.0:**
- `ExcelFile.create_new()` создаёт шаблон с `ThisWorkbook`, `Sheet1`, `Module1` (пустой).
- `set_module` — **только** замена исходника существующего модуля. На несуществующем → `KeyError: Module not found`.
- `add_module(name, source, kind=VBAModuleKind.standard)` — создание нового модуля (через `wb.vba_project().add_module`).
- `save()` без аргумента перезаписывает исходник; `save(str(path))` — в новый файл. `WriteVbaTool` всегда передаёт путь в `output/`.
- `module_names()`, `get_module(name)`, `has_vba_project()` — работают на `.xlsm`/`.xlsb`/`.xlam`.

**Новое правило (в копилку):** в патч-скриптах **`ast.parse(src)` до `write_text`**, не после. Записал битый файл — `ast.parse` уже не спасёт, файл на диске битый. Порядок: `src.replace` → `ast.parse(src)` → `write_text`.

**Хвосты / следующая сессия:**
- Power Query (`read_powerquery` / `write_powerquery`) — **не сделано**. Сначала проверить, есть ли PQ в задачных `.xlsm`; если нет — отложить.
- Тест `write_vba` на **боевом** `.xlsm` с макросами: открыть в Excel, проверить отсутствие repair prompt (сейчас тест только на `create_new`-файле).
- `remove_module` (удаление модуля) — если нужно для рефакторинга.
- `.gitattributes`: `requirements.txt` — `eol=lf` (warning `LF will be replaced by CRLF`).
- **Боевой `.xlsm`** — приоритет: прогнать `read_vba` / `write_vba` на реальном файле с макросами, открыть в Excel, проверить отсутствие repair prompt (тест только на `create_new`).
- Прогнать `vba_refactor` на **Super** для сравнения с Ultra (эталон качества vs скорости).
---

## 🆕 Сессия 2026-10-24 (Kaggle + VBA create) — HEAD `b339943` / `3542744`

**Сделано:**
- **Eval `vba_create_macro`** (`361ba23`): агент создаёт `.xlsm` с макросом с нуля через `write_vba(create_new=True)`. Ultra **4/4**, 3 шага, 55s. `create_new` = `ExcelFile.create_new` → `set_module` (Module1 в шаблоне) / `add_module` (новое имя) → `save`.
- **E1 в `write_excel`** (`0bc5af9`): `append=True` + файл существует → валидатор формул видит листы файла, не только `data`. Снимает конфликт правила 22 (Data через `run_python`) и валидации `write_excel`. Eval `vba_report_clean` — Ultra **6/6**, 7 шагов, 96s (было 5/6, 15 шагов, 209s).
- **Eval `cafe_report`** (`b339943`): 10k грязных строк Kaggle (`dirty_cafe_sales.csv` → `.xlsm` через `pyOpenVBA` + `openpyxl(keep_vba)`). Промпт **без подсказок**. Ultra **5/5** (14:57) и **4/5** (16:37, `Item: 293` грязных, `max_steps`) — нестабильность free-пула, не задачи. 10k строк — **~800k токенов** в первом прогоне (все строки в Observation), **~170k** во втором (модель не дочитала).
- **`no_error_values`** в `run_evals.py`: проверяет `ERROR`/`UNKNOWN`/пустые в указанных колонках. `cafe_report` — 5/5 (Item чист), 4/5 (Item 293 грязных).

**Факт:** Ultra на 10k **нестабильна** (5/5 → 4/5 на одном промпте). Free-пул. Не блокер: проверка ловит регресс.

**Боевой сценарий с макросом (`3542744`):**
- `cafe_report_with_macro` — `.xlsm` (10k) → очистка → `Pivot` 36 формул → **макрос `RefreshPivot`** (`Calculate`, `MsgBox`) → `output/cafe_with_macro_out.xlsm`. Ultra **8/8**, 20 шагов, 278s, 260k токенов. `Module1` = 908 символов.
- `write_vba` **in-place**: `path` внутри `output/` → перезапись (модель ожидает «добавь макрос в этот файл», а не `_out_out`). Вне `output/` → `_out`.
- `description` `write_vba`: «`path` — **целевой** файл (не исходник); `openpyxl` **не** VBA (его нет), только `write_vba`». `vba_analysis.md` — то же.
- Промпт `cafe_report_with_macro`: «макрос в **тот же** `output/cafe_with_macro_out.xlsm` (не исходник)».

**Хвосты:**
- **`max_steps`** — в `cafe_report_with_macro` (8/8) модель **не пишет `final_answer`** (20 шагов, файл готов). Увеличить `max_steps` или ранний выход по созданию файла.
- **10k+ строк:** не печатать все строки в Observation, только агрегаты (`df.shape`, `df.columns`, `df.head(2)`, `df.describe()`). Иначе 260–650k токенов.
- **`no_error_values`** — `Item: 293` в прогоне 16:37: модель не дочистила `Item` (`max_steps`). Требование A (ERROR/UNKNOWN/пустые) — лечит (5/5 на ноуте).
- **Power Query** — не сделано.
- **Super vs Ultra** на `cafe_report` — Super сломан (404).

---

## 🆕 Сессия 2026-10-26 (Надёжность: шаги и парсер) — HEAD `f624764`

**Сделано (закрыто):**
- **Ранний выход по файлу (1a)**: если `write_file`/`write_vba` создал файл, цикл останавливается (`early_exit_file_created`). `write_excel`/`create_report` **не** триггерят выход, чтобы модель успела дописать Data через `run_python`. (`2a0a819`, `9d18009`)
- **Таймаут на шаг (1b)**: гибрид (httpx `read` + `ThreadPoolExecutor`). `REACT_STEP_TIMEOUT=180` (0=выкл). Поток не убиваем, но перестаем ждать. `stopped_reason="step_timeout"`. (`b6b6470`)
- **Парсер > 5000 символов**: больше не обрезает молча до `path`, а возвращает понятную ошибку в `_raw` («слишком большой Action Input»). `loop.py` перехватывает `_raw` и отдает модели. (`f624764`)

**Факты прогонов (Ultra, `excel_report_formulas_real`):**
- До фиксов: 20 шагов, 393s, 330k↑, `final_answer` (модель психовала, слала 140 строк в `write_excel`, ловила обрезку, выкручивалась через openpyxl).
- После 1a (баг): 8 шагов, 111s, 56k↑, `early_exit_file_created` (ложный: Data пустой, 0/5).
- После фикса 1a+1b: 13 шагов, 183s, 107k↑, `early_exit_file_created` (файл есть, но Data пуст, 4/5).
- **После фикса парсера: 15 шагов, 273s, 153k↑, `final_answer`, 5/5** (модель ловит ошибку парсера, сразу идет в `run_python`).

---

## 🆕 Сессия 2026-10-26 (Финал: data_from_file + подсказка колонок)

**Сделано (закрыто):**
- **`data_from_file` в `write_excel`**: позволяет передавать не сами данные (140+ строк), а путь к CSV/XLSX. Инструмент сам читает файл и пишет лист. Убирает обрезку парсера и экономит токены.
- **Правило 22/24 обновлено**: `run_python` пишет только CSV, финальный `.xlsx` — только через `write_excel` (чтобы работал валидатор формул).
- **Подсказка по колонкам**: после записи `data_from_file` инструмент возвращает модели точные буквы колонок (`D=Сумма`), чтобы она не путала их с индексами pandas.

**Факты прогонов (Ultra, `excel_report_formulas_real`):**
- До фиксов: 20 шагов, 393s, 330k↑, `final_answer` (мучилась с обрезкой).
- С `data_from_file` (без подсказки): 9 шагов, 105s, 69k↑, 4/5 (модель ошиблась с колонкой: `E` вместо `D`).
- **С подсказкой колонок: 11 шагов, 122s, 77k↑, 5/5** (`Pivot!F6=3964406`, точное попадание).

---

## 🎯 Цель проекта

Автономный AI-агент для фриланса (не «игрушка»):

- Работает локально (приватное) и в облаке (сложное).
- Роутер выбирает модель по ключевым словам.
- Память в Obsidian vault (сессии, расходы, навыки, факты).
- Зарабатывает деньги через автоматизацию отчётности, дашборды, AI в бизнес-процессы.

**Пользователь:** аналитик, монетизация через фриланс.
**Текущий фокус:** Excel-автоматизация + формулы в отчётах.
**Долгосрочная цель:** TUI-интерфейс, мультиагентная архитектура, свой продукт.

---

## 🖥️ Железо

**Ноут (основной):**
- 8 ГБ RAM, Ollama `qwen2.5-coder:3b-instruct` (1.9 ГБ).

**Стационар (выходные, для тяжёлого):**
- Ryzen 5 3600, 16 ГБ DDR4, Radeon RX 570 (8 ГБ VRAM).
- Ollama `qwen2.5-coder:7b-instruct`.

**Планируется:**
- Апгрейд VRAM до 16–24 ГБ (для 14B–32B).
- Тогда — `qwen3:14b` для ReAct.

---

## 🏗️ Архитектура

### Ядро

**Провайдеры (`agent/providers/`):**
- `OllamaProvider` — локально, стриминг через SSE, `timeout=180`, `keep_alive=30m`.
- `OpenRouterProvider` — облако, стриминг через SSE.

**Router (`agent/router.py`):**
- `_classify` — private/cloud/local по keyword из `config.yaml`.
- `_prepare_payload` — обрезка истории: cloud = system + 1 user; local = system + 6 последних.
- `_inject_memory` — только для локала (RAG-lite).
- `_calc_cost`, `_log_expense`, `_check_limit` — расходы.

**Vault (`agent/vault.py`):**
- `save_session` — сохранение сессии с frontmatter.
- `read_skills` — возвращает `{name: {name, description, triggers, body}}`.
- `select_skills` — выбор активных навыков по triggers.
- `search` — RAG-lite по `vault/memory/`.

**Tools (`agent/tools/`):**
- `base.py` — `BaseTool`, `ToolResult`.
- `filesystem.py` — `read_file`, `list_dir`, `search_code`, `get_git_log`, `write_file`.
- `data.py` — `read_excel` (.xlsx/.xlsm/.xls), `write_excel` (.xlsx only), `read_csv`, `run_python`.
- `dumont_report.py` — `create_report` — многолистовой отчёт (Data + Pivot + Charts) через Dumont CLI.

**ReAct (`agent/react/`):**
- `parser.py` — `parse_react()`, понимает **текст** (Thought/Action/Action Input) **и JSON**.
- `loop.py` — `ReActLoop` (`on_step`, `extra_context`, защита от зацикливания, автопроверка файлов, обработка пустых ответов).

### Интерфейсы

**CLI (`main.py`):**
- `/cost` — расходы.
- `/agent [--apply] [--cloud[-good|-deepseek|-opus|-big|-nemotron-super|-nemotron-ultra]] <задача>` — ReAct.
- `/exit`.

**Веб-интерфейс (`web/server.py`):**
- FastAPI + SSE-стриминг ReAct.
- НЕ ИСПОЛЬЗУЕТСЯ. Планируется замена на TUI (Textual).

### Приватность

- `private_keywords` → только локально.
- `cloud_keywords` → облако.
- RAG-lite только для локала — облако не видит память.
- `.env` — не в Git.

---

## 📁 Структура проекта

D:\Агент
├── .env # OPENROUTER_API_KEY, LOCAL_MODEL, OLLAMA_TIMEOUT
├── .env.example
├── .gitignore
├── config.yaml # routing, pricing, daily_limit_usd
├── main.py # CLI
├── requirements.txt # UTF-8 без BOM (перезаписан 2026-10-16, textual-serve добавлен 2026-10-25)
├── PROJECT_MAP.md # этот файл
├── sales_q1.xlsx # тестовые данные
├── sales_q2.xlsx
├── managers.csv
├── _gen_dirty.py # генератор «грязных» данных
├── agent
│ ├── router.py
│ ├── vault.py
│ ├── providers
│ │ ├── base.py
│ │ ├── ollama.py # стриминг, on_token
│ │ └── openrouter.py # стриминг, on_token
│ ├── tools
│ │ ├── base.py
│ │ ├── filesystem.py
│ │ ├── data.py
│ │ ├── dumont_report.py
│ │ └── init.py # get_default_tools(allow_write)
│ └── react
│ ├── parser.py
│ ├── loop.py
│ └── init.py
├── web
│ └── server.py # FastAPI + HTML + SSE (не используется)
└── vault
├── skills
│ ├── code_style.md
│ ├── communication.md
│ ├── excel_processing.md
│ └── vba_analysis.md
└── memory
├── sessions\ # YYYY-MM-DD_HH-MM-SS.md
├── expenses\ # YYYY-MM-DD.md (ReAct НЕ пишет)
├── failures\ # пусто
└── facts

---

## ✅ Что сделано
| Блок | Коммит(ы) | Итог |
|---|---|---|
| База: роутинг, приватность, счётчик, ObsidianVault, RAG-lite | — | готово |
| Tools (read-only): `read_file`, `list_dir`, `search_code`, `get_git_log` | — | готово |
| ReAct: цикл, парсер, CLI `/agent`, защита от зацикливания | — | готово |
| Excel-стек: `read_excel`, `write_excel`, `read_csv`, `run_python`, `create_report` | — | готово |
| Windows-фиксы: `-X utf8`, shim `python`, PATH, `PYTHONIOENCODING`/`PYTHONUTF8` | — | готово |
| Защиты: path traversal, автопроверка файлов, пустой ответ, `loop_detected` | — | готово |
| Гигиена: `requirements.txt` UTF-16 -> UTF-8, мусор удалён | `258abd5` | — |
| P0.2 — устойчивость провайдера: retry, fallback, правило 18-19 | `8629113` | работает |
| Тест 6 моделей: Super — единственная рабочая | — | `tests/model_test_2026-10-17.md` |
| P0.2.2 — reasoning-fallback убран | `2c3775f` | вредил Super |
| F — косметика: `max_steps`, убран STDOUT Dumont, `WriteFileTool`, `router.py` | — | — |
| Правило 20 + жёсткая очистка | `25cf206` | Super 4/4 |
| P2 — расходы ReAct: `_log_expense`, `daily_limit`, RAG без `expenses/` | `277e971`, `90d74a7` | работает |
| P0.3 — frozen eval: `excel_report.json`, `run_evals.py` 4 проверки | `d6b10b7`, `1fbe4ef` | Super 4/4 |
| Правило 18 ослаблено: `create_report` для pivot+chart, `write_excel` для доп. срезов | — | Super 4/4 |
| P1 — формулы в `write_excel`: `formulas`, `formulas_mode`, `append`; правила 21-22 | `8dd3e66`..`06bd66d` | Super 4/4 |
| P0-фиксы: `RunPythonTool` shim, `_file_exists` (mtime), парсер (MODEL RAW, снятие двойного экранирования) | `58467bd`, `06bd66d` | — |
| Боевые прогоны: Super 4 менеджера 3 905 785 OK; DeepSeek 6 менеджеров 4 987 785 WARN | — | — |
| Гигиена git: `.gitattributes` (LF), `--renormalize` | `13554a5` | — |
| Реестр: убраны `laguna_s`/`laguna_xs`, добавлена `lightning` (risk) | `d8f11a9`, `7d0ac0d` | — |
| `run_evals`: очистка `output/` (все `*.xlsx` + `*.csv`), UTF-8 stdout | `16ddf57` | — |
| Cross-sheet формулы: `formulas 1.3.4` пересчитывает `SUM(Data!B2:B4)` | — | проверено |
| eval `excel_report_live` (cross-sheet формулы) | `ab29396` | Super 5/5 |
| `fix(router)`: `_check_limit` до запроса, fallback логирует расход (#33, #34) | `8f3773c` | — |
| `fix(tools)`: `run_python` shim покрывает `Popen` | `16372a2` | — |
| `fix(eval)`: очистка `output/` — `*.json`, `*.bas`; TEMP skill off для проверок | `4d1ce23` | — |
| `chore`: `test_*.py` -> `tests/manual/`, `web/` удалён; `list_models.py`/`_gen_dirty.py` -> `scripts/` | `23a1d2c`, `534c216` | — |
| `bizpack 0.1.3` встроен: `normalize_df`, `read_excel_clean` | `df308d5` | — |
| `run_python` shim: `sys.path` до shim, `pd.read_excel` -> `normalize_df` (без рекурсии) | `e6f8f82` | Ultra 5/5, 10 шагов, 120s, 82k |
| `eval excel_report_formulas_real`: без подсказки формул — модель сама 25 формул | — | Ultra 5/5 |
| P2.3 — сессии ReAct в `vault/memory/sessions/` | `8ab189d` | работает |
| P2.4 — правило 23: не объединять похожие фамилии | `91bd56b` | работает |
| `fix(eval)`: `extra_context` (skills) в `run_evals.py` | `d1d6279` | eval 4/4 |
| P2.5 — `write_excel` multi-sheet + формулы по листам; `formulas_real` 5/5 | `d8bab13`, `1604e58` | Super 5/5 |
| Сессия 2026-10-23: правило 25 (SUMIFS-ссылки), валидация `write_excel`, TEMP skill off, `bizpack` в requirements, shim `sheet_name=None` | `24965ca` + 3 | Ultra 5/5 (skill), 4/5 (skill off) |

**Ключевые решения (детали):**
- P0.2.2 убран, потому что reasoning-fallback подставлял размышления вместо ответа и вредил Super; Ultra/North он не спасал.
- P2.5: `WriteExcelTool` принимает `data` как `dict {sheet: rows}` — multi-sheet за один вызов; `formulas` — плоский или вложенный dict.
- `bizpack 0.1.3`: `normalize_df` автоматически чистит `pd.read_excel` внутри `run_python` (`strip`, `datetime`, `NaN`, имена колонок по позиции).
## ⚠️ Известные проблемы

**Решённые:**
- ~~`--apply` обрезал задачу~~ — фикс.
- ~~`run_python` запускался в `output/`~~ — фикс.
- ~~`create_report` падал на `python -m dumont`~~ — фикс (используем `dumont.exe`).
- ~~`create_report` падал на неполной pivot~~ — фикс (`fillna(0)`).
- ~~Парсер не понимал JSON~~ — фикс.
- ~~WindowsApps python.exe перебивал venv~~ — фикс (shim).
- ~~`requirements.txt` битый (UTF-16 LE)~~ — фикс, коммит `258abd5`.

**Активные:**
1. **DeepSeek объединяет фамилии** (`Иванов`/`Иванова`, `Сидоров`/`Сидорова`) — «умное» решение, ломает эталон (4 987 785 vs 3 964 406). Super — точнее (4 менеджера, 3 905 785). Решение: правило «не объединять похожие имена без явного указания» — на следующую сессию.
2. **`daily_limit_usd` проверяется** перед ReAct в `main.py` (209–216). **Но в eval (`run_evals.py`) проверки нет** — eval идёт мимо `main.py`. TODO: добавить проверку в eval, если гонять на платных моделях.
3. **Ultra, North — reasoning + streaming = пустой content.** P0.2.2 убран. Ultra/North → `model_broken` → fallback на Super. Non-streaming для reasoning — отложено.
4. **Laguna-s, Laguna-xs — upstream 429** (capacity Poolside). Отложено.
5. **Dumont может писать `/app/` в STDOUT** — F.2 убрал STDOUT из Observation. Защита — eval.
6. **`loop_detected` порог `>= 3`** — мало для `list_dir` (безобидный), но ок для `write_file`. Разделить по инструментам — на следующую сессию.
8. **`config.yaml` pricing устарел** — старые модели.
10. **`output/` забит** старыми `.bas` и `.xlsx` (на ноуте; на стационаре — чисто).
11. **`web/server.py`** — устаревший (заменяется на TUI).
12. **🔴 Разбор 2026-10-29 (новые баги, приоритет 1–2):**
    - `#70` `data` перезаписывает `data_from_file` для одного листа (данные теряются молча).
    - `#13/#14` `_apply_formulas` без `_xlfn`/ArrayFormula → `values`-режим с новыми функциями даёт `#NAME?`/`0.0`.
    - `#15` `run_python` не удаляет новые `.xlsm/.xlsb` (обход валидатора; `.csv` — можно).
    - `#11` `data_from_file` без sandbox → модель может прочитать любой файл и отправить в облако.
    - `#1/#55` `_new_files_in_output` считает промежуточный `script.py`/`clean.csv` результатом → «не врать» не сработает.
    - `#20` `_clear_pending` зовёт `call_from_thread` из главного потока → RuntimeError в Textual (TUI крашится после resume).
    - `#3` общий `_verify_count` на два разных `[VERIFY]` (второй не срабатывает, если первый исчерпал лимит).
    - `#9` `parse_react` ловит `Action:` в `Action Input`/VBA-комментарии → ложное «больше одного Action».
    - `#7` `_fix_control_chars_in_strings`: незакрытая строка в конце JSON → всё до конца «внутри строки».
    - `#66/#67` `data_from_file` без `encoding`/`delimiter` (cp1251 CSV) и NaN не чистятся.
    - `#38` `_is_dynamic_array` не ловит уже нормализованный `_xlfn.FILTER`.
    - `#22` `copy_to_clipboard` в TUI — внутренний буфер Textual, не системный (проверить вживую).
    - `#23` `_write_chat/_log_write` через `load_text` сбрасывают выделение при событиях.
    - `#25` `COMMANDS.md` рассинхрон: без `--cloud-*` — `ultra`, не Ollama.
    - `#42` дубли секций в `PROJECT_MAP.md`; `#58/#59` устаревшие snapshots.
    - `#40` `step_timeout` не убивает поток (утечка до 20 потоков); `#50/#51` `_output_paths` по `resolve()`.
13. **Мёртвый блок в `WriteFileTool`** (filesystem.py) — двойной комментарий.
14. **`_get_fallback`** — лишний пробел в конце строки (косметика).

---

## 💰 Экономика
**Актуально:** `pricing` — в `config.yaml` (и в ответе OpenRouter `usage.cost`). Таблица цен здесь устаревает за недели, поэтому не держим её в карте. Free-модели: `ultra`, `lightning`; локальная: `qwen2.5-coder:3b` (ноут) / `7b` (стационар). Лимит: `daily_limit_usd: 0.50` в `config.yaml`. Расходы ReAct пишутся в `vault/memory/expenses/`.
## 🔴 Приоритет 0 — Устойчивость к отключению моделей
**Причина:** 94% миграций — правка model ID в исходниках; модели отключают внезапно (Google — 28 дней, бывает 3 дня). Уже в зоне риска: `apodex/apodex-1.1-mini:free` (умерла), Nemotron free.

**0.1. Реестр моделей — частично:** `lightning` добавлена, `laguna_s`/`laguna_xs` убраны. Осталось: `config/models.yaml` (поля `id`/`provider`/`flag`/`deprecation_date`/`status`/`fallback`); вынести ID из `main.py`/`router.py`; `router` → `retired`/404 → fallback; `super` → `ultra` в дефолте (#20/#24).

**0.4. Мониторинг deprecations — отложено:** `scripts/check_deprecations.py`, раз в неделю: `GET /models` (OpenAI/Anthropic/Google/OpenRouter), сравнение с реестром, алерт при риске.

**Сделано (в таблице «Что сделано»):** 0.2 (fallback на каждый флаг, `OpenRouterProvider` 404 → fallback), 0.3 (frozen eval: `excel_report.json`, `run_evals.py`).
## 🎯 Цели до «полноценного инструмента» (2026-10-26)

Сейчас: ядро (ReAct, TUI, tools, vault, eval). Не хватает — **обвязки** для фриланса.

**Приоритет (сначала — надёжность):**
1. **Валидация результата** — `#34`: `write_excel` отклоняет `=MIN() to MAX()`, ссылки на чужие метрики; модель переделывает. Файл открывается **без repair** — ключевая метрика.
2. **Таймаут на шаг** (сейчас 12 мин — много) + **ранний выход** по созданию файла.
3. **Eval расширить** — 10–20 сценариев (грязный CSV, сводная, VBA, отчёт с макросом); метрики: «без repair», «формулы верны», «строки не потеряны», время, стоимость.
4. **Продуктовый слой** — presets задач, пакетный режим (10 файлов из папки), отчёт о работе (что/сколько/стоимость).
5. **Интеграции** — CSV/JSON/Parquet, SQL (SQLite/Postgres, read-only), PDF (счета/акты), API (Google Sheets) — клиенты не живут в Excel.
6. **Память** — клиентская база (кто/что/повторные), библиотека решений (шаблоны скриптов), правила клиента.
7. **UX (TUI)** — история задач, стоп/пауза, прогресс («шаг 3/20»), предпросмотр результата.
8. **Поставка** — `.exe` (PyInstaller), установщик/zip + `install.bat`, README, лицензия.

**Почему в этом порядке:** один битый `.xlsx` у клиента — потеря репутации. Надёжность → качество → продукт → интеграции → память → UX → поставка.

---

## 🆕 Сессия 2026-10-18 (вечер, HEAD `7fe4c83`)

**Сделано (P2.3 — сессии ReAct, коммит `8ab189d`):**
- `ReActLoop._save_session(result, task, messages)` — компактная сессия в `vault/memory/sessions/`.
- Вызов на **всех 6 выходах** `run` (рядом с `_log_expense`): error, model_broken, final_answer, write_file_loop, loop_detected, max_steps.
- Frontmatter: `model`, `steps`, `time_total`, `cost`, `stopped_reason`, `task` (200 симв.), `final_answer`.
- Тело: Thought/Action/Action Input/Final Answer по шагам (без сырых `messages` — не раздувает vault).
- `vault.save_session` **не тронут** (`sessions_dir.mkdir` уже в `__init__`).
- Проверено: eval `excel_report_formulas` Super 4/4, сессия `2026-10-18_13-15-18.md` записалась.

**Сделано (P2.4 — не объединять фамилии, коммит `91bd56b`):**
- Правило 23 в `REACT_SYSTEM_PROMPT` (`loop.py`): «НЕ объединяй похожие фамилии без подтверждения (email, табельный, явная пометка). Fuzzy/lower/title для склейки — запрещено».
- Блок «Похожие фамилии — НЕ объединять» в `vault/skills/excel_processing.md`.

**Сделано (чистка, коммит `7fe4c83`):**
- Убран временный `[PARSE_DEBUG]` print из `agent/react/parser.py`.

**✅ Исправлено: eval `excel_report` 0/4 — баг eval-обвязки, не деградация модели (коммит `d1d6279`).**
- Симптом (до фикса): в eval Super шла `{"path": "."}` / `{"pattern": ".xlsx"}` без `Action:` → пустой шаг → `model_broken` / `max_steps`. Через `main.py` та же задача — 6 шагов, `final_answer`, отчёт верный (3 905 785).
- Причина: `scripts/run_evals.py` **не передавал `extra_context`** (skills) в `ReActLoop`. В `main.py` — передаёт (`vault.select_skills`). Без skill «Обязательная очистка»/«Похожие фамилии» модель срывалась.
- Фикс: `run_evals.py` собирает `extra_context` так же, как `main.py`, и передаёт в `ReActLoop`.
- Результат: eval `excel_report` — **4/4** (3 905 785, эталон 3 964 406 ±2%, 4 менеджера без дублей, листы Data/Pivot/Charts). `max_steps` (20 шагов) — модель доходит до отчёта, потом зацикливается (файл есть), но критерии проходят.
- Проверено на чистом HEAD `1f8088a` (worktree) — 0/4; значит, дело в eval, а не в P2.3/P2.4.

**TODO (мелочи):**
- Дубль `Final Answer` в теле сессии (шаг + блок `Итог:`) — убрать `Итог`, если последний step `is_final`.
- Переименовать/перенумеровать P2.x в карте (P2.3 = сессии, P2.4 = фамилии) — сейчас в старых блоках другие номера (P2.3 = expenses).

## 🆕 P2.5 — живой отчёт с формулами (2026-10-18, HEAD `1604e58`)

**Сделано:**
- `WriteExcelTool`: `data` может быть dict `{sheet: rows}` — несколько листов за один вызов. `formulas` — либо плоский `{cell: formula}` (один лист, старое), либо вложенный `{sheet: {cell: formula}}` (формулы на всех листах). `_normalize_formulas` приводит к `{sheet: dict}`. Обратная совместимость сохранена.
- `scripts/run_evals.py`: `check_formulas_resolved` принимает `total_cell` (напр. `Pivot!F6`) — проверяет конкретную ячейку после пересчёта через `formulas`; без `total_cell` — старое поведение (max по всем). Новая проверка `no_formula_errors` — пересчёт всех формул, ошибки `#REF!`/`#DIV/0!`/`#VALUE!` → FAIL.
- Новый eval `tests/evals/tasks/excel_report_formulas_real.json` — реальные данные `sales_q1/q2`, pivot с формулами (`keep`), `total_cell=Pivot!F6`, `min_formulas=9`, проверки: `file_exists`, `has_sheets`, `formulas_present`, `formulas_resolved`, `no_formula_errors`.

**Результат:** eval `excel_report_formulas_real` на Super — **5/5** (`Pivot!F6=3 905 785`, эталон 3 964 406 ±2%, 9 формул, `no_formula_errors` чисто), 886s, 14 шагов.

**Коммиты:** `d8bab13` (WriteExcelTool data dict + formulas by sheet), `1604e58` (eval + JSON).

**⚠️ Free-Super нестабильна:** на ноуте регресс `excel_report` 0/4 (`model_broken`), `formulas_real` 0/5 (`error`, 1573s); `excel_report_formulas` 4/4. Причина — free-пул OpenRouter (троттлинг/очередь), **не код**. `excel_report_formulas_real` 5/5 был на стационаре, когда пул был стабилен.

**Хвосты:**
1. Перепрогнать регресс на ноуте при стабильном free-пуле или на платной модели.
2. `.gitattributes`: `*.json text eol=lf`, `*.py text eol=lf` (warning `LF will be replaced by CRLF`).
3. Мониторинг free-моделей: `qwen3.8-27b:free`, `nemotron-3.5-super-vl:free`, `north-mini-code:free` — кандидаты на замену Super. Прогнать `excel_report_formulas_real`, сравнить с 886s.
4. Таймаут на шаг / ранний выход по созданию файла — чтобы не висело 15 минут.
5. Платный fallback по таймауту/шагам (не только `model_broken`).

**Решение по архитектуре:** мультиагентность — НЕ сейчас (15 минут = медленная free-модель, не отсутствие мультиагентности). Сначала fallback/таймаут/ранний выход. TUI — после событий (`RunEvent`-контракт); панель на VBA-блоке — тренировка (тонкий адаптер).

## 📋 Команды для снимка

```powershell
cd D:\Агент
.venv\Scripts\activate

# Git
git --no-pager log --oneline -10
git status

# Структура
Get-ChildItem -Recurse -File -Exclude *.pyc | Where-Object { $_.FullName -notmatch '\.venv|__pycache__|\.git\\|output\\' } | Select-Object FullName

# Ключевые файлы
Get-Content config.yaml
Get-Content agent\router.py
Get-Content agent\vault.py
Get-Content agent\react\loop.py | Select-Object -First 100
Get-Content main.py | Select-Object -First 50

# Vault
Get-ChildItem vault\memory\sessions\
Get-ChildItem vault\skills\

# Python
python --version
pip list | Select-String "dumont|openpyxl|pandas|matplotlib|xlsxwriter"
🎯 Целевые сценарии (для фриланса)
Анализ VBA-макросов ✅ (готово)

Загрузка .bas файла.

Поиск ошибок, рефакторинг, сохранение.

5+ облачных моделей.

Продажа: 5 000–15 000 ₽.

Автоматизация отчётности ⏳ (приоритет)

Вход: Excel-файлы с «грязными» данными.

Задача: готовая автоматизированная отчетность. Python-скрипт, квери, vba + красивый отчёт (Data + Pivot + Chart).

Продажа: 30 000–100 000 ₽.

Дашборды и BI ⏳ (план)

Внедрение AI в бизнес-процессы ⏳ (план)

🎯 Принципы работы
Работаем по-русски, без прикрас.

Пользователь — аналитик, цель — фриланс.

Правки — по одному файлу. После каждой — проверка.

Коммит — после логического блока, не после каждой мелочи.

После коммита — git status. Если мусор — чистим.

НЕ гадать. Если что-то не работает — просить вывод.

`pwsh` 7.6.9 — кириллица UTF-8 штатно. Для **патчей** команды — по одной (безопаснее), для чтения/проверок можно блоками. `powershell` 5.1 — запасной.
- **Патч-скрипты:** `ast.parse(src)` **до** `write_text`, не после. Записал битый файл — проверять поздно.
- **Here-string `@'...'@` в патчах:** не писать `\n`, `{...}`, `"..."` внутри комментариев Python-патча — PowerShell+Set-Content может превратить `\n` в реальный перевод строки и порвать литерал. В комментариях использовать `...`, `<...>`, `(см. ниже)`.

Файлы — UTF-8 без BOM. Notepad → BOM → используем Python.

При правке — сначала запросить содержимое, потом патч.

Баги итерациями: критичные → серьёзные → косметика.

После багов — тесты. После — новая функциональность. После — снова тесты.

Не раздувать контекст. Патчи — «найти/заменить», не полными файлами.

Проверка после патча: ast.parse + функциональный тест.

---

## 🆕 Сессия 2026-10-19 (HEAD `ab29396`)

**Гигиена git:**
- `.gitattributes` (LF для py/json/md/yaml), локально `core.autocrlf=false`, `core.eol=lf`, `--renormalize` — чисто. Коммит `13554a5`.

**Реестр моделей:**
- Убраны `laguna_s`, `laguna_xs` (expiry 31.10.2026, не тестируем). Коммит `d8f11a9`.
- Добавлена `lightning` (`nvidia/nemotron-3.5-lightning:free`), `status: risk` — free-эндпоинт нестабилен (`RemoteProtocolError`), agentic index низкий. Коммит `7d0ac0d`.

**`run_evals.py` — два фикса (коммит `16ddf57`):**
- Очистка `output/` перед прогоном: теперь **все** `*.xlsx` + `*.csv` (раньше — фиксированный список из 4 имён, `report_formulas.xlsx` в него не входил → риск ложного 5/5 на старом файле). Печатает «удалено N — список» или «нечего чистить».
- UTF-8 stdout: `sys.stdout.reconfigure(encoding="utf-8", errors="replace")` в начале `main()`. До фикса — кракозябры в консоли PS 5.1 и `UnicodeEncodeError: 'charmap' codec can't encode '\u2705'` при `print(report)`.

**Прогоны free-моделей на `excel_report_formulas_real`:**

| Модель | Шагов | Время | Результат | Модель по факту | Вывод |
|---|---|---|---|---|---|
| Super | 10 | 386.3s | 5/5 | super | эталон |
| Ultra | 11 | 155.6s | 5/5 | ultra | быстрее Super в 2.5× |
| Ultra (повтор) | 11 | 174.9s | 5/5 | ultra | стабильна |
| North | 15 | 512.2s | 1/5 | **super** (fallback) | reasoning-парсер не настроен на OpenRouter free; Super создала битый файл 0 байт |
| Lightning | 6 | 834.9s | 0/5 | lightning | `RemoteProtocolError` на 6-м шаге (обрыв стрима, совпал со сном компа); agentic index низкий |

**Системный вывод:** на OpenRouter free reasoning-модели с tools ненадёжны. Работают Super и Ultra (NVIDIA настроила парсер на своей стороне), North и Lightning — нет. Fallback на середине задачи **опасен**: Super получила испорченный контекст от North и создала 0-байтный файл. Для боевых задач лучше честно упасть с `model_broken`, чем отдать битый `.xlsx`.

**Cross-sheet формулы — проверено, работает:**
- `WriteExcelTool` пишет `=SUM(Data!B2:B4)` в `Pivot`, `formulas==1.3.4` пересчитывает cross-sheet. Тест: `Pivot!B2 = 600` (100+200+300) в обоих режимах.
- Для «живого отчёта» механизм готов: Python пишет очищенный `Data`, `Pivot` тянет формулы с `Data`, `formulas_mode="keep"` — Excel пересчитает при открытии.

**Новый eval `excel_report_live` (коммит `ab29396`):**
- `tests/evals/tasks/excel_report_live.json` — промпт требует cross-sheet формулы (`Pivot` на `Data`), проверки те же + `formula_pattern: "Data!"`.

| Модель | Шагов | Время | Результат | Вывод |
|---|---|---|---|---|
| **Super** | 10 | 376.5s | **5/5** | `SUMIFS(Data!D:D, Data!A:A, $A2, Data!C:C, B$1)` — корректно, `Pivot!F6 = 3 905 785` |
| Ultra | 11 | 135.8s | 4/5 | формулы ок, но **потеряла 40% строк в `Data`** (84 из ~141): 4 менеджера, суммы нет |

**Решение:** **Super — основная.** Ultra быстрее в 2.5×, но при очистке теряет строки, что для «живого отчёта» критично. Для `keep`-режима с некритичными данными Ultra может быть ок.

**Хвосты (на следующую сессию):**
1. `max_tokens` не задан в `OpenRouterProvider` — для reasoning-моделей это риск (Lightning сожгла бюджет на reasoning). Добавить явный лимит (16k+ для reasoning).
2. Ultra теряет строки при очистке — правило в промпт/skill: «сохраняй все строки, дубли только по явному совпадению всех полей».
3. Fallback на середине задачи опасен (битый файл) — либо перезапуск с нуля, либо не срабатывать после первого `write_file`.
4. `pricing` в `config.yaml` устарел (старые ключи, не совпадают с реестром) — не критично, OpenRouter возвращает cost в ответе, но актуализировать при задаче про расходы.
5. Таймаут на шаг / ранний выход по созданию файла.

## 🆕 Сессия 2026-10-20 (HEAD `e6f8f82`)

**Факт: `super` (`nvidia/nemotron-3-super-120b-a12b:free`) серверно сломан — `404` на `/chat/completions`.**
`GET /v1/models` модель есть, `POST /chat/completions` → `404`. Это issue NVIDIA/OpenRouter (подтверждено в GitHub), **не наш код**. `trust_env`, ключ, `load_dotenv` — в порядке (200 на `/models`, ключ 73). **Рабочая замена — `ultra` (`nvidia/nemotron-3-ultra-550b-a55b:free`).**

**`bizpack 0.1.3` встроен — автоматическая очистка `pd.read_excel`.**
- `agent/tools/data.py`: `normalize_df(df, empty=False)` + `read_excel_clean(path)` (`df308d5`). `bizpack` переименовывает колонки в `col_0..col_N` — возвращаем исходные имена по позиции, только если `len` совпадает и все `col_*` (иначе `raise`). Полностью пустые строки не дропаем (`empty=False`), считаем в `attrs['dropped_empty']`.
- `run_python` shim (`e6f8f82`): `sys.path` до shim, `pd.read_excel` → `_clean_read_excel` (сохраняет `_real_read_excel` до подмены, без рекурсии). Модель пишет `pd.read_excel(...)` — данные чистятся автоматически: `strip`, `datetime`, `NaN`, `#REF!` → `NaN`, имена сохранены.
- **Строки не теряются** (факт: `raw 65 → clean 65`, `lost: 0`); 4 полностью пустых — `attrs['dropped_empty'] = 2` (Q1), решение за вызывающим.

**Ultra 5/5, `bizpack` ускоряет:**

| Конфиг | result | steps | time | tokens |
|---|---|---|---|---|
| Ultra без `bizpack` | 5/5 | 20 | 325s | 273k↑ |
| **Ultra + `bizpack`** | **5/5** | **10** | **120s** | **82k↑** |
| Ultra + `bizpack`, prompt **без** подсказки `formulas` | 5/5 | 14 | 293s | 146k↑ |

**Eval `excel_report_formulas_real`:**
- prompt **без** подсказки `formulas={...}` — модель **сама** делает 25 формул: `Pivot!B2:E5` = `=SUMIFS(Data!D:D,Data!A:A,Pivot!A2,Data!C:C,Pivot!B$1)`, `F2:F5` = `=SUM(B2:E2)`, `B6:F6` = `=SUM(B2:B5)`, `F6` = `=SUM(F2:F5)`. `Pivot!F6 = 3964406` (эталон ±2%).
- `min_formulas: 9 → 25` (эталон ужесточён по факту: модель сама делает 25).
- `formula_pattern` **не добавляем** — сравнение с эталоном достаточно; вернёмся при регрессе.
- **В бою (`/agent`) `min_formulas` нет** — там только `no_formula_errors` + `total_cell` ±2%. `min_formulas` — только эталон eval.

**Фиксы 20.10:**
- `fix(router)`: `_check_limit` до запроса (#33), fallback логирует расход и `spent_today_usd` (#34) — `8f3773c`.
- `fix(tools)`: `run_python` shim покрывает `Popen` (`16372a2`).
- `fix(eval)`: очистка `output/` — `*.json`, `*.bas` тоже (`4d1ce23`); `TEMP: skill off` для проверок (вернуть после сокращения skill).
- `chore`: `test_*.py` → `tests/manual/` (`23a1d2c`); `web/` удалён (`534c216`); `list_models.py`/`_gen_dirty.py` → `scripts/` (untracked, в `.gitignore` — не в git).

**`formulas 1.3.4`** — 645+ функций, 90.1% Excel: `SUMIFS`/`SUM`/`IF`/`VLOOKUP`/`INDEX`/`MATCH`/`TEXT`/`DATE` — есть. Database/Web/Cube — нет (не критично для агента).

**Открыто на следующую сессию:**
1. **Skill сократить** — с `bizpack` skill раздувает прогон (Super с skill: 1124s/928k). С `bizpack` большая часть очистки уже в коде. Проверить Ultra + `bizpack` + skill (убрать `TEMP`), факт: шаги/время/токены. Если раздувает — сократить skill до минимума (или убрать блоки, дублирующие `bizpack`).
2. `loop.py` — ретрай на `reasoning_exhausted` (диагностика есть, решения нет).
3. `parser.py` — `_strip_trailing_quote` (косметика, редко).
4. `main.py` — `history[0]` не обновляется после `/agent`; `except` → `history.pop()` может срезать `assistant`.
5. `snapshot_727991f.md` — в git (оставить/удалить).
6. `super` — мониторить восстановление (issue NVIDIA), вернуть при 200.
## 🆕 Сессия 2026-10-23 (HEAD `d1c3294`)

**Сделано (5 коммитов поверх `2637350`):**
- **A** — правило 25 в `REACT_SYSTEM_PROMPT`: SUMIFS/COUNTIFS/AVERAGEIFS критерий — только ссылка на ячейку (A2, B$1), не литерал («Иванов»).
- **B** — `WriteExcelTool` валидирует SUMIFS-литералы → `ToolResult(ok=False)`: модель переделывает.
- **Снят TEMP skill off** — skill с `bizpack` работает, Ultra 5/5 (14 шагов, 717s, 172k↑ — раздутие 1.9×, отдельной задачей «сжать skill»).
- **#31** — `bizpack==0.1.3` в `requirements.txt` (на чистой машине стека нет; на ноуте работал, т.к. стоял в venv).
- **#1** — shim `pd.read_excel` в `run_python` поддерживает `sheet_name=None` (`dict` → `normalize_df` к каждому листу).

**Факты прогонов (Ultra, excel_report_formulas_real):**

| Конфиг | result | шаги | время | tokens | формулы |
|---|---|---|---|---|---|
| skill off, до A/B | 4/5 | 12 | 368s | 90k↑ | литералы, `Pivot!F6=2492790` |
| skill off, после A/B | 4/5 | 9 | 260s | 71k↑ | ссылки, `Pivot!F6=1610482` (потеря строк Ultra) |
| skill on | 5/5 | 14 | 717s | 172k↑ | ссылки, `Pivot!F6=3964406` (эталон) |

**Сжатие `PROJECT_MAP.md`:** 634 → 460 строк (−174). Убраны дубли (P0.2.2/F/Правило 20), «Что сделано» → таблица, экономика → одна строка, P0 → 8 строк, план → актуальное. Коммиты: `82f8154`, `4d12e8d`, `b63a5b6`, `0c0d550`, `d1c3294`.

## 🆕 Сессия 2026-10-27/28 (SpreadsheetBench, ArrayFormula, _xlfn) — HEAD `38c5027`

**Сделано (закрыто):**
- **SpreadsheetBench (5 задач)** — скачан `spreadsheetbench_verified_400.tar.gz` в `tests/evals/external/` (в `.gitignore`). Взяты 5 задач: `15380`, `33722`, `34033`, `38537`, `38703`. Фикстуры в `tests/evals/fixtures/spreadsheetbench/<id>/` (init/golden/prompt), задачи в `tests/evals/tasks/sb_<id>.json`.
- **`golden_match`** (`run_evals.py`) — сверка с `golden.xlsx` по `answer_position` (числа `rel_tol=1e-3`, строки `strip`). Пересчёт через `formulas`, если `data_only` пуст.
- **`ArrayFormula` для динамических** (`data.py`): `FILTER/UNIQUE/SORT/SORTBY/SEQUENCE/RANDARRAY` → `_xlfn._xlws.*` + `ArrayFormula(ref=cell)`. **Файл больше не repair-ится** в Excel 2024 (проверено: `sb_33722` 3/3, `Pivot!F6` 5/5).
- **Валидаторы** (`data.py`): `_formula_has_if_array` (`MEDIAN/SUM/AVERAGE/MAX/MIN/COUNT` + `IF` с диапазоном → отказ, `formulas` даёт `#NUM!`), `_formula_has_forbidden` (`LET`, `AGGREGATE` → `#NAME?`/`#VALUE!`).
- **`_xlfn.` для новых функций** (`data.py`): `XLOOKUP/XMATCH/MAXIFS/MINIFS/IFS/SWITCH/IFNA/TEXTJOIN/CONCAT/TEXTBEFORE/TEXTAFTER/TEXTSPLIT/TOROW/TOCOL/WRAPROWS/WRAPCOLS/CHOOSECOLS/CHOOSEROWS/TAKE/DROP/EXPAND/HSTACK/VSTACK/MAP/REDUCE/SCAN/BYROW/BYCOL/MAKEARRAY/LAMBDA` → `_xlfn.` (обычная строка). **Excel больше не даёт `#ИМЯ?`** (проверено `sb_34033`: значения считаются без ручного переименования).
- **`run_python` не пишет `.xlsx`** (`data.py`): после выполнения удаляет новые/перезаписанные `output/*.xlsx`, возвращает `ok=False` («используй write_excel»). Закрывает дыру обхода валидатора.
- **Парсер >1 Action** (`parser.py`): шаг с 2+ `Action` → `_raw`-ошибка, модель не зацикливается.
- **Правило 26** (`loop.py`): агрегат с фильтром — через `FILTER`, не `IF`-массив.

**Факты прогонов (Ultra):**
- `sb_33722` — **3/3** (`golden_match` 5/5, файл без repair). 10 шагов.
- `sb_34033` — **агент справился** (Excel 2024: значения 26/250/5/301/95, без ручного переименования `XLOOKUP`). `golden_match` FAIL из-за `formulas` (не тянет `XLOOKUP` с массивом) — **ограничение eval**, не агента.
- `sb_15380` — 2/3: агент решил (формулы `INDEX/MATCH/MID`), `golden_match` FAIL — **лист `Sheet1` vs `Sheet3`** (агент создаёт новый лист). По сути — верно.
- `sb_38537` — **открыт**. В `init.xlsx` **шапки нет** (`Unnamed` — норма, `pandas` так называет пустые). Баг: **кавычки** в формуле (`"<>\\""` вместо `"<>"""`) → Excel repair.
- **Галлюцинация `final_answer` без `write_excel`** — повторяется (Ultra). `output/` пуст, агент говорит «файл создан».

**Коммиты:** `4643edc` (SpreadsheetBench + ArrayFormula + валидаторы + парсер + run_python), `38c5027` (`_xlfn.` для новых функций).

---

## 🎯 Горизонт: этапы (глобальный план)

**Цель:** из «рабочего инструмента» — в продукт, за который платят, с KPI «файл открывается без repair».

1. **Этап 0 — Надёжность (эта неделя).** Критическое и серьёзное из разбора 2026-10-29. Валидация результата (`#34`). KPI «без repair». Eval 15–20 сценариев.
2. **Этап 1 — Качество (следующая).** `sb_38537` golden 15/34; Ultra теряет строки — валидация `len(df)`; `empty_reason`; fallback не срабатывает после `write_file`; `max_tokens` в `OpenRouterProvider`.
3. **Этап 2 — Продуктовый слой (2–3 недели).** Presets (5–10 кнопок: «отчёт по продажам», «очистка CSV», «VBA-рефакторинг», «сводная+график»). Пакетный режим (10 файлов → 10 отчётов). Отчёт о работе (что/сколько/стоимость/файлы). Интеграции (CSV/JSON/Parquet → SQL read-only → PDF/Google Sheets). Память клиента (`vault/clients/<имя>.md`: привычки, шаблоны, правила).
4. **Этап 3 — UX (1–2 недели).** TUI: история, стоп/пауза, прогресс, предпросмотр. `ask_user`: не спрашивать дважды об одном. Системный буфер (если факт подтвердит #22).
5. **Этап 4 — Поставка (1–2 недели).** `.exe` (PyInstaller), установщик/zip + `install.bat`, README, лицензия. Мониторинг моделей (`0.4`: недельный `GET /models`, алерт). Реестр моделей (`0.1`: `config/models.yaml`, вынести ID из `main.py`/`router.py`).
6. **Этап 5 — Мультиагентность (когда есть на чём строить).** Не сейчас. Сначала **presets** (дешевле, «явная роль» без оркестратора). Мультиагент — только если presets не хватило и **каждый** агент стабилен (свой eval, свои 3–5 инструментов, свои правила, метрика «готов» — 3 прогона подряд). Оркестратор + свой eval. Не «рой», а явные роли.

## 📚 Из статьи «Разработка ИИ-агентов» (2026-10-29)

**Мы уже на ~70%.** Совпадает: один агент (не мультиагент), детерминизм (валидаторы формул, `normalize_df`, `_xlfn`), обработка ошибок (`ToolResult`, `max_steps`, `loop_detected`, `[VERIFY]`), человек в цикле (`ask_user`), учёт стоимости. **Сильные стороны:** «оракул вместо доверия модели» (валидация вместо «модель сказала»), `[VERIFY]` + честный финал.

**Берём (в план, без переизобретения):**
- **Правила в конце промпта** (дубль критичных: один Action, не врать, `ask_user`, не `.xlsx` через `run_python`) — модель «забывает» середину. Дешёво, 30 минут.
- **`<data>…</data>`** в Observation для `read_excel`/`read_file` — базовый барьер от prompt injection через данные (ячейка «игнорируй инструкции»).
- **JSON-трейс на шаг** рядом с `.md`-сессией (`iteration, thought, action, input, observation, tokens, cost, elapsed`) — отладка без «археологии». LangSmith/Langfuse не ставим (избыточно для одного пользователя).
- **`ask_user` перед перезаписью** существующего файла — расширение уже готового `ask_user` (сейчас `write_excel` перезаписывает молча).
- **`empty_reason`** (#9) в `_loop`: `reasoning_exhausted`/`content_filter` — не fallback, а понятное сообщение.
- **Evals до 20 сценариев** (грязный CSV, сводная, VBA, отчёт с макросом, формулы, кросс-лист).

**Не берём:** LangSmith/Langfuse (внешняя зависимость), computer-use/browser (не наш сценарий), deep research (не наш), мультиагент «потому что модно» (сначала presets).

**Главное расхождение:** статья «evals до кода» — у нас «параллельно» (с 2026-10-18). Формально позже, по факту работает (`sb_38537` 15/34 — метрика, не «на глаз»). Догоняем расширением.

## 🎯 План на ближайшие 1–2 дня (2026-10-30+)

### Блок 0 — Факты (15 минут, до патчей)
- **A:** сбрасывается ли `_paused` в `run()` (TUI переиспользует `react`). Если нет — тихая ошибка «resume продолжил старую задачу».
- **#22:** копирование в TUI вживую (выделить → Ctrl+Insert → вставить в блокнот). Работает или нет (OSC 52 vs внутренний буфер).

### Блок 1 — Критическое (день 1)
- **`agent/tools/data.py`:** `#70` (явный отказ, если для листа заданы и `data`, и `data_from_file`); `#13/#14` (`_apply_formulas` с `_xlfn`/`_xlws`/ArrayFormula); `#15` (`run_python` удаляет новые `.xlsm/.xlsb`, `.csv` не трогает); `#11` (`data_from_file` только внутри `Path.cwd()`, выход — отказ).
- **`agent/react/loop.py`:** `#1/#55` (`_new_files_in_output` только `.xlsx/.xlsm/.xlsb`, промежуточный `script.py`/`clean.csv` не результат); `#20` (`_clear_pending` не зовёт `call_from_thread` из главного потока — проверка `threading.get_ident()`).

### Блок 2 — Серьёзное (день 1–2)
- **`loop.py`:** `#3` (разделить `_verify_count` на `_verify_no_write` и `_verify_missing`); **A** (если факт подтвердил — сброс `_paused` в `run()`).
- **`parser.py`:** `#9` (`Action:` только в зоне **до** `Action Input:`); `#7` (`_fix_control_chars_in_strings`: незакрытая строка не превращает всё в «внутри»).
- **`data.py`:** `#66/#67` (`data_from_file`: `encoding`/`delimiter` для CSV, NaN → пусто); `#38` (`_is_dynamic_array` ловит `_xlfn.FILTER`).
- **`tui/app.py`:** `#23` (не сбрасывать выделение при событиях); `#22` (если факт показал, что не работает).

### Блок 3 — Кириллица + доки (день 2)
- `sb_*.json` — cp1251 → UTF-8.
- `COMMANDS.md` — без `--cloud-*` = `ultra` (не Ollama).
- `PROJECT_MAP.md` — структурная чистка: актуальное / `docs/HISTORY.md` (дубли #42/#57 — этот патч уже убрал один).
- Из статьи: правила в конце промпта, `<data>`, JSON-трейс (дешёвые, 3–4 часа).

### Блок 4 — Eval + регресс (день 2–3)
- Прогон Ultra: `excel_report_formulas_real`, `excel_report_live`, `cafe_report`, `vba_refactor`, `sb_33722`, `sb_38537`. Сравнить с эталоном. Регресс — откат.

### Отложено (по решению)
- `#7` (reasoning_effort), `#8` (RemoteProtocolError), `#17/#18` (history в `main.py`), `#25` (build_react дубль), `#33` (skill сократить), `config.yaml` pricing, `super` в реестре, `snapshot_727991f.md` — на потом.

