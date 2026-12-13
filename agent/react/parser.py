"""Парсер ReAct-формата.

Модель отвечает текстом в формате:

    Thought: <размышление>
    Action: <имя_инструмента>
    Action Input: <JSON>

или

    Thought: <размышление>
    Final Answer: <финальный ответ>

Парсер вытаскивает эти блоки из сырого текста.
"""

import json
import re
from dataclasses import dataclass, field


@dataclass
class ReActStep:
    """Один шаг ReAct."""
    thought: str = ""
    action: str | None = None
    action_input: dict = field(default_factory=dict)
    final_answer: str | None = None
    raw: str = ""
    observation: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0
    elapsed: float = 0.0

    @property
    def is_final(self) -> bool:
        return self.final_answer is not None

    @property
    def is_action(self) -> bool:
        return self.action is not None

    def __str__(self) -> str:
        parts = []
        if self.thought:
            parts.append(f"Thought: {self.thought}")
        if self.action:
            parts.append(f"Action: {self.action}")
        if self.action_input:
            parts.append(f"Action Input: {json.dumps(self.action_input, ensure_ascii=False)}")
        if self.final_answer:
            parts.append(f"Final Answer: {self.final_answer}")
        return "\n".join(parts) if parts else "(пустой шаг)"


# Регулярки. Работают и с \n, и с \r\n.
RE_THOUGHT = re.compile(
    r"Thought:\s*(.+?)(?=\n\s*(?:Action|Final Answer|Observation):|\Z)",
    re.DOTALL | re.IGNORECASE,
)
RE_ACTION = re.compile(
    r"Action:\s*([a-zA-Z_][a-zA-Z0-9_]*)",
    re.IGNORECASE,
)
RE_ACTION_INPUT = re.compile(
    r"Action Input:\s*(.+?)(?=\n\s*(?:Thought|Observation|Final Answer):|\Z)",
    re.DOTALL | re.IGNORECASE,
)
RE_FINAL = re.compile(
    r"Final Answer:\s*(.+?)\Z",
    re.DOTALL | re.IGNORECASE,
)

def _clean_keys(d: dict) -> dict:
    """Убирает лишние кавычки у ключей и мусорные концевые кавычки у строк.

    Бывает, 7B возвращает {"\\"path\\"": "x"} → ключ '"path"'.
    Бывает, модель добавляет мусорный \\" в конец строки: 'print(1)\\n"'.
    """
    result = {}
    for k, v in d.items():
        if isinstance(k, str):
            k = k.strip().strip('"').strip("'")
        if isinstance(v, str):
            v = _strip_trailing_quote(v)
        result[k] = v
    return result


def _strip_trailing_quote(s: str) -> str:
    """Срезает ОДИНОЧНУЮ (непарную) концевую кавычку — мусор от модели.

    НЕ трогает парные кавычки: 'Q1' остаётся 'Q1'.
    """
    if not s or len(s) < 2:
        return s
    last = s[-1]
    if last not in ('"', "'"):
        return s
    # Нечётное количество — одна непарная, срезаем
    if s.count(last) % 2 == 1:
        return s[:-1]
    return s

def _unescape_one_level(raw: str) -> str:
    """Снимает ОДИН слой экранирования, не трогая не-ASCII символы.

    Раньше здесь был raw.encode("utf-8").decode("unicode_escape"):
    он декодирует UTF-8 байты как latin-1, поэтому "Данные" превращались
    в "Ð”Ð°Ð½Ð½Ñ‹Ðµ" — путь молча уходил в инструмент уже битым.
    Раскрываем только \\" \\' \\\\ \\n \\r \\t, остальное оставляем как есть.
    """
    if not raw:
        return raw
    out = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == "\\" and i + 1 < n:
            nxt = raw[i + 1]
            if nxt in ('"', "'", "\\"):
                out.append(nxt)
                i += 2
                continue
            if nxt == "n":
                out.append("\n")
                i += 2
                continue
            if nxt == "r":
                out.append("\r")
                i += 2
                continue
            if nxt == "t":
                out.append("\t")
                i += 2
                continue
        out.append(ch)
        i += 1
    return "".join(out)

