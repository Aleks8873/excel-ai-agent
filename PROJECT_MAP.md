# 📋 Карта проекта: AI-агент с роутером

**Обновлено:** 2026-10-17 (вечер)
**Машина:** Стационар (C:\Агент) — сейчас, Ноут (D:\Агент) — основной
**Git:** HEAD = `2c3775f`
**Remote:** не настроен (Яндекс лежит)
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
1. **ReAct не пишет расходы** — `vault/memory/expenses/` пуста от ReAct.
2. **`daily_limit_usd` не проверяется** в ReAct (только в чате).
3. **Ultra, North — reasoning + streaming = пустой content.** P0.2.2 убран (вредил Super, Ultra/North не спасал). Ultra/North → `model_broken` → fallback на Super (P0.2.3). Non-streaming для reasoning-моделей — отдельная задача (отложена).
4. **Laguna-s, Laguna-xs — upstream 429** (capacity Poolside). Retry из P0.2.1 не поймал (429 до стрима, в `raise_for_status`). Отложено.
5. **Dumont может писать `/app/` в STDOUT** (Dumont CLI считает, что в контейнере). F.2 убрал STDOUT из Observation, но модель может выдумать `/app/` в `Final Answer`. Защита — eval.
6. **Super может врать в `Final Answer`** — eval ловит (4/4 при чистом output). Обязательный eval перед выдачей клиенту.
8. **`config.yaml` pricing устарел** — старые модели.
9. **`expenses/` попадает в RAG-поиск** — лишний шум.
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

**Боевой тест (Excel-отчёт):**

| Модель | Шагов | Время | Стоимость | Результат |
|--------|-------|-------|-----------|-----------|
| Haiku | 5 | 41.6s | $0.0058 | ✅ |
| DeepSeek | 10 | 70.0s | $0.0076 | ✅ |
| Ultra | 11 | 193.6s | $0 | ✅ |
| Super | 15 | 393.6s | $0 | ❌ max_steps (до фиксов) |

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

**P2 — сделан (коммиты `277e971`, `90d74a7`).**

**C.1. Формулы в отчётах (P1)**
1. Добавить библиотеку `formulas` в `requirements.txt`.
2. Расширить `write_excel` — параметр `formulas` (dict: ячейка → формула).
3. Пересчёт формул после записи.
4. Тесты + eval.

**Причина:** клиентские отчёты с пересчётом — реальная ценность. Статичные числа — вчерашний день.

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

Файлы — UTF-8 без BOM. Notepad → BOM → используем Python.

При правке — сначала запросить содержимое, потом патч.

Баги итерациями: критичные → серьёзные → косметика.

После багов — тесты. После — новая функциональность. После — снова тесты.

Не раздувать контекст. Патчи — «найти/заменить», не полными файлами.

Проверка после патча: ast.parse + функциональный тест.
