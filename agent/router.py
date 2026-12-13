from pathlib import Path
from datetime import date
import re
import yaml

from agent.providers.base import BaseProvider, Message, LLMResponse
from agent.vault import ObsidianVault

class Router:
    """Решает, куда отправить запрос: локально или в облако."""

    def __init__(
        self,
        local: BaseProvider,
        cloud: BaseProvider,
        config_path: str | Path = "config.yaml",
        vault: ObsidianVault | None = None,
        expenses_dir: str | Path | None = None,
    ):
        self.local = local
        self.cloud = cloud
        self.config = self._load_config(config_path)
        self.vault = vault

        # Счётчик расходов
        self.daily_limit_usd = float(self.config.get("daily_limit_usd", 0.50))
        self._expenses_dir = (
            Path(expenses_dir) if expenses_dir else Path("vault/memory/expenses")
        )
        self._expenses_dir.mkdir(parents=True, exist_ok=True)
        # Расходы за сегодня, уже записанные в файл (в т.ч. ReAct и прошлыми
        # процессами): без этого счётчик всегда начинался с нуля и дневной
        # лимит не ограничивал ничего.
        self.spent_today_usd = self._load_today_spend()

    def _load_config(self, path: str | Path) -> dict:
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(
                f"Конфиг {p} не найден. Создай config.yaml в корне проекта."
            )
        with p.open("r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    _RE_COST = re.compile(r"\|\s*\$([0-9]+(?:\.[0-9]+)?)\s*$", re.MULTILINE)

    def _load_today_spend(self) -> float:
        """Сумма сегодняшних расходов из vault/memory/expenses/YYYY-MM-DD.md."""
        path = self._expenses_dir / f"{date.today().isoformat()}.md"
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return 0.0
        total = 0.0
        for raw in self._RE_COST.findall(text):
            try:
                total += float(raw)
            except ValueError:
                continue
        return total

    def add_spend(self, cost_usd: float) -> None:
        """Учесть расход, уже записанный в файл другим компонентом (ReAct)."""
        if cost_usd and cost_usd > 0:
            self.spent_today_usd += float(cost_usd)

    def _is_private(self, text: str) -> bool:
        """Проверка на приватность — используется в fallback."""
        low = text.lower()
        return any(
            kw.lower() in low
            for kw in self.config["routing"].get("private_keywords", [])
        )

    def _classify(self, text: str) -> str:
        """Возвращает 'local' или 'cloud' для данного запроса."""
        if self._is_private(text):
            return "local"

        low = text.lower()
        for kw in self.config["routing"].get("cloud_keywords", []):
            if kw.lower() in low:
                return "cloud"

        return "local"

    def _get_provider(self, choice: str) -> BaseProvider:
        return self.local if choice == "local" else self.cloud

    def _get_fallback(self, choice: str) -> BaseProvider:
        return self.cloud if choice == "local" else self.local

    def _inject_memory(
        self,
        messages: list[Message],
        query: str,
    ) -> list[Message]:
        """Ищет релевантное в vault/memory/ и вставляет как system-сообщение."""
        if not self.vault or not query.strip():
            return messages

        results = self.vault.search(query, limit=3)
        if not results:
            return messages

        # Собираем контекст из найденных кусков
        snippets = []
        for path, snippet in results:
            rel = path.relative_to(self.vault.root) if hasattr(path, "relative_to") else path
            snippets.append(f"### Из {rel}\n\n{snippet.strip()}")

        context = (
            "# Контекст из долгосрочной памяти\n\n"
            "Ниже — фрагменты из прошлых сессий, которые могут быть релевантны.\n"
            "Используй их, если они относятся к вопросу. Если не относятся — игнорируй.\n\n"
            + "\n\n---\n\n".join(snippets)
        )

        memory_msg = Message(role="system", content=context)

        # Вставляем memory_msg после system-сообщений, но перед user
        system_msgs = [m for m in messages if m.role == "system"]
        non_system = [m for m in messages if m.role != "system"]
        return system_msgs + [memory_msg] + non_system

    def _prepare_payload(self, messages: list[Message]) -> list[Message]:
        """system + последние 6 сообщений, но с лимитом по объёму.

        Если суммарно символов больше HISTORY_CHAR_LIMIT — оставляем
        system + минимум 2 последних сообщения (свежие важнее).
        """
        system_msgs = [m for m in messages if m.role == "system"]
        non_system = [m for m in messages if m.role != "system"]
        tail = non_system[-6:]

        _LIMIT = 40000
        def _size(ms):
            return sum(len(m.content or "") for m in ms)

        # Режем с начала tail, пока не уложимся (минимум 2 последних).
        while len(tail) > 2 and _size(system_msgs + tail) > _LIMIT:
            tail = tail[1:]
        return system_msgs + tail
    def _calc_cost(
        self,
        response: LLMResponse,
        provider_name: str,
        model_name: str,
    ) -> float:
        """Считает стоимость запроса в USD. Приоритет: cost из ответа провайдера → таблица цен → 0."""
        # 1. Провайдер сам вернул cost (OpenRouter умеет)
        if response.cost_usd > 0:
            return response.cost_usd

        # 2. Считаем по таблице (для Ollama или моделей без cost)
        pricing = self.config.get("pricing", {}).get(model_name)
        if not pricing:
            return 0.0

        input_cost = (response.input_tokens / 1_000_000) * pricing.get("input", 0.0)
        output_cost = (response.output_tokens / 1_000_000) * pricing.get("output", 0.0)
        return input_cost + output_cost

    def _log_expense(
        self,
        response: LLMResponse,
        provider_name: str,
        cost_usd: float,
    ) -> None:
        """Пишет строку расхода в vault/memory/expenses/YYYY-MM-DD.md."""
        today = date.today().isoformat()
        path = self._expenses_dir / f"{today}.md"

        line = (
            f"- {provider_name}/{response.model} | "
            f"{response.input_tokens}↑ {response.output_tokens}↓ | "
            f"${cost_usd:.6f}\n"
        )

        # Если файла нет — создаём с заголовком
        if not path.exists():
            header = f"# Расходы за {today}\n\n"
            path.write_text(header, encoding="utf-8")

        with path.open("a", encoding="utf-8") as f:
            f.write(line)

    def _check_limit(self) -> None:
        """Бросает RuntimeError, если превышен дневной лимит."""
        if self.spent_today_usd >= self.daily_limit_usd:
            raise RuntimeError(
                f"Дневной лимит превышен: "
                f"${self.spent_today_usd:.4f} >= ${self.daily_limit_usd:.4f}. "
                f"Агент остановлен."
            )

    def route_and_chat(
        self,
        messages: list[Message],
    ) -> tuple[str, "object"]:
        """Определяет провайдера, отправляет запрос, при неудаче — fallback."""
        last_user = next(
            (m.content for m in reversed(messages) if m.role == "user"),
            "",
        )
        choice = self._classify(last_user)
        provider = self._get_provider(choice)

        if not provider.is_available():
            fallback = self._get_fallback(choice)
            if not fallback.is_available():
                raise RuntimeError(
                    f"Ни {provider.name}, ни {fallback.name} недоступны."
                )
            provider = fallback
            choice = "local" if choice == "cloud" else "cloud"

        payload = self._prepare_payload(messages)
        # Память подмешиваем ТОЛЬКО для локала — облако не должно видеть прошлое
        if choice == "local":
            payload = self._inject_memory(payload, last_user)

        # Лимит проверяем ДО запроса: если уже на лимите — не тратим
        # деньги на ещё один вызов и не логируем расход, которого не было.
        self._check_limit()

        try:
            response = provider.chat(payload)
            cost = self._calc_cost(response, provider.name, response.model)
            self.spent_today_usd += cost
            self._log_expense(response, provider.name, cost)
            return choice, response
        except Exception as exc:
            # Приватный запрос не отправляем в облако как fallback.
            if choice == "local" and self._is_private(last_user):
                raise RuntimeError(
                    f"Локальная модель не справилась ({type(exc).__name__}). "
                    f"Запрос приватный — в облако не отправляю."
                ) from exc

            fallback = self._get_fallback(choice)
            if fallback.is_available():
                print(
                    f"[router] {provider.name} упал ({type(exc).__name__}: {exc}), "
                    f"переключаюсь на {fallback.name}"
                )
                fb_choice = "local" if choice == "cloud" else "cloud"
                fb_payload = self._prepare_payload(messages)
                response = fallback.chat(fb_payload)
                # Fallback тоже тратит деньги: логируем расход и увеличиваем счётчик
                fb_cost = self._calc_cost(response, fallback.name, response.model)
                self.spent_today_usd += fb_cost
                self._log_expense(response, fallback.name, fb_cost)
                return fb_choice, response
            raise
