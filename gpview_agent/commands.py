"""Slash commands. Typing / filters this list, the way a terminal agent exposes its controls."""

from __future__ import annotations

from gpview_agent.router import SPECIALISTS

COMMANDS = (
    ("/model", "choose the model"),
    ("/effort", "choose reasoning effort: low, medium, or high"),
    ("/agents", "choose which agent handles the work"),
    ("/answer", "explain the analysis and do not run it"),
    ("/plan", "list the steps and do not run them"),
    ("/act", "run the analysis with tools"),
    ("/fix", "repair the last failed step"),
    ("/key", "add the API key for this model"),
    ("/gateway", "show Slack and the inbox gateway"),
    ("/skills", "show the steps each agent follows"),
    ("/clear", "start a new conversation"),
    ("/quit", "leave"),
)


def all_commands() -> list[tuple[str, str]]:
    commands = list(COMMANDS)
    for name, spec in SPECIALISTS.items():
        commands.append((f"/{name}", spec["purpose"]))
    return commands


def matching_commands(typed: str) -> list[tuple[str, str]]:
    if not typed.startswith("/"):
        return []
    needle = typed.lower()
    return [item for item in all_commands() if item[0].startswith(needle)]
