# 📋 Карта проекта: AI-агент с роутером

**Обновлено:** 2026-10-30
**Машина:** Ноут (D:\Агент) — основной, Стационар (C:\Агент) — синхронизирован (bundle)
**Среда:** PowerShell 7.6.9 (`pwsh`), кириллица UTF-8 читается штатно. Старая 5.1 — только запасной вариант.
**Git:** HEAD = `cc292d7` (эталон для отката до сессии: `012dafa`)
**Remote:** не настроен (перенос через git bundle)
**Состояние:** рабочий инструмент; ядро устойчиво (13 патчей, регресс 2/2 eval зелёный, JSON-трейс, история диалога); можно брать заказы

---

## 🆕 Сессия 2026-10-30 (перенумерация, JSON-трейс, `<data>`, `_raw`, лимит 50, история облака, чек-лист ask_user) — HEAD `146f332`

**Сделано (закрыто):**
- **Промпт `loop.py`:** перенумерация правил 1…24 подряд (было 1–11, 15–27 с дырами 12–14). Текст правил не менялся, только номера. `a5f7f02`. Регресс 5/5 + 5/5.
- **JSON-трейс шагов** (`parser.py` + `loop.py` + `vault.py`, `ab45549`): `ReActStep` расширен полями `observation/tokens_in/tokens_out/cost/elapsed`; заполнение в `_loop` (`_call_tool` + после `response`); `Vault.save_trace` пишет `vault/memory/traces/<stem>.json` рядом с `.md`-сессией. `vault/memory/` в `.gitignore` — трейсы не коммитятся. Регресс 5/5 + 5/5.

**Факты прогонов (Ultra):**
- `excel_report_formulas_real`: 5/5, 13 шагов, 185s, `Pivot!F6 = 3 905 785`.
- `excel_report_live`: 5/5, 13 шагов, 279s, `Pivot!F6 = 3 905 785`.
- Трейс `2026-10-30_19-31-46.json`: `observation` полный, `elapsed` 0.01–0.52s, `tokens_in/out` по шагам. Видно шаг 1: `action: null`, `_raw` = «больше одного Action» — модель с первого раза выдала 3 `read_excel`.

**`<data>` на `read_file` (`ebe870c`):**
- Обёртка `<data>…</data>` только для `read_file` в `_call_tool`. `read_excel`/`run_python`/`read_csv` не трогаем.
- `vba_refactor` 4/4, `excel_report_live` 5/5, `excel_report_formulas_real` 5/5 (12 шагов) — A/B: без обёртки 5/5 (15 шагов).
- Падение 20:01 (0/5, 20 шагов, битый `_raw` на шаге 8) — **нестабильность Ultra**, не регресс: в `action_input` `<data>` не появлялся, `read_file` не вызывался. Модель сама написала битый JSON (`Pivot` без `]`).
- Вывод: обёртка безопасна, барьер от prompt injection. Копирования `<data>` в Action Input не зафиксировано.

**`_raw`-фикс (`6638c22`):**
- В `_call_tool`, если `_raw` начинается с `{` (нераспарсенный JSON) — возвращать понятную ошибку с подсказкой `data_from_file`, а не эхо JSON. Иначе (`_raw` — сообщение) — как есть.
- Регресс `excel_report_formulas_real` 5/5.

**`write_excel` лимит 30 → 50 (`_patch_limit`):**
- Pivot-агрегат 32 строки резался ложной защитой. Теперь до 50 (Pivot 4×10 = 40+). Сырьё 140 строк по-прежнему через `data_from_file`.

**История диалога для облака (`228c8a7`):**
- `router._prepare_payload`: облако видит `system + последние 6 не-system` (было: только последний user). «А теперь за Q2» — понимает.
- Токены не выросли: 111k vs 128k. Регресс 5/5.

**Чек-лист `ask_user` (`146f332`):**
- Правило 24 переписано: перед первым Action проверить (а) путь к входу, (б) колонку агрегации, (в) путь к выходу. Нет — `ask_user`, не гадать. «То же, что в прошлый раз» — из истории.
- Эффект: `excel_report_formulas_real` — **8 шагов, 85s, 58k токенов** (было 13/185s/128k). Лучший прогон сессии.

