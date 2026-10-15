"""Инструменты для работы с файловой системой (read-only)."""

import subprocess
from pathlib import Path

from .base import BaseTool, ToolResult


class ReadFileTool(BaseTool):
    """Читает файл целиком."""

    name = "read_file"
    description = "Прочитать файл по пути. Аргумент: path (строка)."

    def __init__(self, max_bytes: int = 100_000):
        self.max_bytes = max_bytes

    @staticmethod
    def _decode(data: bytes) -> str | None:
        """Пробует декодировать в нескольких кодировках."""
        # UTF-16 (BOM FF FE или FE FF)
        if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
            try:
                return data.decode("utf-16")
            except UnicodeDecodeError:
                pass
        # UTF-8 with BOM
        if data.startswith(b"\xef\xbb\xbf"):
            try:
                return data.decode("utf-8-sig")
            except UnicodeDecodeError:
                pass
        # Пробуем по очереди
        for enc in ("utf-8", "cp1251", "latin-1"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
        return None

    def run(self, path: str = "", **_) -> ToolResult:
        if not path:
            return ToolResult(ok=False, content="", error="path не задан")

        p = Path(path)
        if not p.exists():
            return ToolResult(ok=False, content="", error=f"Файл не найден: {path}")
        if not p.is_file():
            return ToolResult(ok=False, content="", error=f"Не файл: {path}")

        try:
            data = p.read_bytes()
        except Exception as e:
            return ToolResult(ok=False, content="", error=f"Ошибка чтения: {e}")

        truncated = False
        if len(data) > self.max_bytes:
            data = data[: self.max_bytes]
            truncated = True

        text = self._decode(data)
        if text is None:
            return ToolResult(
                ok=False,
                content="",
                error="Не удалось декодировать файл ни в одной кодировке",
            )

        if truncated:
            text += f"\n\n... [файл обрезан до {self.max_bytes} байт]"

        return ToolResult(ok=True, content=text)

class ListDirTool(BaseTool):
    """Список файлов и папок в директории."""

    name = "list_dir"
    description = "Список файлов в папке. Аргумент: path (строка)."

    def run(self, path: str = ".", **_) -> ToolResult:
        p = Path(path)
        if not p.exists():
            return ToolResult(ok=False, content="", error=f"Папка не найдена: {path}")
        if not p.is_dir():
            return ToolResult(ok=False, content="", error=f"Не папка: {path}")

        try:
            items = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
        except Exception as e:
            return ToolResult(ok=False, content="", error=f"Ошибка: {e}")

        lines = []
        for item in items:
            if item.is_dir():
                lines.append(f"[DIR]  {item.name}/")
            else:
                size = item.stat().st_size
                lines.append(f"       {item.name}  ({size} B)")

        if not lines:
            lines = ["(пусто)"]

        return ToolResult(ok=True, content="\n".join(lines))


class SearchCodeTool(BaseTool):
    """Поиск строки/паттерна в файлах указанной папки."""

    name = "search_code"
    description = (
        "Найти строку в файлах. Аргументы: "
        "pattern (строка), path (папка, по умолчанию '.'), "
        "extensions (список расширений, например ['.py', '.md'])."
    )

    DEFAULT_EXTS = (".py", ".md", ".txt", ".yaml", ".yml", ".json", ".toml")
    IGNORE_DIRS = {".venv", "venv", "__pycache__", ".git", ".idea", ".vscode", "node_modules"}

    def run(
        self,
        pattern: str = "",
        path: str = ".",
        extensions: list | None = None,
        max_results: int = 50,
        **_,
    ) -> ToolResult:
        if not pattern:
            return ToolResult(ok=False, content="", error="pattern не задан")

        root = Path(path)
        if not root.exists():
            return ToolResult(ok=False, content="", error=f"Путь не найден: {path}")

        exts = tuple(extensions) if extensions else self.DEFAULT_EXTS
        pattern_low = pattern.lower()
        results = []

        for file in root.rglob("*"):
            if not file.is_file():
                continue
            # Пропускаем служебные папки
            if any(part in self.IGNORE_DIRS for part in file.parts):
                continue
            if file.suffix.lower() not in exts:
                continue

            try:
                for i, line in enumerate(
                    file.read_text(encoding="utf-8", errors="ignore").splitlines(),
                    start=1,
                ):
                    if pattern_low in line.lower():
                        results.append(f"{file}:{i}: {line.strip()[:200]}")
                        if len(results) >= max_results:
                            break
            except Exception:
                continue

            if len(results) >= max_results:
                break

        if not results:
            return ToolResult(ok=True, content=f"Ничего не найдено по '{pattern}'")

        body = "\n".join(results)
        if len(results) >= max_results:
            body += f"\n\n... [показано {max_results} результатов]"
        return ToolResult(ok=True, content=body)


class GitLogTool(BaseTool):
    """Последние коммиты через git log."""

    name = "get_git_log"
    description = "Последние N коммитов. Аргумент: limit (int, по умолчанию 10)."

    def run(self, limit: int = 10, **_) -> ToolResult:
        try:
            r = subprocess.run(
                ["git", "log", f"-n{limit}", "--oneline", "--decorate"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
        except FileNotFoundError:
            return ToolResult(ok=False, content="", error="git не установлен")
        except subprocess.TimeoutExpired:
            return ToolResult(ok=False, content="", error="git timeout")

        if r.returncode != 0:
            return ToolResult(
                ok=False,
                content="",
                error=f"git вернул {r.returncode}: {r.stderr.strip()}",
            )
        return ToolResult(ok=True, content=r.stdout.strip() or "(нет коммитов)")
class WriteFileTool(BaseTool):
    """Записывает текст в файл.

    Безопасность: пишет ТОЛЬКО внутри safe_dir.
    """

    name = "write_file"
    description = (
        "Записать текст в файл. Аргументы: "
        "path (относительный путь внутри output/), content (строка)."
    )

    def __init__(self, safe_dir: str = "output"):
        self.safe_dir = Path(safe_dir).resolve()
        self.safe_dir.mkdir(parents=True, exist_ok=True)

    def run(self, path: str = "", content: str = "", **_kwargs) -> ToolResult:
        # Fallback для больших JSON: _raw_content от парсера
        raw_content = _kwargs.get("_raw_content")
        if raw_content and not content:
            import re as _re
            # Ищем значение поля "content" в сыром тексте
            m = _re.search(
                r'"content"\s*:\s*"(.*?)"\s*\}?\s*$',
                raw_content,
                _re.DOTALL,
            )
            if m:
                extracted = m.group(1)
                # Разэкранируем типичные последовательности
                extracted = (
                    extracted
                    .replace('\\"', '"')
                    .replace("\\n", "\n")
                    .replace("\\t", "\t")
                    .replace("\\\\", "\\")
                )
                content = extracted

        # Убираем префикс output/ или output\ если модель его добавила
            

        # Убираем префикс output/ или output\ если модель его добавила
        if path.lower().startswith("output/") or path.lower().startswith("output\\"):
            path = path[7:].lstrip("/\\")

        # Безопасность: только внутри safe_dir
        target = (self.safe_dir / path).resolve()
        try:
            target.relative_to(self.safe_dir)
        except ValueError:
            return ToolResult(
                ok=False,
                content="",
                error=f"Запись разрешена только внутри {self.safe_dir}",
            )

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        except Exception as e:
            return ToolResult(
                ok=False, content="", error=f"Ошибка записи: {type(e).__name__}: {e}"
            )

        return ToolResult(
            ok=True,
            content=f"Записано: {target}\nРазмер: {len(content)} символов",
        )    