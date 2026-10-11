# 📋 Карта проекта: AI-агент с роутером

**Обновлено:** 2026-10-11
**Машина:** Стационар (Ryzen 5 3600 + 16 ГБ + RX 570 8 ГБ)
**Путь:** `C:\Агент\`
**Версия:** после Задачи 5 (ReAct + стриминг)
**Git:** коммиты `e691ed6` … `ed7b7da` (7 на ноуте, локальный не пушится)

---

## 🎯 Цель проекта

Автономный AI-агент для фриланса:
- работает **локально** (приватное) и в **облаке** (сложное);
- **роутер** выбирает модель;
- **память** в Obsidian vault;
- **зарабатывает деньги**, а не «игрушка».

**Пользователь:** аналитик, монетизация через фриланс (отчётность, дашборды, AI в бизнес).

---

## 🖥️ Железо

**Стационар (основной):**
- Ryzen 5 3600 + 16 ГБ DDR4
- Radeon RX 570 (8 ГБ VRAM)
- SSD C: — проект, HDD D: — архив
- Ollama: `qwen2.5-coder:7b-instruct`

**Ноут (выходные/резерв):**
- 8 ГБ RAM
- Ollama: `qwen2.5-coder:3b-instruct`

**Планируется:**
- Апгрейд VRAM до 16–24 ГБ (для 14B–32B)
- Тогда — `qwen3:14b` для ReAct

---

## 🏗️ Архитектура

**Провайдеры:**
- `OllamaProvider` — локально, **стриминг**, timeout=300, keep_alive=30m
- `OpenRouterProvider` — облако, модель `openrouter/free`

**Router (`agent/router.py`):**
- `_classify` — private/cloud/local по keywords из `config.yaml`
- `_prepare_payload` — обрезка: cloud = system + 1 user; local = system + 6 последних
- `_inject_memory` — **только для локала**, RAG-lite по `vault/memory/`
- `_calc_cost`, `_log_expense`, `_check_limit` — расходы

**Vault (`agent/vault.py`):**
- `save_session` — сохранение сессии с frontmatter
- `read_skills` — возвращает {name: {name, description, triggers, body}}
- `select_skills` — выбор активных навыков по triggers
- `search` — RAG-lite по `vault/memory/`

**Tools (`agent/tools/`):**
- `read_file(path)` — умный `_decode` (UTF-16, UTF-8 BOM, cp1251, latin-1)
- `list_dir(path)`
- `search_code(pattern, path, extensions)` — с IGNORE_DIRS (`.venv`, `.git`, `__pycache__`)
- `get_git_log(limit)`

**ReAct (`agent/react/`):**
- `parser.py` — `parse_react()` → `ReActStep` (thought/action/action_input/final_answer)
- `loop.py` — `ReActLoop` (provider, tools, max_steps=8, verbose, extra_context)
- Формат: `Thought/Action/Action Input/Final Answer`

**Приватность:**
- private_keywords → только локально
- cloud_keywords → облако
- RAG-lite **только для локала** — облако не видит память

---

## 📁 Структура проекта

```
C:\Агент\
├── .env                    # OPENROUTER_API_KEY, LOCAL_MODEL, OLLAMA_TIMEOUT, CLOUD_MODEL
├── .env.example
├── .gitignore
├── config.yaml             # routing, pricing, daily_limit_usd
├── main.py                 # CLI, /cost, /agent
├── requirements.txt
├── test_*.py
├── test_react_parser.py
├── test_react_loop.py
├── test_stream.py          # тест стриминга
├── test_macro.bas          # тестовый VBA-макрос
├── PROJECT_MAP.md          # ← этот файл
├── agent\
│   ├── router.py
│   ├── vault.py
│   ├── providers\
│   │   ├── base.py         # Message, LLMResponse, BaseProvider
│   │   ├── ollama.py       # СТРИМИНГ, on_token callback
│   │   └── openrouter.py
│   ├── tools\
│   │   ├── base.py         # BaseTool, ToolResult
│   │   ├── filesystem.py   # read_file, list_dir, search_code, get_git_log
│   │   └── __init__.py     # get_default_tools()
│   ├── react\
│   │   ├── parser.py       # parse_react
│   │   ├── loop.py         # ReActLoop
│   │   └── __init__.py
│   └── tools\              # (см. выше)
└── vault\
    ├── skills\
    │   ├── code_style.md           # triggers: [код, python, ...]
    │   ├── communication.md        # triggers: [привет, письмо, ...]
    │   └── vba_analysis.md         # triggers: [vba, макрос, macro, .bas, ошибки, ...]
    └── memory\
        ├── sessions\       # YYYY-MM-DD_HH-MM-SS.md
        ├── expenses\       # YYYY-MM-DD.md
        └── facts\          # пусто (потом)
