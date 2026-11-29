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
    ('/history', 'list recent jobs in this folder'),
    ('/results', 'show output files: /results [job id]'),
    ('/files', 'list scientific inputs in the current directory'),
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


def command_reply(text: str) -> str | None:
    """A slash command from Slack or the inbox. None means it is a normal request."""
    raw = " ".join(text.strip().split())
    if not raw:
        return None
    head = raw.split()[0]
    if head.count("/") > 1:
        return None
    if head == "/gateway":
        from gpview_agent.gateway import status_text

        return status_text()
    known = {name for name, _purpose in all_commands()} | {"/help", "/?", "/provider", "/clear"}
    if raw in {"?", "help"} or head in known:
        return "That command is for the gpview terminal. /gateway shows the gateway status."
    if head.startswith("/") and head[1:].replace("-", "").isidentifier():
        return "Unknown command. In the terminal, type / to see the list."
    return None
