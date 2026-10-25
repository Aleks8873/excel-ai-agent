"""Инструмент создания красивого Excel-отчёта через Dumont (Data + Pivot + Chart)."""

import subprocess
import sys
from pathlib import Path

from .base import BaseTool, ToolResult


class CreateReportTool(BaseTool):
    """Создаёт многолистовой Excel-отчёт через Dumont CLI.

    Вход: чистый CSV в output/. Выход: xlsx в output/ с листами Data, Pivot, Charts.
    ВАЖНО: данные должны быть УЖЕ очищены (регистр, пропуски, дубли).
    """

    name = "create_report"
    description = (
        "Создать красивый Excel-отчёт из ЧИСТОГО CSV через Dumont. "
        "Возвращает .xlsx с тремя листами: Data (сырьё с форматированием), "
        "Pivot (сводная с итогами), Charts (встроенный график). "
        "Аргументы: csv_path (путь к CSV внутри output/), xlsx_path (имя файла), "
        "pivot_values (колонка-значение, обязательно), "
        "pivot_index (колонка-строки, обязательно), "
        "pivot_columns (колонка-колонки, опционально; ВАЖНО: не должно быть NaN/пустых — "
        "заполни 'N/A' до create_report, иначе Dumont падает), "
        "aggfunc (sum/mean/count/min/max, по умолчанию sum), "
        "chart (bar/line/pie/doughnut/scatter/area/none, по умолчанию bar). "
        "ВАЖНО: перед вызовом убедись, что данные почищены — Dumont НЕ чистит."
    )

    def __init__(self, safe_dir: str = "output", timeout: int = 60):
        self.safe_dir = Path(safe_dir).resolve()
        self.safe_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout

    def run(
        self,
        csv_path: str = "",
        xlsx_path: str = "",
        pivot_values: str = "",
        pivot_index: str = "",
        pivot_columns: str = "",
        aggfunc: str = "sum",
        chart: str = "bar",
        **_
    ) -> ToolResult:
        if not csv_path:
            return ToolResult(ok=False, content="", error="csv_path не задан")
        if not xlsx_path:
            return ToolResult(ok=False, content="", error="xlsx_path не задан")
        if not pivot_values or not pivot_index:
            return ToolResult(
                ok=False, content="",
                error="pivot_values и pivot_index обязательны",
            )

        # Убираем префикс output/ если есть
        csv_rel = csv_path
        if csv_rel.lower().startswith("output/") or csv_rel.lower().startswith("output\\"):
            csv_rel = csv_rel[7:].lstrip("/\\")
        xlsx_rel = xlsx_path
        if xlsx_rel.lower().startswith("output/") or xlsx_rel.lower().startswith("output\\"):
            xlsx_rel = xlsx_rel[7:].lstrip("/\\")

        csv_full = (self.safe_dir / csv_rel).resolve()
        xlsx_full = (self.safe_dir / xlsx_rel).resolve()

        # Проверка, что оба внутри safe_dir
        for p in (csv_full, xlsx_full):
            try:
                p.relative_to(self.safe_dir)
            except ValueError:
                return ToolResult(
                    ok=False, content="",
                    error=f"Только внутри {self.safe_dir}. Получено: {p}",
                )

        if not csv_full.exists():
            return ToolResult(ok=False, content="", error=f"CSV не найден: {csv_rel}")

        # Dumont требует ДВЕ оси и ПОЛНУЮ pivot-матрицу.
        # Если pivot_columns не задан — подставляем "Итого".
        # Если в pivot-матрице есть пропуски (не все комбинации заполнены) —
        # заполняем нулями. Иначе Dumont падает с 'float has no len()'.
        tmp_csv_full = None
        actual_csv = csv_full
        actual_pivot_columns = pivot_columns

        try:
            import pandas as pd
        except ImportError:
            return ToolResult(
                ok=False, content="",
                error="pandas не установлен (нужен для подготовки CSV)",
            )

        try:
            df = pd.read_csv(csv_full, encoding="utf-8")
        except Exception as e:
            return ToolResult(
                ok=False, content="",
                error=f"Не прочитать CSV: {type(e).__name__}: {e}",
            )

        # Проверяем, что pivot-колонки есть
        for col in (pivot_index, pivot_values):
            if col not in df.columns:
                return ToolResult(
                    ok=False, content="",
                    error=f"Колонка '{col}' не найдена в CSV. Есть: {list(df.columns)}",
                )
        if pivot_columns and pivot_columns not in df.columns:
            return ToolResult(
                ok=False, content="",
                error=f"Колонка '{pivot_columns}' не найдена в CSV. Есть: {list(df.columns)}",
            )

        try:
            if pivot_columns:
                # Строим ПОЛНУЮ матрицу index × columns с нулями.
                # dropna в pivot_table убран в pandas 3.0
                # (new implementation не вводит NA-строки — dropna не нужен,
                # а явный dropna=False бросает ValueError). fill_value=0
                # достаточно: пропуски заполняются нулями ДО pivot.
                full = df.pivot_table(
                    values=pivot_values,
                    index=pivot_index,
                    columns=pivot_columns,
                    aggfunc=aggfunc,
                    fill_value=0,
                ).fillna(0)

                # Разворачиваем обратно в "длинный" формат.
                # stack() без dropna: в pandas 3.0 dropna убран (new implementation
                # не вводит NA-строки — dropna не нужен, явный dropna=False
                # бросает ValueError). fill_value=0 в pivot_table уже заполнил
                # пропуски нулями; fillna('N/A') ниже страхует от 'nan'.
                df = full.stack().reset_index()
                df.columns = [pivot_index, pivot_columns, pivot_values]
                df[pivot_columns] = df[pivot_columns].fillna("N/A").astype(str)
            else:
                if "Итого" in df.columns:
                    return ToolResult(
                        ok=False, content="",
                        error="Колонка 'Итого' уже есть в данных. Укажи pivot_columns явно.",
                    )
                df["Итого"] = "Итого"
                actual_pivot_columns = "Итого"
        except Exception as e:
            return ToolResult(
                ok=False, content="",
                error=f"Ошибка подготовки pivot: {type(e).__name__}: {e}",
            )

        # Пишем временный CSV ВСЕГДА — структура могла измениться после pivot_table
        tmp_name = f"_tmp_dumont_{abs(hash(str(xlsx_full))) % 10**8}.csv"
        tmp_csv_full = (self.safe_dir / tmp_name).resolve()
        try:
            df.to_csv(tmp_csv_full, index=False, encoding="utf-8")
        except Exception as e:
            return ToolResult(
                ok=False, content="",
                error=f"Не записать временный CSV: {type(e).__name__}: {e}",
            )
        actual_csv = tmp_csv_full
        if not pivot_columns:
            actual_pivot_columns = "Итого"

        # Ищем CLI dumont (entry point в venv/Scripts)
        venv_bin = Path(sys.executable).parent
        dumont_candidates = [
            venv_bin / "dumont.exe",
            venv_bin / "dumont",
            venv_bin / "dumont.cmd",
        ]
        dumont_bin = None
        for c in dumont_candidates:
            if c.exists():
                dumont_bin = str(c)
                break

        if dumont_bin:
            base_cmd = [dumont_bin, "export"]
        else:
            # fallback: python -m dumont.cli (если есть)
            base_cmd = [sys.executable, "-m", "dumont.cli", "export"]

        # Собираем команду
        cmd = base_cmd + [
            "-i", str(actual_csv),
            "-o", str(xlsx_full),
            "--pivot-values", pivot_values,
            "--pivot-index", pivot_index,
            "--aggfunc", aggfunc,
            "--chart", chart,
            "--pivot-columns", actual_pivot_columns,
        ]

        # UTF-8 для subprocess
        env = {
            **__import__("os").environ,
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
        }

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                cwd=str(self.safe_dir),
                env=env,
            )
        except subprocess.TimeoutExpired:
            return ToolResult(
                ok=False, content="",
                error=f"Таймаут {self.timeout}с. Dumont выполняется слишком долго.",
            )
        except Exception as e:
            return ToolResult(
                ok=False, content="",
                error=f"Ошибка запуска Dumont: {type(e).__name__}: {e}",
            )
        finally:
            # Убираем временный CSV в любом случае — успех, ошибка, timeout
            if tmp_csv_full and tmp_csv_full.exists():
                try:
                    tmp_csv_full.unlink()
                except Exception:
                    pass

        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        parts = []
        if out:
            parts.append(f"STDOUT:\n{out}")
        if err:
            parts.append(f"STDERR:\n{err}")
        if proc.returncode != 0:
            parts.append(f"(exit code: {proc.returncode})")

        content = "\n\n".join(parts) if parts else "(пустой вывод)"

        if proc.returncode != 0:
            return ToolResult(
                ok=False, content=content,
                error=(err or f"exit code {proc.returncode}")[:500],
            )
        
        if not xlsx_full.exists():
            return ToolResult(
                ok=False, content=content,
                error=f"Dumont завершился без ошибок, но {xlsx_rel} не создан",
            )

        # F.2: не включаем STDOUT Dumont в Observation — он может содержать
        # POSIX-путь /app/... (Dumont CLI считает, что работает в контейнере).
        # Модели нужен только реальный Windows-путь.
        return ToolResult(
            ok=True,
            content=f"Отчёт создан: {xlsx_full}",
        )