# История сессий проекта (архив)

Актуальное состояние — `PROJECT_MAP.md`. Здесь — детали прошлых сессий, таблица «Что сделано», «Команды для снимка».

---

## 🆕 Сессия 2026-12-13 (надёжность: падения, деньги, парсер, Excel, TUI)

**По итогам аудита проекта.** Исправлено:

- **`loop.py`**: `ask_user` + `Final Answer` в одном шаге больше не падает (`TypeError: 'NoneType'` на `observation[:500]`) — выделен общий `_need_info_stop`; fallback включается и на ошибке провайдера (401/429/таймаут), а не только на пустом content; расходы пишутся дельтой (раньше total дублировался при need_info → resume); пустые шаги срезаются по одному, а не слепо `steps[:-3]`.
- **`parser.py`**: `run_python` + JSON с настоящими переводами строк в `code` парсится (B9); убран `unicode_escape` — кириллица в double-escaped JSON больше не превращается в mojibake.
- **`data.py`**: `run_python` откатывает изменённые книги из снимка и удаляет новые (B4); плоские `formulas` при `data`-словаре привязываются к реальному листу, а не к `Sheet1`; `replace_sheet` на новом файле не оставляет лист-сироту `Sheet`; `formula_template` проходит проверку массивных формул (CHOOSE/A:A&B:B/SUMPRODUCT); `xlookup()`/`filter()` строчными нормализуются (B25).
- **`router.py`**: `spent_today_usd` читается из `vault/memory/expenses/YYYY-MM-DD.md` за сегодня, добавлен `add_spend()`; порог лимита `>=` (как в `main.py`).
- **`main.py` / `config/models.yaml`**: модель по умолчанию — `default_cloud: ultra` из реестра (`status: active`), а не хардкод; расход ReAct попадает в дневной лимит; `super` помечен `risk` (404).
- **`openrouter.py`**: `is_available()` проверяет `/key` (401 → «нет»); публичный `/models` больше не даёт ложный «cloud OK».
- **`tui/app.py`**: Rich-разметка режется по списку тегов — `[1, 2]`/`[Sheet1]` в чате не исчезают; `RE_OUTPUT` ловит пробелы в именах (кириллица работала и раньше — диагноз B30 был неточным).

**Тесты:** `tests/test_core.py` — 15 офлайн-тестов (unittest, без сети и модели):
`python -m unittest discover -s tests -p "test_core.py" -v`.

### Этап A: проверяльщик отчётов + «замок» на финальном ответе

- **`agent/verify.py`** — открывает готовый `.xlsx` и проверяет: файл цел, ошибок `#REF!/#NAME?/#VALUE!` нет, формулы пересчитываются прямо по данным листов (`SUM`, `COUNT`, `COUNTIF(S)`, `SUMIF(S)`, ссылки на ячейки), «Итого» = сумме слагаемых, а контрольные числа из паспорта совпадают с эталоном.
- **Паспорт задачи** (`_test_data/contract.json`) — что и где проверять: выходной файл, эталон, метрики (ячейка или подсчёт строк/строк по условию).
- **`verify_report`** — новый инструмент: агент может проверить отчёт сам до `Final Answer`.
- **Замок в `loop.py`**: при наличии паспорта финал не принимается, пока проверка не пройдена (до 2 попыток исправления, затем честный `verify_failed`). Эвристики «файл не создан» при паспорте отключаются — проверка главнее.
- **Проверка на реальном прогоне 2026-12-13**: 3 из 6 чисел не сошлись (`r1` 90 вместо 30, `r3` 305 вместо 339, `r4` 96 вместо 122) — раньше это уходило в `final_answer` как «всё совпало», теперь блокируется.
- **Тесты:** `tests/test_verify.py` — 6 проверок проверяльщика + 2 проверки замка (офлайн).

