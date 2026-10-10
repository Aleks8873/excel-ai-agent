"""Работа с Obsidian vault: сохранение сессий, чтение памяти и навыков."""

from pathlib import Path
from datetime import datetime
from typing import Iterable

import frontmatter


class ObsidianVault:
    """Обёртка над папкой vault/.

    Структура:
        vault/
          memory/          — долгосрочная память (сессии, факты)
            sessions/      — сессии диалога
            expenses/      — расходы (пишет Router)
          skills/          — навыки агента (инструкции, промпты)
    """

    def __init__(self, root: str | Path = "vault"):
        self.root = Path(root)
        self.memory_dir = self.root / "memory"
        self.sessions_dir = self.memory_dir / "sessions"
        self.skills_dir = self.root / "skills"

        # Создаём все нужные папки при инициализации
        for d in (self.memory_dir, self.sessions_dir, self.skills_dir):
            d.mkdir(parents=True, exist_ok=True)

    # ---------- Сохранение сессии ----------

    def save_session(
        self,
        history: list,
        metadata: dict | None = None,
    ) -> Path:
        """Сохраняет историю диалога в vault/memory/sessions/YYYY-MM-DD_HH-MM.md.

        history: список Message (role, content).
        metadata: доп. поля (модель, токены, стоимость).
        """
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%d")
        time_str = now.strftime("%H-%M-%S")
        filename = f"{date_str}_{time_str}.md"
        path = self.sessions_dir / filename

        # Формируем frontmatter
        meta = {
            "date": date_str,
            "time": now.strftime("%H:%M:%S"),
        }
        if metadata:
            meta.update(metadata)

        # Формируем тело в виде markdown
        lines = []
        for msg in history:
            role = getattr(msg, "role", "unknown")
            content = getattr(msg, "content", "")
            if role == "system":
                continue  # system prompt не сохраняем
            prefix = "**Ты:**" if role == "user" else "**Агент:**"
            lines.append(f"{prefix}\n\n{content}\n")

        body = "\n---\n\n".join(lines) if lines else "(пустая сессия)"

        # Создаём frontmatter-объект и сохраняем
        post = frontmatter.Post(body, **meta)
        with path.open("w", encoding="utf-8") as f:
            f.write(frontmatter.dumps(post))

        return path

    # ---------- Чтение памяти ----------

    def read_memory_files(self) -> Iterable[tuple[Path, dict, str]]:
        """Генератор: (путь, frontmatter, тело) по всем файлам в memory/."""
        for path in self.memory_dir.rglob("*.md"):
            try:
                post = frontmatter.load(path)
                yield path, dict(post.metadata), post.content
            except Exception:
                continue

    # ---------- Навыки ----------

    def read_skills(self) -> dict[str, str]:
        """Читает vault/skills/*.md. Возвращает {имя_файла: содержимое}."""
        skills = {}
        if not self.skills_dir.exists():
            return skills
        for path in self.skills_dir.glob("*.md"):
            try:
                post = frontmatter.load(path)
                skills[path.stem] = post.content
            except Exception:
                continue
        return skills

    # ---------- Поиск (RAG-lite) ----------

    def search(self, query: str, limit: int = 5) -> list[tuple[Path, str]]:
        """Простой поиск по ключевым словам в memory/.

        Возвращает список (путь, релевантный кусок).
        """
        # Разбиваем запрос на слова длиннее 3 символов
        words = [w.lower() for w in query.split() if len(w) > 3]
        if not words:
            return []

        results = []
        for path, meta, body in self.read_memory_files():
            # Пропускаем сами сессии, чтобы не искать в текущем диалоге
            if "sessions" in str(path):
                continue

            body_low = body.lower()
            # Считаем сколько слов запроса встречается
            score = sum(1 for w in words if w in body_low)
            if score > 0:
                # Берём первые 500 символов вокруг первого совпадения
                snippet = self._extract_snippet(body, words[0], window=500)
                results.append((path, snippet, score))

        # Сортируем по score, берём топ-N
        results.sort(key=lambda x: x[2], reverse=True)
        return [(p, s) for p, s, _ in results[:limit]]

    @staticmethod
    def _extract_snippet(text: str, keyword: str, window: int = 500) -> str:
        """Вырезает кусок текста вокруг первого вхождения keyword."""
        idx = text.lower().find(keyword.lower())
        if idx < 0:
            return text[:window]
        start = max(0, idx - window // 2)
        end = min(len(text), idx + window // 2)
        return text[start:end]