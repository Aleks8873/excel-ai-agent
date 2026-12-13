# 📋 Карта проекта: AI-агент с роутером

**Обновлено:** 2026-12-13
**Машина:** Ноут (D:\Агент) — основной, Стационар (C:\Агент) — синхронизирован (bundle)
**Среда:** PowerShell 7.6.9 (`pwsh`), кириллица UTF-8. 5.1 — запасной.
**Git:** HEAD = `686dba5` (эталон отката до сессии 2026-11-04: `db8417b`)
**Remote:** не настроен (перенос через git bundle)
**Состояние:** рабочий инструмент; боевой прогон 2026-11-04 — `final_answer`, 43 шага, expected/факт 6/6 (500/154/30/598443/339/122); B1/B2/B3/B5/B7 fixed, контекст-бюджет, ask_user на неоднозначности

---

## 📚 Ссылки на документацию

- **История сессий** (11-02, 10-31, 10-30, 10-29/30, …): `docs/HISTORY.md`.
- **Реестр багов** (активные, средние, косметика): `docs/BUGS.md`.
- **План этапов 0–5 + из статьи**: `docs/PLAN.md`.
- **Команды**: `COMMANDS.md`.

Сессия 2026-11-02 (кратко): `write_excel` — путь только в `output/`, `target` без срезания `output/`, guard `append/overwrite/replace_sheet`, `safe_dir="."`, `ref_sheets` без `append`, `formulas_mode=keep` по умолчанию; промпт — 22c, блок «ВАЖНО», `keep` + пустые = норма. Тяжёлый тест: `final_answer`, 38 шагов, 918 с, метрики `r1=30 / r2=598443 / r3=339 / r4=122`. Коммиты `2a9eafe`, `ca190c8`.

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
- `verify_report.py` — `verify_report` — проверка готового отчёта по паспорту задачи (см. `agent/verify.py`).

**Проверка (`agent/verify.py`):**
- Пересчёт формул без Excel (`SUM`, `COUNTIF(S)`, `SUMIF(S)`, ссылки), проверка «Итого», ошибок в ячейках, сверка контрольных чисел с `expected.json`.
- Паспорт задачи — JSON (`output`, `expected`, `metrics`); передаётся через `--contract <путь>` или `AGENT_CONTRACT`, либо `contract.json` в корне.

**ReAct (`agent/react/`):**
- `parser.py` — `parse_react()`, понимает **текст** (Thought/Action/Action Input) **и JSON**.
- `loop.py` — `ReActLoop` (`on_step`, `extra_context`, защита от зацикливания, автопроверка файлов, обработка пустых ответов).

### Интерфейсы

**CLI (`main.py`):**
- `/cost` — расходы.
- `/agent [--apply] [--contract <паспорт>] [--cloud[-good|-deepseek|-opus|-big|-nemotron-super|-nemotron-ultra]] <задача>` — ReAct.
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

**Активные (fixed — в `HISTORY.md`):**
1. **DeepSeek объединяет фамилии** (`Иванов`/`Иванова`, `Сидоров`/`Сидорова`) — «умное» решение, ломает эталон (4 987 785 vs 3 964 406). Super — точнее (4 менеджера, 3 905 785). Решение: правило «не объединять похожие имена без явного указания» — на следующую сессию.
2. **`daily_limit_usd` проверяется** перед ReAct в `main.py` (209–216). **Но в eval (`run_evals.py`) проверки нет** — eval идёт мимо `main.py`. TODO: добавить проверку в eval, если гонять на платных моделях.
3. **Ultra, North — reasoning + streaming = пустой content.** P0.2.2 убран. Ultra/North → `model_broken` → fallback на Super. Non-streaming для reasoning — отложено.
4. **Laguna-s, Laguna-xs — upstream 429** (capacity Poolside). Отложено.
5. **Dumont может писать `/app/` в STDOUT** — F.2 убрал STDOUT из Observation. Защита — eval.
6. **`loop_detected` порог `>= 3`** — мало для `list_dir` (безобидный), но ок для `write_file`. Разделить по инструментам — на следующую сессию.
8. **`config.yaml` pricing устарел** — старые модели.
10. **`output/` забит** старыми `.bas` и `.xlsx` (на ноуте; на стационаре — чисто).
11. **`web/server.py`** — устаревший (заменяется на TUI).
12. **Разбор 2026-10-29** — см. `docs/BUGS.md` (B8–B10, B21–B27).
13. **Мёртвый блок в `WriteFileTool`** (filesystem.py) — двойной комментарий.
14. **`_get_fallback`** — лишний пробел в конце строки (косметика).

---

## 💰 Экономика
**Актуально:** `pricing` — в `config.yaml` (и в ответе OpenRouter `usage.cost`). Таблица цен здесь устаревает за недели, поэтому не держим её в карте. Free-модели: `ultra`, `lightning`; локальная: `qwen2.5-coder:3b` (ноут) / `7b` (стационар). Лимит: `daily_limit_usd: 0.50` в `config.yaml`. Расходы ReAct пишутся в `vault/memory/expenses/`.
## 🔗 Устойчивость моделей, план, отложено

См. `docs/PLAN.md`: этапы 0–5, устойчивость моделей (реестр `config/models.yaml`, мониторинг `scripts/check_deprecations.py`), «из статьи», «отложено».