def _fix_control_chars_in_strings(raw: str) -> str:
    """Заменяет «живые» переводы строк/табы ВНУТРИ JSON-строк на \\n/\\r/\\t.

    JSON требует внутри строкового значения именно два символа «\\n»,
    а модели (Ultra) часто пишут настоящий перенос. Из-за этого json.loads
    падает, и Action Input уходит в {'_raw': ...}. Снаружи строк не трогаем.
    """
    if not raw:
        return raw
    _quote_balance_odd = (raw.count('"') % 2) == 1
    out = []
    in_str = False
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if in_str:
            if ch == "\\" and i + 1 < n:
                # Экранированный символ: переносим как есть (\", \\, \n уже).
                out.append(ch)
                out.append(raw[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
                out.append(ch)
                i += 1
                continue
            if ch == "\n":
                out.append("\\n")
                i += 1
                continue
            if ch == "\r":
                out.append("\\r")
                i += 1
                continue
            if ch == "\t":
                out.append("\\t")
                i += 1
                continue
            out.append(ch)
            i += 1
            continue
        # снаружи строки
        if ch == '"':
            in_str = True
        out.append(ch)
        i += 1
    if _quote_balance_odd and in_str:
        # 7: хвост после незакрытой кавычки не трогаем.
        return raw
    return "".join(out)


def _parse_action_input(raw: str) -> dict:
    """Пытается распарсить Action Input как JSON.
    Обрабатывает:
    - обычный JSON: {"path": "x"}
    - markdown-обёртку: ```json ... ```
    - двойную обёртку в кавычки: "{\"path\": \"x\"}"
    - одинарные кавычки вместо двойных
    - невалидный JSON (возвращает {'_raw': raw})
    """
    raw = raw.strip()
    if not raw:
        return {}
    # Чиним «живые» \n/\r/\t внутри JSON-строк (Ultra так пишет code).
    raw = _fix_control_chars_in_strings(raw)

    # Чистим финальный мусор от модели: закрывающие \" \n ' и лишние кавычки
    # Пример: '{"code": "...\\n"}' → '{"code": "..."}'
    # Срезаем хвосты: \n, \", ', " в конце строки
    raw = raw.rstrip()
    # Убираем trailing \n и одиночные кавычки в конце
    while raw and raw[-1] in ("\n", "\r", " ", "\t"):
        raw = raw[:-1]
    # Если в конце "сломанный" мусор — пробуем срезать
    if raw.endswith('\\"'):
        raw = raw[:-2]
    if raw.endswith("\\'"):
        raw = raw[:-2]

    # Убираем markdown-обёртку ```json ... ```
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        raw = raw.strip()

    # Если вся строка обёрнута в кавычки — снимаем одну пару
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
        inner = raw[1:-1]

        # Попытка 1: обычный JSON из inner
        try:
            parsed = json.loads(inner)
            if isinstance(parsed, dict):
                # Если dict — только {"_raw": "<json-строка>"} — распарсить внутренний.
                # Модель иногда упаковывает Action Input в "_raw": "{\"code\": ...}".
                if set(parsed.keys()) == {"_raw"} and isinstance(parsed["_raw"], str):
                    inner_raw = parsed["_raw"]
                    try:
                        inner_parsed = json.loads(inner_raw)
                        if isinstance(inner_parsed, dict):
                            return _clean_keys(inner_parsed)
                    except json.JSONDecodeError:
                        pass
                return _clean_keys(parsed)
            if isinstance(parsed, str):
                inner = parsed
        except json.JSONDecodeError:
            pass

        # Попытка 2: раскрыть escape-последовательности вручную
        # \\" → ", \\n → \n, \\\\ → \\
        if "\\" in inner:
            # Безопасно раскрываем только базовые escape-последовательности, не трогая кириллицу
            inner = re.sub(
                r'\\([nrt"\\\\])',
                lambda m: {'n': '\n', 'r': '\r', 't': '\t', '"': '"', '\\': '\\'}[m.group(1)],
                inner,
            )

        # Попытка 3: обычный JSON из inner после unescape
        try:
            parsed = json.loads(inner)
            if isinstance(parsed, dict):
                return _clean_keys(parsed)
        except json.JSONDecodeError:
            pass

        raw = inner

    # Обычный JSON
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            # {"_raw": "<json-строка>"} — распарсить внутренний (модель упаковывает Action Input).
            if set(parsed.keys()) == {"_raw"} and isinstance(parsed["_raw"], str):
                inner_raw = parsed["_raw"]
                try:
                    inner_parsed = json.loads(inner_raw)
                    if isinstance(inner_parsed, dict):
                        return _clean_keys(inner_parsed)
                except json.JSONDecodeError:
                    pass
            return _clean_keys(parsed)
    except json.JSONDecodeError:
        pass

    # Fallback: снять ОДИН слой экранирования (\\" -> ") и попробовать снова
    if '\\"' in raw or "\\'" in raw:
        try:
            unescaped = _unescape_one_level(raw)
            parsed = json.loads(unescaped)
            if isinstance(parsed, dict):
                return _clean_keys(parsed)
        except json.JSONDecodeError:
            pass

    # Заменяем одинарные кавычки на двойные (грубо, для простых случаев)
    if "'" in raw and '"' not in raw:
        fixed = raw.replace("'", '"')
        try:
            parsed = json.loads(fixed)
            if isinstance(parsed, dict):
                return _clean_keys(parsed)
        except json.JSONDecodeError:
            pass
        # Попытка: заменить \' на ' (Python json этого не принимает)
    if "\\'" in raw:
        fixed = raw.replace("\\'", "'")
        try:
            parsed = json.loads(fixed)
            if isinstance(parsed, dict):
                return _clean_keys(parsed)
        except json.JSONDecodeError:
            pass

    # Защита от переполнения: если Action Input слишком большой —
    # НЕ обрезаем молча, а возвращаем понятную ошибку в _raw.
    # Факт 2026-10-26: молчаливая обрезка (path только) ломала write_excel
    # и run_python (code не задан), модель тратила 20 шагов.
    if len(raw) > 5000:
        return {
            "_raw": (
                f"\u26a0\ufe0f Action Input \u0441\u043b\u0438\u0448\u043a\u043e\u043c "
                f"\u0431\u043e\u043b\u044c\u0448\u043e\u0439 ({len(raw)} \u0441\u0438\u043c\u0432\u043e\u043b\u043e\u0432, "
                "\u043b\u0438\u043c\u0438\u0442 5000). "
                "\u041d\u0415 \u043f\u0435\u0440\u0435\u0434\u0430\u0432\u0430\u0439 \u0431\u043e\u043b\u044c\u0448\u0438\u0435 "
                "\u0434\u0430\u043d\u043d\u044b\u0435 \u0447\u0435\u0440\u0435\u0437 chat. "
                "\u0418\u0441\u043f\u043e\u043b\u044c\u0437\u0443\u0439 run_python \u0441 "
                "\u0447\u0442\u0435\u043d\u0438\u0435\u043c \u0438\u0437 \u0444\u0430\u0439\u043b\u0430 "
                "\u0438\u043b\u0438 write_excel \u0442\u043e\u043b\u044c\u043a\u043e \u0434\u043b\u044f "
                "\u0430\u0433\u0440\u0435\u0433\u0430\u0442\u043e\u0432 (5\u201320 \u0441\u0442\u0440\u043e\u043a)."
            )
        }
    # Совсем не получилось
    return {"_raw": raw}


def _json_objects(text: str) -> list[dict]:
    """Возвращает все JSON-объекты верхнего уровня из текста, по порядку.

    Нужен для случаев, когда модель пишет несколько JSON подряд:
        {"Action": ...}

        {"Action": ...}
    json.loads на такой строке падает с "Extra data", а raw_decode — нет:
    он парсит первый объект и возвращает позицию конца, дальше идём циклом.
    Строковые литералы внутри JSON (с "{" или "}") не мешают: raw_decode
    сам отслеживает кавычки и экранирование.
    """
    if not text:
        return []
    decoder = json.JSONDecoder()
    objs: list[dict] = []
    i = 0
    n = len(text)
    while i < n:
        # Ищем начало следующего объекта — первый "{"
        while i < n and text[i] != "{":
            i += 1
        if i >= n:
            break
        try:
            obj, end = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            i += 1
            continue
        if isinstance(obj, dict):
            objs.append(obj)
        i = end
    return objs


def parse_react(text: str) -> ReActStep:
    """Парсит ответ модели в ReActStep. Понимает text-формат и JSON."""
    step = ReActStep(raw=text)

    if not text or not text.strip():
        return step

    # Защита: больше одного Action в одном шаге (модель путается, loop зацикливается).
    # 9: Action: считаем только в начале строки (^\s*Action\s*:).
    # Иначе 'Action:' внутри Action Input (JSON-строка, VBA-комментарий)
    # даёт ложное «больше одного Action».
    _actions = re.findall(
        r"(?im)^[ \t]*Action[ \t]*:[ \t]*([a-zA-Z_][a-zA-Z0-9_]*)", text
    )
    if len(_actions) > 1:
        # thought сохраняем, если он есть (не считаем шаг "пустым")
        m_thought = re.search(r"Thought:\s*(.+?)(?=\n\s*(?:Action|Final Answer|Observation):|\Z)", text, re.DOTALL | re.IGNORECASE)
        if m_thought:
            step.thought = m_thought.group(1).strip()
        step.action_input = {"_raw": (
            "в шаге больше одного Action (" + ", ".join(_actions) + "). "
            "Напиши ровно ОДИН Action + Action Input за шаг."
        )}
        return step

    # --- JSON-формат (Super/Ultra Nemotron и др.) ---
    stripped = text.strip()
    # Убираем markdown-обёртку ```json ... ```
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
        stripped = stripped.strip()
    if "{" in stripped:
        # Собираем ВСЕ JSON-объекты из ответа (raw_decode в цикле).
        # Это чинит случай "два JSON подряд": json.loads падает с Extra data,
        # а нам нужен первый валидный объект с Action/Final Answer.
        # Префикс до "{" (Thought: ... {...}) обрабатывается автоматически:
        # _json_objects пропускает всё до первого "{".
        objects = _json_objects(stripped)
        obj = None
        for parsed in objects:
            if any(k in parsed for k in ("Action", "action", "Final Answer", "final_answer", "final")):
                obj = parsed
                break
            if obj is None:
                obj = parsed
        if obj is not None:
            # Thought
            for k in ("Thought", "thought"):
                if k in obj:
                    step.thought = str(obj[k]).strip()
                    break
            # Final Answer
            for k in ("Final Answer", "final_answer", "final"):
                if k in obj:
                    step.final_answer = str(obj[k]).strip()
                    return step
            # Action + Action Input
            action = None
            for k in ("Action", "action"):
                if k in obj:
                    action = str(obj[k]).strip()
                    break
            if action:
                step.action = action
                for k in ("Action Input", "action_input", "actionInput"):
                    if k in obj:
                        ai = obj[k]
                        if isinstance(ai, dict):
                            step.action_input = _clean_keys(ai)
                        elif isinstance(ai, str):
                            step.action_input = _parse_action_input(ai)
                        else:
                            step.action_input = {"_raw": str(ai)}
                        break
                return step

    # --- Text-формат (Thought/Action/Action Input) ---
    # Thought
    m = RE_THOUGHT.search(text)
    
    if m:
        step.thought = m.group(1).strip()

    # Action — заполняем, но НЕ return: Final Answer может быть в том же ответе.
    # loop.py проверяет is_final ПЕРВЫМ — если оба, вернётся по final,
    # action не выполнится (правило 8 нарушено моделью — но финальный ответ не теряем).
    m = RE_ACTION.search(text)
    if m:
        step.action = m.group(1).strip()
        m_in = RE_ACTION_INPUT.search(text)
        if m_in:
            raw_in = m_in.group(1)
            # run_python: ВСЕГДА текст (даже если похоже на JSON).
            # Логика: попробовать JSON с "code"; если не вышло — весь текст
            # до следующего Observation/Final Answer (лимит 5000 не применяется).
            if step.action == "run_python":
                _code = None
                if raw_in.lstrip().startswith("{"):
                    try:
                        # B9: модель пишет код с НАСТОЯЩИМИ переводами строк
                        # внутри JSON-строки — json.loads на таком падает.
                        # Чиним управляющие символы, как в общей ветке.
                        _parsed = json.loads(_fix_control_chars_in_strings(raw_in))
                        if isinstance(_parsed, dict) and isinstance(_parsed.get("code"), str):
                            _code = _parsed["code"]
                    except Exception:
                        # Начинается с "{", но JSON битый. НЕ брать весь JSON
                        # как код (в Python попадёт {"code": ...} -> SyntaxError).
                        # Возвращаем понятную ошибку, модель переделает.
                        step.action_input = {"_raw": (
                            "Action Input для run_python начинается с '{', но это битый JSON. "
                            "Напиши код БЕЗ JSON-обёртки: Action Input: <python-код как есть>. "
                            "Кавычки и переносы строк экранировать не нужно."
                        )}
                        return step
                if _code is None:
                    m_code = re.search(
                        r"Action Input:\s*(.+?)(?=\n\s*(?:Observation|Final Answer):|\Z)",
                        text, re.DOTALL | re.IGNORECASE,
                    )
                    _code = (m_code.group(1) if m_code else raw_in).strip()
                step.action_input = {"code": _code}
            else:
                step.action_input = _parse_action_input(raw_in)

    # Final Answer — ищем ВСЕГДА, даже если Action найден.
    m = RE_FINAL.search(text)
    if m:
        step.final_answer = m.group(1).strip()

    return step
