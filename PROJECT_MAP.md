# 📋 Карта проекта: AI-агент с роутером

**Обновлено:** 2026-10-19
**Машина:** Ноут (D:\Агент) — основной, Стационар (C:\Агент) — синхронизирован (bundle)
**Git:** HEAD = `ab29396`
**Remote:** не настроен (перенос через git bundle)
**Состояние:** рабочий инструмент, можно брать заказы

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
├── requirements.txt # UTF-8 без BOM (перезаписан 2026-10-16)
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

**База:** роутинг, приватность, счётчик расходов, ObsidianVault, скиллы, RAG-lite.

**Инструменты (read-only):** `read_file`, `list_dir`, `search_code`, `get_git_log`.

**ReAct:** цикл, парсер, CLI `/agent`, фильтр навыков по триггерам, стриминг, `write_file` с `--apply`, защита от зацикливания.

**Excel-стек:**
- `read_excel` — `.xlsx`, `.xlsm` (с предупреждением про VBA), `.xls`.
- `write_excel` — только `.xlsx`, **запрет** `.xlsm`.
- `read_csv` — авто-определение кодировки (utf-8/cp1251) и разделителя.
- `run_python` — sandbox (timeout 10s), **cwd = корень проекта**.
- `create_report` (Dumont) — многолистовой отчёт (Data + Pivot + Charts), **автозаполнение неполной pivot нулями**.

**Windows-фиксы:**
- `-X utf8` в `run_python` (иначе `open()` без encoding → не UTF-8).
- Shim для `subprocess.run` (`'python'` → `sys.executable`).
- Вырезание `WindowsApps` из PATH.
- `PYTHONIOENCODING=utf-8`, `PYTHONUTF8=1`.

**Защиты:**
- Path traversal — через `relative_to`, не `startswith`.
- Автопроверка файлов в `ReActLoop` — если модель **обещала** создать файл, но его нет — не принимаем `Final Answer`.
- Обработка пустого ответа — 3 пустых подряд → `model_broken`, стоп.
- `loop_detected` — порог `>= 3`.
- Мёртвый код в parser удалён.

**Скиллы:**
- `code_style.md`, `communication.md`, `vba_analysis.md`, `excel_processing.md`.
- Все — UTF-8 без CRLF.

**Гигиена (2026-10-16):**
- `requirements.txt` перезаписан из UTF-16 LE (BOM+CRLF) в UTF-8 (LF). Коммит `258abd5`.
- Мусор `PROJECT_SNAPSHOT.txt`, `snapshot.py` удалены.

**P0.2 — устойчивость провайдера (2026-10-17, коммит `8629113`):**
- `OpenRouterProvider.chat()`: retry на 429/5xx (3 попытки, backoff 1s→2s→4s, `Retry-After`).
- `_chat_once()`: чтение `delta.reasoning` / `delta.reasoning_content`, fallback `content = reasoning`, если `content` пуст.
- `ReActLoop`: `fallback_provider` — при `model_broken` (3 пустых подряд) переключение на Super.
- `main.py`: для всех облачных моделей fallback = `cloud_nemotron_super`.
- `REACT_SYSTEM_PROMPT`: правила 18-19 — обязательное использование `create_report`, честное сообщение, если недоступен.

**Тест моделей (2026-10-17):**
- 6 моделей прогнаны на задаче Excel-отчёта. Результаты: `tests/model_test_2026-10-17.md`.
- **Super — единственная рабочая** (98.5% суммы без fallback).
- Ultra, North — reasoning + streaming = пустой content.
- Laguna-s, Laguna-xs — upstream 429 (capacity Poolside).
- local_7b — 5.5% суммы, только для отладки.
- P0.2 проверен в бою: Ultra → fallback → Super → `final_answer`.

**P0.2.2 — убран (2026-10-17, коммит `2c3775f`):**
- Reasoning-fallback (`content = reasoning`) вредил Super (подставлял размышления вместо структурированного ответа).
- Ultra/North он не спасал (всё равно `model_broken`).
- Убран. Ultra/North → `model_broken` → fallback на Super (P0.2.3).


