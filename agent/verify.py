"""Проверяльщик готового отчёта.

Что делает:
  * открывает книгу и проверяет, что она цела;
  * ищет ячейки с ошибками (#REF!, #NAME?, #VALUE!, #DIV/0!, #NUM!, #N/A);
  * пересчитывает формулы прямо по данным листов (без Excel):
    SUM, COUNT, COUNTIF, COUNTIFS, SUMIF, SUMIFS;
  * проверяет, что «Итого» равно сумме слагаемых в строке;
  * если есть паспорт задачи (contract) — сверяет контрольные числа
    с эталоном (expected.json) и объясняет, что именно не сошлось.

Паспорт задачи (JSON):
{
  "output": "output/report.xlsx",
  "expected": "tests/expected.json",
  "metrics": {
    "r1": {"cell": "Сводная_Группы!E2"},
    "n_sku": {"sheet": "Data_ProductCards", "count_rows": true},
    "n_active": {"sheet": "Data_ActiveMatrix",
                 "count_rows_where": {"column": "Активна", "equals": "да"}}
  }
}
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
from openpyxl.utils import column_index_from_string

ERROR_TOKENS = ("#REF!", "#NAME?", "#VALUE!", "#DIV/0!", "#NUM!", "#N/A", "#NULL!")
_MAX_RANGE_ROWS = 200_000


class Unsupported(Exception):
    """Формула, которую проверяльщик не умеет считать."""


def _split_args(text: str) -> list[str]:
    out, cur, depth, quote = [], [], 0, False
    for ch in text:
        if ch == '"':
            quote = not quote
        if not quote:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 0:
                out.append("".join(cur).strip())
                cur = []
                continue
        cur.append(ch)
    if cur:
        out.append("".join(cur).strip())
    return out


def _to_number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip().replace(",", "."))
        except ValueError:
            return None
    return None


class _Book:
    """Книга с ленивым пересчётом формул."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.wb = openpyxl.load_workbook(self.path, data_only=False)
        self.unsupported: list[str] = []
        self._memo: dict[tuple[str, str], object] = {}
        self._ranges: dict[tuple[str, str], list] = {}

    def close(self) -> None:
        try:
            self.wb.close()
        except Exception:
            pass

    def sheet(self, name: str):
        if name in self.wb.sheetnames:
            return self.wb[name]
        for s in self.wb.sheetnames:
            if s.lower() == str(name).lower():
                return self.wb[s]
        raise KeyError(f"лист {name!r} не найден")

    # ---------- значения ----------

    def value(self, sheet: str, coord: str):
        key = (str(sheet).lower(), str(coord).replace("$", "").upper())
        if key in self._memo:
            return self._memo[key]
        ws = self.sheet(sheet)
        raw = ws[coord].value
        if isinstance(raw, str) and raw.startswith("="):
            try:
                val = self._eval(raw, sheet)
            except Unsupported as e:
                self.unsupported.append(str(e))
                val = None
            except Exception as e:  # битая формула
                self.unsupported.append(f"{coord}: {type(e).__name__}: {e}")
                val = None
        else:
            val = raw
        self._memo[key] = val
        return val

    def range_values(self, ref: str, current_sheet: str) -> list:
        ref = ref.strip()
        if "!" in ref:
            sheet, rng = ref.rsplit("!", 1)
            sheet = sheet.strip().strip("'")
        else:
            sheet, rng = current_sheet, ref
        rng = rng.replace("$", "").strip()
        cache_key = (sheet.lower(), rng.upper())
        if cache_key in self._ranges:
            return self._ranges[cache_key]
        m = re.fullmatch(r"([A-Za-z]{1,3})(\d+)?:([A-Za-z]{1,3})(\d+)?", rng)
        if not m:
            raise Unsupported(f"диапазон {ref}")
        c1, r1, c2, r2 = m.groups()
        ws = self.sheet(sheet)
        start = int(r1) if r1 else 1
        end = int(r2) if r2 else ws.max_row
        if c1.upper() == c2.upper():
            cols = [c1.upper()]
        else:
            cols = [
                openpyxl.utils.get_column_letter(i)
                for i in range(
                    column_index_from_string(c1.upper()),
                    column_index_from_string(c2.upper()) + 1,
                )
            ]
        if (end - start + 1) * len(cols) > _MAX_RANGE_ROWS:
            raise Unsupported(f"слишком большой диапазон {ref}")
        values = [
            self.value(sheet, f"{col}{r}") for r in range(start, end + 1) for col in cols
        ]
        self._ranges[cache_key] = values
        return values

    # ---------- формулы ----------

    def _criteria_mask(self, values: list, crit, current_sheet: str) -> list[bool]:
        op = "="
        target = crit
        if isinstance(crit, str):
            c = crit.strip()
            if c.startswith('"') and c.endswith('"') and len(c) >= 2:
                c = c[1:-1]
            elif re.fullmatch(r"\$?[A-Za-z]{1,3}\$?\d+", c):
                c = self.value(current_sheet, c.replace("$", ""))
            if isinstance(c, str):
                for o in ("<=", ">=", "<>", "<", ">", "="):
                    if c.startswith(o):
                        op, c = o, c[len(o):].strip()
                        break
                if c.startswith('"') and c.endswith('"') and len(c) >= 2:
                    c = c[1:-1]
            target = c
        num_target = _to_number(target)
        mask = []
        for v in values:
            num_v = _to_number(v)
            if op in ("<", ">", "<=", ">=") and num_target is not None and num_v is not None:
                ok = {
                    "<": num_v < num_target,
                    ">": num_v > num_target,
                    "<=": num_v <= num_target,
                    ">=": num_v >= num_target,
                }[op]
            elif op == "<>":
                ok = str(v).strip() != str(target).strip()
            elif num_target is not None and num_v is not None:
                ok = num_v == num_target
            else:
                ok = str(v).strip() == str(target).strip()
            mask.append(bool(ok))
        return mask

    def _eval(self, formula: str, sheet: str):
        text = formula[1:].strip()
        if re.fullmatch(r"-?\d+(\.\d+)?", text):
            return float(text)
        # простая ссылка на ячейку: =B2 или =Data!B2
        cell = re.fullmatch(r"(?:(?P<sheet>[^!]+)!)?\$?(?P<col>[A-Za-z]{1,3})\$?(?P<row>\d+)", text)
        if cell:
            target_sheet = (cell.group("sheet") or sheet).strip().strip("'")
            coord = f"{cell.group('col')}{cell.group('row')}"
            return self.value(target_sheet, coord)
        m = re.fullmatch(r"([A-Za-z]+)\((.*)\)", text, re.S)
        if not m:
            raise Unsupported(text[:50])
        fn = m.group(1).upper()
        args = _split_args(m.group(2))
        if fn == "SUM":
            total = 0.0
            for a in args:
                if re.fullmatch(r"-?\d+(\.\d+)?", a):
                    total += float(a)
                else:
                    vals = self.range_values(a, sheet)
                    total += sum(_to_number(v) or 0.0 for v in vals)
            return total
        if fn == "COUNT":
            vals = self.range_values(args[0], sheet)
            return sum(1 for v in vals if _to_number(v) is not None)
        if fn == "COUNTIF":
            vals = self.range_values(args[0], sheet)
            return sum(self._criteria_mask(vals, args[1], sheet))
        if fn == "SUMIF":
            vals = self.range_values(args[0], sheet)
            mask = self._criteria_mask(vals, args[1], sheet)
            sums = self.range_values(args[2], sheet) if len(args) > 2 else vals
            return sum((_to_number(v) or 0.0) for v, k in zip(sums, mask) if k)
        if fn in ("COUNTIFS", "SUMIFS"):
            start = 0
            sums = None
            if fn == "SUMIFS":
                sums = self.range_values(args[0], sheet)
                start = 1
            pairs = args[start:]
            if len(pairs) % 2:
                raise Unsupported(f"{fn}: непарные аргументы")
            masks = []
            for i in range(0, len(pairs), 2):
                vals = self.range_values(pairs[i], sheet)
                masks.append(self._criteria_mask(vals, pairs[i + 1], sheet))
            length = len(masks[0])
            for mk in masks[1:]:
                if len(mk) != length:
                    raise Unsupported(f"{fn}: диапазоны разной длины")
            if fn == "COUNTIFS":
                return sum(1 for j in range(length) if all(mk[j] for mk in masks))
            if sums is None or len(sums) != length:
                raise Unsupported("SUMIFS: диапазон сумм не совпадает")
            return sum((_to_number(sums[j]) or 0.0) for j in range(length) if all(mk[j] for mk in masks))
        raise Unsupported(f"{fn}()")


