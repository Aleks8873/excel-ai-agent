"""Загрузчик реестра моделей из config/models.yaml."""

from pathlib import Path

import yaml


class ModelRegistry:
    """Реестр моделей. Читает config/models.yaml.

    Поля модели:
        id: model ID для провайдера (например, "nvidia/nemotron-3-super-120b-a12b:free")
        provider: "openrouter" | "ollama"
        status: "active" | "risk" | "retired"
        flag: CLI-флаг (например, "--cloud-nemotron-super") или None
        fallback: ключ другой модели (или None)
        deprecation_date: "YYYY-MM-DD" (или None)
        note: свободный текст (опционально)
    """

    def __init__(self, path: str | Path = "config/models.yaml"):
        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(f"Реестр моделей не найден: {self.path}")
        with self.path.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        self.models: dict[str, dict] = data.get("models") or {}
        self.default_cloud_key: str | None = data.get("default_cloud")
        self._validate()

    def _validate(self) -> None:
        """Проверяет, что fallback ссылается на существующий ключ."""
        for key, m in self.models.items():
            if not isinstance(m, dict):
                raise ValueError(f"Модель '{key}': ожидался dict, получено {type(m).__name__}")
            if "id" not in m:
                raise ValueError(f"Модель '{key}': не задан 'id'")
            fb = m.get("fallback")
            if fb is not None and fb not in self.models:
                raise ValueError(
                    f"Модель '{key}': fallback '{fb}' не найден в реестре. "
                    f"Доступные: {list(self.models.keys())}"
                )
        dc = self.default_cloud_key
        if dc is not None:
            if dc not in self.models:
                raise ValueError(
                    f"default_cloud '{dc}' не найден в реестре. "
                    f"Доступные: {list(self.models.keys())}"
                )
            if self.models[dc].get("provider") != "openrouter":
                raise ValueError(
                    f"default_cloud '{dc}' должен быть provider: openrouter"
                )

    # ---------- Доступ ----------

    def get(self, key: str) -> dict:
        """Возвращает модель по ключу. KeyError если нет."""
        if key not in self.models:
            raise KeyError(
                f"Модель '{key}' не найдена. Доступные: {list(self.models.keys())}"
            )
        return self.models[key]

    def by_flag(self, flag: str) -> tuple[str, dict] | None:
        """Ищет модель по CLI-флагу (например, '--cloud-nemotron-super')."""
        for key, m in self.models.items():
            if m.get("flag") == flag:
                return key, m
        return None

    def status_of(self, key: str) -> str:
        """Возвращает status модели ('active' | 'risk' | 'retired')."""
        return self.get(key).get("status", "unknown")

    def fallback_for(self, key: str) -> str | None:
        """Возвращает ключ fallback-модели (или None)."""
        return self.get(key).get("fallback")

    def default_cloud(self) -> str | None:
        """Ключ облачной модели по умолчанию (default_cloud из реестра)."""
        return self.default_cloud_key

    def active_models(self) -> dict[str, dict]:
        """Возвращает только модели со status='active'."""
        return {k: m for k, m in self.models.items() if m.get("status") == "active"}

    def by_provider(self, provider: str) -> dict[str, dict]:
        """Возвращает модели указанного провайдера ('openrouter' | 'ollama')."""
        return {k: m for k, m in self.models.items() if m.get("provider") == provider}

    def model_id(self, key: str) -> str:
        """Возвращает model ID для провайдера."""
        return self.get(key)["id"]

    def __repr__(self) -> str:
        return (
            f"<ModelRegistry: {len(self.models)} моделей, "
            f"active={len(self.active_models())}>"
        )
