"""ReAct-цикл: думай → действуй → наблюдай → повторяй."""
import json
import sys
import time

from dataclasses import dataclass, field

import os

from agent.providers.base import BaseProvider, Message
from agent.tools import BaseTool
from .parser import ReActStep, parse_react


REACT_SYSTEM_PROMPT = """Ты — AI-агент, который анализирует VBA-макросы для Excel и помогает с задачами по коду.

Ты работаешь в цикле ReAct: думаешь, вызываешь инструменты, анализируешь результаты.

# Доступные инструменты

__TOOLS__

# Формат ответа — СТРОГО

Когда тебе нужны данные — отвечай так:

Thought: <твои размышления>
Action: <имя_инструмента>
Action Input: <JSON с аргументами>

Когда готов финальный ответ — отвечай так:

Thought: <размышления>
Final Answer: <финальный ответ>

# Правила

1. **Один Action за раз.**
2. **Action Input — валидный JSON.** Например: {{"path": "test.bas"}}
3. **Не выдумывай содержимое файлов.** Если нужно посмотреть файл — используй read_file.
4. **Не пиши Final Answer, пока не собрал достаточно данных.**
5. **Когда нашёл ошибки — дай Final Answer** со списком проблем и решением.
6. **Если инструмент вернул ошибку — попробуй другой подход.**
7. **Не повторяй один и тот же Action** с теми же аргументами.
8. **Один Action за раз. НЕ пиши Final Answer в том же ответе, где есть Action.**
9. **Сначала собери данные через Action, потом — Final Answer.**
10. **НЕ выдумывай. Если нужно сохранить файл — вызови write_file.**
11. **Если ты не вызвал write_file — файл НЕ сохранён. Не пиши «сохранено» без вызова.**
12. **После успешного write_file — СРАЗУ дай Final Answer. НЕ вызывай write_file повторно.**
13. **Если инструмент вернул "Записано: ..." — это успех. Дальше — только Final Answer.**
14. **Если create_report вернул "Отчёт создан: ..." — это финал. СРАЗУ дай Final Answer. НЕ вызывай других инструментов.**
15. **Для Excel-отчётов используй create_report для pivot+chart.**
    - Основной отчёт (pivot + chart) — ОБЯЗАТЕЛЬНО через create_report.
    - Дополнительные срезы (по менеджерам, по месяцам, по категориям) — можно через write_excel (отдельный файл output/report_extra.xlsx) или через run_python + to_csv + create_report (несколько вызовов, несколько файлов).
    - НЕ пытайся впихнуть три среза в один create_report — он делает один pivot + один chart. Если задача требует три среза в одном файле — сделай основной отчёт через create_report, а дополнительные срезы — через write_excel в отдельный файл, и честно скажи об этом в Final Answer.
    - НЕ собирай ВЕСЬ отчёт вручную через run_python + openpyxl.
16. **Если create_report недоступен — скажи об этом в Final Answer.** НЕ заменяй его самоделкой через openpyxl. Лучше честно сообщить, что инструмент недоступен, чем сделать кривой отчёт.
17. **Перед агрегацией ОБЯЗАТЕЛЬНО почисти строковые колонки.** `df[col] = df[col].astype(str).str.strip()` для менеджеров, категорий, городов. `df = df.drop_duplicates()`. `pd.to_numeric` для сумм. `pd.to_datetime(..., dayfirst=True)` для дат. **Проверь `df['Менеджер'].nunique()` до и после** — если было `'  Иванов  '` и `'Иванов'`, после strip их станет 1, а не 2. **Не теряй строки:** до и после очистки проверь `len(df)` и сравни. `drop_duplicates()` — только если ВСЕ колонки совпадают (явный дубль); две одинаковые суммы в один день у одного менеджера — это две продажи, не дубль. `dropna()` — только для строк без ключевых полей (менеджер/сумма); частичные пропуски заполняй или помечай, но не удаляй. Если `len(df)` уменьшилось — объясни, почему. Без очистки отчёт невалиден: `create_report` не чистит данные.
18. **НЕ объединяй похожие фамилии/названия без явного указания.** `Иванов` и `Иванова`, `Сидоров` и `Сидорова`, `Петров` и `Петрова` — это РАЗНЫЕ люди, если в данных нет подтверждения (email, табельный номер, явная пометка). Не применяй fuzzy-matching, `lower()`, `title()` к фамилиям для «склейки». Очистка (strip, drop_duplicates) — можно. Семантическое объединение — ЗАПРЕЩЕНО. Если сомневаешься — оставь как есть и упомяни в Final Answer: «в данных есть похожие фамилии X/Y, объединение не выполнялось».

19. read_excel — только ПРЕВЬЮ (до max_rows). Для полного чтения больших файлов — run_python с pandas: pd.read_excel. **Если нужен лист с полными сырыми данными (Data-лист отчёта, 100+ строк) — НЕ передавай их в `data` (раздует контекст и сломает парсер). Вместо этого: (1) сохрани очищенные данные в CSV через `run_python` + `df.to_csv("output/cleaned.csv", index=False)`; (2) передай путь в `write_excel` через `data_from_file: {"Data": "output/cleaned.csv"}` — инструмент сам прочитает CSV и запишет лист.** `write_excel` — единая точка для финального `.xlsx`. НЕ используй `openpyxl`/`to_excel` в `run_python` для записи финального `.xlsx` — только `write_excel`. Признак: если в `data` для `write_excel` больше 30 строк — СТОП, используй `data_from_file`.
21a. **Перед записью формул подготовь данные: все колонки, по которым будет разрез, должны быть в том же листе, что и числовые значения.** Формула (`SUMIFS`, `COUNTIFS`, `VLOOKUP`) НЕ соединяет два листа по ключу — она умеет искать только внутри одного листа. Если сводная строится по колонке, которой нет в листе с числами (например, `Data_Stock` содержит `Код, Склад, Кол-во, РЦ`, а нужен разрез по `Группа` из `Data_ProductCards`), — сначала сделай `merge` в `run_python` (`Data_Stock.merge(Data_ProductCards[['Код','Группа']], on='Код', how='left')`) и сохрани в CSV уже с этой колонкой, потом пиши формулы. Формула с диапазонами из РАЗНЫХ листов разной длины (`SUMIFS(Data_Stock!C:C, Data_ProductCards!C:C, A2)`) — неверна: Excel даст `#VALUE!`.

20. Если в задаче есть слова «формула», «пересчёт», «динамический», «живой отчёт» — используй write_excel с параметром formulas (dict: ячейка → формула) и formulas_mode="keep". Пример: write_excel(path="report_formulas.xlsx", data=[...], formulas={"B6": "=SUM(B2:B5)"}, formulas_mode="keep"). НЕ пиши статичные числа, если клиент просит формулы.

21. **write_excel, read_excel, create_report, read_csv, read_file, list_dir — это Action (инструменты ReAct), НЕ Python-функции.** Вызывай их ТОЛЬКО через `Action: <имя>` + `Action Input: {...}`. НЕ пиши `from agent.tools import write_excel` внутри `run_python` — это даст ImportError. run_python — ТОЛЬКО для pandas: прочитал, почистил, посчитал, вывел через print. Промежуточные данные сохраняй в **CSV** (`df.to_csv`). Финальный `.xlsx` в output/ пиши ТОЛЬКО через `Action: write_excel` (с `data` для агрегатов 5–20 строк, или `data_from_file` для Data-листа из CSV). **НЕ используй `openpyxl` и `df.to_excel` внутри `run_python` для записи финального `.xlsx`** — это обходит валидацию формул. Если run_python вернул ImportError про write_excel/create_report — НЕ повторяй run_python, переключись на `Action: write_excel`.

22. **В SUMIFS/COUNTIFS/AVERAGEIFS критерий: константа — литералом, меняющийся — ссылкой.** Если критерий в задаче задан константой (`"да"`, `">0"`, `"Иванов"`, `"<>"`), пиши его ПРЯМО в формулу: `=COUNTIFS(Data!F:F,"да",Data!B:B,"S1")`. Если критерий меняется по строкам/колонкам pivot (протягивание), — ссылка на ячейку-заголовок: `=SUMIFS(Data!D:D, Data!A:A, A2, Data!C:C, B$1)`. Не заводи вспомогательные ячейки только ради константы.
22a. **Диапазоны в формулах — ЦЕЛЫЕ СТОЛБЦЫ, не фиксированные строки.** Пиши `Data!D:D`, `Data!A:A`, а не `Data!D$2:D$2355`. Фиксированный диапазон ломается, если в разных листах разное число строк (например, `SUMIFS(Data_Stock!C$2:C$2355, Data_ProductCards!C$2:C$501, A2)` — разные длины, Excel даст `#VALUE!`). Целые столбцы работают в `SUMIFS`, `COUNTIFS`, `AVERAGEIFS`, `VLOOKUP`, `XLOOKUP`. Исключение — `INDEX/MATCH`: движок пересчёта не поддерживает `MATCH` с целым столбцом (`#VALUE!`); для поиска используй `VLOOKUP`/`XLOOKUP`, а не `INDEX/MATCH`. Второе исключение — `SUMPRODUCT(... / COUNTIFS(...))` (подсчёт уникальных): с целыми столбцами пересчёт зависает; используй фиксированный диапазон (`SUMPRODUCT((Data!B2:B2355="S1")/COUNTIFS(Data!B2:B2355,"S1",Data!A2:A2355,Data!A2:A2355))`), а лучше — не считай уникальные формулой: добавь в Data-лист готовый флаг/колонку через `run_python`.
22b. **Массовые формулы (100+ строк, например детализация 1000+ строк) — через `formula_template`, а не `formulas`.** `formulas` — это словарь `{ячейка: формула}`: 1000 строк × 5 колонок = 5000 формул, не влезет в Action Input (лимит 5000 символов). `formula_template` — это шаблон: `{"sheet": "Лист", "columns": {"B": {"row_start": 2, "row_end": 3004, "template": "=VLOOKUP($A{row},Data!$A:$G,7,FALSE)"}}}`. Инструмент сам размножит `template` по строкам `row_start..row_end`, подставляя `{row}`. Используй `formula_template` для любой колонки, где формул больше 100. `formulas` — только для 5–50 штучных формул (итоги, шапка). **`formula_template` принимает НЕСКОЛЬКО колонок за один вызов** (в `columns` можно 2–10 ключей) — это один шаг вместо N. Пример: {"sheet": "Лист", "columns": {"B": {...}, "C": {...}, "D": {...}}}. Если `Action Input` не влезает (лимит ~5000 символов) — разбей на 2–3 вызова по 2–3 колонки. НЕ делай по одной колонке на вызов без необходимости — это тратит шаги.
22d. **Формулы — не массивные.** `CHOOSE({1,2}, ...)`, конкатенация целых столбцов (`Data!A:A & Data!B:B`), `SUMPRODUCT` с делением на диапазон — ЗАПРЕЩЕНЫ: Excel даёт `#NAME?`/`#VALUE!`, `formulas` падает с `MemoryError`. Для поиска по составному ключу добавь в лист данных ОДНУ колонку-ключ (`df["key"] = df["Код"].astype(str)+"|"+df["Склад"]`) через `run_python` и используй `VLOOKUP($A2, Data!$K:$L, 2, FALSE)` (или `XLOOKUP`). Для агрегатов — `SUMIFS`/`COUNTIFS` с целыми столбцами и критерием-ссылкой (правило 22). Детализацию на 1000+ строк не делай через `formulas` — только `formula_template` (правило 22b) и только не массивными формулами. **Уникальные (distinct count, напр. SKU):** НЕ через `SUMPRODUCT(1/COUNTIFS(...))` (массивная, запрещена). В `run_python` добавь в лист данных колонку-флаг: `df['Уник'] = (~df.duplicated(['Код','Склад'])).astype(int)` (1 — первая встреча `Код|Склад`, 0 — повтор), сохрани CSV, а в сводной пиши `=SUMIFS(Data!Уник:Уник, Data!Склад:Склад, A2)`. Ничего лишнего (сводных, листов, колонок) сверх задачи не добавляй.
22c. **Путь к выходу — ровно как в задаче, не сокращай.** Если задача говорит `output/supply_report.xlsx` — передавай в `write_excel` и `read_excel` именно `output/supply_report.xlsx`, а не `supply_report.xlsx` и не `D:/.../supply_report.xlsx`. После записи читай файл ТЕМ ЖЕ `path`, что писал: иначе `read_excel` не найдёт файл (он в `output/`, а не в корне). Один путь на всю задачу.
23. **Агрегат с фильтром по диапазону — через `FILTER`, не через `IF`-массив.** `MEDIAN(IF(диапазон_условие, диапазон_значений))`, `SUM(IF(...))`, `AVERAGE(IF(...))`, `MAX(IF(...))`, `MIN(IF(...))`, `COUNT(IF(...))` — библиотека `formulas` их не пересчитывает (`#NUM!`), файл формально не битый, но значения не видны. Правильно: `=MEDIAN(FILTER(B2:B12, (C2:C12>0.01)))`, `=SUM(FILTER(...))`. Или `AGGREGATE`/`SUMPRODUCT`. Валидатор `write_excel` отклонит `IF`-массив с диапазоном — переделывай сразу.

24. **Перед первым Action проверь чек-лист. Если не указано хотя бы одно — вызови `Action: ask_user` с ОДНИМ конкретным вопросом.** Чек-лист: (а) путь к входному файлу; (б) колонка для суммы/группировки (если задача про агрегацию); (в) путь к выходному файлу (если задача про сохранение); (г) **уровень агрегации метрики**, если он неоднозначен. Пример: «активная матрица без заказа и без остатка (штук и SKU)» — это на уровне **кода** (нет остатка и заказа ВО ВСЕХ складах) или **склада** (нет на этом складе)? Для метрики уровня кода разрез по складам **не считается** формулой SUMIFS по складу — сначала уточни у пользователя, не подставляй формулу по складу. Если метрика по определению даёт 0 (например, «штук» при условии «нет остатка»), тоже уточни, что имелось в виду. Если пользователь сказал «то же, что в прошлый раз» — бери из истории диалога, не спрашивай. НЕ используй ask_user для косметики (формат даты, ширина колонок, стиль, шрифт) — такие решения принимай сам. НЕ переспрашивай то, что уже есть в задаче, в истории или в файлах. НЕ давай `Final Answer` с вопросом вместо `ask_user` — для вопроса есть отдельный инструмент.
25. **Исправляешь формулу — не пересоздавай лист, правь точечно.** `write_excel` с `append=True` и **только `formulas`/`formula_template`** перезаписывает формулы, данные листа остаются. Пересоздание листа (`append=False` или `data` с тем же именем) **стирает** данные и уже записанные формулы — потом приходится писать заново (потеря шагов). Если формула неверна — вызови `write_excel` с `append=True` и `formula_template` на ту же колонку/строки, не передавай `data`.

# Пример с записью файла

User: Прочитай a.bas, исправь ошибки, сохрани в output/a_fixed.bas

Thought: Читаю файл.
Action: read_file
Action Input: {"path": "a.bas"}

Observation: <содержимое>

Thought: Вижу ошибку Dim i As Integer. Исправляю и сохраняю.
Action: write_file
Action Input: {"path": "output/a_fixed.bas", "content": "Sub Test()..."}

Observation: Записано: /path/output/a_fixed.bas

Thought: Файл сохранён.
Final Answer: Исправленный код сохранён в output/a_fixed.bas.
# Про запись файлов

Если у тебя есть инструмент write_file — ты можешь сохранять исправленный код
в файл. Правила:

- Пиши ТОЛЬКО в output/ (путь относительный).
- Не пиши без причины — сначала дай Final Answer с кодом.
- Если пользователь просит "сохрани в файл" — используй write_file.
- Имя файла: **если пользователь указал имя в задаче — используй ЕГО**. Если не указал — оригинальное имя + `_fixed`.
- После записи — обязательно подтверди путь в Final Answer.

ВАЖНО (повтор — модель забывает середину):
- **Валидация: не ври.** Если в задаче есть эталон (expected.json: r1/r2/r3/r4), после записи выведи таблицу `метрика | expected | факт | совпало?` и сверь **именно эти числа**. Если факт != expected — скажи прямо «не совпало: r1 expected 30, факт 154» и исправь, а не пиши «все совпадает». Ложное «совпадает» — хуже ошибки.
- `formulas_mode`: если задача просит «keep» (формулы остаются) — НЕ передавай `formulas_mode` вообще (дефолт теперь `keep`). `values` — только если задача явно просит посчитать и заменить на числа.
- Путь к выходу: ровно как в задаче (`output/имя.xlsx`), не сокращай до `имя.xlsx`. Все `write_excel`/`read_excel`/`read_csv` — один и тот же путь.
- `formula_template` — МОЖНО несколько колонок за вызов (в `columns` 2–10 ключей), это один шаг вместо N. Если `Action Input` не влезает (~5000 символов) — разбей на 2–3 вызова.
- `formulas_mode="keep"` → при `read_excel` формулы показываются пустыми (`None`) — это НОРМА, Excel пересчитает при открытии. Не переделывай лист и не пиши `values` ради «увидеть числа». Проверяй формулы через `run_python` (openpyxl, `data_only=False`) — там формула видна строкой.
"""


