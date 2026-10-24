"""Инструменты для работы с VBA в Excel-файлах (.xlsm/.xlsb)."""

from pathlib import Path

from .base import BaseTool, ToolResult


VBA_EXTS = (".xlsm", ".xlsb", ".xlam")


def _check_ext(path: Path) -> str | None:
    """Возвращает текст ошибки, если расширение не VBA-контейнер."""
    if path.suffix.lower() not in VBA_EXTS:
        return f"Ожидается .xlsm/.xlsb/.xlam, получено: {path.suffix or '(без расширения)'}"
    return None


class ReadVbaTool(BaseTool):
    """Читает VBA-модули из .xlsm/.xlsb/.xlam."""

    name = "read_vba"
    description = (
        "Прочитать VBA-код из Excel-файла (.xlsm/.xlsb/.xlam). "
        "Аргументы: path (строка), module (опционально, имя модуля). "
        "Без module — список модулей и первые строки каждого. "
        "С module — полный исходник модуля."
    )

    def run(self, path: str = "", module: str = "", **_) -> ToolResult:
        if not path:
            return ToolResult(ok=False, content="", error="path не задан")

        p = Path(path)
        if not p.exists():
            return ToolResult(ok=False, content="", error=f"Файл не найден: {path}")
        if not p.is_file():
            return ToolResult(ok=False, content="", error=f"Не файл: {path}")

        ext_err = _check_ext(p)
        if ext_err:
            return ToolResult(ok=False, content="", error=ext_err)

        try:
            from pyopenvba import ExcelFile
        except ImportError:
            return ToolResult(
                ok=False, content="",
                error="pyOpenVBA не установлен (pip install pyOpenVBA)",
            )

        try:
            with ExcelFile(str(p)) as wb:
                if not wb.has_vba_project():
                    return ToolResult(
                        ok=False, content="",
                        error=f"В файле {p.name} нет VBA-проекта (макросы отсутствуют)",
                    )
                names = wb.module_names()
                if not names:
                    return ToolResult(ok=True, content="VBA-проект пуст (модулей нет)")

                if module:
                    if module not in names:
                        return ToolResult(
                            ok=False, content="",
                            error=f"Модуль {module!r} не найден. Есть: {', '.join(names)}",
                        )
                    src = wb.get_module(module)
                    return ToolResult(ok=True, content=src)

                lines = [f"Файл: {p.name}", f"Модули ({len(names)}):", ""]
                for name in names:
                    src = wb.get_module(name)
                    first = src.strip().splitlines()[:5]
                    preview = "\n".join(first) if first else "(пусто)"
                    lines.append(f"--- {name} ---")
                    lines.append(preview)
                    lines.append("")
                return ToolResult(ok=True, content="\n".join(lines))
        except Exception as e:
            return ToolResult(
                ok=False, content="",
                error=f"Ошибка чтения VBA: {type(e).__name__}: {e}",
            )


