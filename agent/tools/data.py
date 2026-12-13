"""Инструменты для работы с данными: Excel, CSV, Python-скрипты."""

import os
import shutil
import subprocess
import uuid
import sys
import tempfile
from pathlib import Path

from .base import BaseTool, ToolResult
import re


# ------------------------------------------------------- helpers (формулы)

import re as _re

# Ссылка на лист в формуле Excel: Data!A1, 'My Sheet'!A1.
# Двойные кавычки (строковые литералы) вырезаются до поиска.
_SHEET_REF_RE = _re.compile(r"'?([A-Za-zА-Яа-я_][\w ]*)'?\!")


def _referenced_sheets(formula: str) -> set[str]:
    """Возвращает lowercase-имена листов, на которые ссылается формула.

    Строковые литералы в двойных кавычках вырезаются, чтобы "ok!" внутри
    =IF(A1>0, "ok!", "no") не считался ссылкой на лист ok.
    Апострофы вокруг имени листа ('My Sheet'!A1) — часть синтаксиса Excel,
    они остаются и учитываются паттерном.
    """
    if not isinstance(formula, str):
        return set()
    # Убираем строковые литералы: "..." -> ""
    cleaned = _re.sub(r'"[^"]*"', '""', formula)
    return {m.group(1).strip().lower() for m in _SHEET_REF_RE.finditer(cleaned)}


def _close_hint(missing, existing) -> str:
    """Подсказка: ближайшие имена листов из файла (difflib)."""
    try:
        import difflib
        have = sorted(existing)
        hints = []
        for m in missing:
            c = difflib.get_close_matches(m, have, n=1, cutoff=0.5)
            if c:
                hints.append(f"{m!r} -> {c[0]!r}")
        if hints:
            return ("\n\u0412\u043e\u0437\u043c\u043e\u0436\u043d\u043e, \u0442\u044b "
                    "\u0438\u043c\u0435\u043b \u0432 \u0432\u0438\u0434\u0443: "
                    + "; ".join(hints)
                    + ". \u0418\u0441\u043f\u043e\u043b\u044c\u0437\u0443\u0439 \u0442\u043e\u0447\u043d\u044b\u0435 "
                    "\u0438\u043c\u0435\u043d\u0430 \u0438\u0437 \u043f\u043e\u0441\u043b\u0435\u0434\u043d\u0435\u0433\u043e "
                    "write_excel/\u0441\u043f\u0438\u0441\u043a\u0430 \u043b\u0438\u0441\u0442\u043e\u0432.")
    except Exception:
        pass
    return ""


def _formula_is_array_heavy(formula: str) -> tuple[bool, str]:
    """Проверяет массивно-тяжёлые формулы на целые столбцы.

    Такие формулы Excel не пересчитает без CSE (даёт #NAME?/#VALUE!),
    а formulas падает с MemoryError при загрузке (dense-модель по A:A).

    Возвращает (is_heavy, detail).
    """
    if not isinstance(formula, str) or not formula.startswith("="):
        return False, ""
    import re as _r
    up = formula.upper()
    # 1) CHOOSE({1,2}, ...) — массивная склейка
    if _r.search(r"CHOOSE\s*\(\s*\{", up):
        return True, ("формула использует CHOOSE({...}) — это массивная формула, "
                      "Excel её не пересчитает без CSE, formulas падает с MemoryError")
    # 2) конкатенация целых столбцов: A:A & B:B
    if _r.search(r"[A-Z]{1,3}:[A-Z]{1,3}\s*&", up) or _r.search(r"&\s*[A-Z]{1,3}:[A-Z]{1,3}", up):
        return True, ("конкатенация целых столбцов (A:A & B:B) — массивная "
                      "формула на миллионы ячеек")
    # 3) SUMPRODUCT с делением и диапазоном A:A — деление массивов
    if "SUMPRODUCT" in up and "/" in up and _r.search(r"[A-Z]{1,3}:[A-Z]{1,3}", up):
        return True, ("SUMPRODUCT с делением на диапазон A:A — массивная "
                      "формула, Excel даст #VALUE!, formulas — MemoryError")
    return False, ""


def _formula_has_sumifs_literals(formula: str) -> tuple[bool, str]:
    """Проверяет, есть ли в SUMIFS/COUNTIFS/AVERAGEIFS строковый литерал-критерий.

    Правило 25: критерий должен быть ссылкой на ячейку (A2, B$1),
    не литералом ("Иванов"). Исключение — операторы сравнения
    ("<>", ">0", "<=100") — это не литеральные значения, а условия.

    Возвращает (has_literal, detail), где detail — короткое описание
    первой найденной проблемы (для сообщения модели).
    """
    # 2026-11-01: проверка ОТКЛЮЧЕНА (эксперимент). Литералы-константы
    # ("да", ">0", "Иванов") разрешены: в сводных без протягивания они
    # безопасны и логичнее ссылки на ячейку. Вернуть — раскомментировать
    # блок ниже и убрать ранний return.
    return False, ""
    if not isinstance(formula, str):
        return False, ""
    text = formula
    func_re = _re.compile(r"\b(SUMIFS|COUNTIFS|AVERAGEIFS)\s*\(", _re.IGNORECASE)
    literal_re = _re.compile(r'"([^"]*)"')
    for m in func_re.finditer(text):
        # Найти парную закрывающую скобку с учётом вложенности.
        i = m.end()
        depth = 1
        while i < len(text) and depth > 0:
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
            i += 1
        inner = text[m.end():i - 1]
        for lm in literal_re.finditer(inner):
            val = lm.group(1).strip()
            # Операторы сравнения — допустимы.
            if val and val[0] in "<>=!":
                continue
            return True, f"{m.group(1).upper()} с литералом {chr(34)}{val}{chr(34)}"
    return False, ""


# ------------------------------------------------------- bizpack normalize

def normalize_df(df, empty=False):
    """Очистка грязного DataFrame через bizpack.

    bizpack переименовывает колонки в col_0..col_N — возвращаем исходные
    имена по позиции, только если len совпадает и все col_* (иначе raise:
    bizpack удалил/переставил колонку, позиционное переименование опасно).
    Полностью пустые строки не дропаем (empty=False) — считаем в
    attrs['dropped_empty'], решение за вызывающим.
    """
    import bizpack as bp
    orig_cols = list(df.columns)
    n_raw = len(df)
    if n_raw == 0:
        # #2: пустая таблица (0 строк) — bp.clean может упасть.
        # Возвращаем как есть, ставим attrs, чтобы вызывающий видел.
        df.attrs["rows_raw"] = 0
        df.attrs["rows_clean"] = 0
        df.attrs["dropped_empty"] = 0
        return df
    clean = bp.clean(df.copy(), empty=empty)
    if len(clean.columns) == len(orig_cols):
        # Имена колонок: убираем пробелы по краям (pd.read_excel часто
        # возвращает 'Категория ' с хвостовым пробелом — модель падает
        # на df['Категория'] -> KeyError -> битый JSON -> _raw-петля).
        clean.columns = [
            c.strip() if isinstance(c, str) else c for c in orig_cols
        ]
    else:
        # B5: не теряем данные. bp.clean обычно переименовывает col_* по
        # позиции; если число колонок изменилось — восстанавливаем имена
        # позиционно до min(len), недостающие колонки добиваем NaN,
        # лишние — отбрасываем, и фиксируем факт в attrs.
        n_out = len(clean.columns)
        n_min = min(len(orig_cols), n_out)
        new_cols = list(orig_cols[:n_min])
        if n_out > n_min:
            new_cols += [f"extra_{i}" for i in range(n_out - n_min)]
        clean.columns = new_cols
        for c in orig_cols[n_min:]:
            clean[c] = float("nan")
        clean = clean[[c for c in orig_cols if c in clean.columns]]
        clean.attrs["col_mismatch"] = {
            "before": len(orig_cols),
            "after": n_out,
            "restored": n_min,
        }
    if not empty:
        key_cols = [c for c in orig_cols if c in ("Менеджер", "Сумма")]
        if key_cols:
            dropped = int(clean[key_cols].isna().all(axis=1).sum())
            clean.attrs["dropped_empty"] = dropped
    clean.attrs["rows_raw"] = n_raw
    clean.attrs["rows_clean"] = len(clean)
    return clean


def read_excel_clean(path, **kwargs):
    """pd.read_excel + normalize_df."""
    import pandas as _pd
    df = _pd.read_excel(path, **kwargs)
    return normalize_df(df)


# ---------------------------------------------------------------- read_excel

