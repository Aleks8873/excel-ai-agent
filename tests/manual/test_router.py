from agent.router import Router
from agent.providers.ollama import OllamaProvider
from agent.providers.openrouter import OpenRouterProvider

router = Router(
    OllamaProvider(),
    OpenRouterProvider(),
    config_path="config.yaml",
)

print("=== Загруженный конфиг ===")
print(router.config)
print()

print("=== Классификация ===")
tests = [
    "Вот пароль от базы: secret123, проверь архитектуру подключения",
    "Объясни подробно, что такое dependency injection",
    "Привет, как дела",
    "Мой клиент: Иван Петров, помоги составить письмо",
    "Разберись, почему не работает деплой",
]
for t in tests:
    choice = router._classify(t)
    marker = "✅" if (("пароль" in t.lower() or "клиент:" in t.lower()) and choice == "local") else "  "
    print(f"{choice:6} {marker} ← {t}")
    