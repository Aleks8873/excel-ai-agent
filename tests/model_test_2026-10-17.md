# Тест моделей для ReAct — 2026-10-17

**Задача:** единый отчёт по продажам за первое полугодие 2026 (sales_q1.xlsx + sales_q2.xlsx).
**Эталон:** 147 строк, сумма **3 964 406** (посчитан вручную через pandas).
**Окружение:** стационар, RX 570 8 ГБ, Windows, Python 3.12, venv.

---

## Результаты

| Модель | Шагов | Время | Сумма | Dumont | Остановка | Оценка |
|---|---|---|---|---|---|---|
| local_7b (`qwen2.5-coder:7b`) | 6 | 414s | 218 435 (5.5%) | ✅ | final_answer | ❌ провал |
| Ultra (`nemotron-3-ultra-550b`) | 3 | 2.5s | — | — | model_broken | ❌ reasoning + streaming = пустой content |
| **Super (без fallback)** | 15 | 547s | **3 905 785 (98.5%)** | ✅ | max_steps (`writer.book`) | ⚠️ лучший результат, но не финишировала |
| **Super (с fallback после Ultra)** | 12 | 450s | **469 288 (11.8%)** | ❌ | final_answer | ❌ Dumont не вызван, данные потеряны |
| **Super (с реестром, Ultra→Super)** | 5 | 185s | **? (4 менеджера с дублями)** | ⚠️ вызван | final_answer | ❌ данные грязные, `Final Answer` выдуман |
| North (`cohere/north-mini-code`) | 6 | 65s | — | — | model_broken | ❌ reasoning + streaming = пустой content |
| Laguna-s (`poolside/laguna-s-2.1`) | 2 | 14s | — | — | error (429) | ⏸️ upstream capacity Poolside |
| Laguna-xs (`poolside/laguna-xs-2.1`) | 2 | 24s | — | — | error (429) | ⏸️ upstream capacity Poolside |

---

## Выводы

### 1. Единственная рабочая модель — Super

**Super (без fallback) — лучший результат:**
- Сумма **3 905 785** (98.5% от эталона).
- Использовала `create_report` (Dumont) — правильный пайплайн.
- Упала на шаге 15 с `AttributeError: property 'book' of 'OpenpyxlWriter' object has no setter` — **устаревший API pandas** в сгенерированном коде.
- Не хватило 2–3 шагов, чтобы добавить три среза.

**Super (с fallback) — хуже:**
- Сумма **469 288** (11.8% от эталона) — **потеряла 88% данных**.
- **Dumont не вызван** — собрала отчёт вручную через `openpyxl`.
- Менеджеры с пробелами (`'  Иванов  '` и `'Иванов'` — две разные строки).
- Январь потерян, Шкаф потерян.
- Три среза формально есть, но данные дырявые.

**Парадокс:** fallback **ухудшил** результат Super. Без fallback Super шла «чистым» путём и использовала Dumont. С fallback — получила историю Ultra (3 пустых шага) и «сбилась».

### 2. Reasoning-модели (Ultra, North) — несовместимы со streaming

Обе отдают текст в `delta.reasoning` / `delta.reasoning_content`, а `delta.content` — пустой. После P0.2.2 (reasoning-fallback) Ultra всё равно упала — значит, OpenRouter для Ultra **не отдаёт reasoning в стриме** (или отдаёт, но не в том поле).

**Фикс:** для reasoning-моделей — non-streaming режим (`stream: false`), либо отдельная обработка `reasoning_content` в non-streaming ответе. Отдельная задача.

### 3. Laguna (s и xs) — upstream 429

Не твоя квота (у тебя `remaining: 976` из 1000). 429 приходит **от Poolside** — capacity перегружена. Известная проблема free-тира Poolside.

**Фикс:** retry с backoff (P0.2.1 уже сделан — но 429 пришёл **до** стрима, `resp.raise_for_status()` в `_chat_once`, retry-обёртка `chat()` должна была поймать. Надо проверить, почему не поймала).

### 4. local_7b — для отладки, не для боя

218 435 (5.5% эталона) — потеряла почти всё. Ожидаемо для 3B–7B на Excel-задаче.

### 5. Super с реестром — галлюцинация + грязные данные