class WriteVbaTool(BaseTool):
    """Записывает VBA-модуль в новый .xlsm внутри output/."""

    name = "write_vba"
    description = (
        "Записать VBA-модуль в Excel-файл. Аргументы: "
        "path (ЦЕЛЕВОЙ .xlsm/.xlsb/.xlam — файл, в который пишется макрос; "
        "не исходник! Если данные уже очищены в output/report.xlsm — path=output/report.xlsm), "
        "module (имя модуля), code (код VBA), "
        "output_path (опционально, имя в output/, по умолчанию — имя исходника с _out), "
        "create_if_missing (True — создать модуль, если его нет; по умолчанию False), "
        "create_new (True — создать новый .xlsm с нуля; path = имя файла в output/). "
        "ВАЖНО: openpyxl НЕ умеет создавать/редактировать VBA (openpyxl.vba не существует). "
        "Для любого VBA — этот инструмент, не openpyxl. "
        "Данные (Data/Pivot) должны быть уже в path — write_vba их не создаёт, только макрос. "
        "Исходный файл не перезаписывается."
    )

    def __init__(self, safe_dir: str = "output"):
        self.safe_dir = Path(safe_dir).resolve()
        self.safe_dir.mkdir(parents=True, exist_ok=True)

    def run(
        self,
        path: str = "",
        module: str = "",
        code: str = "",
        output_path: str = "",
        create_if_missing: bool = False,
        create_new: bool = False,
        **_,
    ) -> ToolResult:
        if not path:
            return ToolResult(ok=False, content="", error="path не задан")
        if not module:
            return ToolResult(ok=False, content="", error="module не задан")
        if not code or not code.strip():
            return ToolResult(ok=False, content="", error="code пуст")

        if create_new:
            # Создать новый .xlsm с нуля в output/. path — имя файла, не путь к исходнику.
            if not path.lower().endswith(".xlsm"):
                return ToolResult(
                    ok=False, content="",
                    error=f"create_new поддерживает только .xlsm, получено: {path}",
                )
            new_name = path
            low_new = new_name.lower()
            if low_new.startswith("output/") or low_new.startswith("output\\"):
                new_name = new_name[7:].lstrip("/\\")
            new_target = (self.safe_dir / new_name).resolve()
            try:
                new_target.relative_to(self.safe_dir)
            except ValueError:
                return ToolResult(
                    ok=False, content="",
                    error=f"Запись разрешена только внутри {self.safe_dir}",
                )
            try:
                from pyopenvba import ExcelFile, VBAModuleKind
            except ImportError:
                return ToolResult(
                    ok=False, content="",
                    error="pyOpenVBA не установлен (pip install pyOpenVBA)",
                )
            try:
                with ExcelFile.create_new(str(new_target)) as wb:
                    # Шаблон create_new уже содержит ThisWorkbook/Sheet1/Module1
                    # (Module1 пустой). Для существующего — set_module, для
                    # нового имени — add_module.
                    if module in wb.module_names():
                        wb.set_module(module, code)
                    else:
                        wb.vba_project().add_module(
                            module, code, kind=VBAModuleKind.standard
                        )
                    wb.save()
                return ToolResult(
                    ok=True,
                    content=(
                        f"Создан: {new_target}\nМодуль: {module}\n"
                        f"Размер кода: {len(code)} символов"
                    ),
                )
            except Exception as e:
                return ToolResult(
                    ok=False, content="",
                    error=f"Ошибка создания VBA-файла: {type(e).__name__}: {e}",
                )

        p = Path(path)
        if not p.exists():
            return ToolResult(ok=False, content="", error=f"Файл не найден: {path}")
        if not p.is_file():
            return ToolResult(ok=False, content="", error=f"Не файл: {path}")

        ext_err = _check_ext(p)
        if ext_err:
            return ToolResult(ok=False, content="", error=ext_err)

        try:
            from pyopenvba import ExcelFile
        except ImportError:
            return ToolResult(
                ok=False, content="",
                error="pyOpenVBA не установлен (pip install pyOpenVBA)",
            )

        if output_path:
            out_name = output_path
        else:
            # In-place, если path уже внутри output/ (модель ожидает "перезапиши этот файл").
            # Вне output/ (например, tests/evals/fixtures/) — не трогаем исходник, пишем _out.
            try:
                p.resolve().relative_to(self.safe_dir)
                out_name = p.name  # in-place
            except ValueError:
                out_name = f"{p.stem}_out{p.suffix}"

        low = out_name.lower()
        if low.startswith("output/") or low.startswith("output\\"):
            out_name = out_name[7:].lstrip("/\\")

        target = (self.safe_dir / out_name).resolve()
        try:
            target.relative_to(self.safe_dir)
        except ValueError:
            return ToolResult(
                ok=False, content="",
                error=f"Запись разрешена только внутри {self.safe_dir}",
            )

        try:
            with ExcelFile(str(p)) as wb:
                if not wb.has_vba_project():
                    return ToolResult(
                        ok=False, content="",
                        error=f"В файле {p.name} нет VBA-проекта — set_module невозможен",
                    )
                names = wb.module_names()
                created = False
                if module in names:
                    wb.set_module(module, code)
                elif create_if_missing:
                    from pyopenvba import VBAModuleKind
                    wb.vba_project().add_module(
                        module, code, kind=VBAModuleKind.standard
                    )
                    created = True
                else:
                    return ToolResult(
                        ok=False, content="",
                        error=(
                            f"Модуль {module!r} не найден. Есть: {', '.join(names)}. "
                            f"Для создания нового модуля — create_if_missing=True."
                        ),
                    )
                wb.save(str(target))
            status = "создан" if created else "обновлён"
            return ToolResult(
                ok=True,
                content=(
                    f"Записано: {target}\nМодуль: {module} ({status})\n"
                    f"Размер кода: {len(code)} символов"
                ),
            )
        except Exception as e:
            return ToolResult(
                ok=False, content="",
                error=f"Ошибка записи VBA: {type(e).__name__}: {e}",
            )
