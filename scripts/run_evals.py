"""Прогон frozen eval: задача → модель → проверка критериев.

Использование:
    python -m scripts.run_evals --model super
    python -m scripts.run_evals --model super --task excel_report
    python -m scripts.run_evals --model super --no-agent  # только проверка файла

Проверяет:
    - file_exists: output/report.xlsx существует
    - total_sum_matches: сумма = 3964406 ± 2%
    - has_sheets: есть листы (любые из Data/Pivot/Charts/По менеджерам/...)
    - no_duplicate_managers: нет дублей менеджеров после strip+lower
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

# Корень проекта
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Загружаем .env (OPENROUTER_API_KEY, LOCAL_MODEL, ...)
from dotenv import load_dotenv
load_dotenv(dotenv_path=ROOT / ".env")

from agent.models import ModelRegistry
from agent.providers.ollama import OllamaProvider
from agent.providers.openrouter import OpenRouterProvider
from agent.tools import get_default_tools
from agent.react.loop import ReActLoop
from agent.vault import ObsidianVault


def load_task(task_id: str) -> dict:
    path = ROOT / "tests" / "evals" / "tasks" / f"{task_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"Задача не найдена: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def build_provider(model_key: str, registry: ModelRegistry):
    """Создаёт провайдер по ключу из реестра."""
    m = registry.get(model_key)
    provider_name = m.get("provider")
    model_id = m["id"]
    if provider_name == "ollama":
        return OllamaProvider(model=model_id, timeout=180.0)
    elif provider_name == "openrouter":
        return OpenRouterProvider(model=model_id)
    else:
        raise ValueError(f"Неизвестный провайдер: {provider_name}")


def check_file_exists(expected_path: str) -> tuple[bool, str]:
    p = ROOT / expected_path
    if p.exists():
        return True, f"OK: {p} ({p.stat().st_size} bytes)"
    return False, f"FAIL: файл не найден: {p}"


def check_total_sum(report_path: str, expected_sum: int, tolerance: float) -> tuple[bool, str]:
    """Читает report_path, ищет все числовые значения, сравнивает сумму."""
    import openpyxl
    p = ROOT / report_path
    if not p.exists():
        return False, f"FAIL: {report_path} не найден"

    wb = openpyxl.load_workbook(p, data_only=True)
    try:
        # Ищем сумму во всех листах: все числа, которые могут быть суммой
        candidates = []
        for sheet in wb.sheetnames:
            ws = wb[sheet]
            for row in ws.iter_rows(values_only=True):
                for cell in row:
                    if isinstance(cell, (int, float)) and cell > 1000:
                        candidates.append((sheet, cell))

        # Берём максимальное число (обычно Total)
        if not candidates:
            return False, "FAIL: в файле нет чисел > 1000"

        max_val = max(c for _, c in candidates)
        low = expected_sum * (1 - tolerance)
        high = expected_sum * (1 + tolerance)

        if low <= max_val <= high:
            return True, f"OK: max={max_val} (эталон {expected_sum} ±{tolerance*100:.0f}%)"
        else:
            return False, (
                f"FAIL: max={max_val}, ожидалось {expected_sum} ±{tolerance*100:.0f}% "
                f"({low:.0f}–{high:.0f}). Кандидаты: {candidates[:5]}"
            )
    finally:
        wb.close()


def check_has_sheets(report_path: str, expected_sheets: list[str]) -> tuple[bool, str]:
    import openpyxl
    p = ROOT / report_path
    if not p.exists():
        return False, f"FAIL: {report_path} не найден"
    wb = openpyxl.load_workbook(p, data_only=True)
    try:
        actual = wb.sheetnames
        found = [s for s in expected_sheets if s in actual]
        if found:
            return True, f"OK: найдены листы {found} (всего: {actual})"
        return False, f"FAIL: ни один из {expected_sheets} не найден. Есть: {actual}"
    finally:
        wb.close()


def check_no_duplicate_managers(report_path: str) -> tuple[bool, str]:
    """Проверяет, что в листе 'По менеджерам' или Pivot нет дублей после strip."""
    import openpyxl
    p = ROOT / report_path
    if not p.exists():
        return False, f"FAIL: {report_path} не найден"

    wb = openpyxl.load_workbook(p, data_only=True)
    try:
        # Ищем лист с менеджерами
        target = None
        for s in ("По менеджерам", "Pivot", "Data"):
            if s in wb.sheetnames:
                target = s
                break
        if target is None:
            return False, "FAIL: нет листа с менеджерами"

        ws = wb[target]
        names = []
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row and row[0]:
                name = str(row[0]).strip()
                if name and name.lower() not in ("total", "итого", "менеджер"):
                    names.append(name)

        # Нормализация: strip + lower
        normalized = [n.strip().lower() for n in names]
        dupes = set(n for n in normalized if normalized.count(n) > 1)

        if dupes:
            return False, f"FAIL: дубли менеджеров (после strip): {dupes}. Все: {names}"
        return True, f"OK: менеджеры без дублей: {names}"
    finally:
        wb.close()

        
def _find_formula_cells(report_path: Path) -> list[tuple[str, str, str]]:
    """Возвращает [(sheet, cell, formula_str), ...] для всех ячеек с формулами."""
    import openpyxl
    wb = openpyxl.load_workbook(report_path, data_only=False)
    found = []
    try:
        for sheet in wb.sheetnames:
            ws = wb[sheet]
            for row in ws.iter_rows():
                for cell in row:
                    v = cell.value
                    if isinstance(v, str) and v.startswith("="):
                        found.append((sheet, cell.coordinate, v))
    finally:
        wb.close()
    return found


def check_formulas_present(report_path: str, min_formulas: int = 1) -> tuple[bool, str]:
    """Проверяет, что в отчёте есть хотя бы min_formulas формул."""
    p = ROOT / report_path
    if not p.exists():
        return False, f"FAIL: {report_path} не найден"
    cells = _find_formula_cells(p)
    if len(cells) < min_formulas:
        return False, f"FAIL: найдено формул {len(cells)}, ожидалось ≥{min_formulas}"
    sample = [f"{s}!{c}={f}" for s, c, f in cells[:5]]
    return True, f"OK: формул {len(cells)}, примеры: {sample}"


def check_formulas_resolved(
    report_path: str,
    expected_sum: int,
    tolerance: float,
    total_cell: str | None = None,
) -> tuple[bool, str]:
    import formulas as fml
    p = ROOT / report_path
    if not p.exists():
        return False, f"FAIL: {report_path} не найден"
    cells = _find_formula_cells(p)
    if not cells:
        return False, "FAIL: в файле нет формул"
    try:
        xl_model = fml.ExcelModel().loads(str(p)).finish()
        solution = xl_model.calculate()
    except Exception as e:
        return False, f"ERROR: formulas: {type(e).__name__}: {e}"
    fname = p.name

    def resolve(sheet: str, coord: str):
        key = f"'[{fname}]{sheet.upper()}'!{coord.upper()}"
        if key not in solution:
            return None, f"{sheet}!{coord}: нет ключа"
        try:
            val = solution[key].value[0][0]
            val = val.item() if hasattr(val, 'item') else val
        except (IndexError, TypeError, AttributeError) as e:
            return None, f"{sheet}!{coord}: {e}"
        if isinstance(val, str) and val.startswith('#'):
            return None, f"{sheet}!{coord}={val}"
        return val, None

    low = expected_sum * (1 - tolerance)
    high = expected_sum * (1 + tolerance)

    # Режим total_cell: проверяем конкретную ячейку (напр. "Pivot!F6")
    if total_cell:
        if "!" not in total_cell:
            return False, f"FAIL: total_cell={total_cell!r}, ожидалось 'Лист!Ячейка'"
        sh, coord = total_cell.split("!", 1)
        val, err = resolve(sh.strip(), coord.strip())
        if err:
            return False, f"FAIL: {err}"
        if not isinstance(val, (int, float)):
            return False, f"FAIL: {total_cell} = {val!r}, ожидалось число"
        if low <= val <= high:
            return True, f"OK: {total_cell}={val} (эталон {expected_sum} ±{tolerance*100:.0f}%)"
        return False, f"FAIL: {total_cell}={val}, ожидалось {expected_sum} ±{tolerance*100:.0f}%"

    # Старый режим: max по всем формулам
    values = []
    errors = []
    for sheet, coord, formula in cells:
        val, err = resolve(sheet, coord)
        if err:
            errors.append(err)
            continue
        if isinstance(val, (int, float)):
            values.append((f"{sheet}!{coord}", val, formula))
    if errors:
        return False, f"FAIL: ошибки пересчёта: {errors[:5]}"
    if not values:
        return False, "FAIL: формулы не дали чисел"
    max_val = max(v for _, v, _ in values)
    if low <= max_val <= high:
        return True, f"OK: max={max_val} (эталон {expected_sum} ±{tolerance*100:.0f}%), всего формул: {len(values)}"
    return False, f"FAIL: max={max_val}, ожидалось {expected_sum} ±{tolerance*100:.0f}%"


def check_no_formula_errors(report_path: str) -> tuple[bool, str]:
    """Пересчитывает все формулы и проверяет, что нет #REF!/#DIV/0!/#VALUE! и т.п."""
    import formulas as fml
    p = ROOT / report_path
    if not p.exists():
        return False, f"FAIL: {report_path} не найден"
    cells = _find_formula_cells(p)
    if not cells:
        return True, "OK: формул нет — проверять нечего"
    try:
        xl_model = fml.ExcelModel().loads(str(p)).finish()
        solution = xl_model.calculate()
    except Exception as e:
        return False, f"ERROR: formulas: {type(e).__name__}: {e}"
    fname = p.name
    errors = []
    for sheet, coord, formula in cells:
        key = f"'[{fname}]{sheet.upper()}'!{coord.upper()}"
        if key not in solution:
            errors.append(f"{sheet}!{coord}: нет ключа")
            continue
        try:
            val = solution[key].value[0][0]
            val = val.item() if hasattr(val, 'item') else val
        except (IndexError, TypeError, AttributeError) as e:
            errors.append(f"{sheet}!{coord}: {e}")
            continue
        if isinstance(val, str) and val.startswith('#'):
            errors.append(f"{sheet}!{coord}={val}")
    if errors:
        return False, f"FAIL: ошибки в формулах: {errors[:5]}"
    return True, f"OK: все {len(cells)} формул(ы) пересчитались без ошибок"