**F — косметика (2026-10-17):**
- F.1: `max_steps=20` в `main.py`.
- F.2: убран STDOUT Dumont из Observation (мог содержать `/app/`).
- F.3: убран мёртвый блок в `WriteFileTool`.
- F.4: trailing whitespace в `router.py`.

**Правило 20 + жёсткая очистка (2026-10-17, коммит `25cf206`):**
- `vault/skills/excel_processing.md` — блок «Обязательная очистка (НЕ ПРОПУСКАТЬ)»: `strip()`, `drop_duplicates()`, `to_numeric`, `to_datetime(dayfirst=True)`, `dropna`.
- `REACT_SYSTEM_PROMPT` — правило 20: «Перед агрегацией ОБЯЗАТЕЛЬНО почисти строковые колонки, проверь `nunique()` до и после».
- `scripts/run_evals.py` — очистка `output/` перед прогоном (удаление `report.xlsx`, `clean_sales.csv`, `report_extra.xlsx`).
- **Результат: Super 4/4** (8 шагов, 122s, `final_answer`, сумма 3 905 785).

**P0.2.2 — убран (2026-10-17, коммит `2c3775f`):**
- Reasoning-fallback (`content = reasoning`) вредил Super (подставлял размышления вместо структурированного ответа).
- Ultra/North он не спасал (всё равно `model_broken`).
- Убран. Ultra/North → `model_broken` → fallback на Super (P0.2.3).

**P2 — расходы ReAct (2026-10-17, коммиты `277e971`, `90d74a7`):**
- P2.1/P2.4: логирование расходов в `ReActLoop._log_expense()` (6 вызовов на все `return`). Работает и в CLI, и в eval.
- P2.2: проверка `daily_limit_usd` до запуска ReAct (`main.py`).
- P2.3: `expenses/` исключён из RAG (`vault.search`).

**F — косметика (2026-10-17):**
- F.1: `max_steps=20` в `main.py`.
- F.2: убран STDOUT Dumont из Observation (мог содержать `/app/`).
- F.3: убран мёртвый блок в `WriteFileTool`.
- F.4: trailing whitespace в `router.py`.

**Правило 20 + жёсткая очистка (2026-10-17, коммит `25cf206`):**
- `vault/skills/excel_processing.md` — блок «Обязательная очистка (НЕ ПРОПУСКАТЬ)»: `strip()`, `drop_duplicates()`, `to_numeric`, `to_datetime(dayfirst=True)`, `dropna`.
- `REACT_SYSTEM_PROMPT` — правило 20: «Перед агрегацией ОБЯЗАТЕЛЬНО почисти строковые колонки, проверь `nunique()` до и после».
- `scripts/run_evals.py` — очистка `output/` перед прогоном (удаление `report.xlsx`, `clean_sales.csv`, `report_extra.xlsx`).
- **Результат: Super 4/4** (8 шагов, 122s, `final_answer`, сумма 3 905 785).

**P0.3 — frozen eval (2026-10-17, коммит `d6b10b7`):**
- `tests/evals/tasks/excel_report.json` — метаданные задачи (эталон суммы 3 964 406, допуск ±2%).
- `tests/evals/tasks/excel_report.md` — человекочитаемое описание.
- `scripts/run_evals.py` — прогон модели на задаче + 4 проверки: `file_exists`, `total_sum_matches`, `has_sheets`, `no_duplicate_managers`.
- Фикс eval: загрузка `.env` + вывод `Final Answer` при ошибке (коммит `1fbe4ef`).
- **Результат: Super прошла 4/4** (9 шагов, 283s, `final_answer`, сумма 3 905 785 = 98.5% эталона).
- **eval — обязательный шаг перед сменой модели.**

**Правило 18 ослаблено (2026-10-17):**
- Было: «Для Excel-отчётов ОБЯЗАТЕЛЬНО `create_report`, НЕСКОЛЬКО РАЗ для срезов».
- Стало: «`create_report` для pivot+chart, `write_excel` для доп. срезов (отдельный файл), не пытайся впихнуть три среза в один `create_report`».
- Причина: Super застревала в размышлениях «три среза vs create_report», выдавала галлюцинации.
- После ослабления: Super 4/4 на eval.