class ReadExcelTool(BaseTool):
    """Читает Excel-файл (.xlsx) и возвращает структуру: листы, заголовки, первые строки."""

    name = "read_excel"
    description = (
        "Прочитать ПРЕВЬЮ Excel-файла (.xlsx): листы, заголовки, первые max_rows строк. "
        "Аргументы: path (строка), sheet (опционально), max_rows (по умолчанию 20). "
        "ВАЖНО: это превью, НЕ полные данные. Для полного чтения/обработки — run_python с pandas: "
        "df = pd.read_excel('file.xlsx', sheet_name='Q1'). НЕ пытайся прочитать всё через read_excel."
    )

    def run(self, path: str = "", sheet: str = "", max_rows: int = 20, **_) -> ToolResult:
        if not path:
            return ToolResult(ok=False, content="", error="path не задан")

        p = Path(path)
        if not p.exists():
            return ToolResult(ok=False, content="", error=f"Файл не найден: {path}")
        if not p.is_file():
            return ToolResult(ok=False, content="", error=f"Не файл: {path}")

        try:
            import openpyxl
        except ImportError:
            return ToolResult(
                ok=False, content="", error="openpyxl не установлен (pip install openpyxl)"
            )

        ext = p.suffix.lower()

        try:
            if ext == ".xlsm":
                wb = openpyxl.load_workbook(
                    p, read_only=True, data_only=True, keep_vba=True
                )
            else:
                wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        except Exception as e:
            return ToolResult(
                ok=False, content="", error=f"Ошибка чтения: {type(e).__name__}: {e}"
            )

        try:
            lines = []
            lines.append(f"Файл: {p.name}")
            lines.append(f"Формат: {ext}")
            if ext == ".xlsm":
                lines.append("⚠️ Файл с макросами. VBA не запускается, только данные.")
            lines.append(f"Листы: {', '.join(wb.sheetnames)}")
            lines.append("")

            sheets_to_read = [sheet] if sheet else wb.sheetnames[:3]

            for sheet_name in sheets_to_read:
                if sheet_name not in wb.sheetnames:
                    lines.append(f"--- Лист '{sheet_name}': НЕ НАЙДЕН ---")
                    continue

                ws = wb[sheet_name]
                lines.append(f"--- Лист '{sheet_name}' ---")
                lines.append(f"Размер: {ws.max_row} строк × {ws.max_column} колонок")

                row_count = 0
                for row in ws.iter_rows(values_only=True):
                    if row_count >= max_rows:
                        lines.append(f"... (показано {max_rows} строк)")
                        break
                    cells = [str(c) if c is not None else "" for c in row]
                    lines.append(" | ".join(cells))
                    row_count += 1

                lines.append("")

            return ToolResult(ok=True, content="\n".join(lines))
        finally:
            wb.close()


# --------------------------------------------------------------- write_excel