```

---

## ✅ Что сделано

**База (Задачи 0–3):**
- Роутинг private/cloud/local
- Приватность — облако не видит память
- Счётчик расходов, лимит $0.50, `/cost`
- ObsidianVault: сохранение сессий (UTF-8, frontmatter)
- Навыки из `vault/skills/` → в SYSTEM_PROMPT
- RAG-lite поиск по `vault/memory/` (**только для локала**)
- Try/except в `main.py` — агент не падает

**Задача 4 — Инструменты (read-only):**
- `read_file` — умный `_decode`, читает UTF-16/UTF-8/cp1251
- `list_dir`, `search_code` (с IGNORE_DIRS), `get_git_log`

**Задача 5 — ReAct:**
- `parser.py` — парсер ReAct-формата
- `loop.py` — цикл think → act → observe → repeat
- Команда `/agent <задача>` в `main.py`
- **Фильтр навыков по triggers** — экономия токенов
- **Передача активных навыков** в ReAct через `extra_context`
- **Стриминг** в `ollama.py` — решает таймауты на длинных ответах

---

## ⚠️ Известные проблемы

1. **`openrouter/free` — рулетка.** Иногда `User Safety: safe` (content-safety) вместо ответа. Решение: заменить на `deepseek/deepseek-chat` перед реальной работой.

2. **7B на 8 ГБ VRAM — медленно.** ~4.5 токенов/сек. 170 сек на 760 токенов — норма. Апгрейд VRAM → быстрее.

3. **7B галлюцинирует VBA-синтаксис.** `Try...Catch` — не VBA. Навык `vba_analysis` помогает, но не идеально. Для продакшена — облако с хорошей моделью.

4. **PowerShell 5.1 показывает UTF-8 как кракозябры.** Файлы правильные. Читать через `python -c "print(open(..., encoding='utf-8').read())"` или PowerShell 7.

5. **`ollama` команда не в PATH.** На стационаре PATH не сохранился. Использовать полный путь: `& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"`. Или добавить в PATH через `sysdm.cpl`.

6. **Git не установлен на стационаре.** Локальный `.git` есть (7 коммитов с ноута). Установить Git для commit-ов.

7. **GitHub через Яндекс не пушится** — Яндекс лежит. Локально Git работает.

---

## 💰 Экономика

**Расценки (USD за 1M токенов):**
| Модель | Вход | Выход |
|---|---|---|
| DeepSeek V4 Flash | $0.14 | $0.28 |
| GPT-5.6 Luna | $0.20 | $1.20 |
| Grok 4.5 | $2.00 | $6.00 |
| Claude Opus 5 | $5.00 | $25.00 |

**Локаль — $0.**
**`openrouter/free` — $0** (лимиты 50/день без депозита).

**Текущий лимит:** `daily_limit_usd: 0.50` в `config.yaml`.

---

## ⏳ Что в планах

### Задача 5.5 — write_file
- Инструмент `write_file(path, content)` **с подтверждением** (`/agent --apply`)
- Ограничение: **только** в `vault/` или указанную папку
- Зачем: агент сам сохраняет исправленный код

### Задача 6 — веб-интерфейс
- Chatnificent (быстрый старт) или FastAPI + HTML
- Показать **ReAct-лог** и финальный ответ

### Позже
- `profile.md` в `vault/memory/facts/` — профиль пользователя
- Скиллы для фриланса: `freelance_pricing`, `client_communication`, `project_process`
- Semantic search (Natasha, FAISS) — когда RAG-lite перестанет хватать
- Апгрейд VRAM → `qwen3:14b` для ReAct

---

## 📋 Команды для снимка сервера

**Скопируй вывод этих команд в новый чат:**

```powershell
cd C:\Агент
.venv\Scripts\activate

# 1. Git-состояние
git log --oneline -10
git status

# 2. Структура
Get-ChildItem -Recurse -File -Exclude *.pyc | Where-Object { $_.FullName -notmatch '\.venv|__pycache__|\.git\\|snapshot' } | Select-Object FullName

# 3. Ключевые файлы
Get-Content config.yaml
Get-Content agent\router.py
Get-Content agent\vault.py
Get-Content agent\react\loop.py
Get-Content main.py

# 4. Vault
Get-ChildItem vault\memory\sessions\
Get-ChildItem vault\skills\

# 5. Ollama
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" list
curl.exe http://127.0.0.1:11434/api/tags

# 6. .env (без ключа!)
Get-Content .env | ForEach-Object { if ($_ -match '=') { ($_ -split '=')[0] + '=***' } }

# 7. Python
python --version
pip list
```

---

## 🔑 Что важно помнить в новом чате

1. Работаем по-русски, без прикрас.
2. Пользователь — аналитик, цель — фриланс.
3. **Стационар — основной** (7B), ноут — выходные (3B).
4. **PROJECT_MAP.md** — актуальная карта. Обновлять при изменениях.
5. **Vault** — UTF-8, frontmatter, Obsidian.
6. Приватность — критична, облако **не видит** память.
7. Стиль: правки по одному файлу, проверка после каждого, коммит после фичи.
8. Не гадать — просить вывод команд.
9. **Команда `/agent <задача>`** — запускает ReAct.
10. **Стриминг** в `ollama.py` — не менять на `stream: False` без причины.

---

## 🚀 Быстрый старт в новом чате

**Скинь в первый пост:**

1. **Эту карту** (весь текст).
2. **Вывод команд** (снимок сервера).
3. **Текущую задачу** — что делаем.

Я подхвачу с любого места.

---

## 📌 Принципы работы

- Перед экспериментом — **бэкап** (копия `C:\Агент\` без `.venv`).
- После фичи — **коммит** (когда Git будет).
- Скидывай **вывод** — не гадаю.
- Если сломалось — **восстановление** из бэкапа.
- Файлы — **UTF-8 без BOM**.
- Читать UTF-8 в PowerShell 5.1 — `python -c "print(open(..., encoding='utf-8').read())"`.