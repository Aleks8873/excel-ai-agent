"""Реестр инструментов агента."""

from .base import BaseTool, ToolResult
from .filesystem import (
    ReadFileTool,
    ListDirTool,
    SearchCodeTool,
    GitLogTool,
    WriteFileTool,
)


def get_default_tools(allow_write: bool = False) -> dict[str, BaseTool]:
    """Возвращает словарь инструментов.

    allow_write=False (по умолчанию) — read-only режим.
    allow_write=True — добавляется write_file (в output/).
    """
    tools = [
        ReadFileTool(),
        ListDirTool(),
        SearchCodeTool(),
        GitLogTool(),
    ]
    if allow_write:
        tools.append(WriteFileTool())
    return {t.name: t for t in tools}


__all__ = [
    "BaseTool",
    "ToolResult",
    "ReadFileTool",
    "ListDirTool",
    "SearchCodeTool",
    "GitLogTool",
    "WriteFileTool",
    "get_default_tools",
]