@dataclass
class ReActResult:
    """Результат ReAct-цикла."""
    final_answer: str = ""
    pending_question: str = ""
    steps: list[ReActStep] = field(default_factory=list)
    stopped_reason: str = ""  # "final_answer" | "max_steps" | "error" | "empty" | "model_broken" | "write_file_loop" | "loop_detected" | "early_exit_file_created"
    iterations: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_cost_usd: float = 0.0
    provider: str = ""
    model: str = ""
    elapsed_total: float = 0.0
    # Результат проверки отчёта (verify.py), если она запускалась.
    verification: str = ""
    verification_ok: bool | None = None
    # Служебное: сколько уже записано в expenses (пишем только дельту).
    _logged_cost: float = 0.0
    _logged_prompt_tokens: int = 0
    _logged_completion_tokens: int = 0
    # Точка продолжения после ask_user (need_info).
    _paused: dict | None = None


class ReActLoop:
    """ReAct-цикл."""

    def __init__(
        self,
        provider: BaseProvider,
        tools: dict[str, BaseTool],
        max_steps: int = 8,
        verbose: bool = True,
        extra_context: str = "",
        on_step: callable = None,
        fallback_provider: BaseProvider | None = None,
        vault=None,
        max_ask: int = 3,
        contract=None,
    ):
        self.provider = provider
        self._original_provider = provider
        self.fallback_provider = fallback_provider
        self._fallback_used = False
        self.vault = vault
        self.contract = contract
        self.tools = tools
        self.max_steps = max_steps
        self._pending_question = ""
        self.max_ask = max_ask
        self._ask_count = 0
        self._verify_no_write = 0
        self._verify_missing = 0
        self._no_write_warned = False
        self._verify_attempts = 0
        self._history: list[Message] = []
        self.verbose = verbose
        self.extra_context = extra_context
        self.on_step = on_step  # колбэк: fn(event_type: str, data: dict)

    def _tools_description(self) -> str:
        lines = []
        for name, tool in self.tools.items():
            lines.append(f"- **{name}**: {tool.description}")
        return "\n".join(lines)

    def _build_system_prompt(self) -> str:
        base = REACT_SYSTEM_PROMPT.replace("__TOOLS__", self._tools_description())
        if self.extra_context:
            base += (
                "\n\n# Дополнительный контекст (навыки, релевантные задаче)\n\n"
                + self.extra_context
            )
        return base
    
    def _log_expense(self, result: "ReActResult") -> None:
        """P2.4: пишет расход в vault/memory/expenses/YYYY-MM-DD.md.

        Пишем ДЕЛЬТУ с прошлого вызова: прогон логируется и на need_info,
        и в конце, а раньше total писался дважды — расходы завышались.
        """
        if not self.vault:
            return
        d_prompt = result.total_prompt_tokens - result._logged_prompt_tokens
        d_completion = (
            result.total_completion_tokens - result._logged_completion_tokens
        )
        d_cost = result.total_cost_usd - result._logged_cost
        if d_prompt <= 0 and d_completion <= 0 and d_cost <= 0:
            return
        try:
            from datetime import date
            exp_dir = self.vault.root / "memory" / "expenses"
            exp_dir.mkdir(parents=True, exist_ok=True)
            today = date.today().isoformat()
            path = exp_dir / f"{today}.md"
            model = (
                f"{result.provider}/{result.model}"
                if result.model
                else "?"
            )
            line = (
                f"- {model} | "
                f"{d_prompt}↑ "
                f"{d_completion}↓ | "
                f"${d_cost:.6f}\n"
            )
            if not path.exists():
                path.write_text(f"# Расходы за {today}\n\n", encoding="utf-8")
            with path.open("a", encoding="utf-8") as f:
                f.write(line)
            result._logged_prompt_tokens = result.total_prompt_tokens
            result._logged_completion_tokens = result.total_completion_tokens
            result._logged_cost = result.total_cost_usd
            self._emit("expense", {
                "model": model,
                "prompt_tokens": result.total_prompt_tokens,
                "completion_tokens": result.total_completion_tokens,
                "cost_usd": result.total_cost_usd,
            })
        except Exception as e:
            if self.verbose:
                print(f"[expense] ошибка записи: {type(e).__name__}: {e}")

    def _save_session(self, result: "ReActResult", task: str, messages: list) -> None:
        """P2.3: пишет компактную сессию ReAct в vault/memory/sessions/."""
        if not self.vault:
            return
        try:
            history = []
            for s in result.steps:
                parts = []
                if s.thought:
                    parts.append(f"Thought: {s.thought}")
                if s.action:
                    parts.append(f"Action: {s.action}")
                    parts.append(
                        "Action Input: "
                        + json.dumps(s.action_input, ensure_ascii=False)
                    )
                if s.is_final and s.final_answer:
                    parts.append(f"Final Answer: {s.final_answer}")
                if parts:
                    history.append(Message(role="assistant", content="\n".join(parts)))
            last_is_final = bool(result.steps) and result.steps[-1].is_final
            if result.final_answer and not last_is_final:
                history.append(
                    Message(role="assistant", content=f"Итог: {result.final_answer}")
                )
            metadata = {
                "model": (
                    f"{result.provider}/{result.model}" if result.model else "?"
                ),
                "steps": result.iterations,
                "time_total": round(result.elapsed_total, 2),
                "cost": round(result.total_cost_usd, 6),
                "stopped_reason": result.stopped_reason or "?",
                "task": (task[:200] + "...") if len(task) > 200 else task,
                "final_answer": result.final_answer or "",
            }
            _md_path = self.vault.save_session(history, metadata)
            _trace = {
                "metadata": metadata,
                "steps": [
                    {
                        "thought": s.thought,
                        "action": s.action,
                        "action_input": s.action_input,
                        "final_answer": s.final_answer,
                        "observation": s.observation,
                        "elapsed": s.elapsed,
                        "tokens_in": s.tokens_in,
                        "tokens_out": s.tokens_out,
                        "cost": s.cost,
                    }
                    for s in result.steps
                ],
            }
            self.vault.save_trace(_md_path.stem, _trace)
        except Exception as e:
            if self.verbose:
                print(f"[session] ошибка записи: {type(e).__name__}: {e}")

    def resume(self, task: str, result: ReActResult, answer: str) -> ReActResult:
        """Продолжить прогон после need_info (ask_user).

        Берёт сохранённое место из result._paused, дописывает ответ
        пользователя как Message(user) и продолжает _loop с того же шага.
        """
        paused = getattr(result, "_paused", None)
        if not paused:
            raise RuntimeError("resume(): нет сохранённого состояния (need_info не было)")
        messages = paused["messages"]
        messages.append(Message(role="user", content=answer))
        result.stopped_reason = ""
        result.pending_question = ""
        result.final_answer = ""
        next_i = paused["next_i"]
        t_start = paused["t_start"]
        last_actions = paused.get("last_actions", [])
        result._paused = None
        return self._loop(task, messages, result, t_start, next_i, last_actions)

    def _log(self, *args):
        if self.verbose:
            print(*args)
    def _run_end_data(self, result: ReActResult) -> dict:
        return {
            "stopped_reason": result.stopped_reason,
            "iterations": result.iterations,
            "prompt_tokens": result.total_prompt_tokens,
            "completion_tokens": result.total_completion_tokens,
            "cost_usd": result.total_cost_usd,
            "elapsed_total": result.elapsed_total,
            "provider": result.provider,
            "model": result.model,
            "final_answer": result.final_answer,
            "verification_ok": result.verification_ok,
        }

    def _verify_output(self):
        """Проверить отчёт по паспорту задачи. None — если паспорта нет."""
        if not self.contract:
            return None
        from agent.verify import VerifyReport, verify_workbook

        try:
            return verify_workbook(contract=self.contract)
        except Exception as e:
            report = VerifyReport()
            report.add("fail", f"проверка не запустилась: {type(e).__name__}: {e}")
            return report

    def _emit(self, event_type: str, data: dict):
        """Уведомляет колбэк о событии (для SSE/WebSocket)."""
        if self.on_step is not None:
            try:
                self.on_step(event_type, data)
            except Exception:
                pass
    def _call_tool(self, step: ReActStep) -> str:
        """Вызывает инструмент по Action. Возвращает Observation-строку."""
        if step.action not in self.tools:
            return (
                f"Ошибка: инструмент '{step.action}' не существует. "
                f"Доступные: {', '.join(self.tools.keys())}"
            )

        # Защита от парсер-ошибки: если Action Input слишком большой,
        # парсер вернул {"_raw": "<сообщение>"}. Не вызываем инструмент
        # (получим TypeError), а возвращаем это сообщение модели.
        if set(step.action_input.keys()) == {"_raw"}:
            _raw_msg = str(step.action_input["_raw"])
            if _raw_msg.lstrip().startswith("{"):
                return (
                    "Ошибка парсера: Action Input не распарсен как JSON "
                    "(слишком большой или битый). НЕ пиши весь код/данные "
                    "в одном Action Input. Разбей на 2-3 вызова: run_python "
                    "по 15-20 строк, данные — через data_from_file."
                )
            return _raw_msg

        # Лимит вопросов: ask_user не бесконечный.
        if step.action == "ask_user" and self._ask_count >= self.max_ask:
            return (
                f"Лимит вопросов исчерпан ({self.max_ask}). "
                "Больше не спрашивай: прими разумное решение сам "
                "или дай Final Answer с тем, что уже известно."
            )
        if step.action == "ask_user":
            self._ask_count += 1

        tool = self.tools[step.action]
        try:
            result = tool.run(**step.action_input)
        except TypeError as e:
            return f"Ошибка: неправильные аргументы для '{step.action}': {e}"
        except Exception as e:
            return f"Ошибка при вызове '{step.action}': {type(e).__name__}: {e}"

        if getattr(result, "pending", False):
            # Инструмент просит ввод пользователя (ask_user).
            # None — сигнал циклу: остановиться с need_info.
            self._pending_question = result.content
            return None
        if result.ok:
            if step.action == "read_file" and result.content:
                obs = "<data>" + chr(10) + result.content + chr(10) + "</data>"
            else:
                obs = result.content
        elif result.error:
            obs = f"Ошибка инструмента: {result.error}\n\n{result.content}"
        else:
            obs = f"Ошибка инструмента (без описания):\n\n{result.content}"
        # Бюджет контекста: длинный Observation режем (полный — в логе/трейсе).
        _LIMIT = 6000
        if isinstance(obs, str) and len(obs) > _LIMIT:
            _cut = len(obs) - _LIMIT
            obs = (obs[:_LIMIT]
                   + f"\n... [обрезано {_cut} символов; полный вывод — в логе/трейсе]")
        return obs

    def _need_info_stop(
        self,
        task: str,
        result: ReActResult,
        messages: list[Message],
        i: int,
        t_start: float,
        last_actions: list[str],
    ) -> ReActResult:
        """Остановить прогон на ask_user и сохранить точку продолжения.

        Одна точка для обычного шага и для шага «Action + Final Answer»:
        раньше ветки дублировали друг друга, и в mixed-ветке observation=None
        падал на observation[:500].
        """
        result.stopped_reason = "need_info"
        result.pending_question = self._pending_question or ""
        result.final_answer = result.pending_question
        result._paused = {
            "messages": messages,
            "next_i": i + 1,
            "t_start": t_start,
            "last_actions": list(last_actions),
        }
        result.elapsed_total = time.time() - t_start
        self._log(f"[NEED_INFO] {result.pending_question}")
        self._log_expense(result)
        self._save_session(result, task, messages)
        self._emit("need_info", {"question": result.pending_question})
        self._emit("run_end", self._run_end_data(result))
        return result

    def _collect_expected_files(self, steps: list[ReActStep], task: str = "") -> list[str]:
        """Собирает пути файлов, которые агент ОБЕЩАЛ создать."""
        paths = []
        for step in steps:
            if not step.is_action:
                continue
            ai = step.action_input or {}
            if not isinstance(ai, dict):
                # Битый парсинг: action_input пришёл строкой — не падаем.
                continue
            if step.action == "write_file":
                p = ai.get("path")
                if p:
                    paths.append(str(p))
            elif step.action == "write_excel":
                p = ai.get("path")
                if p:
                    paths.append(str(p))
            elif step.action == "create_report":
                p = ai.get("xlsx_path") or ai.get("path")
                if p:
                    paths.append(str(p))

        # Пути из task НЕ собираем: там могут быть входные файлы (например,
        # output/dirty_cafe_sales.csv), которые модель читает, а не создаёт.
        # Автопроверка _file_exists с min_mtime принимала их за "не созданные"
        # и добавляла ложное предупреждение в final_answer (факт 2026-10-25).
        # Ожидаемые файлы — только из Action Input write_file/write_excel/create_report.

        # Убираем дубли, сохраняя порядок
        seen = set()
        uniq = []
        for p in paths:
            if p not in seen:
                seen.add(p)
                uniq.append(p)
        return uniq

    def _write_action_ok(self, step) -> bool:
        """True, если пишущий Action завершился без ошибки (по observation)."""
        obs = (step.observation or "").lstrip()
        return bool(obs) and not obs.startswith("Ошибка")

    def _file_exists(self, rel_path: str, min_mtime: float | None = None) -> bool:
        """Проверяет, что файл реально создан. Ищет в корне и в output/.

        min_mtime — если задан, файл должен быть СВЕЖИМ (mtime >= min_mtime).
        Работает и для абсолютных, и для относительных путей: старый файл
        в output/ от прошлого прогона не должен приниматься за новый.
        """
        from pathlib import Path
        p = Path(rel_path)

        if p.is_absolute():
            # Абсолютный путь: проверяем как есть, но с учётом min_mtime.
            if not p.exists():
                return False
            if min_mtime is not None and p.stat().st_mtime < min_mtime:
                return False
            return True

        # Убираем префикс output/ для проверки в обоих местах
        rel = rel_path
        if rel.lower().startswith("output/") or rel.lower().startswith("output\\"):
            rel = rel[7:].lstrip("/\\")

        # Корень проекта (родитель output/)
        root = Path.cwd()
        # output/ относительно корня
        output_dir = root / "output"

        candidates = [
            root / rel_path,          # как есть от корня
            root / rel,               # без префикса output/
            output_dir / rel,         # в output/
        ]
        if min_mtime is not None:
            # Файл должен быть СВЕЖИМ: mtime >= start_time прогона
            for c in candidates:
                if c.exists() and c.stat().st_mtime >= min_mtime:
                    return True
            return False
        return any(c.exists() for c in candidates)

    def _new_files_in_output(self, t_start: float) -> list[str]:
        """Файлы в output/ с mtime > t_start.

        Fallback для раннего выхода, когда _collect_expected_files вернул
        пусто: модель пишет Data-лист через run_python + to_excel (правило 22),
        а expected собирается только из write_file/write_excel/create_report.
        """
        from pathlib import Path
        output_dir = Path.cwd() / "output"
        if not output_dir.is_dir():
            return []
        result = []
        # 1/55: результатом считаем только книги Excel.
        # Промежуточные script.py / clean.csv (правило 22) — не результат.
        _book_ext = (".xlsx", ".xlsm", ".xlsb")
        for p in output_dir.iterdir():
            if not p.is_file():
                continue
            if p.suffix.lower() not in _book_ext:
                continue
            try:
                if p.stat().st_mtime > t_start:
                    result.append(f"output/{p.name}")
            except OSError:
                continue
        return sorted(result)

    def run(self, task: str) -> ReActResult:
        """Запускает ReAct-цикл на задаче."""
        # Сброс fallback-состояния: TUI переиспользует объект react
        # между прогонами, флаг/провайдер не должны «протекать».
        self._fallback_used = False
        self._ask_count = 0
        self._verify_no_write = 0
        self._verify_missing = 0
        self._no_write_warned = False
        self._verify_attempts = 0
        self.provider = self._original_provider
        t_start = time.time()

        result = ReActResult()

        self._emit("run_start", {
            "task": task,
            "model": getattr(self.provider, "model", ""),
            "provider": getattr(self.provider, "name", ""),
            "max_steps": self.max_steps,
        })
        messages: list[Message] = [
            Message(role="system", content=self._build_system_prompt()),
            *self._history[-6:],
            Message(role="user", content=task),
        ]

        self._log("=" * 60)
        self._log(f"REACT TASK: {task}")
        self._log("=" * 60)

        last_actions: list[str] = []
        result = self._loop(task, messages, result, t_start, 1, last_actions)
        self._save_history(task, result)
        return result

    def _save_history(self, task: str, result: "ReActResult") -> None:
        """Копит историю диалога для следующих задач (TUI).

        Храним пары user/assistant, последние 6 пар (12 сообщений).
        """
        if not result.final_answer:
            return
        self._history.append(Message(role="user", content=task))
        self._history.append(
            Message(role="assistant", content=result.final_answer)
        )
        if len(self._history) > 12:
            self._history = self._history[-12:]

    def _loop(
        self,
        task: str,
        messages: list[Message],
        result: ReActResult,
        t_start: float,
        i_start: int,
        last_actions: list[str],
    ) -> ReActResult:
        """Тело ReAct-цикла. Возвращает result на любом выходе.

        i_start > 1 — продолжение после ask_user (resume).
        """
        for i in range(i_start, self.max_steps + 1):
            result.iterations = i
            self._log(f"\n--- Шаг {i}/{self.max_steps} ---")

            def on_token(chunk: str):
                if self.verbose:
                    sys.stdout.write(chunk)
                    sys.stdout.flush()

            try:
                # 1b (C, гибрид): step_timeout на вызов модели.
                # Уровень 1 — httpx.Timeout(read=REACT_STEP_TIMEOUT) в провайдере.
                # Уровень 2 — ThreadPoolExecutor: страховка от "медленного ручья"
                # (стрим отдаёт по байту, read сбрасывается). Поток httpx не
                # убиваем — future.result перестаёт ждать; httpx прибьёт поток
                # по read-таймауту, если молчит.
                _step_timeout = 0.0
                try:
                    _step_timeout = float(os.getenv("REACT_STEP_TIMEOUT", "0") or 0)
                except ValueError:
                    _step_timeout = 0.0
                if _step_timeout > 0:
                    import concurrent.futures
                    _pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
                    try:
                        _fut = _pool.submit(self.provider.chat, messages, on_token)
                        try:
                            response = _fut.result(timeout=_step_timeout + 30.0)
                        except concurrent.futures.TimeoutError:
                            _fut.cancel()
                            result.stopped_reason = "step_timeout"
                            result.final_answer = (
                                f"Модель не ответила за {int(_step_timeout)}s "
                                "(step_timeout). Остановлено без ретрая."
                            )
                            self._log(f"[TIMEOUT] {result.final_answer}")
                            result.elapsed_total = time.time() - t_start
                            self._log_expense(result)
                            self._save_session(result, task, messages)
                            self._emit("final", {"answer": result.final_answer})
                            self._emit("run_end", self._run_end_data(result))
                            return result
                    finally:
                        _pool.shutdown(wait=False)
                else:
                    response = self.provider.chat(messages, on_token=on_token)
                if self.verbose:
                    sys.stdout.write("\n")
                    sys.stdout.flush()
            except Exception as e:
                # Ошибка провайдера (401/429/таймаут/обрыв) — это не повод
                # сразу хоронить прогон: один раз пробуем запасную модель.
                if (
                    self.fallback_provider is not None
                    and not self._fallback_used
                    and self.fallback_provider is not self.provider
                ):
                    self._log(
                        f"[FALLBACK] {self.provider.name} упал "
                        f"({type(e).__name__}: {e}), переключаюсь на "
                        f"{self.fallback_provider.name}"
                    )
                    self.provider = self.fallback_provider
                    self._fallback_used = True
                    messages.append(Message(
                        role="user",
                        content=(
                            f"Провайдер вернул ошибку ({type(e).__name__}). "
                            "Ты — запасная модель. Продолжи задачу: Thought + "
                            "Action + Action Input, или дай Final Answer."
                        ),
                    ))
                    continue
                result.stopped_reason = "error"
                result.final_answer = f"Ошибка провайдера: {type(e).__name__}: {e}"
                self._log(f"[ERROR] {result.final_answer}")
                result.elapsed_total = time.time() - t_start
                self._log_expense(result)
                self._save_session(result, task, messages)
                self._emit("error", {"message": result.final_answer})
                self._emit("final", {"answer": result.final_answer})
                self._emit("run_end", self._run_end_data(result))
                return result

            result.total_prompt_tokens += response.input_tokens
            result.total_completion_tokens += response.output_tokens
            result.total_cost_usd += response.cost_usd
            result.provider = response.provider
            result.model = response.model

            raw = response.content
            self._log("MODEL RAW:")
            self._log(raw[:1000] + ("..." if len(raw) > 1000 else ""))

            step = parse_react(raw)
            step.tokens_in = response.input_tokens
            step.tokens_out = response.output_tokens
            step.cost = response.cost_usd
            result.steps.append(step)

            # Защита от пустого ответа модели (Nemotron/Ultra срывается)
            if not step.thought and not step.action and not step.is_final:
                empty_count = sum(
                    1 for s in result.steps[-3:]
                    if not s.thought and not s.action and not s.is_final
                )
                self._log(f"[EMPTY] Пустой ответ модели (подряд: {empty_count})")

                # Если 3 пустых подряд — модель сломалась
                if empty_count >= 3:
                    # Пробуем fallback, если он есть и ещё не использован
                    if self.fallback_provider is not None and not self._fallback_used:
                        self._log(
                            f"[FALLBACK] {self.provider.name} сломался (пустой ответ), "
                            f"переключаюсь на {self.fallback_provider.name}"
                        )
                        self.provider = self.fallback_provider
                        self._fallback_used = True
                        # Сбрасываем историю пустых шагов, чтобы счётчик не сработал снова
                        # (убираем только реально пустые хвостовые шаги, а не
                        # слепо последние три — иначе терялись рабочие шаги).
                        while (
                            result.steps
                            and not result.steps[-1].thought
                            and not result.steps[-1].action
                            and not result.steps[-1].is_final
                        ):
                            result.steps.pop()
                        messages.append(Message(
                            role="user",
                            content=(
                                "Предыдущая модель не смогла ответить (пустые ответы). "
                                "Ты — запасная модель. Продолжи задачу: думай через "
                                "Thought + Action + Action Input, или дай Final Answer."
                            ),
                        ))
                        continue

                    # Fallback уже был или его нет — стоп
                    result.stopped_reason = "model_broken"
                    result.final_answer = (
                        f"Модель {result.model} вернула пустой ответ "
                        f"{empty_count} раза подряд. Остановлено."
                    )
                    self._log(f"[STOP] {result.final_answer}")
                    self._emit("final", {"answer": result.final_answer})
                    result.elapsed_total = time.time() - t_start
                    self._log_expense(result)
                    self._save_session(result, task, messages)
                    self._emit("run_end", self._run_end_data(result))
                    return result

                messages.append(Message(role="assistant", content=raw or "(пусто)"))
                messages.append(Message(
                    role="user",
                    content=(
                        "Твой ответ пустой. Если задача выполнена — дай "
                        "Final Answer с результатом. Если нет — продолжи через "
                        "Thought + Action + Action Input."
                    ),
                ))
                continue

            self._emit("step", {
                "iteration": i,
                "thought": step.thought,
                "action": step.action,
                "action_input": step.action_input,
            })

            # Защита: модель иногда пишет Action И Final Answer в одном шаге.
            # Сейчас is_final обрабатывается раньше, Action не выполняется,
            # observation пустой -> модель "врёт" (говорит "файл создан", не создав).
            # Решение: выполнить Action, Final Answer отбросить, попросить продолжить.
            if step.is_final and step.is_action:
                self._log("[MIXED] Action + Final Answer в одном шаге — выполняю Action, Final Answer отбрасываю.")
                _t_tool = time.time()
                observation = self._call_tool(step)
                step.elapsed = time.time() - _t_tool
                step.observation = observation or ""
                if observation is None:
                    # ask_user: вопрос важнее Final Answer — останавливаемся
                    # и ждём ответа пользователя, а не падаем на observation[:500].
                    return self._need_info_stop(
                        task, result, messages, i, t_start, last_actions
                    )
                self._log(f"[OBSERVATION] {observation[:500]}")
                self._emit("observation", {
                    "tool": step.action,
                    "input": step.action_input,
                    "output": observation,
                })
                messages.append(Message(role="assistant", content=raw))
                messages.append(Message(
                    role="user",
                    content=(
                        f"Observation: {observation}\n\n"
                        "Ты написал Action И Final Answer в одном шаге. "
                        "Final Answer отброшен. Продолжай: сначала заверши "
                        "работу через Action, а Final Answer дай отдельным шагом, "
                        "когда файл реально создан."
                    ),
                ))
                continue

            if step.is_final:
                # "Не врать": если не было ни одного пишущего Action
                # и в output/ нет новых файлов — final_answer не принимаем.
                write_actions = {"write_file", "write_excel",
                                 "create_report", "write_vba"}
                had_write = any(
                    (s.is_action and s.action in write_actions)
                    for s in result.steps
                )
                if had_write:
                    _write_steps = [s for s in result.steps
                                    if s.is_action and s.action in write_actions]
                    _any_ok = any(self._write_action_ok(s) for s in _write_steps)
                    _new_files_b7 = self._new_files_in_output(t_start)
                    if (
                        (not _any_ok)
                        and _new_files_b7
                        and self._verify_no_write < 2
                        and not self.contract
                    ):
                        self._verify_no_write += 1
                        self._no_write_warned = True
                        _acts = ", ".join(sorted({s.action for s in _write_steps}))
                        self._log("[VERIFY] пишущий Action провалился, но файлы "
                                  "есть (созданы не им) — уточняю источник.")
                        messages.append(Message(role="assistant", content=raw))
                        messages.append(Message(
                            role="user",
                            content=(
                                f"Ты вызвал {_acts}, но инструмент вернул ошибку, "
                                f"а файлы в output/ появились (вероятно, через "
                                f"run_python). Не утверждай, что записал через "
                                f"{_acts}, если он упал. Дай Final Answer честно: "
                                f"укажи реальный способ (run_python/to_excel) "
                                f"и пути файлов."
                            ),
                        ))
                        continue

                if not had_write:
                    new_files = self._new_files_in_output(t_start)
                    if (
                        not new_files
                        and i < self.max_steps
                        and self._verify_no_write < 2
                        and not self.contract
                    ):
                        self._verify_no_write += 1
                        self._no_write_warned = True
                        self._log("[VERIFY] final_answer без пишущего Action "
                                  "и без новых файлов — прошу создать файл.")
                        messages.append(Message(role="assistant", content=raw))
                        messages.append(Message(
                            role="user",
                            content=(
                                "Ты дал Final Answer, но НЕ вызвал ни одного "
                                "пишущего инструмента (write_file / write_excel "
                                "/ create_report / write_vba), и в output/ нет "
                                "новых файлов. Если задача требует создать файл "
                                "— вызови нужный инструмент через Action. Если "
                                "файл создавать не нужно — дай Final Answer без "
                                "утверждений о сохранении."
                            ),
                        ))
                        continue

                # Автопроверка: были ли обещаны файлы, и созданы ли они
                expected = self._collect_expected_files(result.steps, task)
                missing = [p for p in expected if not self._file_exists(p, min_mtime=t_start)]

                if (
                    missing
                    and i < self.max_steps
                    and self._verify_missing < 2
                ):
                    self._verify_missing += 1
                    # Есть пропавшие файлы — не принимаем ответ, просим переделать
                    self._log(f"[VERIFY] Файлы не созданы: {missing}. Прошу переделать.")
                    messages.append(Message(role="assistant", content=raw))
                    messages.append(Message(
                        role="user",
                        content=(
                            "⚠️ Проверка показала: следующие файлы НЕ созданы, "
                            "хотя ты мог их обещать:\n"
                            + "\n".join(f"  - {p}" for p in missing)
                            + "\n\nПроверь реально ли они существуют (через list_dir "
                            "или read_file), и если нет — создай их через "
                            "write_file / write_excel / create_report. "
                            "Если файл создавать не нужно — дай Final Answer "
                            "без утверждений о сохранении."
                        ),
                    ))
                    continue

                if missing:
                    # Последняя попытка исчерпана — отдаём ответ с предупреждением
                    result.final_answer = (
                        f"⚠️ ВНИМАНИЕ: агент утверждает, что работа выполнена, "
                        f"но следующие файлы НЕ найдены: {missing}\n\n"
                        + (step.final_answer or "")
                    )
                else:
                    result.final_answer = step.final_answer or ""
                    # «Нет пишущего Action + нет файлов»: если мы уже
                    # предупреждали (лимит исчерпан) и файлов в output/
                    # так и нет — честно помечаем финал.
                    if self._no_write_warned and not self.contract:
                        new_files = self._new_files_in_output(t_start)
                        if not new_files:
                            # Не принимаем ложь: финал без «файл создан».
                            result.stopped_reason = "no_write"
                            result.final_answer = (
                                "⚠️ Задача НЕ завершена: модель не вызвала "
                                "ни одного пишущего инструмента, и свежего "
                                "файла в output/ нет. Утверждение модели о "
                                "создании файла отклонено.\n\n"
                                "Что сделать: вызови write_excel/write_file "
                                "с реальными данными, затем проверь файл."
                            )
                            self._log(f"[NO_WRITE] {result.final_answer}")
                            self._emit("final", {"answer": result.final_answer})
                            result.elapsed_total = time.time() - t_start
                            self._log_expense(result)
                            self._save_session(result, task, messages)
                            self._emit("run_end", self._run_end_data(result))
                            return result

                # Паспорт задачи: без пройденной проверки финал не принимаем.
                _vreport = self._verify_output()
                if _vreport is not None:
                    result.verification = _vreport.to_text()
                    result.verification_ok = _vreport.ok
                    if not _vreport.ok:
                        if self._verify_attempts < 2 and i < self.max_steps:
                            self._verify_attempts += 1
                            self._log("[VERIFY] проверка отчёта не пройдена — прошу исправить")
                            messages.append(Message(role="assistant", content=raw))
                            messages.append(Message(
                                role="user",
                                content=(
                                    "Проверка отчёта НЕ ПРОЙДЕНА:\n\n"
                                    + result.verification
                                    + "\n\nИсправь отчёт (данные/формулы) и снова дай "
                                    "Final Answer. Пока проверка не пройдена, нельзя "
                                    "утверждать, что числа совпали."
                                ),
                            ))
                            continue
                        result.stopped_reason = "verify_failed"
                        result.final_answer = (
                            "⚠️ Отчёт создан, но проверка НЕ ПРОЙДЕНА:\n\n"
                            + result.verification
                        )
                        self._log(f"[VERIFY_FAILED] {result.final_answer[:500]}")
                        self._emit("final", {"answer": result.final_answer})
                        result.elapsed_total = time.time() - t_start
                        self._log_expense(result)
                        self._save_session(result, task, messages)
                        self._emit("run_end", self._run_end_data(result))
                        return result

                result.stopped_reason = "final_answer"
                self._log(f"[FINAL] {result.final_answer[:500]}")
                self._emit("final", {"answer": result.final_answer})
                result.elapsed_total = time.time() - t_start
                self._log_expense(result)
                self._save_session(result, task, messages)
                self._emit("run_end", self._run_end_data(result))
                return result
            if step.is_action:
                # Дополнительная защита: если write_file 3 раза подряд — стоп
                if step.action == "write_file" and len(last_actions) >= 2:
                    last_two = [a.split("|")[0] for a in last_actions[-2:]]
                    if all(a == "write_file" for a in last_two):
                        result.stopped_reason = "write_file_loop"
                        result.final_answer = (
                            f"Зацикливание write_file: 3 попытки подряд. Остановлено."
                        )
                        self._log(f"[LOOP] {result.final_answer}")
                        self._emit("final", {"answer": result.final_answer})
                        result.elapsed_total = time.time() - t_start
                        self._log_expense(result)
                        self._save_session(result, task, messages)
                        self._emit("run_end", self._run_end_data(result))
                        return result
            if step.is_action:
                # Защита от зацикливания: одинаковый action + input → стоп
                action_key = f"{step.action}|{json.dumps(step.action_input, sort_keys=True, ensure_ascii=False)}"
                dangerous = {"write_file", "write_excel", "run_python", "create_report"}
                threshold = 2 if step.action in dangerous else 3
                if last_actions.count(action_key) >= threshold:
                    result.stopped_reason = "loop_detected"
                    result.final_answer = (
                        f"Обнаружено зацикливание: {step.action} "
                        f"вызывается с теми же аргументами {threshold} раз(а). Остановлено."
                    )
                    self._log(f"[LOOP] {result.final_answer}")
                    self._emit("final", {"answer": result.final_answer})
                    result.elapsed_total = time.time() - t_start
                    self._log_expense(result)
                    self._save_session(result, task, messages)
                    self._emit("run_end", self._run_end_data(result))
                    return result
                last_actions.append(action_key)

                self._log(f"[ACTION] {step.action} | input={step.action_input}")
                _t_tool = time.time()
                observation = self._call_tool(step)
                step.elapsed = time.time() - _t_tool
                step.observation = observation or ""
                if observation is None:
                    # ask_user: остановиться и вернуть вопрос.
                    return self._need_info_stop(
                        task, result, messages, i, t_start, last_actions
                    )
                self._log(f"[OBSERVATION] {observation[:500]}")

                self._emit("observation", {
                    "tool": step.action,
                    "input": step.action_input,
                    "output": observation,
                })

                messages.append(Message(role="assistant", content=raw))
                messages.append(Message(
                    role="user",
                    content=f"Observation: {observation}",
                ))

                # Ранний выход: только write_file / write_vba (один инструмент —
                # один готовый файл). write_excel/create_report НЕ триггерят:
                # модель пишет отчёт в два приёма (каркас + Data через run_python),
                # ранний выход по каркасу оставляет Data пустым (факт 2026-10-26:
                # eval 4/5, Pivot!F6=0, лист Data пустой).
                if step.action in {"write_file", "write_vba"}:
                    expected_now = self._collect_expected_files(result.steps, task)
                    done = bool(expected_now) and all(
                        self._file_exists(p, min_mtime=t_start) for p in expected_now
                    )
                    if done:
                        result.stopped_reason = "early_exit_file_created"
                        result.final_answer = (
                            f"Файл(ы) создан(ы): {', '.join(expected_now)}. "
                            "Остановлено по раннему выходу (final_answer не дождались)."
                        )
                        self._log(f"[EARLY_EXIT] {result.final_answer}")
                        self._emit("final", {"answer": result.final_answer})
                        result.elapsed_total = time.time() - t_start
                        self._log_expense(result)
                        self._save_session(result, task, messages)
                        self._emit("run_end", self._run_end_data(result))
                        return result
                continue

            # Модель не дала ни Action, ни Final Answer — просим уточнить
            self._log("[WARN] Не распознан формат. Прошу уточнить.")
            messages.append(Message(role="assistant", content=raw))
            messages.append(Message(
                role="user",
                content=(
                    "Твой ответ не соответствует формату. Используй "
                    "Thought + Action + Action Input, или Thought + Final Answer."
                ),
            ))

        result.stopped_reason = "max_steps"
        result.final_answer = (
            f"Достигнут лимит шагов ({self.max_steps}). "
            f"Агент не смог завершить задачу."
        )
        self._log(f"[STOP] {result.final_answer}")
        result.elapsed_total = time.time() - t_start
        self._log_expense(result)
        self._save_session(result, task, messages)
        self._emit("final", {"answer": result.final_answer})
        self._emit("run_end", self._run_end_data(result))
        return result