@dataclass
class VerifyReport:
    path: str = ""
    checks: list[tuple[str, str]] = field(default_factory=list)  # (level, text)
    metrics: list[dict] = field(default_factory=list)

    def add(self, level: str, text: str) -> None:
        self.checks.append((level, text))

    @property
    def ok(self) -> bool:
        return not any(level == "fail" for level, _ in self.checks) and all(
            m.get("ok") for m in self.metrics
        )

    def to_text(self) -> str:
        lines = [f"Проверка отчёта: {self.path}"]
        marks = {"ok": "[ok]", "warn": "[внимание]", "fail": "[ОШИБКА]"}
        for level, text in self.checks:
            lines.append(f"{marks.get(level, level)} {text}")
        if self.metrics:
            lines.append("")
            lines.append("Контрольные числа:")
            for m in self.metrics:
                flag = "ok" if m.get("ok") else "НЕ СОШЛОСЬ"
                lines.append(
                    f"  - {m['id']}: ожидалось {m.get('expected')}, "
                    f"получено {m.get('actual')} ({m.get('where', '')}) — {flag}"
                )
        lines.append("")
        lines.append("ИТОГ: " + ("ПРОЙДЕНО" if self.ok else "НЕ ПРОЙДЕНО"))
        return "\n".join(lines)