def check_vba_module_present(report_path: str, module_name: str) -> tuple[bool, str]:
    """Проверяет, что .xlsm содержит модуль module_name и он читается."""
    from agent.tools.vba import ReadVbaTool
    p = ROOT / report_path
    if not p.exists():
        return False, f"файл не найден: {report_path}"
    res = ReadVbaTool().run(path=str(p), module=module_name)
    if not res.ok:
        return False, f"read_vba: {res.error}"
    return True, f"модуль {module_name!r} есть, {len(res.content)} символов"


def check_vba_forbidden_patterns(
    report_path: str, module_name: str, patterns: list[str]
) -> tuple[bool, str]:
    """Проверяет, что в модуле НЕТ запрещённых паттернов (грязный код)."""
    from agent.tools.vba import ReadVbaTool
    p = ROOT / report_path
    if not p.exists():
        return False, f"файл не найден: {report_path}"
    res = ReadVbaTool().run(path=str(p), module=module_name)
    if not res.ok:
        return False, f"read_vba: {res.error}"
    found = [pat for pat in patterns if pat in res.content]
    if found:
        return False, f"остались запрещённые: {found}"
    return True, f"запрещённых нет (проверено {len(patterns)})"


def check_vba_required_patterns(
    report_path: str, module_name: str, patterns: list[str]
) -> tuple[bool, str]:
    """Проверяет, что в модуле ЕСТЬ все требуемые паттерны (правильный код)."""
    from agent.tools.vba import ReadVbaTool
    p = ROOT / report_path
    if not p.exists():
        return False, f"файл не найден: {report_path}"
    res = ReadVbaTool().run(path=str(p), module=module_name)
    if not res.ok:
        return False, f"read_vba: {res.error}"
    missing = [pat for pat in patterns if pat not in res.content]
    if missing:
        return False, f"не хватает: {missing}"
    return True, f"все требуемые есть (проверено {len(patterns)})"