class WriteExcelTool(BaseTool):
    """Записывает данные в Excel-файл (.xlsx) внутри output/."""

    name = "write_excel"
    description = (
        "Записать данные в Excel. Аргументы: path (внутри output/), "
        "data (список списков), sheet (опционально, по умолчанию 'Sheet1'), "
        "formulas (dict: ячейка → формула, напр. {\"B4\": \"=SUM(B2:B3)\"}; "        "или вложенный dict: лист → {ячейка: формула}, напр. {\"Pivot\": {\"F2\": \"=SUM(B2:E2)\"}}), "
        "formula_template (dict: массовые формулы по шаблону, для 100+ строк. "
        "Формат: {\"sheet\": \"Лист\", \"columns\": {\"B\": {\"row_start\": 2, \"row_end\": 3004, "
        "\"template\": \"=VLOOKUP($A{row},Data!$A:$G,7,FALSE)\"}}}. "
        "Инструмент сам размножит template по строкам row_start..row_end, "
        "подставляя {row}. Используй вместо formulas, когда формул > 100 — "
        "не раздувает Action Input. ОДНА колонка за вызов: в columns ровно "
        "один ключ; для 8 колонок — 8 вызовов write_excel с append=True), "
        "formulas_mode ('values' — пересчитать и заменить на числа, 'keep' — оставить формулы для Excel), "
        "append (True — дописать лист в существующий файл), "
        "overwrite (True — явно разрешить перезаписать существующий файл целиком; "
        "без него перезапись запрещена), "
        "replace_sheet (имя листа — заменить ТОЛЬКО этот лист, остальные сохранить; "
        "в data должен быть ровно один лист), "
        "data_from_file (dict: лист → путь к CSV/XLSX. Читает данные из файла "
        "вместо передачи огромного списка в чат. Для Data-листа 100+ строк — "
        "ОБЯЗАТЕЛЬНО используй это, а не data)."
    )

    def __init__(self, safe_dir: str = "output"):
        self.safe_dir = Path(safe_dir).resolve()
        self.safe_dir.mkdir(parents=True, exist_ok=True)

    def run(
        self,
        path: str = "",
        data: list | dict | None = None,
        sheet: str = "Sheet1",
        formulas: dict | None = None,
        formula_template: dict | None = None,
        formulas_mode: str = "keep",
        append: bool = False,
        overwrite: bool = False,
        replace_sheet: str = "",
        data_from_file: dict | None = None,
        **_,
    ) -> ToolResult:
        if not path:
            return ToolResult(ok=False, content="", error="path не задан")

        _target = (self.safe_dir / path).resolve()
        if _target.exists():
            _n = sum([bool(append), bool(overwrite), bool(replace_sheet)])
            if _n > 1:
                return ToolResult(
                    ok=False, content="",
                    error=(
                        "взаимоисключающие флаги: append / overwrite / replace_sheet — "
                        "выбери РОВНО один. append=True — дописать лист; "
                        "overwrite=True — перезаписать книгу целиком; "
                        "replace_sheet=<имя> — заменить только этот лист."
                    ),
                )
            if _n == 0:
                try:
                    import openpyxl as _opx
                    _wb = _opx.load_workbook(_target, read_only=True)
                    _sheets = sorted(_wb.sheetnames)
                    _wb.close()
                except Exception:
                    _sheets = []
                return ToolResult(
                    ok=False, content="",
                    error=(
                        f"файл {path} уже существует (листы: {_sheets}). "
                        "Перезапись без явного согласия запрещена. Выбери одно: "
                        "append=True — дописать новый лист; "
                        "overwrite=True — перезаписать книгу целиком (старые листы исчезнут); "
                        "replace_sheet=<имя листа> — заменить только этот лист, остальные сохранить."
                    ),
                )
            if replace_sheet and isinstance(data, dict) and len(data) > 1:
                return ToolResult(
                    ok=False, content="",
                    error=(
                        f"replace_sheet={replace_sheet!r} требует ровно ОДИН лист в data, "
                        f"а передано {len(data)}: {sorted(data)}. "
                        "Либо передай один лист, либо используй append=True для нескольких."
                    ),
                )

        # Путь: только output/ (или абсолютный внутри output/). Не писать в корень.
        _p = Path(path)
        if not _p.is_absolute():
            _parts = _p.parts
            if not (_parts and _parts[0].lower() == "output"):
                return ToolResult(
                    ok=False, content="",
                    error=(
                        f"путь {path!r} вне output/. Пиши ТОЛЬКО в output/<имя>.xlsx "
                        f"(например, output/supply_report.xlsx). "
                        "Не сокращай до имени файла и не пиши в корень проекта."
                    ),
                )

        # data_from_file: читаем CSV/XLSX в from_file_sheets
        from_file_sheets: dict[str, list] = {}
        if data_from_file:
            import pandas as pd
            _root = Path.cwd().resolve()
            for sheet_name, file_path in data_from_file.items():
                # 11: sandbox — только внутри корня проекта.
                fp = (Path(file_path) if Path(file_path).is_absolute() else (_root / file_path)).resolve()
                if _root != fp and _root not in fp.parents:
                    return ToolResult(
                        ok=False, content="",
                        error=f"data_from_file: путь вне корня проекта запрещён: {file_path}",
                    )
                if not fp.exists():
                    return ToolResult(ok=False, content="", error=f"Файл не найден: {file_path}")
                try:
                    if fp.suffix.lower() == ".csv":
                        # 66: cp1251 и разделитель ';' (частый случай в РФ).
                        _enc = "utf-8"
                        try:
                            _head = fp.read_text(encoding="utf-8")[:4096]
                        except UnicodeDecodeError:
                            _enc = "cp1251"
                            _head = fp.read_text(encoding="cp1251")[:4096]
                        _sep = ";" if _head.count(";") > _head.count(",") else ","
                        df = pd.read_csv(fp, encoding=_enc, sep=_sep)
                    elif fp.suffix.lower() in (".xlsx", ".xls", ".xlsm"):
                        df = pd.read_excel(fp)
                    else:
                        return ToolResult(ok=False, content="", error=f"Неподдерживаемый формат: {fp.suffix}")
                    # 67: пустые строки убрать, NaN в ячейках -> "" (а не "nan" в листе).
                    df = df.dropna(how="all")
                    df = df.fillna("")
                    # 67b: строки из одних пробелов — тоже мусор. Обрезаем
                    # пробелы в строковых ячейках и выкидываем полностью пустые.
                    df = df.apply(
                        lambda col: col.map(lambda v: v.strip() if isinstance(v, str) else v)
                    )
                    df = df[
                        ~df.apply(
                            lambda row: all((v == "" or v is None) for v in row), axis=1
                        )
                    ]
                    rows = [df.columns.tolist()] + df.values.tolist()
                    from_file_sheets[str(sheet_name)] = rows
                except Exception as e:
                    return ToolResult(ok=False, content="", error=f"Ошибка чтения {file_path}: {e}")

        if not data and not from_file_sheets and not formula_template and not formulas:
            return ToolResult(ok=False, content="", error="data пуст (и data_from_file, formula_template, formulas не заданы)")

        # Жёсткая защита от больших данных в чате (правило 22).
        # Если в data > 30 строк — модель должна была сохранить в CSV
        # и передать путь через data_from_file.
        def _check_too_big(sh_name, rows):
            if isinstance(rows, (list, tuple)) and len(rows) > 30:
                return (
                    f"\u041e\u0448\u0438\u0431\u043a\u0430: \u0432 data[{sh_name!r}] "
                    f"{len(rows)} \u0441\u0442\u0440\u043e\u043a (>30). "
                    "\u041d\u0415 \u043f\u0435\u0440\u0435\u0434\u0430\u0432\u0430\u0439 \u0431\u043e\u043b\u044c\u0448\u0438\u0435 "
                    "\u0434\u0430\u043d\u043d\u044b\u0435 \u0447\u0435\u0440\u0435\u0437 data. "
                    "\u0421\u043e\u0445\u0440\u0430\u043d\u0438 \u0438\u0445 \u0432 CSV "
                    "\u0447\u0435\u0440\u0435\u0437 run_python (df.to_csv), "
                    f"\u0430 \u0437\u0430\u0442\u0435\u043c \u043f\u0435\u0440\u0435\u0434\u0430\u0439 "
                    f"\u043f\u0443\u0442\u044c \u0447\u0435\u0440\u0435\u0437 "
                    f"data_from_file: {{\"{sh_name}\": \"output/file.csv\"}}."
                )
            return None

        # data должна быть list of lists, dict (лист -> строки) или None.
        # Строка (JSON-текст) — частая ошибка модели: list(str) разложит её по символам.
        if data is not None and not isinstance(data, (list, tuple, dict)):
            return ToolResult(
                ok=False, content="",
                error=(
                    f"data должна быть list of lists или dict (лист -> строки), "
                    f"получено {type(data).__name__}. Если данные большие — "
                    f"сохрани их в CSV через run_python и передай через data_from_file."
                ),
            )

        if isinstance(data, dict):
            for sh, rows in data.items():
                err = _check_too_big(sh, rows)
                if err:
                    return ToolResult(ok=False, content="", error=err)
        elif isinstance(data, (list, tuple)):
            err = _check_too_big(sheet, data)
            if err:
                return ToolResult(ok=False, content="", error=err)

        # 70: не разрешаем один и тот же лист и в data, и в data_from_file.
        if from_file_sheets:
            if isinstance(data, dict):
                _dup = [str(sh) for sh in data.keys() if str(sh) in from_file_sheets]
            else:
                _dup = [sheet] if (data and sheet in from_file_sheets) else []
            if _dup:
                return ToolResult(
                    ok=False, content="",
                    error=(
                        "Лист(ы) " + ", ".join(repr(s) for s in _dup)
                        + " заданы и в data, и в data_from_file. "
                        "Для одного листа - что-то одно: либо data, "
                        "либо data_from_file (иначе данные теряются молча)."
                    ),
                )

        # Нормализация data: list -> {sheet: list}; dict -> как есть
        if isinstance(data, dict):
            data_by_sheet = dict(from_file_sheets)  # сначала из файлов
            for sh, rows in data.items():
                if not isinstance(rows, (list, tuple)):
                    return ToolResult(
                        ok=False, content="",
                        error=f"data[{sh!r}] должен быть списком строк, получено {type(rows).__name__}",
                    )
                data_by_sheet[str(sh)] = list(rows)
        else:
            data_by_sheet = dict(from_file_sheets)  # сначала из файлов
            if data:
                data_by_sheet[sheet] = list(data)

        # Плоские formulas (ячейка -> формула) относятся к листу `sheet`.
        # Если данные пришли словарём из ОДНОГО листа, а sheet остался
        # дефолтным "Sheet1" — формулы ушли бы в несуществующий лист:
        # файл записан, а формул в нём нет (модель получает ошибку и
        # переделывает шаг). Привязываем формулы к реальному листу.
        if (
            isinstance(data, dict)
            and len(data_by_sheet) == 1
            and formulas
            and not any(isinstance(v, dict) for v in formulas.values())
            and sheet not in data_by_sheet
        ):
            sheet = next(iter(data_by_sheet))

        # Правило 25: критерии SUMIFS/COUNTIFS/AVERAGEIFS — ссылки на ячейки, не литералы.
        # Если модель пишет SUMIFS(..., "Иванов", ...) — отчёт "залипает" на одном значении.
        # Возвращаем ok=False, чтобы модель переделала на ссылки (A2, B$1).
        if formulas:
            for sh_key, fdict in (
                formulas.items() if any(isinstance(v, dict) for v in formulas.values()) else [(sheet, formulas)]
            ):
                for cell, f in fdict.items():
                    is_heavy, hdetail = _formula_is_array_heavy(f)
                    if is_heavy:
                        return ToolResult(
                            ok=False, content="",
                            error=(
                                f"{sh_key}!{cell}: {hdetail}. "
                                f"Переделай без массивных формул: добавь в лист "
                                f"данных колонку-ключ и используй VLOOKUP/INDEX+MATCH "
                                f"по ключу, либо SUMIFS/COUNTIFS. Для 1000+ строк "
                                f"детализацию формулами не делай — только сводные."
                            ),
                        )
                    has_lit, detail = _formula_has_sumifs_literals(f)
                    if has_lit:
                        return ToolResult(
                            ok=False, content="",
                            error=(
                                f"{sh_key}!{cell}: {detail}. "
                                f"Критерии SUMIFS/COUNTIFS/AVERAGEIFS должны быть ссылками "
                                f"на ячейки (A2, B$1), не литералами. Переделай: критерий — "
                                f"ячейка заголовка pivot (A2 для строки, B$1 для колонки). "
                                f"Если нужен \"итого по всем\" — используй \"<>\" как оператор."
                            ),
                        )

        # Запрет .xlsm — openpyxl не сохраняет VBA
        if path.lower().endswith(".xlsm"):
            return ToolResult(
                ok=False,
                content="",
                error=(
                    "Запись .xlsm не поддерживается. openpyxl не создаёт "
                    "рабочие макросы. Сохрани как .xlsx."
                ),
            )

        # Срезаем префикс output/ только если safe_dir сам указывает на output.
        # При safe_dir="." (корень) path="output/foo.xlsx" должен остаться как есть.
        _sd_name = self.safe_dir.name.lower()
        if _sd_name == "output" and (
            path.lower().startswith("output/") or path.lower().startswith("output\\")
        ):
            path = path[7:].lstrip("/\\")

        target = (self.safe_dir / path).resolve()
        try:
            target.relative_to(self.safe_dir)
        except ValueError:
            return ToolResult(
                ok=False, content="", error=f"Запись разрешена только внутри {self.safe_dir}"
            )

        # Проверка: формулы ссылаются только на существующие листы data.
        # Иначе formulas вернёт "Worksheet DATA does not exist" и #REF!/0 вместо суммы.
        if formulas:
            ref_sheets: set[str] = set()
            for fdict in (
                formulas.values()
                if any(isinstance(v, dict) for v in formulas.values())
                else [formulas]
            ):
                for f in fdict.values():
                    ref_sheets |= _referenced_sheets(f)
            existing = {sh.lower() for sh in data_by_sheet}
            # При append листы уже могут быть в файле (напр. Data записан
            # через run_python по правилу 22, Pivot — через write_excel).
            # Валидатор должен их видеть, иначе модель застрянет между
            # правилом 22 и требованием data.
            if target.exists() and not overwrite:
                try:
                    import openpyxl as _opx
                    _wb = _opx.load_workbook(target, read_only=True)
                    existing |= {s.lower() for s in _wb.sheetnames}
                    _wb.close()
                except Exception:
                    pass
            missing = sorted(ref_sheets - existing)
            if missing:
                have_file = ""
                if target.exists() and not overwrite:
                    try:
                        import openpyxl as _opx2
                        _wb2 = _opx2.load_workbook(target, read_only=True)
                        have_file = f", в файле: {sorted(_wb2.sheetnames)}"
                        _wb2.close()
                    except Exception:
                        pass
                return ToolResult(
                    ok=False, content="",
                    error=(
                        f"формулы ссылаются на лист(ы) {missing}, которых нет ни в data "
                        f"({sorted(data_by_sheet)}), ни в существующем файле{have_file}. "
                        f"Либо добавь эти листы в data, либо запиши их в файл заранее "
                        f"(run_python по правилу 22) и вызови write_excel с append=True."
                        + _close_hint(missing, existing)
                    ),
                )

        try:
            import openpyxl
        except ImportError:
            return ToolResult(
                ok=False, content="", error="openpyxl не установлен (pip install openpyxl)"
            )

        try:
            _replaced = None
            if append and target.exists():
                wb = openpyxl.load_workbook(target)
                first = True
            elif replace_sheet and target.exists():
                wb = openpyxl.load_workbook(target)
                first = True
                _want = replace_sheet.lower()
                _actual = next((s for s in wb.sheetnames if s.lower() == _want), None)
                if _actual is not None:
                    _idx = wb.sheetnames.index(_actual)
                    del wb[_actual]
                    _replaced = _idx
            elif overwrite and target.exists():
                wb = openpyxl.Workbook()
                first = True
            else:
                wb = openpyxl.Workbook()
                first = True

            for sh, rows in data_by_sheet.items():
                _created = False
                if append and target.exists() and sh in wb.sheetnames:
                    # Дописываем в существующий лист, НЕ удаляя его.
                    ws = wb[sh]
                elif first and replace_sheet and not target.exists():
                    # replace_sheet на НОВОМ файле: заменять нечего — пишем
                    # в дефолтный лист книги, иначе рядом с данными остаётся
                    # пустой "Sheet" (лист-сирота, на который ссылаются формулы).
                    ws = wb.active
                    ws.title = sh
                    first = False
                elif first and not (append and target.exists()) and not replace_sheet:
                    ws = wb.active
                    ws.title = sh
                    first = False
                elif first and append and target.exists():
                    # B3: при append в существующий файл и дефолтном листе
                    # (Sheet1, модель лист не указала) — пишем в активный лист
                    # файла, а не создаём новый Sheet1 (иначе данные "теряются").
                    if sh == "Sheet1" and sh not in wb.sheetnames:
                        ws = wb.active
                    else:
                        ws = wb.create_sheet(sh)
                        _created = True
                    first = False
                elif first and _replaced is not None:
                    ws = wb.create_sheet(sh, index=_replaced)
                    _created = True
                    first = False
                else:
                    ws = wb.create_sheet(sh)
                    _created = True
                # B3: при append в существующий лист пропускаем строку-заголовок,
                # если она совпадает с ws[1] (с учётом strip) и после неё есть данные.
                if append and target.exists() and rows and ws.max_row >= 1:
                    header = [c.value for c in ws[1]]
                    first_row = list(rows[0]) if isinstance(rows[0], (list, tuple)) else [rows[0]]
                    def _norm(c):
                        return str(c).strip() if c is not None else ""
                    if [_norm(c) for c in first_row] == [_norm(c) for c in header] and len(rows) > 1:
                        rows = rows[1:]
                # Новый лист в openpyxl содержит пустую строку 1 —
                # удаляем её, чтобы данные начинались с строки 1
                # (иначе заголовок съезжает на 2, формулы A2 ломаются).
                if _created and ws.max_row == 1 and all(
                    c.value is None for c in ws[1]
                ):
                    ws.delete_rows(1)
                for row in rows:
                    if isinstance(row, (list, tuple)):
                        ws.append(list(row))
                    else:
                        ws.append([row])

            target.parent.mkdir(parents=True, exist_ok=True)
            wb.save(target)
            wb.close()
        except Exception as e:
            return ToolResult(
                ok=False, content="", error=f"Ошибка записи: {type(e).__name__}: {e}"
            )

        # formula_template: массовые формулы по шаблону.
        # Формат: {"sheet": "...", "columns": {"B": {"row_start": 2, "row_end": 3004, "template": "=VLOOKUP($A{row},...)"}}}
        # Разворачиваем в плоский {ячейка: формула} и сливаем с formulas.
        if formula_template:
            _tpl_sheet = formula_template.get("sheet")
            if not _tpl_sheet:
                return ToolResult(
                    ok=False, content="",
                    error=(
                        "formula_template без 'sheet': укажи лист, куда писать формулы, "
                        "например {\"sheet\": \"Сводная_Склады\", \"columns\": {...}}. "
                        "Иначе формулы уйдут на Sheet1 и потеряются."
                    ),
                )
            _tpl_cols = formula_template.get("columns") or {}
            if not isinstance(_tpl_cols, dict):
                return ToolResult(
                    ok=False, content="",
                    error="formula_template['columns'] должен быть dict: {колонка: {row_start, row_end, template}}",
                )
            _expanded: dict[str, str] = {}
            for col, spec in _tpl_cols.items():
                if not isinstance(spec, dict):
                    return ToolResult(
                        ok=False, content="",
                        error=f"formula_template['columns'][{col!r}] должен быть dict",
                    )
                tpl = spec.get("template", "")
                r0 = int(spec.get("row_start", 2))
                r1 = int(spec.get("row_end", r0))
                if not isinstance(tpl, str) or not tpl.startswith("="):
                    return ToolResult(
                        ok=False, content="",
                        error=f"formula_template[{col!r}].template должен начинаться с '='",
                    )
                if "{row}" not in tpl:
                    return ToolResult(
                        ok=False, content="",
                        error=(
                            f"formula_template[{col!r}].template должен содержать {{row}} "
                            f"(подстановка номера строки). Пример: "
                            f"{{\"sheet\": \"Лист\", \"columns\": "
                            f"{{\"B\": {{\"row_start\": 2, \"row_end\": 100, "
                            f"\"template\": \"=SUMIFS(Data!C:C, Data!A:A, A{{row}})\"}}}}}}. "
                            f"Без {{row}} шаблон не размножить по строкам."
                        ),
                    )
                for r in range(r0, r1 + 1):
                    _expanded[f"{col}{r}"] = tpl.replace("{row}", str(r))
            # Всегда собираем ВЛОЖЕННЫЙ dict {лист: {ячейка: формула}},
            # чтобы _normalize_formulas не отправил плоский dict на sheet (Sheet1).
            if formulas:
                if any(isinstance(v, dict) for v in formulas.values()):
                    formulas = dict(formulas)
                    formulas.setdefault(_tpl_sheet, {})
                    formulas[_tpl_sheet] = {**formulas[_tpl_sheet], **_expanded}
                else:
                    # плоский formulas относится к default_sheet (sheet), шаблон — к _tpl_sheet
                    _flat = {sheet: dict(formulas)} if sheet != _tpl_sheet else {}
                    _flat.setdefault(_tpl_sheet, {})
                    _flat[_tpl_sheet] = {**_flat.get(_tpl_sheet, {}), **_expanded}
                    formulas = _flat
            else:
                formulas = {_tpl_sheet: _expanded}

        # Пересчёт формул, если переданы
        recalc_info = ""
        if formulas:
            if formulas_mode not in ("values", "keep"):
                return ToolResult(
                    ok=False,
                    content="",
                    error=f"formulas_mode={formulas_mode!r}, ожидалось 'values' или 'keep'",
                )
            # Нормализация: плоский dict -> {sheet: dict}; вложенный -> как есть
            by_sheet = self._normalize_formulas(formulas, sheet)
            total_formulas = sum(len(f) for f in by_sheet.values())
            if formulas_mode == "values":
                for sh, fdict in by_sheet.items():
                    recalc_err = self._apply_formulas(target, sh, fdict)
                    if recalc_err:
                        return ToolResult(
                            ok=False,
                            content=f"Файл записан, но пересчёт формул не удался (лист {sh}): {recalc_err}",
                            error=recalc_err,
                        )
                recalc_info = f" (пересчитано формул: {total_formulas}, режим: values)"
            else:  # keep
                for sh, fdict in by_sheet.items():
                    write_err = self._write_formulas(target, sh, fdict)
                    if write_err:
                        return ToolResult(
                            ok=False,
                            content=f"Файл записан, но формулы не вписаны (лист {sh}): {write_err}",
                            error=write_err,
                        )
                recalc_info = (
                    f" (формулы записаны: {total_formulas} на {len(by_sheet)} лист(ах), "
                    f"режим: keep — Excel пересчитает при открытии)"
                )

        mode_info = " (append)" if append and target.exists() else ""
        cols_info = ""
        # Всегда показываем ИТОГОВЫЙ список листов файла: модель часто
        # ссылается на имена из исходных файлов (Sheet1), которых в новом
        # файле нет. Явный список — источник истины для формул.
        try:
            import openpyxl as _oxl0
            _wb0 = _oxl0.load_workbook(target, read_only=True)
            _sheets_now = list(_wb0.sheetnames)
            _wb0.close()
            cols_info += (
                "\n\n⚠️ ЛИСТЫ ФАЙЛА "
                "(это ВСЕ листы, других нет): "
                + ", ".join(_sheets_now)
                + ". В формулах используй "
                "ТОЛЬКО эти имена. "
                "Имена из исходных файлов "
                "(Sheet1, orders_in_transit и т.п.) в этом файле "
                "НЕ существуют."
            )
        except Exception:
            pass
        if data_from_file:
            # Подсказка модели: точные буквы колонок на записанных листах.
            # Факт 2026-10-26: модель путала D (Сумма) и E (Дата) из-за того,
            # что pandas в .head() показывает индекс — сдвиг на 1.
            try:
                import openpyxl as _oxl
                from openpyxl.utils import get_column_letter
                _wb = _oxl.load_workbook(target, read_only=True)
                parts = []
                for _sh_name in data_from_file:
                    if _sh_name in _wb.sheetnames:
                        _ws = _wb[_sh_name]
                        _header = [c.value for c in next(_ws.iter_rows(min_row=1, max_row=1))]
                        _cols = []
                        for _i, _h in enumerate(_header, 1):
                            if _h is not None:
                                _cols.append(f"{get_column_letter(_i)}={_h}")
                        parts.append(f"{_sh_name}: " + ", ".join(_cols))
                _wb.close()
                if parts:
                    cols_info = (
                        "\n\n\u26a0\ufe0f \u041a\u041e\u041b\u041e\u041d\u041a\u0418 "
                        "\u043d\u0430 \u0437\u0430\u043f\u0438\u0441\u0430\u043d\u043d\u044b\u0445 "
                        "\u043b\u0438\u0441\u0442\u0430\u0445 (\u0438\u0441\u043f\u043e\u043b\u044c\u0437\u0443\u0439 "
                        "\u0442\u043e\u0447\u043d\u044b\u0435 \u0431\u0443\u043a\u0432\u044b \u0434\u043b\u044f \u0444\u043e\u0440\u043c\u0443\u043b: "
                        "SUMIFS, COUNTIFS, VLOOKUP \u0438 \u0442.\u043f.; \u043d\u0435 \u0443\u0433\u0430\u0434\u044b\u0432\u0430\u0439):\n"
                        + "\n".join(parts)
                    )
            except Exception:
                pass
        return ToolResult(ok=True, content=f"Записано: {target}{mode_info}{recalc_info}{cols_info}")

    def _normalize_formulas(self, formulas: dict, default_sheet: str) -> dict:
        """Приводит formulas к виду {лист: {ячейка: формула}}.

        Плоский dict (значения — строки-формулы) -> один лист default_sheet.
        Вложенный dict (значения — dict) -> как есть.
        """
        if not formulas:
            return {}
        values = list(formulas.values())
        nested = any(isinstance(v, dict) for v in values)
        if not nested:
            return {default_sheet: dict(formulas)}
        result = {}
        for sh, fdict in formulas.items():
            if not isinstance(fdict, dict):
                raise ValueError(
                    f"formulas: для листа {sh!r} ожидался dict ячеек, "
                    f"получено {type(fdict).__name__}"
                )
            result[sh] = dict(fdict)
        return result

    _XLWS_FUNCS = ("FILTER", "UNIQUE", "SORT", "SORTBY", "SEQUENCE", "RANDARRAY")

    _XLFN_FUNCS = (
        "XLOOKUP", "XMATCH", "MAXIFS", "MINIFS", "IFS", "SWITCH", "IFNA",
        "TEXTJOIN", "CONCAT", "TEXTBEFORE", "TEXTAFTER", "TEXTSPLIT",
        "TOROW", "TOCOL", "WRAPROWS", "WRAPCOLS", "CHOOSECOLS", "CHOOSEROWS",
        "TAKE", "DROP", "EXPAND", "HSTACK", "VSTACK",
        "MAP", "REDUCE", "SCAN", "BYROW", "BYCOL", "MAKEARRAY", "LAMBDA",
    )

    @classmethod
    def _normalize_xlfn(cls, formula: str) -> str:
        """Добавляет _xlfn. перед новыми функциями, если его нет."""
        for fn in cls._XLFN_FUNCS:
            pattern = r"(?<![_\w.])" + fn + r"(?=\s*\()"
            repl = "_xlfn." + fn
            # IGNORECASE: модель пишет xlookup()/filter() строчными —
            # без флага такие формулы оставались не нормализованными.
            formula = re.sub(pattern, repl, formula, flags=re.IGNORECASE)
            formula = formula.replace("_xlfn._xlfn.", "_xlfn.")
        return formula


    _IF_AGG_FUNCS = ("MEDIAN", "SUM", "AVERAGE", "MAX", "MIN", "COUNT")

    _FORBIDDEN_FUNCS = ("LET", "AGGREGATE")

    @classmethod
    def _formula_has_forbidden(cls, formula: str) -> tuple[bool, str]:
        """True, если формула содержит функцию, которую не пересчитывает formulas."""
        for fn in cls._FORBIDDEN_FUNCS:
            if re.search(r"\b" + fn + r"\s*\(", formula, flags=re.IGNORECASE):
                return True, fn
        return False, ""


    @classmethod
    def _formula_has_if_array(cls, formula: str) -> tuple[bool, str]:
        """True, если внутри агрегата стоит IF(...) с диапазоном (двоеточие в условии).

        Такая конструкция не пересчитывается библиотекой formulas (возвращает #NUM!),
        файл формально не битый, но проверка/клиент значений не увидят.
        """
        for agg in cls._IF_AGG_FUNCS:
            # ищем АГРЕГАТ(...IF(
            pat = r"\b" + agg + r"\s*\([^()]*?\bIF\s*\("
            for m in re.finditer(pat, formula, flags=re.IGNORECASE):
                start = m.end()
                # взять содержимое IF(...) до сбалансированной скобки
                depth = 1
                i = start
                while i < len(formula) and depth > 0:
                    ch = formula[i]
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                    i += 1
                inner = formula[start:i-1]
                # условие — до первой запятой на верхнем уровне
                depth = 0
                cond_end = len(inner)
                for j, ch in enumerate(inner):
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                    elif ch == "," and depth == 0:
                        cond_end = j
                        break
                cond = inner[:cond_end]
                if ":" in cond:
                    return True, agg
        return False, ""


    @classmethod
    def _formula_has_array_criteria(cls, formula: str) -> tuple[bool, str]:
        """True, если в COUNTIFS/SUMIFS/AVERAGEIFS критерий — диапазон, а не ячейка.

        COUNTIFS/SUMIFS/AVERAGEIFS принимают критерий ТОЛЬКО как скаляр
        (A2, $B$1). Диапазон (A:A, A2:A100) — синтаксически невалиден,
        Excel при открытии удаляет такую формулу ("восстанавливает" файл).
        """
        if not isinstance(formula, str):
            return False, ""
        func_re = _re.compile(r"\b(SUMIFS|COUNTIFS|AVERAGEIFS)\s*\(", _re.IGNORECASE)
        # аргумент-критерий: A:A, $A$1:$A$100, Лист!A:A, 'Лист 1'!A:A
        range_re = _re.compile(
            r"(?:'[^']+'|[A-Za-zА-Яа-я_][\w.]*)!\$?[A-Z]{1,3}\$?\d*:\$?[A-Z]{1,3}\$?\d*"
            r"|\$?[A-Z]{1,3}\$?\d*:\$?[A-Z]{1,3}\$?\d*"
        )
        for m in func_re.finditer(formula):
            # найти содержимое функции до сбалансированной скобки
            start = m.end()
            depth = 1
            i = start
            while i < len(formula) and depth > 0:
                ch = formula[i]
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                i += 1
            inner = formula[start:i-1]
            # разбить по запятым верхнего уровня
            args = []
            depth = 0
            cur = []
            for ch in inner:
                if ch == "(":
                    depth += 1
                    cur.append(ch)
                elif ch == ")":
                    depth -= 1
                    cur.append(ch)
                elif ch == "," and depth == 0:
                    args.append("".join(cur).strip())
                    cur = []
                else:
                    cur.append(ch)
            if cur:
                args.append("".join(cur).strip())
            # COUNTIFS(crit_range1, crit1, crit_range2, crit2, ...) — критерии на 1,3,5...
            # SUMIFS(sum_range, crit_range1, crit1, ...) — критерии на 2,4,6...
            # AVERAGEIFS как SUMIFS.
            fn_upper = m.group(1).upper()
            start = 1 if fn_upper == "COUNTIFS" else 2
            for idx in range(start, len(args), 2):
                crit = args[idx]
                # пропускаем литералы и операторы ("да", ">0", "<>")
                if crit.startswith('"'):
                    continue
                if range_re.fullmatch(crit):
                    return True, m.group(1).upper()
        return False, ""

    @classmethod
    def _formula_has_cross_sheet_sumifs(cls, formula: str) -> tuple[bool, str]:
        """True, если в SUMIFS/COUNTIFS/AVERAGEIFS sum_range и criteria_range на разных листах.

        SUMIFS не соединяет два листа по ключу. Data_Stock!C:C и Data_Products!C:C —
        разные листы, результат #VALUE!/мусор. Нужен merge в run_python (правило 21a).
        """
        if not isinstance(formula, str):
            return False, ""
        func_re = _re.compile(r"\b(SUMIFS|COUNTIFS|AVERAGEIFS)\s*\(", _re.IGNORECASE)
        sheet_re = _re.compile(r"(?:'([^']+)'|([A-Za-zА-Яа-я_][\w.]*))!")
        for m in func_re.finditer(formula):
            start = m.end()
            depth = 1
            i = start
            while i < len(formula) and depth > 0:
                ch = formula[i]
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                i += 1
            inner = formula[start:i-1]
            args = []
            depth = 0
            cur = []
            for ch in inner:
                if ch == "(":
                    depth += 1
                    cur.append(ch)
                elif ch == ")":
                    depth -= 1
                    cur.append(ch)
                elif ch == "," and depth == 0:
                    args.append("".join(cur).strip())
                    cur = []
                else:
                    cur.append(ch)
            if cur:
                args.append("".join(cur).strip())
            if len(args) < 3:
                continue
            sheets = set()
            for a in args:
                sm = sheet_re.match(a)
                if sm:
                    sheets.add((sm.group(1) or sm.group(2) or "").strip().lower())
            if len(sheets) > 1:
                return True, m.group(1).upper()
        return False, ""

    @classmethod
    def _normalize_xlws(cls, formula: str) -> str:
        """Добавляет префикс _xlfn._xlws. перед динамическими функциями, если его нет."""
        for fn in cls._XLWS_FUNCS:
            pattern = r"(?<![_\w.])" + fn + r"(?=\s*\()"
            repl = "_xlfn._xlws." + fn
            formula = re.sub(pattern, repl, formula, flags=re.IGNORECASE)
            formula = formula.replace("_xlfn._xlws._xlfn._xlws.", "_xlfn._xlws.")
        return formula

    @classmethod
    def _is_dynamic_array(cls, formula: str) -> bool:
        up = formula.upper()
        for fn in cls._XLWS_FUNCS:
            if re.search(r"(?<![_\w.])" + fn + r"(?=\s*\()", formula, re.IGNORECASE):
                return True
            if ("_xlfn._xlws." + fn) in up:
                return True
            # 38: уже нормализованный _xlfn.FILTER (без _xlws.) — тоже динамика.
            if ("_xlfn." + fn) in up:
                return True
        return False

    def _write_formulas(self, target: Path, sheet: str, formulas: dict) -> str | None:
        """Записывает формулы в файл без пересчёта. Для режима keep."""
        try:
            import openpyxl
        except ImportError as e:
            return f"зависимость не установлена: {e}"
        try:
            wb = openpyxl.load_workbook(target)
            actual_sheet = next(
                (s for s in wb.sheetnames if s.lower() == sheet.lower()), None
            )
            if actual_sheet is None:
                names = ", ".join(wb.sheetnames)
                wb.close()
                return f"лист '{sheet}' не найден (есть: {names})"
            ws = wb[actual_sheet]
            from openpyxl.worksheet.formula import ArrayFormula
            for cell_ref, formula in formulas.items():
                # Терпим ключ с именем листа ("Лист!C2"): отрезаем префикс.
                if isinstance(cell_ref, str) and "!" in cell_ref:
                    _pref, _cell = cell_ref.rsplit("!", 1)
                    if _pref.strip("'").lower() == str(actual_sheet).lower():
                        cell_ref = _cell
                if not isinstance(formula, str) or not formula.startswith("="):
                    wb.close()
                    return f"формула для {cell_ref} должна быть строкой, начинающейся с '='"
                has_forbidden, fn_name = self._formula_has_forbidden(formula)
                if has_forbidden:
                    wb.close()
                    return (
                        f"формула содержит {fn_name}() — библиотека formulas её не "
                        f"пересчитывает (ячейка {cell_ref}). Перепиши без {fn_name}: "
                        f"MAXIFS/MINIFS/SUMIFS (поддерживаются), INDEX/MATCH/IF "
                        f"(с ArrayFormula), или SUMPRODUCT."
                    )
                # Массивные формулы (CHOOSE({...}), A:A&B:B, SUMPRODUCT с делением)
                # проверяются и здесь: formula_template разворачивается уже после
                # общей валидации и раньше проходил мимо неё.
                is_heavy, hdetail = _formula_is_array_heavy(formula)
                if is_heavy:
                    wb.close()
                    return (
                        f"формула для {cell_ref} массивная: {hdetail}. "
                        f"Excel удалит её при открытии. Сделай колонку-ключ в "
                        f"run_python и используй SUMIFS/VLOOKUP по ней."
                    )
                has_if_arr, agg = self._formula_has_if_array(formula)
                if has_if_arr:
                    wb.close()
                    return (
                        f"формула {agg}(IF(...)) с диапазоном в условии не "
                        f"пересчитывается библиотекой formulas (ячейка {cell_ref}). "
                        f"Используй {agg}(FILTER(диапазон, условие)) или AGGREGATE/SUMPRODUCT."
                    )
                has_arr_crit, fn_arr = self._formula_has_array_criteria(formula)
                if has_arr_crit:
                    wb.close()
                    return (
                        f"формула {fn_arr} с диапазоном-критерием (ячейка {cell_ref}). "
                        f"Критерий {fn_arr} должен быть ОДНОЙ ячейкой (A2, $B$1), не диапазоном "
                        f"(A:A, A2:A100). Excel удаляет такие формулы при открытии "
                        f"(\"восстанавливает\" файл). Замени диапазон на ячейку-заголовок "
                        f"pivot или на ссылку ($A2)."
                    )
                has_cross, fn_cross = self._formula_has_cross_sheet_sumifs(formula)
                if has_cross:
                    wb.close()
                    return (
                        f"формула {fn_cross} ссылается на РАЗНЫЕ листы в sum_range и "
                        f"criteria_range (ячейка {cell_ref}). {fn_cross} не соединяет листы "
                        f"по ключу — Excel даст #VALUE!. Сначала сделай merge в run_python "
                        f"(Data_Stock.merge(Data_Products[[\'Код\',\'Группа\']], on=\'Код\')) "
                        f"и сохрани в CSV уже с нужной колонкой, потом пиши формулы."
                    )
                # Синтаксис: баланс скобок.
                if formula.count("(") != formula.count(")"):
                    wb.close()
                    return (
                        f"формула для {cell_ref} синтаксически неверна: несбалансированные "
                        f"скобки (открывающих {formula.count(chr(40))}, закрывающих {formula.count(chr(41))}). "
                        f"Excel удалит такую формулу при открытии. Исправь формулу."
                    )
                # Синтаксис: минимум аргументов в SUMIFS/COUNTIFS/AVERAGEIFS.
                _fn_re = re.compile(r"\b(SUMIFS|COUNTIFS|AVERAGEIFS)\s*\(", _re.IGNORECASE)
                for _m in _fn_re.finditer(formula):
                    _start = _m.end()
                    _depth = 1
                    _i = _start
                    while _i < len(formula) and _depth > 0:
                        if formula[_i] == "(":
                            _depth += 1
                        elif formula[_i] == ")":
                            _depth -= 1
                        _i += 1
                    _inner = formula[_start:_i-1]
                    _args = 0
                    _d = 0
                    for _ch in _inner:
                        if _ch == "(":
                            _d += 1
                        elif _ch == ")":
                            _d -= 1
                        elif _ch == "," and _d == 0:
                            _args += 1
                    if _inner.strip():
                        _args += 1
                    _fn_up = _m.group(1).upper()
                    _min = 2 if _fn_up == "COUNTIFS" else 3
                    if _args < _min:
                        wb.close()
                        return (
                            f"формула {_fn_up} с {_args} аргумент(ами) для {cell_ref} — "
                            f"нужно минимум {_min}. Excel удалит такую формулу при открытии. "
                            f"Пример: =SUMIFS(Диапазон_суммы, Диапазон_критерия, Критерий)."
                        )
                if self._is_dynamic_array(formula):
                    normalized = self._normalize_xlws(formula)
                    ws[cell_ref] = ArrayFormula(cell_ref, normalized)
                    continue
                formula = self._normalize_xlfn(formula)
                ws[cell_ref] = formula
            wb.save(target)
            wb.close()
            return None
        except Exception as e:
            return f"запись формул: {type(e).__name__}: {e}"

    def _apply_formulas(self, target: Path, sheet: str, formulas: dict) -> str | None:
        """Пересчитывает формулы через formulas и заменяет их на значения.

        Возвращает None при успехе, строку с ошибкой при неудаче.

        formulas сам справляется с любым регистром листов и ссылок,
        поэтому апперкейс не нужен. Ключи solution — всегда с именем листа
        в верхнем регистре, значения — numpy-массив [[val]].
        """
        try:
            import openpyxl
            import formulas as fml
            from openpyxl.worksheet.formula import ArrayFormula
        except ImportError as e:
            return f"зависимость не установлена: {e}"

        # --- 1. Запись формул ---------------------------------------------
        try:
            wb = openpyxl.load_workbook(target)
            actual_sheet = next(
                (s for s in wb.sheetnames if s.lower() == sheet.lower()), None
            )
            if actual_sheet is None:
                names = ", ".join(wb.sheetnames)
                wb.close()
                return f"лист '{sheet}' не найден (есть: {names})"
            ws = wb[actual_sheet]
            for cell_ref, formula in formulas.items():
                if not isinstance(formula, str) or not formula.startswith("="):
                    wb.close()
                    return f"формула для {cell_ref} должна быть строкой, начинающейся с '='"
                is_heavy, hdetail = _formula_is_array_heavy(formula)
                if is_heavy:
                    wb.close()
                    return f"формула для {cell_ref} массивная: {hdetail}"
                if self._is_dynamic_array(formula):
                    _norm = self._normalize_xlws(formula)
                    ws[cell_ref] = ArrayFormula(cell_ref, _norm)
                    continue
                ws[cell_ref] = self._normalize_xlfn(formula)
            wb.save(target)
            wb.close()
        except Exception as e:
            return f"запись формул: {type(e).__name__}: {e}"

        # --- 1b. Проверка: все листы, на которые ссылаются формулы, есть в wb ---
        # formulas на несуществующем листе молча возвращает 0.0, а не #REF!,
        # поэтому ловим ДО пересчёта. Иначе 0.0 пройдёт проверку шага 5
        # (isinstance str and startswith("#") его не поймает).
        try:
            wb = openpyxl.load_workbook(target, read_only=True)
            all_sheets = {s.lower() for s in wb.sheetnames}
            wb.close()
        except Exception as e:
            return f"чтение листов перед пересчётом: {type(e).__name__}: {e}"

        ref_sheets: set[str] = set()
        for formula in formulas.values():
            ref_sheets |= _referenced_sheets(formula)
        missing = sorted(ref_sheets - all_sheets)
        if missing:
            return (
                f"формулы ссылаются на лист(ы) {missing}, которых нет в файле "
                f"(есть: {sorted(all_sheets)})"
            )

        # --- 2. Пересчёт через formulas ----------------------------------
        try:
            xl_model = fml.ExcelModel().loads(str(target)).finish()
            solution = xl_model.calculate()
        except Exception as e:
            return f"пересчёт formulas: {type(e).__name__}: {e}"

        # --- 3. Достать значения -----------------------------------------
        fname = target.name
        sheet_upper = sheet.upper()
        resolved: dict[str, object] = {}
        for cell_ref in formulas:
            key = f"'[{fname}]{sheet_upper}'!{cell_ref.upper()}"
            if key not in solution:
                return f"formulas не вернул ключ {key!r}"
            raw = solution[key].value
            # B2: formulas может вернуть скаляр вместо массива [[val]].
            # Тогда raw[0][0] падает — извлекаем безопасно.
            if hasattr(raw, "shape"):
                if getattr(raw, "size", 1) == 0:
                    return f"пустой результат в {key!r}"
                _arr = raw
                while hasattr(_arr, "shape") and getattr(_arr, "ndim", 0) > 0 and _arr.shape[0] == 1 and _arr.ndim > 2:
                    _arr = _arr[0]
                try:
                    val = _arr[0][0] if getattr(_arr, "ndim", 0) >= 2 else _arr.flat[0]
                except (IndexError, TypeError):
                    return f"не удалось извлечь значение из {key!r}: {raw!r}"
            elif isinstance(raw, (list, tuple)):
                if len(raw) == 0:
                    return f"пустой результат в {key!r}"
                first = raw[0]
                val = first[0] if isinstance(first, (list, tuple)) and len(first) > 0 else first
            else:
                val = raw
            # Ошибка формулы (#REF!, #DIV/0!, #VALUE!): не пишем её в файл.
            # Если бы записали, шаг 5 поймал бы, но файл уже перезаписан.
            if isinstance(val, str) and val.startswith("#"):
                return (
                    f"формула в {cell_ref} вернула ошибку {val} "
                    f"(проверь диапазон/лист)"
                )
            # numpy scalar → python scalar
            try:
                val = val.item()
            except AttributeError:
                pass
            resolved[cell_ref] = val

        # --- 4. Замена формул на значения --------------------------------
        try:
            wb = openpyxl.load_workbook(target)
            actual_sheet = next(
                (s for s in wb.sheetnames if s.lower() == sheet.lower()), None
            )
            if actual_sheet is None:
                wb.close()
                return f"лист '{sheet}' потерян"
            ws = wb[actual_sheet]
            for cell_ref, val in resolved.items():
                ws[cell_ref] = val
            wb.save(target)
            wb.close()
        except Exception as e:
            return f"замена формул на значения: {type(e).__name__}: {e}"

        # --- 5. Проверка -------------------------------------------------
        try:
            wb = openpyxl.load_workbook(target, data_only=True)
            actual_sheet = next(
                (s for s in wb.sheetnames if s.lower() == sheet.lower()), None
            )
            ws = wb[actual_sheet]
            empty = []
            errors = []
            for c in formulas:
                val = ws[c].value
                if val is None:
                    empty.append(c)
                elif isinstance(val, str) and val.startswith("#"):
                    errors.append(f"{c}={val}")
            wb.close()
            if empty:
                return f"после пересчёта пустые значения в: {', '.join(empty)}"
            if errors:
                return f"ошибки формул: {', '.join(errors)}"
        except Exception as e:
            return f"проверка результата: {type(e).__name__}: {e}"

        return None


