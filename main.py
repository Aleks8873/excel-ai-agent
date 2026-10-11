import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

from rich.console import Console
from rich.prompt import Prompt

from agent.providers.base import Message
from agent.providers.ollama import OllamaProvider
from agent.providers.openrouter import OpenRouterProvider
from agent.router import Router
from agent.vault import ObsidianVault
console = Console()

SYSTEM_PROMPT = (
    "Ты — полезный ассистент-программист. Отвечай на русском, "
    "кратко и по делу. Если пишешь код — оформляй в блок ```."
)


def main():
    local_model = os.getenv("LOCAL_MODEL", "qwen2.5-coder:3b-instruct")
    local_timeout = float(os.getenv("OLLAMA_TIMEOUT", "180"))
    cloud_model = os.getenv("CLOUD_MODEL", "openrouter/free")

    local = OllamaProvider(model=local_model, timeout=local_timeout)
    cloud = OpenRouterProvider(model=cloud_model)

    console.print("[dim]Проверяю провайдеров...[/]")
    console.print(f"  local  ({local.name}):   {'[green]OK[/]' if local.is_available() else '[red]нет[/]'}")
    console.print(f"  cloud  ({cloud.name}):  {'[green]OK[/]' if cloud.is_available() else '[red]нет[/]'}")

    vault = ObsidianVault(root="vault")
    router = Router(local, cloud, config_path="config.yaml", vault=vault)
        # Загружаем навыки из vault/skills/
    skills = vault.read_skills()
    if skills:
        skills_text = "\n\n".join(
            f"## Навык: {name}\n\n{content}"
            for name, content in skills.items()
        )
        SYSTEM_PROMPT_FULL = (
            SYSTEM_PROMPT
            + "\n\n# Твои навыки\n\n"
            + "Ниже — правила и инструкции, которые ты должен соблюдать:\n\n"
            + skills_text
        )
        console.print(f"[dim]Загружено навыков: {len(skills)} ({', '.join(skills.keys())})[/]")
    else:
        SYSTEM_PROMPT_FULL = SYSTEM_PROMPT
        console.print("[dim]Навыков нет (vault/skills/ пуст)[/]")
        
    console.print("\n[bold green]Агент готов. /exit — выход.[/]")
    console.print("[dim]Приватное → локально. Сложное → облако. Остальное → локально.[/]\n")

    history: list[Message] = [Message(role="system", content=SYSTEM_PROMPT_FULL)]

    while True:
        try:
            user_input = Prompt.ask("[bold cyan]Ты[/]")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Сохраняю сессию...[/]")
            try:
                saved = vault.save_session(history)
                console.print(f"[dim]Сохранено: {saved}[/]")
            except Exception as e:
                console.print(f"[red]Не удалось сохранить: {e}[/]")
            console.print("[dim]Выход.[/]")
            break

        if user_input.strip().lower() in {"/exit", "/quit", "exit", "quit"}:
            console.print("[dim]Сохраняю сессию...[/]")
            try:
                saved = vault.save_session(
                    history,
                    metadata={
                        "spent_usd": round(router.spent_today_usd, 6),
                        "messages": len(history),
                    },
                )
                console.print(f"[dim]Сохранено: {saved}[/]")
            except Exception as e:
                console.print(f"[red]Не удалось сохранить сессию: {e}[/]")
            console.print("[dim]Выход.[/]")
            break
        if user_input.strip().lower() == "/cost":
            spent = router.spent_today_usd
            limit = router.daily_limit_usd
            left = limit - spent
            console.print(f"\n[bold]Расходы сегодня:[/]")
            console.print(f"  Потрачено: [yellow]${spent:.4f}[/]")
            console.print(f"  Лимит:     ${limit:.4f}")
            console.print(f"  Осталось:  [green]${left:.4f}[/]\n")
            continue
        if not user_input.strip():
            continue

        history.append(Message(role="user", content=user_input))

        with console.status("[dim]Думаю...[/]", spinner="dots"):
            try:
                choice, response = router.route_and_chat(history)
            except Exception as e:
                console.print(f"\n[red]Ошибка: {type(e).__name__}: {e}[/]\n")
                history.pop()
                continue

        history.append(Message(role="assistant", content=response.content))

        marker = "[cyan]локально[/]" if choice == "local" else "[magenta]облако[/]"
        tokens_info = (
            f"{response.input_tokens}↑ {response.output_tokens}↓"
            if response.input_tokens or response.output_tokens
            else "—"
        )
        cost_info = (
            f"${response.cost_usd:.4f} (всего ${router.spent_today_usd:.4f})"
            if response.cost_usd > 0
            else f"$0 (всего ${router.spent_today_usd:.4f})"
        )
        console.print(
            f"\n[bold yellow]Агент[/] "
            f"[dim]({marker}, {response.provider}/{response.model}, "
            f"{response.elapsed:.1f}s, {tokens_info}, {cost_info})[/]"
        )
        console.print(response.content)
        console.print()


if __name__ == "__main__":
    main()