**История диалога между задачами (`cc292d7`):**
- `ReActLoop._history` (последние 6 пар user/assistant), `_save_history` после `run()`, подстановка `*self._history[-6:]` в `messages`.
- Факт TUI: Q1 «Собери отчёт из sales_q1.xlsx» → 4 шага, 36s. Q2 «А теперь то же за Q2» → первый Thought **на русском** («аналогичный отчёт»), 7 шагов, 118s. Раньше был английский «I don't have context» — история не доходила.
- `_raw`-фикс в деле: Q2 шаг 3 → «Ошибка парсера… используй data_from_file», шаг 4 — нормальный `run_python`. Без зацикливания.
- Остаток (не баг): очистка Q1 нестабильна (63 vs 60 строк между прогонами) — сумма 1 555 396 vs 1 496 775. Для клиента риск, нужен `len(df)`-контроль.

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

## 🎯 Эталонные точки отката

При регрессе — откат на одну из этих точек (`git reset --hard <sha>` или `git revert`), не «чинить вслепую».

| Правило 22 уточнено: Data-лист 100+ строк — через `run_python`, не `write_excel` | (коммит) | Ultra 5/5, 17→10 шагов, −65% токенов |

- `3542744` — сессия 2026-10-24 (боевой VBA): `cafe_report_with_macro` — Ultra **8/8**, 20 шагов, 278s. `write_vba` in-place + description «целевой файл, openpyxl не VBA».

**История сессий (2026-10-18 … 2026-10-28), таблица «Что сделано», «Команды для снимка» — `docs/HISTORY.md`.**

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

## ✅ Сделано (сводка)

- **Сессия 2026-10-29/30:** 10 патчей (Блоки 1–2, TUI #20, `normalize_df` strip), регресс 3/3 eval зелёный, боевой TUI — `3 964 406`.
- Полная таблица коммитов и все прошлые сессии — в `docs/HISTORY.md`.

---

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

## 🎯 План (обновлено 2026-10-30)

### ✅ Сделано в сессии 2026-10-29/30 (закрыто)
- **Блок 0 (факты):** A — `_paused` на `result`, сброс не нужен; #22 — `Ctrl+Insert` в TUI работает.
- **Блок 1 (критическое):** #70, #13/#14, #15, #11, #1/#55 (`d84dbf9`); #20 TUI (`fa8ef1b`).
- **Блок 2 (серьёзное):** #3 (`010f4a3`); #9/#7 (`b7233c2`); #38, #66/#67 (`ca83c57`); `normalize_df` strip колонок (`52a248c`).
- **Блок 4 (eval):** `vba_refactor` 4/4, `excel_report_formulas_real` 5/5, `excel_report_live` 5/5 (было 0/5 → фикс колонок). Регресса нет.
- **Блок 3 (доки):** `COMMANDS.md` синхронизирован (`633b657`); карта 749 → 302, история в `docs/HISTORY.md`, снапшоты удалены (`012dafa`); шапка HEAD (`59d888c`).

### ⏳ Открыто (следующие сессии)
1. **Реальный «тяжёлый» тест** (не сделано): файл с формулами (вложенные), VBA, Power Query, несколько подключений. Варианты: Chris Webb `.xlsm` (VBA+PQ) или сгенерировать свой. Цель — один честный «экзамен», а не 400 простых.
2. **Из статьи (дешёвые, 3–4 часа):** правила в конце промпта (`loop.py`), `<data>…</data>` в Observation (`data.py`), JSON-журнал по шагам. После каждого — регресс `excel_report_formulas_real` + `excel_report_live`.
3. **Продуктовый слой:** пресеты («Отчёт по продажам», «Очистка CSV», «VBA-рефакторинг») — одна кнопка, без флагов.
4. **GUI-пульт (Tkinter, 1–2 дня):** папка + кнопка + лог + «открыть результат». Ядро не меняется.
5. **Платный «парашют»** (когда пойдут заказы): $10–20 на OpenRouter, одна платная модель как fallback.

### Отложено (по решению)
- `sb_*.json` cp1251 → UTF-8.
- 400 тестов SpreadsheetBench — не гонять все; взять 10–15 простых.
- `sb_33722` — нестабилен (модель не заполняет `H2`), для регресса ядра не использовать.
- `#7` (reasoning_effort), `#8` (RemoteProtocolError), `#17/#18` (history в `main.py`), `#33` (skill сократить), `config.yaml` pricing, `super` в реестре.