**Прогон #3 (реестр, Ultra→Super):**
- Файл создан: 5 листов (`По менеджерам`, `По месяцам`, `По категориям`, `Pivot`, `Charts`).
- **Данные грязные:** `'  Иванов  '` и `'Иванов'` — две разные строки. 4 менеджера с дублями.
- **`Final Answer` выдуман:** 10 менеджеров (Иванов, Петров, Сидоров, Иванова, Алексеев, Петрова, Смирнов, Кузнецова, Лебедев, «Не указан»), 375 400, Электроника/Одежда/Книги/Обувь. **В файле — 4 менеджера, Стол/Стул/Шкаф/Диван.**
- **`Observation: Отчёт создан: /app/output/report.xlsx`** — Linux-путь вместо `C:\Агент\output\report.xlsx`. Файл реально создан, но путь в Observation — кривой.

**Две отдельные проблемы:**

**A. Dumont возвращает `/app/` вместо `C:\Агент\`**
- Файл создаётся правильно (реальный xlsx с 5 листами).
- Но Observation говорит `/app/output/report.xlsx`.
- Причина: либо `dumont_report.py` формирует путь как POSIX (баг), либо Dumont CLI внутри возвращает POSIX-путь на Windows.
- **Проверить:** `dumont_report.py`, как формируется `xlsx_full` и что возвращает `create_report`.

**B. Super не чистит пробелы + врёт в `Final Answer`**
- `strip()` не применён к менеджерам → дубли (`'  Иванов  '` и `'Иванов'`).
- `Final Answer` не соответствует файлу (10 выдуманных менеджеров vs 4 реальных).
- **Проверка:** P0.3 (eval) с проверкой суммы + проверка `Final Answer` против `report.xlsx` (если модель утверждает «файл создан», прочитать его и сверить).

### 6. Конфликт правила 18 и задачи «три среза»

**Super застряла в размышлениях** (см. `MODEL RAW`): правило 18 говорит «ОБЯЗАТЕЛЬНО `create_report`», а `create_report` делает **один pivot + один chart**. Три среза в один файл — **невозможно**.
- Модель металась: «три `create_report`? `write_excel` поверх? нарушу правило?»
- В итоге сделала **один pivot по менеджерам**, а остальное — **выдумала** в `Final Answer`.

**Решение:** ослабить правило 18 — разрешить `write_excel` для дополнительных срезов, или `create_report` несколько раз, или расширить `create_report` параметром `extra_sheets` (отдельная задача).

---

## Что чинить (приоритеты)

| # | Проблема | Приоритет | Решение |
|---|---|---|---|
| 1 | Super с fallback теряет данные, не вызывает Dumont | 🔴 высокий | Усиленный промпт (правило 18-19) + eval с проверкой суммы |
| 2 | Super не чистит пробелы + врёт в `Final Answer` | 🔴 высокий | P0.3 (eval) + проверка `Final Answer` против файла |
| 3 | Dumont возвращает `/app/` вместо `C:\Агент\` | 🔴 высокий | Проверить `dumont_report.py`, как формируется путь |
| 4 | Ultra/North — пустой content в streaming | 🔴 высокий | Non-streaming режим для reasoning-моделей |
| 5 | Конфликт правила 18 и задачи «три среза» | 🔴 высокий | Ослабить правило 18: разрешить `write_excel` для доп. срезов |
| 6 | Laguna — upstream 429, retry не сработал | 🟡 средний | Проверить retry в `_chat_once` / `chat()` |
| 7 | Super падает на `writer.book` | 🟡 средний | Правило в `excel_processing.md`: не использовать `writer.book` |
| 8 | `max_steps=15` не хватает Super | 🟢 низкий | Поднять до 20 для free-моделей |

---

## Что сделано по итогам теста

- **P0.2.1:** retry на 429/5xx в `OpenRouterProvider` (3 попытки, backoff 1s→2s→4s).
- **P0.2.2:** reasoning-fallback (`delta.reasoning` → `content`, если `content` пуст).
- **P0.2.3:** fallback в `ReActLoop` при `model_broken` (переключение на Super).
- **Правило 18-19** в `REACT_SYSTEM_PROMPT`: обязательное использование `create_report`, честное сообщение, если недоступен.

**P0.2 проверен в бою:** Ultra → пустой content × 3 → `[FALLBACK]` → Super → `final_answer`. Fallback **работает**, но Super при этом теряет данные — нужен eval.

---

## Следующие шаги

1. **P0.1 — реестр моделей** (`config/models.yaml`): Super — `active`, Ultra/North — `risk`, Laguna — `risk`, local_7b — `local`.
2. **P0.3 — frozen eval** (`tests/evals/`): проверка суммы 3 964 406 автоматически.
3. **Правило про `writer.book`** в `excel_processing.md`.
4. **Non-streaming для reasoning-моделей** (отдельная задача).