def check_no_error_values(
    report_path: str, sheet_name: str, columns: list[str]
) -> tuple[bool, str]:
    """Проверяет, что в указанном листе нет ERROR/UNKNOWN/пустых в columns."""
    import openpyxl
    p = ROOT / report_path
    if not p.exists():
        return False, f"файл не найден: {report_path}"
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    if sheet_name not in wb.sheetnames:
        wb.close()
        return False, f"лист {sheet_name!r} не найден (есть: {wb.sheetnames})"
    ws = wb[sheet_name]
    header = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
    bad = []
    for col_name in columns:
        if col_name not in header:
            wb.close()
            return False, f"колонка {col_name!r} не найдена (есть: {header})"
    idx = {name: header.index(name) for name in columns}
    count = {name: 0 for name in columns}
    for row in ws.iter_rows(min_row=2, values_only=True):
        for name in columns:
            v = row[idx[name]] if idx[name] < len(row) else None
            if v is None or (isinstance(v, str) and v.strip().upper() in ("ERROR", "UNKNOWN", "")):
                count[name] += 1
    wb.close()
    bad = {k: v for k, v in count.items() if v > 0}
    if bad:
        return False, f"грязные значения: {bad}"
    return True, f"чисто в {columns} (лист {sheet_name})"



def check_golden_match(
    report_path: str,
    golden_path: str,
    answer_sheet: str,
    answer_position: str,
    rel_tol: float = 1e-3,
) -> tuple[bool, str]:
    """Сверяет значения в answer_position нашей книги с golden (data_only)."""
    import openpyxl
    p = ROOT / report_path
    g = ROOT / golden_path
    if not p.exists():
        return False, f"FAIL: {report_path} не найден"
    if not g.exists():
        return False, f"FAIL: golden не найден: {golden_path}"

    wb_ours = openpyxl.load_workbook(p, data_only=True)
    if answer_sheet not in wb_ours.sheetnames:
        wb_ours.close()
        return False, f"FAIL: лист {answer_sheet!r} не найден (есть: {wb_ours.sheetnames})"
    ws_ours = wb_ours[answer_sheet]

    if ":" in answer_position:
        start, end = answer_position.split(":", 1)
    else:
        start = end = answer_position
    cells = [c.coordinate for row in ws_ours[start:end] for c in row]

    need_recalc = any(ws_ours[c].value is None for c in cells)
    recalc = {}
    if need_recalc:
        try:
            import formulas as fml
            xl = fml.ExcelModel().loads(str(p)).finish()
            sol = xl.calculate()
            fname = p.name
            for coord in cells:
                key = f"'[{fname}]{answer_sheet.upper()}'!{coord.upper()}"
                if key in sol:
                    v = sol[key].value[0][0]
                    recalc[coord] = v.item() if hasattr(v, "item") else v
        except Exception as e:
            wb_ours.close()
            return False, f"ERROR: formulas: {type(e).__name__}: {e}"

    def ours_val(coord: str):
        v = ws_ours[coord].value
        if v is None and coord in recalc:
            return recalc[coord]
        return v

    wb_g = openpyxl.load_workbook(g, data_only=True)
    ws_g = wb_g[answer_sheet]
    mismatches = []
    total = 0
    for coord in cells:
        total += 1
        ours = ours_val(coord)
        gold = ws_g[coord].value
        if (ours is None or (isinstance(ours, str) and ours.strip() == "")) and            (gold is None or (isinstance(gold, str) and gold.strip() == "")):
            continue
        if isinstance(ours, (int, float)) and isinstance(gold, (int, float)):
            denom = max(abs(gold), 1e-9)
            if abs(ours - gold) / denom <= rel_tol:
                continue
            mismatches.append(f"{coord}: ours={ours} gold={gold}")
            continue
        if isinstance(ours, str) and isinstance(gold, str):
            if ours.strip() == gold.strip():
                continue
            mismatches.append(f"{coord}: ours={ours!r} gold={gold!r}")
            continue
        mismatches.append(f"{coord}: ours={ours!r} gold={gold!r}")
    wb_ours.close()
    wb_g.close()

    if not mismatches:
        return True, f"OK: {total}/{total} ячеек совпало с golden"
    return False, f"FAIL: {total - len(mismatches)}/{total} совпало, различия: {mismatches[:5]}"


