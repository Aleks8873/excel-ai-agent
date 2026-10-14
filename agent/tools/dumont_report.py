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
        "pivot_columns (колонка-колонки, опционально), "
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
            if not str(p).startswith(str(self.safe_dir)):
                return ToolResult(
                    ok=False, content="",
                    error=f"Только внутри {self.safe_dir}. Получено: {p}",
                )

        if not csv_full.exists():
            return ToolResult(ok=False, content="", error=f"CSV не найден: {csv_rel}")

        # Dumont требует ДВЕ оси. Если pivot_columns не задан —
        # подставляем колонку-заглушку "Итого" во временный CSV.
        tmp_csv_full = None
        actual_csv = csv_full
        actual_pivot_columns = pivot_columns

        if not pivot_columns:
            try:
                import pandas as pd
            except ImportError:
                return ToolResult(
                    ok=False, content="",
                    error="pandas не установлен (нужен для колонки-заглушки)",
                )
            try:
                df = pd.read_csv(csv_full, encoding="utf-8")
            except Exception as e:
                return ToolResult(
                    ok=False, content="",
                    error=f"Не прочитать CSV для колонки-заглушки: {type(e).__name__}: {e}",
                )

            if "Итого" in df.columns:
                return ToolResult(
                    ok=False, content="",
                    error="Колонка 'Итого' уже есть в данных. Укажи pivot_columns явно.",
                )

            df["Итого"] = "Итого"

            # Временный CSV рядом с целевым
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

        # Убираем временный CSV
        if tmp_csv_full and tmp_csv_full.exists():
            try:
                tmp_csv_full.unlink()
            except Exception:
                pass

        # Убираем временный CSV
        if tmp_csv_full and tmp_csv_full.exists():
            try:
                tmp_csv_full.unlink()
            except Exception:
                pass

        # Убираем временный CSV
        if tmp_csv_full and tmp_csv_full.exists():
            try:
                tmp_csv_full.unlink()
            except Exception:
                pass

        if not xlsx_full.exists():
            return ToolResult(
                ok=False, content=content,
                error=f"Dumont завершился без ошибок, но {xlsx_rel} не создан",
            )

        return ToolResult(
            ok=True,
            content=f"Отчёт создан: {xlsx_full}\n\n{content}",
        )