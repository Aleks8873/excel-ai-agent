# Реестр багов и задач

Единый список. `PROJECT_MAP.md` ссылается сюда, не дублирует.
Статусы: `open` / `deferred` / `wontfix`. **Fixed здесь НЕ держим** — закрытые баги уходят в `docs/HISTORY.md` (по сессиям).

## 🔴 Активные (влияют на боевые прогоны)

| # | Файл | Симптом | Серьёзность | Статус |
|---|---|---|---|---|
| B6 | `agent/react/loop.py` | `step_timeout` не убивает поток — утечка до 50 потоков за прогон | 🔴 | deferred (неактуален по факту) |
| B8 | `agent/react/parser.py` | `RE_ACTION` без `^` ловит `Action:` внутри `Action Input` → ложный `action` | 🟡 | open |
| B10 | `agent/tools/filesystem.py` | `WriteFileTool._raw_content` — мёртвый код + неверный regex (`.*?` с DOTALL) | 🟢 | open |
| B12 | `agent/providers/openrouter.py` | `max_tokens=16384` константа — reasoning-модели уходят в reasoning, content пуст | 🟡 | open |
| B13 | `agent/providers/openrouter.py` | `RETRYABLE_STATUS` без `408/425/409` | 🟡 | open |
| B14 | `agent/providers/ollama.py` | `keep_alive="30m"` хардкод (не из `.env`) | 🟢 | open |
| B15 | `agent/tui/app.py` | `_write_chat/_log_write` через `load_text` сбрасывают выделение | 🟢 | open |
| B16 | `config.yaml` | `pricing` устарел — `_calc_cost` вернёт 0 для новых моделей | 🟡 | open |
| B17 | `requirements.txt` | версии из будущего (`pandas==3.0.6`, `numpy==2.5.4` и т.п.) — `pip install` на чистой машине упадёт | 🔴 | open |
| B18 | `requirements.txt` / lock | `textual-serve` в `requirements`, нет в lock; `formulas[excel]` без extra | 🔴 | open |
| B20 | `config/models.yaml` | `super` — помечен `risk` (404), но остаётся fallback-целью: цепочка `ultra → super` может не сработать | 🟡 | open |

## 🟡 Средние (не блокеры, но мешают)

| # | Файл | Симптом | Статус |
|---|---|---|---|
| B21 | `scripts/run_evals.py` | `max_steps=20`, боевой — 50; тяжёлый тест (38 шагов) eval не пройдёт | open |
| B22 | `scripts/run_evals.py` | нет проверки `daily_limit_usd` — на платной сожжёт бюджет | open |
| B23 | `agent/tools/data.py` | `ReadExcelTool` принимает `.xls`, но `openpyxl` его не читает | open |
| B24 | `agent/tools/data.py` | `_formula_has_sumifs_literals` — отключена, 30 строк мёртвого кода | open |
| B26 | `agent/react/loop.py` | `REACT_SYSTEM_PROMPT`: нумерация сбита (21a после 19, до 20) | open |
| B27 | `main.py` / `tui/__main__.py` | `_get_fallback` дублируется в двух местах | open |

## 🟢 Косметика / отложено

| # | Файл | Симптом | Статус |
|---|---|---|---|
| B29 | `agent/react/loop.py` | `result.steps[:-3]` при `len<3` теряет все шаги (диагностика) | deferred |
| B31 | `agent/tui/app.py` | `on_paste` — `Path(text)` на длинном тексте может кинуть `OSError` | open |
| B32 | `config/models.yaml` | `default` — `retired`, но `flag: --cloud` (мёртвый флаг) | deferred |

## Закрыто в сессии 2026-11-02

- **B33** `write_excel` — `target` срезал `output/` при `safe_dir="."` → файл в корне, модель искала в `output/` → `max_steps`. Fixed `ca190c8`.
- **B34** `write_excel` — guard (`append`/`overwrite`/`replace_sheet`), `safe_dir="."`, `ref_sheets` без `append`, `formulas_mode=keep` по умолчанию. Fixed `2a9eafe`.
- **B35** промпт — 22c (путь), блок «ВАЖНО» в конце, `keep` + пустые = норма, сообщение о колонках без `SUMIFS`-якоря. Fixed `2a9eafe`, `ca190c8`.

## Закрыто в сессии 2026-12-13 (надёжность)

- **B4** `run_python` откатывает изменённые `.xlsx/.xlsm/.xlsb` из снимка (и удаляет новые) — макрос больше не портится молча.
- **B9** `run_python` + JSON с реальными `\n` парсится (`_fix_control_chars_in_strings` в этой ветке).
- **B25** `_normalize_xlfn` / `_is_dynamic_array` — `IGNORECASE`, `xlookup()`/`filter()` строчными нормализуются.
- **B28** устарел: лишнего пробела в `_get_fallback` нет — строка удалена из реестра.
- **B30** уточнён: кириллица в `RE_OUTPUT` и так работала (Python 3 `\w`), не ловился **пробел** в имени файла — исправлено.
- Новое (не было в реестре): падение `ask_user` + `Final Answer` в одном шаге; отсутствие fallback на ошибке провайдера; дневной лимит не учитывал ReAct; плоские `formulas` уходили в `Sheet1`; `replace_sheet` оставлял лист-сироту; `formula_template` обходил валидацию формул; `RE_MARKUP` вырезал любые `[...]` из чата; `is_available()` у OpenRouter проверял публичный `/models`.
- **Новое, этап A:** агент мог отдать `Final Answer` с ложной таблицей «expected/факт», ни разу не пересчитав формулы. Добавлен `agent/verify.py` + `verify_report` + замок `verify_failed` в `loop.py` (паспорт задачи обязателен для строгой проверки).

## Ссылки

- История сессий: `docs/HISTORY.md`.
- План этапов: `docs/PLAN.md`.