**Замечание по `.env`:** ключ из `.env` на этой машине отклоняется (`/key` → 401 «User not found»), при этом `is_available()` раньше показывал «OK». Если рабочий ключ приходит из переменной окружения — `load_dotenv` её не перезаписывает; стоит держать `.env` синхронным с рабочим ключом.

**Осталось (не входило в эту сессию):** B6 (поток `step_timeout`), B8 (`RE_ACTION` без `^`), B10/B24 (мёртвый код), B12/B13 (`max_tokens`, retry-статусы), B16 (`pricing`), B21/B22 (eval-скрипт), B26 (нумерация промпта), B31 (`on_paste`).

## 🆕 Сессия 2026-11-04 (B1/B2/B3/B5/B7, контекст, формулы, ask_user) — HEAD `686dba5`

- **B1/B2/B3/B5/B7 fixed** (с тестами): ArrayFormula-импорт, скаляр в `_apply_formulas`, strip+guard заголовка, `normalize_df` без потери данных, `no_write` честный финал.
- **Бюджет контекста**: Observation ≤ 6000 символов, история ≤ 40000 (system + минимум 2).
- **Формулы**: `formulas` без `data`, ошибка `{row}` с примером, ключ `Лист!C2` срезается, `formula_template` — несколько колонок за вызов (22b), уникальные SKU через флаг+SUMIFS.
- **Observation `write_excel`**: всегда список листов файла + `close_hint` (ближайшее имя).
- **Правило 24г**: неоднозначная метрика (уровень кода/склада) → `ask_user`. Сработало: модель остановилась и спросила.
- **Честная валидация**: таблица expected/факт, запрет ложного «совпадает».
- **Скиллы**: `excel_processing` удалён (мёртвый), `vba_analysis` → deferred. `PLAN.md` Этап 0.5.
- **Боевой прогон 2026-11-04**: 43 шага, `final_answer`, expected/факт 6/6 (500/154/30/598443/339/122).

### Эксперимент 2026-11-04: сжатие промпта и правило в конец — ОТКАЧЕНО

- Сжали `REACT_SYSTEM_PROMPT` 15k→5.3k (символов): input-токены упали 1.07M→686k (**−36%**), но качество упало: r1 в сводной = 213 (сумма по складам), `n_stock_codes=458` (потеря кода), final_answer с ложным «совпадает».
- Вернули промпт к `686dba5`, добавили правило «r1 — уровень кода, не сумма по складам; сверь из файла» **в конец** — не помогло: 49 шагов, r1=31, r2=682825, модель **не упомянула** расхождения в Final Answer.
- **Вывод**: r1 (уровень кода) и честная сверка чисел **не решаются промптом** на `nemotron-ultra:free`. Нужна сильная модель (Opus/DeepSeek) или жёсткий валидатор чисел в `loop.py` (Этап 1). Промпт откачен к `686dba5`, эксперимент не коммитился.

## 🆕 Сессия 2026-11-02 (путь, keep, guard write_excel) — HEAD `ca190c8`

**Сделано (закрыто):**
- **`write_excel` guard:** `append` / `overwrite` / `replace_sheet` — взаимоисключающие; файл существует и флагов нет → отказ с подсказкой. `replace_sheet` заменяет только один лист, порядок листов сохраняется.
- **`safe_dir="."`** в `get_default_tools` — путь `output/foo.xlsx` резолвится в `D:\Агент\output\foo.xlsx` (а не `output/output/`).
- **`target` не срезает `output/`** при `safe_dir="."` — главный баг #5: `write_excel` писал в корень, модель искала в `output/`, метание путей → `max_steps`.
- **Путь только в `output/`** — отказ, если `path` не начинается с `output/` и не абсолютный.
- **`ref_sheets`** видит листы в файле и без `append` (при `overwrite=False`).
- **`formulas_mode` по умолчанию `keep`** (было `values`).
- **Промпт:** правило 22c (путь как в задаче), блок «ВАЖНО (повтор)» в конце (keep / путь / `formula_template` — одна колонка), `keep` + пустые при чтении = норма.
- **Сообщение о колонках** — без `SUMIFS`-якоря: «точные буквы для формул: SUMIFS, COUNTIFS, VLOOKUP и т.п.».

