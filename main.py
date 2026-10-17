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
from agent.tools import get_default_tools
from agent.react.loop import ReActLoop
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
    cloud_default = OpenRouterProvider(
        model=os.getenv("CLOUD_MODEL", "apodex/apodex-1.1-mini:free")
    )
    cloud_good = OpenRouterProvider(
        model=os.getenv("CLOUD_MODEL_GOOD", "anthropic/claude-haiku-5.5")
    )
    cloud_big = OpenRouterProvider(
        model=os.getenv("CLOUD_MODEL_BIG", "x-ai/grok-4.20")
    )
    cloud_deepseek = OpenRouterProvider(
        model=os.getenv("CLOUD_MODEL_DEEPSEEK", "deepseek/deepseek-v4.1-flash")
    )
    cloud_opus = OpenRouterProvider(
        model=os.getenv("CLOUD_MODEL_OPUS", "anthropic/claude-opus-5")
    )
    cloud_nemotron_super = OpenRouterProvider(
        model=os.getenv(
            "CLOUD_MODEL_NEMOTRON_SUPER",
            "nvidia/nemotron-3-super-120b-a12b:free",
        )
    )
    cloud_nemotron_ultra = OpenRouterProvider(
        model=os.getenv(
            "CLOUD_MODEL_NEMOTRON_ULTRA",
            "nvidia/nemotron-3-ultra-550b-a55b:free",
        )
    )
    cloud_north = OpenRouterProvider(
        model=os.getenv(
            "CLOUD_MODEL_NORTH",
            "cohere/north-mini-code:free",
        )
    )
    cloud_laguna_s = OpenRouterProvider(
        model=os.getenv(
            "CLOUD_MODEL_LAGUNA_S",
            "poolside/laguna-s-2.1:free",
        )
    )
    cloud_laguna_xs = OpenRouterProvider(
        model=os.getenv(
            "CLOUD_MODEL_LAGUNA_XS",
            "poolside/laguna-xs-2.1:free",
        )
    )
    # Дефолтное облако — то же, что CLOUD_MODEL, используется роутером для обычного чата
    cloud = cloud_default

    console.print("[dim]Проверяю провайдеров...[/]")
    console.print(f"  local  ({local.name}):   {'[green]OK[/]' if local.is_available() else '[red]нет[/]'}")
    console.print(f"  cloud  ({cloud.name}):  {'[green]OK[/]' if cloud.is_available() else '[red]нет[/]'}")

    vault = ObsidianVault(root="vault")
    router = Router(local, cloud, config_path="config.yaml", vault=vault)
    # Загружаем навыки из vault/skills/
    skills_all = vault.read_skills()
    if skills_all:
        # Краткие метаданные — всегда в промпте
        skills_meta_text = "\n".join(
            f"- **{s['name']}**: {s['description']}"
            for s in skills_all.values()
        )
        SYSTEM_PROMPT_BASE = (
            SYSTEM_PROMPT
            + "\n\n# Доступные навыки\n\n"
            + "У тебя есть следующие навыки. "
            + "Их подробное содержимое подгружается, когда запрос релевантен.\n\n"
            + skills_meta_text
        )
        console.print(
            f"[dim]Загружено навыков: {len(skills_all)} "
            f"({', '.join(skills_all.keys())})[/]"
        )
    else:
        SYSTEM_PROMPT_BASE = SYSTEM_PROMPT
        console.print("[dim]Навыков нет (vault/skills/ пуст)[/]")
        
    console.print("\n[bold green]Агент готов. /exit — выход.[/]")
    console.print("[dim]Приватное → локально. Сложное → облако. Остальное → локально.[/]\n")

    history: list[Message] = [Message(role="system", content=SYSTEM_PROMPT_BASE)]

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
        if user_input.strip().lower().startswith("/agent"):
            raw = user_input.strip()[6:].strip()

            # Разбираем флаги в любом порядке
            allow_write = False
            cloud_variant = None  # None = локально; "default" | "good" | "big" | "nvidia" | "gemma"

            while True:
                if raw.startswith("--apply"):
                    allow_write = True
                    raw = raw[7:].strip()
                elif raw.startswith("--cloud-deepseek"):
                    cloud_variant = "deepseek"
                    raw = raw[16:].strip()
                elif raw.startswith("--cloud-good"):
                    cloud_variant = "good"
                    raw = raw[12:].strip()
                elif raw.startswith("--cloud-nemotron-super"):
                    cloud_variant = "nemotron-super"
                    raw = raw[22:].strip()
                elif raw.startswith("--cloud-nemotron-ultra"):
                    cloud_variant = "nemotron-ultra"
                    raw = raw[22:].strip()
                elif raw.startswith("--cloud-north"):
                    cloud_variant = "north"
                    raw = raw[13:].strip()
                elif raw.startswith("--cloud-laguna-s"):
                    cloud_variant = "laguna-s"
                    raw = raw[16:].strip()
                elif raw.startswith("--cloud-laguna-xs"):
                    cloud_variant = "laguna-xs"
                    raw = raw[17:].strip()
                elif raw.startswith("--cloud-opus"):
                    cloud_variant = "opus"
                    raw = raw[12:].strip()
                elif raw.startswith("--cloud-big"):
                    cloud_variant = "big"
                    raw = raw[11:].strip()
                elif raw.startswith("--cloud"):
                    cloud_variant = "default"
                    raw = raw[7:].strip()              
                else:
                    break

            use_cloud = cloud_variant is not None

            task = raw
            if not task:
                console.print(
                    "[red]Использование: /agent [--apply] [--cloud[-good|-deepseek|-opus|-big|-north|-laguna-s|-laguna-xs]] <задача>\n"
                    "  --apply           — разрешить запись в output/\n"
                    "  --cloud-nemotron-super — Nemotron 3 Super 120B (бесплатно)\n"
                    "  --cloud-nemotron-ultra — Nemotron 3 Ultra 550B (бесплатно)\n"
                    "  --cloud-north     — Cohere North Mini Code 30B (бесплатно)\n"
                    "  --cloud-laguna-s  — Poolside Laguna S 118B (бесплатно)\n"
                    "  --cloud-laguna-xs — Poolside Laguna XS 33B (бесплатно, до 31 окт 2026)\n"
                    "  --cloud           — apodex-1.1-mini:free (МЁРТВАЯ, для истории)\n"
                    "  --cloud-good      — Claude Haiku 5.5 (~1.9 ₽)\n"
                    "  --cloud-deepseek  — DeepSeek V4.1 Flash (~1.6 ₽)\n"
                    "  --cloud-big       — Grok 4.20, 2M контекст (~1.7 ₽)\n"
                    "  --cloud-opus      — Claude Opus 5, максимум качества (~53 ₽)\n"
                    "  (без флагов — локальная модель)[/]"
                )
                continue
             # Собираем активные навыки по триггерам из задачи
            selected = vault.select_skills(task, skills_all)
            if selected["active"]:
                active_names = [s["name"] for s in selected["active"]]
                console.print(f"[dim]Активные навыки: {', '.join(active_names)}[/]")
                extra_context = "\n\n".join(
                    f"## Навык: {s['name']}\n\n{s['body']}"
                    for s in selected["active"]
                )
            else:
                extra_context = ""

            # Создаём tools с учётом --apply
            from agent.tools import get_default_tools as _get_tools
            current_tools = _get_tools(allow_write=allow_write)

            # Выбираем провайдера
            if cloud_variant == "nemotron-super":
                react_provider = cloud_nemotron_super
                provider_label = f"облако ({cloud_nemotron_super.model})"
            elif cloud_variant == "nemotron-ultra":
                react_provider = cloud_nemotron_ultra
                provider_label = f"облако ({cloud_nemotron_ultra.model})"
            elif cloud_variant == "north":
                react_provider = cloud_north
                provider_label = f"облако ({cloud_north.model})"
            elif cloud_variant == "laguna-s":
                react_provider = cloud_laguna_s
                provider_label = f"облако ({cloud_laguna_s.model})"
            elif cloud_variant == "laguna-xs":
                react_provider = cloud_laguna_xs
                provider_label = f"облако ({cloud_laguna_xs.model})"
            elif cloud_variant == "good":
                react_provider = cloud_good
                provider_label = f"облако ({cloud_good.model})"
            elif cloud_variant == "deepseek":
                react_provider = cloud_deepseek
                provider_label = f"облако ({cloud_deepseek.model})"
            elif cloud_variant == "opus":
                react_provider = cloud_opus
                provider_label = f"облако ({cloud_opus.model})"
            elif cloud_variant == "big":
                react_provider = cloud_big
                provider_label = f"облако ({cloud_big.model})"
            elif cloud_variant == "default":
                react_provider = cloud_default
                provider_label = f"облако ({cloud_default.model})"
            else:
                react_provider = local
                provider_label = "локально"

            # Создаём loop с актуальными навыками.
            # Fallback: если основная модель — не Super, страхуемся Super.
            # Если основная — Super, fallback не нужен (нечем страховать).
            react_fallback = (
                None
                if react_provider is cloud_nemotron_super
                else cloud_nemotron_super
            )
            react = ReActLoop(
                provider=react_provider,
                tools=current_tools,
                max_steps=15,
                verbose=True,
                extra_context=extra_context,
                fallback_provider=react_fallback,
            )

            if allow_write:
                console.print("[yellow]Режим записи включён: разрешён write_file в output/[/]")
            console.print(f"[dim]Провайдер ReAct: {provider_label}[/]")

            console.print(f"\n[bold cyan]ReAct-агент запущен:[/] {task}\n")
            try:
                react_result = react.run(task)
                console.print(f"\n[bold green]Финальный ответ:[/]")
                console.print(react_result.final_answer)
                cost_str = (
                    f"${react_result.total_cost_usd:.4f}"
                    if react_result.total_cost_usd > 0
                    else "$0"
                )
                model_str = (
                    f"{react_result.provider}/{react_result.model}"
                    if react_result.model
                    else "?"
                )
                console.print(
                    f"\n[dim](шагов: {react_result.iterations}, "
                    f"модель: {model_str}, "
                    f"токенов: {react_result.total_prompt_tokens}↑ "
                    f"{react_result.total_completion_tokens}↓, "
                    f"стоимость: {cost_str}, "
                    f"время: {react_result.elapsed_total:.1f}s, "
                    f"остановка: {react_result.stopped_reason})[/]\n"
                )
            except Exception as e:
                console.print(f"[red]Ошибка ReAct: {type(e).__name__}: {e}[/]\n")
            continue    
        # Выбираем активные навыки по триггерам
        selected = vault.select_skills(user_input, skills_all)
        active_names = [s["name"] for s in selected["active"]]

        if selected["active"]:
            console.print(f"[dim]Активные навыки: {', '.join(active_names)}[/]")

        # Собираем system-контекст с активными навыками
        if selected["active"]:
            active_text = "\n\n".join(
                f"## Навык: {s['name']}\n\n{s['body']}"
                for s in selected["active"]
            )
            system_with_skills = (
                SYSTEM_PROMPT_BASE
                + "\n\n# Активные навыки (релевантны текущему запросу)\n\n"
                + active_text
            )
        else:
            system_with_skills = SYSTEM_PROMPT_BASE

        # Обновляем system-сообщение в истории
        history[0] = Message(role="system", content=system_with_skills)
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