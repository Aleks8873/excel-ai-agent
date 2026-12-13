"""Реестр инструментов агента."""

from .base import BaseTool, ToolResult
from .filesystem import (
    ReadFileTool,
    ListDirTool,
    SearchCodeTool,
    GitLogTool,
    WriteFileTool,
)
from .data import (
    ReadExcelTool,
    WriteExcelTool,
    ReadCsvTool,
    RunPythonTool,
)
from .dumont_report import CreateReportTool
from .vba import ReadVbaTool, WriteVbaTool
from .ask_user import AskUserTool
from .verify_report import VerifyReportTool


def get_default_tools(allow_write: bool = False) -> dict[str, BaseTool]:
    """Возвращает словарь инструментов.

    allow_write=False (по умолчанию) — read-only режим.
    allow_write=True — добавляются write_file, write_excel, run_python (в output/).
    """
    tools = [
        ReadFileTool(),
        ListDirTool(),
        SearchCodeTool(),
        GitLogTool(),
        ReadExcelTool(),
        ReadCsvTool(),
        ReadVbaTool(),
        AskUserTool(),
        VerifyReportTool(),
    ]
    if allow_write:
        tools.append(WriteFileTool())
        tools.append(WriteExcelTool(safe_dir="."))
        tools.append(RunPythonTool())
        tools.append(CreateReportTool())
        tools.append(WriteVbaTool())
    return {t.name: t for t in tools}


__all__ = [
    "BaseTool",
    "ToolResult",
    "ReadFileTool",
    "ListDirTool",
    "SearchCodeTool",
    "GitLogTool",
    "WriteFileTool",
    "ReadExcelTool",
    "WriteExcelTool",
    "ReadCsvTool",
    "RunPythonTool",
    "CreateReportTool",
    "ReadVbaTool",
    "WriteVbaTool",
    "AskUserTool",
    "VerifyReportTool",
    "get_default_tools",
]