**P1 — формулы в write_excel (2026-10-18, коммиты `8dd3e66`..`06bd66d`):**
- `requirements.txt`: `formulas[excel]==1.3.4`.
- `WriteExcelTool`: `formulas` (dict: ячейка → формула) + `formulas_mode` (`values`/`keep`).
- `_apply_formulas` — пересчёт, замена на числа (`values`); ловля `#REF!`.
- `_write_formulas` — запись формул без пересчёта (`keep`).
- `append` — дописывание листов в существующий файл.
- Eval `excel_report_formulas` — Super 4/4.
- Правило 21 (формулы), правило 22 (`read_excel` — превью, >30 строк — `run_python`).
- Skill `excel_processing.md`: блоки «Формулы» + «Большие данные».

**P0-фиксы (2026-10-18, коммиты `58467bd`, `06bd66d`):**
- `RunPythonTool`: `shim + "\n" + code.lstrip()` — многострочный код без `IndentationError`.
- `ReActLoop._file_exists`: `min_mtime >= t_start` — модель не примет старый файл за новый.
- Парсер: сплит по `MODEL RAW:`, снятие двойного экранирования (`\\"` → `"`).

**Боевые прогоны (2026-10-18):**
- Super: 4 менеджера, `=SUM(B2:B5)`, `3 905 785` ✅ (эталон 3.96M ±2%).
- DeepSeek: 6 менеджеров (объединил `Иванов`/`Иванова`), `=SUM(B2:B7)`, `4 987 785` ⚠️ (вне эталона, но честно).
- Расходы ReAct пишутся (`vault/memory/expenses/2026-10-18.md`, DeepSeek $0.081784).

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
12. **PowerShell 5.1** — легко создать мусорный файл случайной командой.
13. **Мёртвый блок в `WriteFileTool`** (filesystem.py) — двойной комментарий.
14. **`_get_fallback`** — лишний пробел в конце строки (косметика).

---

## 💰 Экономика

**Актуальные модели (октябрь 2026):**

| Модель | Вход | Выход | Цена за задачу (~10 шагов) |
|--------|------|-------|----------------------------|
| nvidia/nemotron-3-super-120b-a12b:free | $0 | $0 | $0 |
| nvidia/nemotron-3-ultra-550b-a55b:free | $0 | $0 | $0 |
| deepseek/deepseek-v4.1-flash | $0.30 | $1.20 | $0.008 (~0.61 ₽) |
| anthropic/claude-haiku-5.5 | $0.10 | $0.50 | $0.006 (~0.46 ₽) |
| x-ai/grok-4.20 | $1.25 | $2.50 | ~$0.02 |
| anthropic/claude-opus-5 | $5.00 | $25.00 | ~$0.50 |

**Боевой тест с формулами (2026-10-18, `report_client.xlsx`):**

| Модель | Шагов | Время | Стоимость | Менеджеров | Сумма | Эталон ±2% |
|--------|-------|-------|-----------|------------|-------|------------|
| Super | 8 | 213.3s | $0 | 4 | 3 905 785 | ✅ |
| DeepSeek | 14 | 186.9s | $0.0818 | 6 | 4 987 785 | ❌ (+25%) |

**Рекомендация:**
- **Haiku** — основной для боевых задач.
- **DeepSeek** — бюджетный.
- **Ultra** — бесплатная альтернатива, но медленная.

**Лимит:** `daily_limit_usd: 0.50` в `config.yaml`.

---

## 🔴 Приоритет 0 — Устойчивость к отключению моделей

**Причина:** 94% миграций — правка model ID в исходниках; модели отключают внезапно (Google — 28 дней, бывает 3 дня). Уже в зоне риска: `apodex/apodex-1.1-mini:free` (умерла), Nemotron free.

**0.1. Реестр моделей**
- Создать `config/models.yaml` (или секцию `models:` в `config.yaml` — решить).
- Поля: `id`, `provider`, `flag`, `deprecation_date`, `status` (active/retired/risk), `fallback`.
- Вынести model ID из `main.py`, `router.py`.
- Router: `retired` или 404 → переключение на fallback.

**0.2. Fallback на каждый флаг**
- В реестре — запасная для каждой.
- `OpenRouterProvider`: 404 на model → fallback.
- Распространить на ReAct (сейчас только в `Router._get_fallback`).

