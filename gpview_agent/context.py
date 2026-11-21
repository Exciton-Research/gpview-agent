"""Compress the model context when it gets close to 100k tokens."""

from __future__ import annotations

import json
from pathlib import Path

TOKEN_LIMIT = 100_000
COMPRESS_AT = 80_000
KEEP_TOKENS = 24_000


def estimate_tokens(messages: list[dict]) -> int:
    """Rough token count. Four characters stand in for one token."""
    return sum(_message_tokens(message) for message in messages)


def compress(messages: list[dict]) -> str | None:
    """Replace older turns with a workspace summary once the context nears 100k tokens."""
    if estimate_tokens(messages) < COMPRESS_AT:
        return None
    system = [message for message in messages if message.get("role") == "system" and not message.get("summary")]
    system_ids = {id(message) for message in system}
    body = [message for message in messages if id(message) not in system_ids]
    turns = _turns(body)
    kept: list[list[dict]] = []
    used = estimate_tokens(system)
    for turn in reversed(turns):
        cost = estimate_tokens(turn)
        if kept and used + cost > KEEP_TOKENS:
            break
        kept.append(turn)
        used += cost
    kept.reverse()
    kept_ids = {id(message) for turn in kept for message in turn}
    dropped = [message for message in body if id(message) not in kept_ids]
    summary = {
        "role": "system",
        "summary": True,
        "content": _summary(dropped),
    }
    messages[:] = system + [summary] + [message for turn in kept for message in turn]
    if estimate_tokens(messages) >= TOKEN_LIMIT:
        _shrink_kept(messages)
    return (
        "Context is close to 100k tokens. Older turns were compressed into a workspace summary. "
        "The screen transcript is unchanged."
    )


def _message_tokens(message: dict) -> int:
    chunks = []
    for key in ("content", "tool_calls", "response_output", "anthropic_content"):
        value = message.get(key)
        if value:
            chunks.append(value if isinstance(value, str) else json.dumps(value))
    return max(1, len("\n".join(chunks)) // 4) if chunks else 1


def _turns(messages: list[dict]) -> list[list[dict]]:
    turns: list[list[dict]] = []
    current: list[dict] = []
    for message in messages:
        if message.get("role") == "user" and current:
            turns.append(current)
            current = [message]
        else:
            current.append(message)
    if current:
        turns.append(current)
    return turns


def _summary(messages: list[dict]) -> str:
    lines = [
        "Earlier conversation, compressed because the context was close to 100k tokens.",
        "Trust this summary for older files and results.",
        _workspace_brief(),
        "Important earlier turns:",
    ]
    facts = _facts(messages)
    if facts:
        lines.extend(f"- {fact}" for fact in facts)
    else:
        lines.append("- none")
    return "\n".join(lines)


def _workspace_brief() -> str:
    from gpview_agent.workspace import root

    folder = root()
    lines = [f"Workspace: {folder}"]
    for name in ("logs", "experiments"):
        lines.append(f"{name}: {_files(folder / name)}")
    return "\n".join(lines)


def _files(directory: Path) -> str:
    if not directory.is_dir():
        return "none"
    shown = []
    extra = 0
    for path in sorted(directory.rglob("*")):
        if not path.is_file():
            continue
        if len(shown) < 40:
            shown.append(path.relative_to(directory).as_posix())
        else:
            extra += 1
            if extra >= 200:
                break
    if not shown:
        return "empty"
    text = ", ".join(shown)
    if extra:
        text += f", and {extra} more"
    return text


def _facts(messages: list[dict]) -> list[str]:
    facts = []
    for message in messages:
        role = message.get("role")
        if message.get("summary") and message.get("content"):
            facts.append(_clip(str(message["content"]), 800))
            continue
        if role == "user":
            first = _first_line(message.get("content"))
            if first:
                facts.append("user: " + _clip(first, 240))
        elif role == "tool":
            facts.append(f"{message.get('name') or 'tool'}: {_short_result(message.get('content'))}")
        elif role == "assistant":
            first = _first_line(message.get("content"))
            if first:
                facts.append("reply: " + _clip(first, 240))
    if len(facts) > 30:
        facts = facts[:12] + ["..."] + facts[-16:]
    return facts


def _short_result(content) -> str:
    text = str(content or "")
    try:
        payload = json.loads(text)
    except (TypeError, ValueError):
        return _clip(text, 180)
    if not isinstance(payload, dict):
        return _clip(text, 180)
    kept = []
    for key in ("error", "output", "path", "kind", "natoms", "nbonds", "link", "frames"):
        if payload.get(key) not in (None, "", []):
            kept.append(f"{key}={payload[key]}")
    return _clip("; ".join(kept) or text, 180)


def _first_line(content) -> str:
    return str(content or "").strip().splitlines()[0] if str(content or "").strip() else ""


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _shrink_kept(messages: list[dict]) -> None:
    """A single kept turn can still be huge. Shorten every message except the latest request."""
    latest = len(messages) - 1
    for index, message in enumerate(messages):
        if index == latest and message.get("role") == "user":
            continue
        content = message.get("content")
        if isinstance(content, str) and len(content) > 8000:
            message["content"] = content[:8000] + "\n...[shortened]"
        message.pop("response_output", None)
        message.pop("anthropic_content", None)
    last = messages[-1] if messages else None
    if last and last.get("role") == "user" and isinstance(last.get("content"), str) and len(last["content"]) > 32000:
        last["content"] = last["content"][:32000] + "\n...[shortened]"