# ----------------------------------------------------------------- read_csv

class ReadCsvTool(BaseTool):
    """Читает CSV-файл и возвращает заголовки + первые строки."""

    name = "read_csv"
    description = (
        "Прочитать CSV. Аргументы: path (строка), "
        "delimiter (опционально, по умолчанию ','), max_rows (по умолчанию 20)."
    )

    def run(self, path: str = "", delimiter: str = ",", max_rows: int = 20, **_) -> ToolResult:
        if not path:
            return ToolResult(ok=False, content="", error="path не задан")

        p = Path(path)
        if not p.exists():
            return ToolResult(ok=False, content="", error=f"Файл не найден: {path}")
        if not p.is_file():
            return ToolResult(ok=False, content="", error=f"Не файл: {path}")

        # Пробуем разные кодировки
        text = None
        for enc in ("utf-8", "utf-8-sig", "cp1251", "latin-1"):
            try:
                text = p.read_text(encoding=enc)
                break
            except UnicodeDecodeError:
                continue

        if text is None:
            return ToolResult(
                ok=False, content="", error="Не удалось прочитать файл ни в одной кодировке"
            )

        lines = text.splitlines()

        # Автоопределение разделителя, если delimiter не задан явно (или ",").
        effective_delim = delimiter
        if delimiter in (",", "", None) and lines:
            head = lines[0]
            counts = {d: head.count(d) for d in (",", ";", "\t", "|")}
            best = max(counts, key=counts.get)
            if counts[best] > 0:
                effective_delim = best

        result = [
            f"Файл: {p.name}",
            f"Всего строк: {len(lines)}",
            f"Разделитель: {effective_delim!r}",
            "",
        ]

        for i, line in enumerate(lines[:max_rows]):
            if effective_delim in (",", ";", "|") or effective_delim == "\t":
                parts = line.split(effective_delim)
                if len(parts) > 1:
                    result.append(" | ".join(parts))
                else:
                    result.append(line)
            else:
                result.append(line)

        if len(lines) > max_rows:
            result.append(f"... (показано {max_rows} из {len(lines)})")

        return ToolResult(ok=True, content="\n".join(result))