**0.3. Frozen eval (эталонные наборы)**
- `tests/evals/` — задачи + ожидаемые результаты + проверяемые критерии.
- Датасеты:
  - Bluefin manipulation (7 задач, `Longitude-Labs/bluefin-release`) — вход .xlsx → golden_output.
  - Dados sujos em Excel (Kaggle, 10 000 строк) — массовая грязь.
  - sales_dirty.xlsx (GitHub, 63 строки) — быстрый smoke-тест.
  - SpreadsheetBench 2 — финальный сложный тест.
  - BankerToolBench — 2–3 задачи для сложных сценариев.
- Скрипт: `scripts/run_evals.py`.
- Причина: 4.5% команд проверяют качество при смене модели → 8% «тихих сбоев».

**0.4. Мониторинг deprecations (отложено)**
- `scripts/check_deprecations.py`, раз в неделю.
- Парсит OpenAI / Anthropic / Google / OpenRouter `/models`.
- Сравнивает с `models.yaml`, алерт при риске.

---

## 🎯 План на следующую сессию

### 🔴 Этап A — Тест 3 новых моделей vs Nemotron

1. Добавить в `main.py` флаги:
   - `--cloud-north` → `cohere/north-mini-code:free`
   - `--cloud-laguna-s` → `poolside/laguna-s-2.1:free`
   - `--cloud-laguna-xs` → `poolside/laguna-xs-2.1:free`
2. Одна задача (Excel-отчёт из PROJECT_MAP).
3. Метрики: шаги, время, результат (✅/❌), зацикливания.
4. Ограничение квоты: 50 запросов/день на free-модели.
5. Сравнить с Nemotron Super/Ultra.

### 🔴 Этап B — P0.1 (реестр моделей)

**P0.2 — сделан (коммит `8629113`).**

**P0.1 — следующий:**
1. Создать `config/models.yaml` (или секцию `models:` в `config.yaml`).
2. Поля: `id`, `provider`, `flag`, `deprecation_date`, `status`, `fallback`.
3. Вынести model ID из `main.py`.
4. Super — `active`, Ultra/North — `risk` (reasoning), Laguna — `risk` (429), local_7b — `local`.
5. Router: `retired` или 404 → fallback.

### 🔴 Этап C — P1 (формулы) — **СЛЕДУЮЩИЙ**

### 🔴 Этап C — P1 (формулы) — **done (2026-10-18)**

- `formulas` в `requirements.txt`, `write_excel` с `formulas`/`formulas_mode`/`append`.
- Eval `excel_report_formulas`: Super 4/4.
- Правило 21/22, skill-блоки.
- **Следующий:** P2 — сессии ReAct, `loop_detected` порог, чистка `output/`, правило «не объединять фамилии».

### 🟡 Этап D — P0.3 (eval) — **done (2026-10-17)**

- `tests/evals/` — создано, `scripts/run_evals.py` — работает.
- Super 4/4 на `excel_report`.
- **Расширение (позже):** скачать Bluefin manipulation (7 задач), Dados sujos (10 000 строк), sales_dirty.xlsx (63 строки), SpreadsheetBench 2, BankerToolBench (2–3 задачи).

### 🟢 Этап E — Средний приоритет

- Обновить `pricing` в `config.yaml`.
- Расширить `write_excel` — несколько листов.
- Добавить `rapidfuzz` (опечатки) + `pandera` (валидация).
- Очистка `output/`.
- Починить `main.py` кракозябры.
- Починить мёртвый блок в `WriteFileTool`.

### 🔵 Долгосрочно

- TUI на Textual.
- Обрезка истории ReAct (экономия токенов).
- Semantic search (Natasha/FAISS).
- Мультиагентная архитектура.
- Пуш на GitHub.

### 🟡 Приоритет 3 — VBA + Power Query

1. Установить `pyOpenVBA`.
2. Инструменты: `read_vba`, `write_vba`, `read_powerquery`, `write_powerquery`.
3. Обновить скилл `vba_analysis.md`.
4. Тесты на `.xlsm`.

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

PowerShell 5.1 — команды копировать по одной. Не блоком.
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

