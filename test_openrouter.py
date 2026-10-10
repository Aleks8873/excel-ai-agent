from dotenv import load_dotenv
load_dotenv()

from agent.providers.base import Message
from agent.providers.openrouter import OpenRouterProvider


provider = OpenRouterProvider()

print(f"API key загружен: {'да' if provider.api_key else 'НЕТ'}")
print(f"Доступен: {provider.is_available()}")

if provider.is_available():
    response = provider.chat([
        Message(role="user", content="Ответь одним предложением: что такое облачная LLM?")
    ])
    print(f"\n[{response.elapsed:.1f}s] {response.provider}/{response.model}")
    print(response.content)
else:
    print("OpenRouter недоступен. Проверь ключ и интернет.")