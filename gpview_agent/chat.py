"""Natural-language chat. A model chooses GPView tools, then the tools compute the numbers."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import gpview_agent.loop  # noqa: F401  registers the tools
from gpview_agent.registry import registry
from gpview_agent.skills_loader import load_skills, steps_of


class ModelError(Exception):
    pass


@dataclass
class Settings:
    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = ""

    @property
    def ready(self) -> bool:
        if not self.model:
            return False
        if self.api_key:
            return True
        return "api.openai.com" not in self.base_url


def load_settings(model: str | None = None) -> Settings:
    file_values: dict = {}
    path = Path.home() / ".config" / "gpview" / "config.json"
    if path.exists():
        file_values = json.loads(path.read_text())
    api_key = os.environ.get("GPVIEW_API_KEY") or os.environ.get("OPENAI_API_KEY") or file_values.get("api_key") or ""
    base_url = os.environ.get("GPVIEW_BASE_URL") or file_values.get("base_url") or "https://api.openai.com/v1"
    chosen = model or os.environ.get("GPVIEW_MODEL") or file_values.get("model") or ""
    if not chosen and api_key and "api.openai.com" in base_url:
        chosen = "gpt-4.1"
    return Settings(api_key=str(api_key), base_url=str(base_url).rstrip("/"), model=str(chosen))


def system_prompt() -> str:
    lines = [
        "You are the GPView analysis agent in a chat.",
        "People describe wavefunction and structure analysis in ordinary language. You decide which tool to call.",
        "The tools compute the numbers. Do not invent charges, energies, densities, bond orders, or grid values.",
        "Use the file paths the person gives you. When they name an output file, pass it to the tool.",
        "Restricted open-shell wavefunctions are unsupported.",
        "After the tools return, answer in plain language and include the numbers they reported.",
        "",
        "Skills:",
    ]
    for skill in load_skills().values():
        lines.append(f"- {skill['name']}: {skill['description']}")
        lines.extend(f"  {step}" for step in steps_of(skill["body"]))
    return "\n".join(lines)


def user_message(text: str, paths: list[str], options: dict) -> str:
    parts = [text.strip()]
    if paths:
        parts.append("Input files:\n" + "\n".join(paths))
    kept = {
        key: value
        for key, value in options.items()
        if value not in (None, "", []) and key not in {"help", "json", "list_skills", "list_agents", "model", "files"}
    }
    if kept:
        parts.append("Options:\n" + json.dumps(kept))
    return "\n\n".join(part for part in parts if part)


def converse(messages: list[dict], complete, limit: int = 8, on_tool=None) -> dict:
    """Run tool calls until the model answers. `complete(messages, tools)` returns one assistant message."""
    tools = registry.definitions()
    results = []
    for _ in range(limit):
        message = complete(messages, tools)
        calls = message.get("tool_calls") or []
        record = {"role": "assistant", "content": message.get("content")}
        if calls:
            record["tool_calls"] = calls
        messages.append(record)
        if not calls:
            return {"reply": message.get("content") or "", "results": results}
        for call in calls:
            function = call.get("function") or {}
            name = function.get("name", "")
            raw = function.get("arguments") or "{}"
            arguments = json.loads(raw) if isinstance(raw, str) else raw
            result = registry.call(name, arguments if isinstance(arguments, dict) else {})
            results.append({"tool": name, "arguments": arguments, "result": result})
            if on_tool:
                on_tool(name, result)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", name),
                    "name": name,
                    "content": json.dumps(result),
                }
            )
    raise ModelError("the model did not finish within 8 tool rounds")


def openai_complete(settings: Settings):
    def complete(messages: list[dict], tools: list[dict]) -> dict:
        payload = {"model": settings.model, "messages": messages, "tools": tools}
        request = urllib.request.Request(
            settings.base_url + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={
                "Content-Type": "application/json",
                **({"Authorization": f"Bearer {settings.api_key}"} if settings.api_key else {}),
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                body = json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:500]
            raise ModelError(f"model request failed ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise ModelError(f"could not reach the model at {settings.base_url}: {exc.reason}") from exc
        try:
            return body["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelError("the model response did not contain a message") from exc

    return complete


def setup_hint(settings: Settings) -> str:
    if settings.ready:
        return f"Model: {settings.model}  {settings.base_url}"
    return (
        "No model is connected, so this chat cannot interpret a wavefunction request.\n"
        "Point gpview at any OpenAI-compatible model:\n"
        "  export GPVIEW_API_KEY=...\n"
        "  export GPVIEW_MODEL=gpt-4.1\n"
        "  export GPVIEW_BASE_URL=https://api.openai.com/v1\n"
        "A local server can omit the key. The same values can live in ~/.config/gpview/config.json."
    )