def load_contract(source) -> dict:
    if source is None:
        return {}
    if isinstance(source, dict):
        return dict(source)
    p = Path(source)
    if not p.exists():
        raise FileNotFoundError(f"паспорт задачи не найден: {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def _is_constant_formula(value) -> bool:
    return bool(isinstance(value, str) and re.fullmatch(r"=\s*-?\d+(\.\d+)?", value))


def verify_workbook(path=None, contract=None) -> VerifyReport:
    """Проверить книгу. path/contract можно не задавать, если они есть в паспорте."""
    contract = load_contract(contract)
    if path is None:
        path = contract.get("output")
    if not path:
        raise ValueError("не указан файл для проверки (path или contract.output)")
    out = Path(path)
    report = VerifyReport(path=str(out))
    if not out.exists():
        report.add("fail", f"файл не найден: {out}")
        return report
    report.add("ok", f"файл найден, {out.stat().st_size} байт")

    expected_data = {}
    if contract.get("expected"):
        ep = Path(contract["expected"])
        if ep.exists():
            try:
                expected_data = json.loads(ep.read_text(encoding="utf-8"))
            except Exception as e:
                report.add("warn", f"эталон {ep} не прочитан: {e}")
        else:
            report.add("warn", f"эталон не найден: {ep}")

    book = _Book(out)
    try:
        report.add("ok", f"книга открывается, листов: {len(book.wb.sheetnames)}")

        # ошибки в ячейках
        bad_cells = []
        for ws in book.wb.worksheets:
            for row in ws.iter_rows():
                for c in row:
                    if isinstance(c.value, str) and any(t in c.value for t in ERROR_TOKENS):
                        bad_cells.append(f"{ws.title}!{c.coordinate}={c.value}")
        if bad_cells:
            report.add("fail", "ошибки в ячейках: " + ", ".join(bad_cells[:10]))
        else:
            report.add("ok", "ячеек с #REF!/#NAME?/... нет")

        # формулы-константы и пересчёт формул (только на «лёгких» листах)
        total_formulas = 0
        evaluated = 0
        for ws in book.wb.worksheets:
            formulas = [
                c for row in ws.iter_rows() for c in row
                if isinstance(c.value, str) and c.value.startswith("=")
            ]
            total_formulas += len(formulas)
            if len(formulas) > 500:
                report.add(
                    "warn",
                    f"лист {ws.title}: {len(formulas)} формул — не пересчитываем "
                    f"(слишком тяжёлый), проверяем только структуру",
                )
                continue
            const = [c.coordinate for c in formulas if _is_constant_formula(c.value)]
            if const:
                report.add(
                    "warn",
                    f"лист {ws.title}: формулы-константы (зашитые числа) в "
                    + ", ".join(const[:10]),
                )
            for c in formulas:
                before = len(book.unsupported)
                book.value(ws.title, c.coordinate)
                if len(book.unsupported) == before:
                    evaluated += 1
        report.add(
            "ok" if not book.unsupported else "warn",
            f"формул всего {total_formulas}, пересчитано {evaluated}"
            + (f", не удалось {len(set(book.unsupported))} ({', '.join(sorted(set(book.unsupported))[:3])})"
               if book.unsupported else ""),
        )

        # «Итого» = сумма слагаемых
        for ws in book.wb.worksheets:
            if ws.max_row < 2 or ws.max_row > 200:
                continue
            header = [c.value for c in ws[1]]
            total_cols = [
                i for i, h in enumerate(header)
                if isinstance(h, str) and h.strip().lower() in ("итого", "total")
            ]
            for col_idx in total_cols:
                col_letter = openpyxl.utils.get_column_letter(col_idx + 1)
                for r in range(2, ws.max_row + 1):
                    total_val = _to_number(book.value(ws.title, f"{col_letter}{r}"))
                    if total_val is None:
                        continue
                    parts = 0.0
                    has_part = False
                    for cidx in range(1, col_idx + 1):
                        cl = openpyxl.utils.get_column_letter(cidx)
                        v = _to_number(book.value(ws.title, f"{cl}{r}"))
                        if v is not None:
                            parts += v
                            has_part = True
                    if has_part and abs(parts - total_val) > 0.01:
                        report.add(
                            "fail",
                            f"{ws.title}!{col_letter}{r}: «Итого»={total_val:g}, "
                            f"а сумма слагаемых={parts:g}",
                        )
        if not any(t.startswith("«Итого»") for _, t in report.checks):
            report.add("ok", "«Итого» равно сумме слагаемых")

        # контрольные числа из паспорта
        metrics = contract.get("metrics") or {}
        for mid, spec in metrics.items():
            expected = spec.get("expected", expected_data.get(mid))
            actual = None
            where = ""
            try:
                if spec.get("cell"):
                    sheet, coord = spec["cell"].rsplit("!", 1)
                    where = spec["cell"]
                    actual = book.value(sheet, coord)
                elif spec.get("count_rows"):
                    ws = book.sheet(spec["sheet"])
                    where = f"{spec['sheet']}: строк"
                    actual = max(0, ws.max_row - 1)
                elif spec.get("count_rows_where"):
                    ws = book.sheet(spec["sheet"])
                    col, val = spec["count_rows_where"]["column"], spec["count_rows_where"]["equals"]
                    where = f"{spec['sheet']}: {col} = {val}"
                    col_idx = None
                    for i, c in enumerate(ws[1], 1):
                        if str(c.value).strip().lower() == str(col).strip().lower():
                            col_idx = i
                            break
                    if col_idx is None:
                        raise KeyError(f"колонка {col!r} не найдена")
                    cnt = 0
                    for r in range(2, ws.max_row + 1):
                        v = ws.cell(row=r, column=col_idx).value
                        if str(v).strip().lower() == str(val).strip().lower():
                            cnt += 1
                    actual = cnt
                else:
                    report.add("warn", f"метрика {mid}: не задано, как считать")
                    continue
            except Exception as e:
                report.add("fail", f"метрика {mid}: не удалось получить значение ({e})")
                continue
            tol = float(spec.get("tolerance", 0) or 0)
            ok = False
            if actual is not None and expected is not None:
                na, ne = _to_number(actual), _to_number(expected)
                if na is not None and ne is not None:
                    ok = abs(na - ne) <= tol
                else:
                    ok = str(actual).strip() == str(expected).strip()
            report.metrics.append(
                {"id": mid, "expected": expected, "actual": actual, "where": where, "ok": ok}
            )
        if metrics:
            report.add(
                "ok" if all(m["ok"] for m in report.metrics) else "fail",
                f"контрольные числа: {sum(1 for m in report.metrics if m['ok'])}/"
                f"{len(report.metrics)} совпало",
            )
    finally:
        book.close()
    return report
