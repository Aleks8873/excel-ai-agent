"""Запуск TUI: python -m agent.tui [--apply] [--cloud-<ключ>] [<задача>]."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")

from agent.models import ModelRegistry
from agent.providers.ollama import OllamaProvider
from agent.providers.openrouter import OpenRouterProvider
from agent.react.loop import ReActLoop
from agent.tools import get_default_tools
from agent.vault import ObsidianVault

from agent.tui.app import AgentApp


def parse_flags(raw: str, registry: ModelRegistry) -> tuple[str, bool, str | None, str | None]:
    """Разбирает [--apply] [--cloud-<ключ>] <задача>.

    Возвращает (task, allow_write, cloud_key, error_msg).
    error_msg != None — флаг битый, задачу не запускаем.
    """
    allow_write = False
    cloud_key: str | None = None

    while raw and raw.startswith("--"):
        flag = raw.split(maxsplit=1)[0]
        rest = raw[len(flag):].strip()

        if flag == "--apply":
            allow_write = True
            raw = rest
            continue

        if flag.startswith("--cloud"):
            matched = registry.by_flag(flag)
            if matched is None:
                return "", allow_write, None, f"неизвестный флаг '{flag}'"
            key_candidate, m = matched
            if cloud_key is not None and cloud_key != key_candidate:
                return "", allow_write, None, (
                    f"два разных --cloud-флага: '{cloud_key}' и '{key_candidate}'"
                )
            cloud_key = key_candidate
            raw = rest
            if m.get("status") == "retired":
                fb = registry.fallback_for(cloud_key)
                if fb:
                    cloud_key = fb
            continue

        return "", allow_write, None, f"неизвестный флаг '{flag}'"

    return raw, allow_write, cloud_key, None


def build_react(
    *,
    registry: ModelRegistry,
    providers: dict[str, OpenRouterProvider],
    local: OllamaProvider,
    vault: ObsidianVault,
    cloud_key: str | None,
    allow_write: bool,
    task: str,
) -> ReActLoop:
    """Собирает ReActLoop 1:1 как в main.py. ValueError — облачного провайдера нет."""
    skills_all = vault.read_skills()
    selected = vault.select_skills(task, skills_all) if skills_all else {"active": []}
    if selected["active"]:
        extra_context = "\n\n".join(
            f"## Навык: {s['name']}\n\n{s['body']}" for s in selected["active"]
        )
    else:
        extra_context = ""

    current_tools = get_default_tools(allow_write=allow_write)

    if cloud_key is not None:
        if cloud_key not in providers:
            raise ValueError(
                f"модель '{cloud_key}' есть в реестре, но провайдер не создан"
            )
        react_provider = providers[cloud_key]
    else:
        react_provider = (
            providers.get(registry.default_cloud())
            if registry.default_cloud()
            else None
        ) or providers.get("ultra") or local

    fb_key = registry.fallback_for(cloud_key) if cloud_key else None
    if fb_key and fb_key in providers:
        react_fallback = providers[fb_key]
    else:
        react_fallback = None
        for k in ("ultra", "good"):
            if k in providers and k != cloud_key:
                react_fallback = providers[k]
                break
        if react_fallback is None:
            for k, p in providers.items():
                if k not in ("super", cloud_key):
                    react_fallback = p
                    break

    return ReActLoop(
        provider=react_provider,
        tools=current_tools,
        max_steps=50,
        verbose=False,
        extra_context=extra_context,
        fallback_provider=react_fallback,
        vault=vault,
        contract=os.getenv("AGENT_CONTRACT") or (
            "contract.json" if Path("contract.json").exists() else None
        ),
    )


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv

    registry = ModelRegistry("config/models.yaml")
    local_timeout = float(os.getenv("OLLAMA_TIMEOUT", "180"))
    local_key = "local_7b" if "local_7b" in registry.models else "local_3b"
    local_model = registry.model_id(local_key)
    local = OllamaProvider(model=local_model, timeout=local_timeout)

    providers: dict[str, OpenRouterProvider] = {}
    for key, m in registry.models.items():
        if m.get("provider") != "openrouter":
            continue
        providers[key] = OpenRouterProvider(model=m["id"])

    vault = ObsidianVault(root="vault")

    raw = " ".join(argv).strip()
    task, allow_write, cloud_key, error = parse_flags(raw, registry)
    if error:
        print(f"[tui] ошибка: {error}", file=sys.stderr)
        return 2
    if not task:
        task = ""

    try:
        react = build_react(
            registry=registry,
            providers=providers,
            local=local,
            vault=vault,
            cloud_key=cloud_key,
            allow_write=allow_write,
            task=task,
        )
    except ValueError as e:
        print(f"[tui] ошибка: {e}", file=sys.stderr)
        return 2

    app = AgentApp(
        react=react,
        task=task,
        allow_write=allow_write,
        cloud_key=cloud_key,
    )
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
