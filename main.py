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
from agent.models import ModelRegistry
console = Console()

SYSTEM_PROMPT = (
    "Ты — полезный ассистент-программист. Отвечай на русском, "
    "кратко и по делу. Если пишешь код — оформляй в блок ```."
)


def main():
    # Загружаем реестр моделей из config/models.yaml
    registry = ModelRegistry("config/models.yaml")

    local_timeout = float(os.getenv("OLLAMA_TIMEOUT", "180"))

    # Локальный провайдер — из реестра (local_7b, при отсутствии — local_3b)
    local_key = "local_7b" if "local_7b" in registry.models else "local_3b"
    local_model = registry.model_id(local_key)
    local = OllamaProvider(model=local_model, timeout=local_timeout)

    # Все облачные провайдеры — из реестра
    providers: dict[str, OpenRouterProvider] = {}
    for key, m in registry.models.items():
        if m.get("provider") != "openrouter":
            continue
        providers[key] = OpenRouterProvider(model=m["id"])

    # Дефолтное облако — для роутера (обычный чат)
    cloud = providers.get("good") or next(iter(providers.values()))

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
            cloud_key: str | None = None  # ключ модели в реестре (или None = локально)

            # Сначала --apply
            if raw.startswith("--apply"):
                allow_write = True
                raw = raw[7:].strip()

            # Потом --cloud-* — ищем точное совпадение по флагу из реестра
            if raw.startswith("--cloud"):
                # Извлекаем первый токен
                flag = raw.split()[0] if raw else ""
                matched = registry.by_flag(flag)
                if matched is not None:
                    cloud_key, m = matched
                    raw = raw[len(flag):].strip()
                    if m.get("status") == "retired":
                        console.print(
                            f"[yellow]Модель '{cloud_key}' помечена как retired "
                            f"({m.get('note', '')}). Используем fallback.[/]"
                        )
                        fb = registry.fallback_for(cloud_key)
                        if fb:
                            cloud_key = fb
                else:
                    console.print(
                        f"[red]Флаг '{flag}' не найден в реестре моделей. "
                        f"Проверь config/models.yaml.[/]"
                    )
                    continue

            use_cloud = cloud_key is not None

            task = raw
            if not task:
                # Help-текст генерируется из реестра
                lines = [
                    "[red]Использование: /agent [--apply] [--cloud-<ключ>] <задача>\n",
                    "  --apply  — разрешить запись в output/\n",
                    "  Доступные --cloud-флаги (из config/models.yaml):\n",
                ]
                for key, m in registry.models.items():
                    flag = m.get("flag")
                    if not flag:
                        continue
                    status = m.get("status", "?")
                    note = m.get("note", "")
                    marker = " [red](retired)[/]" if status == "retired" else (
                        " [yellow](risk)[/]" if status == "risk" else ""
                    )
                    suffix = f" — {note}" if note else ""
                    lines.append(f"  {flag:<28} {m['id']}{marker}{suffix}\n")
                lines.append("  (без флагов — локальная модель)[/]")
                console.print("".join(lines))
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

            # Выбираем провайдера из реестра
            if cloud_key is not None:
                if cloud_key not in providers:
                    console.print(
                        f"[red]Модель '{cloud_key}' есть в реестре, но провайдер "
                        f"не создан (provider != openrouter?).[/]"
                    )
                    continue
                react_provider = providers[cloud_key]
                provider_label = f"облако ({registry.model_id(cloud_key)})"
            else:
                react_provider = local
                provider_label = "локально"

            # P2.2: проверка дневного лимита ДО запуска ReAct
            if router.spent_today_usd >= router.daily_limit_usd:
                console.print(
                    f"[red]Дневной лимит превышен: "
                    f"${router.spent_today_usd:.4f} >= ${router.daily_limit_usd:.4f}. "
                    f"ReAct не запущен. /cost — подробности.[/]\n"
                )
                continue

            # Fallback из реестра (для текущей модели)
            fb_key = registry.fallback_for(cloud_key) if cloud_key else None
            if fb_key and fb_key in providers:
                react_fallback = providers[fb_key]
            else:
                # Дефолтный fallback — super, если он не сам текущий
                react_fallback = (
                    providers.get("super")
                    if cloud_key != "super"
                    else None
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

                # P2.1: логируем расходы ReAct в vault/memory/expenses/
                if react_result.total_prompt_tokens or react_result.total_completion_tokens:
                    from datetime import date as _date
                    _today = _date.today().isoformat()
                    _exp_dir = Path("vault/memory/expenses")
                    _exp_dir.mkdir(parents=True, exist_ok=True)
                    _exp_path = _exp_dir / f"{_today}.md"
                    _model = (
                        f"{react_result.provider}/{react_result.model}"
                        if react_result.model
                        else "?"
                    )
                    _line = (
                        f"- {_model} | "
                        f"{react_result.total_prompt_tokens}↑ "
                        f"{react_result.total_completion_tokens}↓ | "
                        f"${react_result.total_cost_usd:.6f}\n"
                    )
                    if not _exp_path.exists():
                        _exp_path.write_text(
                            f"# Расходы за {_today}\n\n", encoding="utf-8"
                        )
                    with _exp_path.open("a", encoding="utf-8") as _f:
                        _f.write(_line)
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