CHECKS = {
    "file_exists": lambda task: check_file_exists(task["expected"]["file_created"]),
    "total_sum_matches": lambda task: check_total_sum(
        task["expected"]["file_created"],
        task["expected"]["total_sum"],
        task["expected"].get("total_sum_tolerance", 0.02),
    ),
    "has_sheets": lambda task: check_has_sheets(
        task["expected"]["file_created"],
        task["expected"].get("sheets_any_of", []),
    ),
    "no_duplicate_managers": lambda task: check_no_duplicate_managers(
        task["expected"]["file_created"]
    ),
    "formulas_present": lambda task: check_formulas_present(
        task["expected"]["file_created"],
        task["expected"].get("min_formulas", 1),
    ),
    "formulas_resolved": lambda task: check_formulas_resolved(
        task["expected"]["file_created"],
        task["expected"]["total_sum"],
        task["expected"].get("total_sum_tolerance", 0.02),
        task["expected"].get("total_cell"),
    ),
    "no_formula_errors": lambda task: check_no_formula_errors(
        task["expected"]["file_created"]
    ),
    "vba_module_present": lambda task: check_vba_module_present(
        task["expected"]["file_created"],
        task["expected"]["module_name"],
    ),
    "vba_forbidden_patterns": lambda task: check_vba_forbidden_patterns(
        task["expected"]["file_created"],
        task["expected"]["module_name"],
        task["expected"].get("forbidden_patterns", []),
    ),
    "vba_required_patterns": lambda task: check_vba_required_patterns(
        task["expected"]["file_created"],
        task["expected"]["module_name"],
        task["expected"].get("required_patterns", []),
    ),
    "no_error_values": lambda task: check_no_error_values(
        task["expected"]["file_created"],
        task["expected"].get("no_error_sheet", "Data"),
        task["expected"].get("no_error_columns", ["Item", "Total Spent"]),
    ),
    "golden_match": lambda task: check_golden_match(
        task["expected"]["file_created"],
        task["expected"]["golden_path"],
        task["expected"]["answer_sheet"],
        task["expected"]["answer_position"],
        task["expected"].get("golden_rel_tol", 1e-3),
    ),
}