# ---------------------------------------------------------------- run_python

class RunPythonTool(BaseTool):
    """Запускает Python-скрипт в sandbox: timeout 60 сек, cwd — корень проекта."""

    name = "run_python"
    description = (
        "Запустить Python-код. Аргументы: code (строка с кодом). "
        "Timeout 60 секунд. Рабочая директория — корень проекта (D:\\Агент). "
        "Входные файлы (sales_q1.xlsx и т.п.) — по имени, без префиксов. "
        "Чтение .xlsm/.xlsx 10k+ строк через pd.read_excel может занять 10–20 сек — "
        "это нормально, не паникуй и не перебирай пути. "
        "Писать результаты — в output/ явно (например, 'output/report.xlsx')."
    )

    def __init__(self, safe_dir: str = "output", timeout: int = 60):
        self.output_dir = Path(safe_dir).resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        # cwd для subprocess — корень проекта (родитель output/)
        self.work_dir = self.output_dir.parent
        self.timeout = timeout

    def run(self, code: str = "", **_) -> ToolResult:
        if not code:
            return ToolResult(ok=False, content="", error="code не задан")

        # Shim: подменяет 'python' на sys.executable в subprocess.run.
        # На Windows иначе подхватывается Store-alias без pandas.
        shim = (
            "import subprocess as _sp, sys as _sys\n"
            "_real_run = _sp.run\n"
            "def _patched_run(cmd, *a, **kw):\n"
            "    if isinstance(cmd, (list, tuple)) and cmd:\n"
            "        if cmd[0] in ('python', 'python.exe', 'python3', 'python3.exe'):\n"
            "            cmd = [_sys.executable] + list(cmd[1:])\n"
            "    return _real_run(cmd, *a, **kw)\n"
            "_sp.run = _patched_run\n"
            "_real_popen = _sp.Popen\n"
            "def _patched_popen(cmd, *a, **kw):\n"
            "    if isinstance(cmd, (list, tuple)) and cmd:\n"
            "        if cmd[0] in ('python', 'python.exe', 'python3', 'python3.exe'):\n"
            "            cmd = [_sys.executable] + list(cmd[1:])\n"
            "    return _real_popen(cmd, *a, **kw)\n"
            "_sp.Popen = _patched_popen\n"
            "import pandas as _pd\n"
            "_real_read_excel = _pd.read_excel\n"
            "def _clean_read_excel(*a, **kw):\n"
            "    res = _real_read_excel(*a, **kw)\n"
            "    import pandas as _pd2\n"
            "    from agent.tools.data import normalize_df\n"
            "    if isinstance(res, dict):\n"
            "        return {k: (normalize_df(v) if isinstance(v, _pd2.DataFrame) else v) for k, v in res.items()}\n"
            "    if isinstance(res, _pd2.DataFrame):\n"
            "        return normalize_df(res)\n"
            "    return res\n"
            "_pd.read_excel = _clean_read_excel\n"
        )

        # Пишем во временный файл в output/ (виден, удаляется в finally)
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", dir=self.output_dir, delete=False, encoding="utf-8"
        ) as f:
            # Корень проекта в sys.path: иначе "from agent.tools import ..."
            # в run_python падает ModuleNotFoundError: No module named 'agent'
            # (sys.path[0] = каталог скрипта output/, а не корень). С корнем
            # модель получает точную ошибку: ImportError: cannot import name
            # 'write_excel' from 'agent.tools' — write_excel это Tool, не функция.
            f.write(
                # sys.path ДО shim: shim импортирует agent.tools.data (read_excel_clean)
                "import sys as _sys\n"
                + "_sys.path.insert(0, " + repr(str(self.work_dir)) + ")\n"
                + shim
                + "\n"
                + code.lstrip()
                + "\n"
            )
            script_path = Path(f.name)

        # Окружение: UTF-8 и venv в PATH
        import os
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        venv_scripts = Path(sys.executable).parent
        env["PATH"] = str(venv_scripts) + os.pathsep + env.get("PATH", "")

        # run_python: снимок output/*.xlsx ДО выполнения.
        # Новые книги — удаляем (обход валидатора), ИЗМЕНЁННЫЕ — откатываем
        # из снимка: раньше модель портила готовый отчёт/макрос, а сообщение
        # врало «НЕ изменены». Для .xlsm это ещё и потеря VBA-проекта.
        _xl_globs = ("*.xlsx", "*.xlsm", "*.xlsb")
        # Снимок кладём внутрь output/ (а не в системный TEMP): каталог от
        # tempfile.mkdtemp() создаётся с правами 0700 и в restricted-окружениях
        # может оказаться недоступен для записи. Имя уникальное, удаляется
        # в finally.
        _backup_dir = self.output_dir / (
            f"._rp_backup_{os.getpid()}_{uuid.uuid4().hex[:8]}"
        )
        try:
            _backup_dir.mkdir(parents=True, exist_ok=False)
        except OSError:
            _backup_dir = None
        _xlsx_before: dict[str, tuple[float, Path]] = {}
        if _backup_dir is not None:
            try:
                for _g in _xl_globs:
                    for _p in self.output_dir.glob(_g):
                        try:
                            _bak = _backup_dir / _p.name
                            shutil.copy2(_p, _bak)
                            _xlsx_before[_p.name] = (_p.stat().st_mtime, _bak)
                        except OSError:
                            continue
            except OSError:
                pass

        def _restore_books() -> tuple[list[str], list[str]]:
            """Удаляет новые книги и откатывает изменённые из снимка."""
            removed: list[str] = []
            restored: list[str] = []
            if _backup_dir is None:
                return removed, restored
            try:
                for _g in _xl_globs:
                    for _p in self.output_dir.glob(_g):
                        _prev = _xlsx_before.get(_p.name)
                        if _prev is None:
                            # Файл создан этим запуском — обход валидатора.
                            _p.unlink()
                            removed.append(_p.name)
                        elif _p.stat().st_mtime > _prev[0]:
                            # Файл был раньше, модель его перезаписала.
                            # Возвращаем снимок: готовый отчёт не теряем
                            # и не оставляем полу-испорченный .xlsm.
                            shutil.copy2(_prev[1], _p)
                            restored.append(_p.name)
            except OSError:
                pass
            return removed, restored

        try:
            proc = subprocess.run(
                [sys.executable, "-X", "utf8", str(script_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                cwd=str(self.work_dir),
                env=env,
            )

            _removed_xlsx, _restored_xlsx = _restore_books()
            if _removed_xlsx or _restored_xlsx:
                parts = []
                if _removed_xlsx:
                    parts.append(
                        "новые .xlsx/.xlsm/.xlsb удалены (обход валидатора): "
                        + ", ".join(sorted(_removed_xlsx))
                    )
                if _restored_xlsx:
                    parts.append(
                        "изменённые .xlsx/.xlsm/.xlsb откатаны из снимка "
                        "(изменения run_python отменены): "
                        + ", ".join(sorted(_restored_xlsx))
                    )
                return ToolResult(
                    ok=False,
                    content="",
                    error=(
                        "run_python не должен писать финальный .xlsx/.xlsm/.xlsb в output/. "
                        + "; ".join(parts) + ". "
                        "Используй Action: write_excel (data, data_from_file "
                        "или append=True) — он валидирует формулы и пишет "
                        "ArrayFormula."
                    ),
                )

            output_parts = []
            if proc.stdout:
                output_parts.append(f"STDOUT:\n{proc.stdout}")
            if proc.stderr:
                output_parts.append(f"STDERR:\n{proc.stderr}")
            output_parts.append(f"Return code: {proc.returncode}")

            content = "\n\n".join(output_parts) if output_parts else "(пустой вывод)"
            if proc.returncode != 0:
                err = (proc.stderr or "").strip() or f"exit code {proc.returncode}"
                return ToolResult(ok=False, content=content, error=err[:500])
            return ToolResult(ok=True, content=content)

        except subprocess.TimeoutExpired:
            # Модель могла успеть записать полу-готовую книгу до таймаута.
            _restore_books()
            return ToolResult(
                ok=False, content="", error=f"Таймаут {self.timeout} сек"
            )
        except Exception as e:
            return ToolResult(
                ok=False, content="", error=f"Ошибка запуска: {type(e).__name__}: {e}"
            )
        finally:
            try:
                script_path.unlink()
            except Exception:
                pass
            if _backup_dir is not None:
                shutil.rmtree(_backup_dir, ignore_errors=True)