**Коммиты:** `2a9eafe` (guard, safe_dir, ref_sheets, keep-дефолт, 22c, сообщение), `ca190c8` (путь только в output/, target без срезания, keep + пустые = норма).

**Факты прогонов:**
- **Тяжёлый тест (Ultra, TUI):** `final_answer`, **38 шагов, 918 с**, `output/supply_report.xlsx` (8 листов). Все метрики: `n_sku=500`, `n_active=154`, `r1=30`, `r2=598443`, `r3=339`, `r4=122`. Файл открывается без repair.
- **До фиксов:** 50 шагов, 1691 с, `max_steps`; 28 шагов, 1004 с, `loop_detected`; 36 шагов, 880 с, `loop_detected`.
- **Проблемы после успеха:** `Сводная_Детализация` — значения, не формулы (интерпретация модели); все Data-листы смерджены в один 30-колоночный `Data_ProductCards` (лишняя работа + токены); расход токенов высокий (1.16 М `tokens_in` на 50 шагов).

---

## 🆕 Сессия 2026-10-31 (тяжёлый тест: 4 источника, 3 сводные — ПРОЙДЕН) — HEAD `a709cdf`

- Генератор `_test_data/` (4 источника + `expected.json`), `r2` исправлен на все РЦ (598443).
- `max_steps=20 → 30`. Тяжёлый тест: 21 шаг, 376 с, `final_answer`, метрики сошлись.
- Откачено: `_raw_streak`, усиленное `_raw`-сообщение (душили работу).
- Осталось: `normalize_df` падает на `Сводная_Склады`; `_raw` при большом `run_python`; `_verify_no_write` не ловит «врёт».

## 🆕 Сессия 2026-10-30 (перенумерация, JSON-трейс, `<data>`, `_raw`, лимит 50, история облака, чек-лист ask_user) — HEAD `146f332`

- Перенумерация правил 1…24 (`a5f7f02`).
- JSON-трейс шагов (`ab45549`): `observation/tokens_in/out/cost/elapsed`, `vault/memory/traces/<stem>.json`.
- `<data>…</data>` на `read_file` (`ebe870c`) — барьер от prompt injection.
- `_raw`-фикс (`6638c22`): нераспарсенный JSON → понятная ошибка с `data_from_file`.
- `write_excel` лимит 30 → 50.
- История диалога для облака (`228c8a7`): `system + 6 не-system`.
- Чек-лист `ask_user` (`146f332`): путь / колонка / выход. Эффект: `excel_report_formulas_real` 8 шагов, 85 с, 58k токенов.
- История между задачами (`cc292d7`): Q1 → Q2 «то же за Q2» понимает.

## 🆕 Сессия 2026-10-29/30 (Блоки 1–2: разбор багов, 10 патчей) — HEAD `52a248c`

- **Блок 1:** #70, #13/#14, #15, #11, #1/#55 (`d84dbf9`); #20 TUI (`fa8ef1b`).
- **Блок 2:** #3 (`010f4a3`); #9/#7 (`b7233c2`); #38, #66/#67 (`ca83c57`); `normalize_df` strip колонок (`52a248c`).
- **Блок 4 (eval):** `vba_refactor` 4/4, `excel_report_formulas_real` 5/5, `excel_report_live` 5/5 (было 0/5 → фикс колонок).
- **Блок 3 (доки):** `COMMANDS.md` (`633b657`); карта 749 → 302, история в `docs/HISTORY.md` (`012dafa`); шапка HEAD (`59d888c`).
- Боевой TUI: `Total sales = 3 964 406` (эталон).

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