def run_checks(task: dict) -> dict:
    """Прогоняет все проверки. Возвращает {check_name: (ok, message)}."""
    results = {}
    for check_name in task["checks"]:
        fn = CHECKS.get(check_name)
        if fn is None:
            results[check_name] = (False, f"UNKNOWN CHECK: {check_name}")
            continue
        try:
            results[check_name] = fn(task)
        except Exception as e:
            results[check_name] = (False, f"ERROR: {type(e).__name__}: {e}")
    return results


def format_report(task: dict, model_key: str, results: dict, agent_result=None) -> str:
    lines = []
    lines.append(f"# Eval: {task['id']} — {model_key}\n")
    lines.append(f"**Дата:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    lines.append(f"**Модель:** {model_key}\n\n")

    lines.append("## Критерии\n\n")
    passed = 0
    for name, (ok, msg) in results.items():
        marker = "✅" if ok else "❌"
        lines.append(f"- {marker} **{name}**: {msg}\n")
        if ok:
            passed += 1

    total = len(results)
    lines.append(f"\n**Итого: {passed}/{total}**\n")

    if agent_result is not None:
        lines.append("\n## Прогон агента\n\n")
        lines.append(f"- Шагов: {agent_result.iterations}\n")
        lines.append(f"- Время: {agent_result.elapsed_total:.1f}s\n")
        lines.append(f"- Остановка: {agent_result.stopped_reason}\n")
        lines.append(f"- Токенов: {agent_result.total_prompt_tokens}↑ {agent_result.total_completion_tokens}↓\n")
        lines.append(f"- Модель (по факту): {agent_result.provider}/{agent_result.model}\n")

    return "".join(lines)


def main():
    # Windows/PowerShell: принудительно UTF-8 для stdout/stderr, иначе
    # emoji в отчёте падают с UnicodeEncodeError (cp1251).
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="super", help="Ключ модели из config/models.yaml")
    parser.add_argument("--task", default="excel_report", help="ID задачи из tests/evals/tasks/")
    parser.add_argument("--no-agent", action="store_true", help="Только проверить существующий файл, не запускать агент")
    parser.add_argument("--apply", action="store_true", default=True, help="Разрешить запись (по умолчанию True)")
    args = parser.parse_args()

    registry = ModelRegistry(ROOT / "config" / "models.yaml")
    task = load_task(args.task)

    agent_result = None
    # Перед запуском агента — очистить output от прошлых результатов агента
    # (.xlsx/.csv). .bas и прочие ручные артефакты не трогаем.
    if not args.no_agent:
        out_dir = ROOT / "output"
        removed = []
        if out_dir.exists():
            for ext in ("*.xlsx", "*.csv", "*.json", "*.bas"):
                for p in out_dir.glob(ext):
                    p.unlink()
                    removed.append(p.name)
        if removed:
            print(f"[eval] Очистка output: удалено {len(removed)} — {', '.join(sorted(removed))}", flush=True)
        else:
            print("[eval] Очистка output: нечего чистить", flush=True)
        print(f"[eval] Запуск {args.model} на задаче {args.task}...", flush=True)
        provider = build_provider(args.model, registry)
        tools = get_default_tools(allow_write=args.apply)
        vault = ObsidianVault(root="vault")
        # Как в main.py: активные навыки по триггерам задачи -> extra_context
        skills_all = vault.read_skills()
        selected = vault.select_skills(task["prompt"], skills_all)
        if selected["active"]:
            print(
                "[eval] Активные навыки: "
                + ", ".join(s["name"] for s in selected["active"]),
                flush=True,
            )
            extra_context = "\n\n".join(
                f"## Навык: {s['name']}\n\n{s['body']}"
                for s in selected["active"]
            )
        else:
            extra_context = ""
        loop = ReActLoop(
            provider=provider,
            tools=tools,
            max_steps=20,
            verbose=False,
            extra_context=extra_context,
            fallback_provider=(
                build_provider(registry.fallback_for(args.model), registry)
                if registry.fallback_for(args.model)
                else None
            ),
            vault=vault,
        )
        agent_result = loop.run(task["prompt"])

        # ask_user: если модель спросила — отвечаем из task["answers"].
        # Если ответов нет — не зависаем, пишем причину, критерии проверятся.
        answers = list(task.get("answers") or [])
        while getattr(agent_result, "stopped_reason", "") == "need_info":
            question = (getattr(agent_result, "pending_question", "") or "").strip()
            if not answers:
                print(
                    f"[eval] need_info без ответа (task={task['id']}): "
                    f"{question[:200]}",
                    flush=True,
                )
                break
            answer = answers.pop(0)
            print(
                f"[eval] need_info -> resume: Q={question[:120]!r} A={answer[:120]!r}",
                flush=True,
            )
            agent_result = loop.resume(task["prompt"], agent_result, answer)

    print(f"[eval] Проверка критериев...", flush=True)
    results = run_checks(task)

    report = format_report(task, args.model, results, agent_result)
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    out_path = ROOT / "tests" / "evals" / "results" / f"{task['id']}_{args.model}_{ts}.md"
    out_path.write_text(report, encoding="utf-8", newline="\n")
    print(report)
    print(f"\n[eval] Отчёт: {out_path}")

    passed = sum(1 for ok, _ in results.values() if ok)
    total = len(results)
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
