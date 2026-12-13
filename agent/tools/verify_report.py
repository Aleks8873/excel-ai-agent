"""Инструмент verify_report: проверить готовый отчёт по паспорту задачи."""

from .base import BaseTool, ToolResult


class VerifyReportTool(BaseTool):
    """Проверить отчёт: формулы, «Итого», контрольные числа."""

    name = "verify_report"
    description = (
        "Проверить готовый отчёт. Аргументы: path (файл .xlsx) и/или "
        "contract (путь к паспорту задачи с контрольными числами). "
        "Пересчитывает формулы по данным листов (SUM/COUNTIF/SUMIFS/...), "
        "проверяет «Итого» и сверяет контрольные числа с эталоном. "
        "Возвращает таблицу: что сошлось, что нет. Вызывай ДО Final Answer."
    )

    def run(self, path: str = "", contract: str = "", **_) -> ToolResult:
        from agent.verify import verify_workbook

        try:
            report = verify_workbook(path=path or None, contract=contract or None)
        except Exception as e:
            return ToolResult(
                ok=False, content="", error=f"проверка не запустилась: {type(e).__name__}: {e}"
            )
        text = report.to_text()
        if report.ok:
            return ToolResult(ok=True, content=text)
        return ToolResult(ok=False, content=text, error="проверка не пройдена (см. отчёт)")
