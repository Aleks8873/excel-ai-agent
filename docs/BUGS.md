# Реестр багов и задач

Единый список. `PROJECT_MAP.md` ссылается сюда, не дублирует.
Статусы: `open` / `fixed` / `wontfix` / `deferred`.
Закрытые (fixed) — см. `docs/HISTORY.md` (по сессиям).

## 🔴 Активные (влияют на боевые прогоны)

| # | Файл | Симптом | Серьёзность | Статус |
|---|---|---|---|---|
| B1 | `agent/tools/data.py` | `_apply_formulas`: `ArrayFormula` без импорта в одном месте — `NameError` в `values` при динамической формуле | 🔴 | open |
| B2 | `agent/tools/data.py` | `_apply_formulas`: `raw[0][0]` падает, если формула вернула скаляр, а не массив | 🔴 | open |
| B3 | `agent/tools/data.py` | `data_from_file` + `append=True`: заголовок может дублироваться (`str()` без `strip`) | 🔴 | open |
| B4 | `agent/tools/data.py` | `run_python` не откатывает **модифицированные** `.xlsm/.xlsb` (валидатор обойдён, макрос испорчен) | 🔴 | open |
| B5 | `agent/tools/data.py` | `normalize_df` `raise` при расхождении колонок — данные теряются | 🔴 | open |
| B6 | `agent/react/loop.py` | `step_timeout` не убивает поток — утечка до 50 потоков за прогон | 🔴 | open |
| B7 | `agent/react/loop.py` | `_verify_no_write` не ловит «врёт» (файл создан `run_python`, а модель говорит «через write_excel») | 🔴 | open |
| B8 | `agent/react/parser.py` | `RE_ACTION` без `^` ловит `Action:` внутри `Action Input` → ложный `action` | 🟡 | open |
| B9 | `agent/react/parser.py` | `run_python` + JSON с `code`: `_fix_control_chars` не применяется к этой ветке | 🟡 | open |
| B10 | `agent/tools/filesystem.py` | `WriteFileTool._raw_content` — мёртвый код + неверный regex (`.*?` с DOTALL) | 🟢 | open |
| B11 | `agent/router.py` | `_prepare_payload`: cloud и local идентичны (6 последних), комментарий врёт про 1 | 🟡 | open |
| B12 | `agent/providers/openrouter.py` | `max_tokens=16384` константа — reasoning-модели уходят в reasoning, content пуст | 🟡 | open |
| B13 | `agent/providers/openrouter.py` | `RETRYABLE_STATUS` без `408/425/409` | 🟡 | open |
| B14 | `agent/providers/ollama.py` | `keep_alive="30m"` хардкод (не из `.env`) | 🟢 | open |
| B15 | `agent/tui/app.py` | `_write_chat/_log_write` через `load_text` сбрасывают выделение | 🟢 | open |
| B16 | `config.yaml` | `pricing` устарел — `_calc_cost` вернёт 0 для новых моделей | 🟡 | open |
| B17 | `requirements.txt` | версии из будущего (`pandas==3.0.6`, `numpy==2.5.4` и т.п.) — `pip install` на чистой машине упадёт | 🔴 | open |
| B18 | `requirements.txt` / lock | `textual-serve` в `requirements`, нет в lock; `formulas[excel]` без extra | 🔴 | open |
| B19 | `PROJECT_MAP.md` | шапка HEAD устарела (было `a709cdf`) | 🟢 | fixed 2026-11-02 |
| B20 | `config/models.yaml` | `super` — `active`, но 404; fallback `ultra → super` сломан | 🟡 | deferred |

## 🟡 Средние (не блокеры, но мешают)

| # | Файл | Симптом | Статус |
|---|---|---|---|
| B21 | `scripts/run_evals.py` | `max_steps=20`, боевой — 50; тяжёлый тест (38 шагов) eval не пройдёт | open |
| B22 | `scripts/run_evals.py` | нет проверки `daily_limit_usd` — на платной сожжёт бюджет | open |
| B23 | `agent/tools/data.py` | `ReadExcelTool` принимает `.xls`, но `openpyxl` его не читает | open |
| B24 | `agent/tools/data.py` | `_formula_has_sumifs_literals` — отключена, 30 строк мёртвого кода | open |
| B25 | `agent/tools/data.py` | `_normalize_xlfn` / `_is_dynamic_array` без `IGNORECASE` — `xlookup`/`filter` строчными не ловятся | open |
| B26 | `agent/react/loop.py` | `REACT_SYSTEM_PROMPT`: нумерация сбита (21a после 19, до 20) | open |
| B27 | `main.py` / `tui/__main__.py` | `_get_fallback` дублируется в двух местах | open |

## 🟢 Косметика / отложено

| # | Файл | Симптом | Статус |
|---|---|---|---|
| B28 | `agent/router.py` | `_get_fallback` — лишний пробел (косметика) | deferred |
| B29 | `agent/react/loop.py` | `result.steps[:-3]` при `len<3` теряет все шаги (диагностика) | deferred |
| B30 | `agent/tui/app.py` | `RE_OUTPUT` не ловит кириллицу в именах файлов | open |
| B31 | `agent/tui/app.py` | `on_paste` — `Path(text)` на длинном тексте может кинуть `OSError` | open |
| B32 | `config/models.yaml` | `default` — `retired`, но `flag: --cloud` (мёртвый флаг) | deferred |

## Закрыто в сессии 2026-11-02

- **B33** `write_excel` — `target` срезал `output/` при `safe_dir="."` → файл в корне, модель искала в `output/` → `max_steps`. Fixed `ca190c8`.
- **B34** `write_excel` — guard (`append`/`overwrite`/`replace_sheet`), `safe_dir="."`, `ref_sheets` без `append`, `formulas_mode=keep` по умолчанию. Fixed `2a9eafe`.
- **B35** промпт — 22c (путь), блок «ВАЖНО» в конце, `keep` + пустые = норма, сообщение о колонках без `SUMIFS`-якоря. Fixed `2a9eafe`, `ca190c8`.

## Ссылки

- История сессий: `docs/HISTORY.md`.
- План этапов: `docs/PLAN.md`.
