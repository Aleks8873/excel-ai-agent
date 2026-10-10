"""Реестр инструментов агента."""

from .base import BaseTool, ToolResult
from .filesystem import (
    ReadFileTool,
    ListDirTool,
    SearchCodeTool,
    GitLogTool,
)


def get_default_tools() -> dict[str, BaseTool]:
    """Возвращает словарь инструментов по умолчанию."""
    tools = [
        ReadFileTool(),
        ListDirTool(),
        SearchCodeTool(),
        GitLogTool(),
    ]
    return {t.name: t for t in tools}


__all__ = [
    "BaseTool",
    "ToolResult",
    "ReadFileTool",
    "ListDirTool",
    "SearchCodeTool",
    "GitLogTool",
    "get_default_tools",
]