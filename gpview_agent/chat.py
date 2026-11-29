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


PROVIDERS = {
    "gpt": {
        "label": "GPT",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-6.2-sol",
        "env": ("GPVIEW_OPENAI_API_KEY", "OPENAI_API_KEY", "GPVIEW_API_KEY"),
    },
    "claude": {
        "label": "Claude",
        "base_url": "https://api.anthropic.com/v1",
        "default_model": "claude-sonnet-5-5",
        "env": ("GPVIEW_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"),
    },
}


def config_path() -> Path:
    override = os.environ.get("GPVIEW_CONFIG")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "gpview" / "config.json"


@dataclass
class Settings:
    provider: str = "gpt"
    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = ""
    effort: str = "medium"

    @property
    def ready(self) -> bool:
        if not self.model:
            return False
        official = "api.openai.com" in self.base_url or "api.anthropic.com" in self.base_url
        return bool(self.api_key) or not official


def _first_env(names: tuple[str, ...]) -> str:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    return ""


def _read_config() -> dict:
    path = config_path()
    if not path.is_file():
        return {}
    loaded = json.loads(path.read_text())
    return loaded if isinstance(loaded, dict) else {}


def load_settings(model: str | None = None, provider: str | None = None) -> Settings:
    file_values = _read_config()
    chosen = (provider or os.environ.get("GPVIEW_PROVIDER") or file_values.get("provider") or "gpt").lower()
    if chosen not in PROVIDERS:
        raise ValueError("provider must be gpt or claude")
    spec = PROVIDERS[chosen]
    block = file_values.get(chosen) if isinstance(file_values.get(chosen), dict) else {}
    file_key = str(block.get("api_key") or "")
    if not file_key and chosen == "gpt":
        file_key = str(file_values.get("api_key") or "")
    env_key = _first_env(spec["env"])
    api_key = normalize_api_key(env_key or file_key)
    if file_key and not env_key and api_key != file_key:
        save_key(chosen, api_key)
    base_url = (
        os.environ.get("GPVIEW_BASE_URL")
        or block.get("base_url")
        or (file_values.get("base_url") if chosen == "gpt" else "")
        or spec["base_url"]
    )
    chosen_model = model or os.environ.get("GPVIEW_MODEL") or block.get("model") or ""
    if not chosen_model and chosen == "gpt":
        chosen_model = str(file_values.get("model") or "")
    if not chosen_model:
        chosen_model = spec["default_model"]
    return Settings(
        provider=chosen,
        api_key=str(api_key),
        base_url=str(base_url).rstrip("/"),
        model=str(chosen_model),
    )


def normalize_api_key(api_key: str) -> str:
    """Drop a second hidden paste. A project key pasted twice is the same text twice."""
    key = api_key.strip()
    if key.lower().startswith("bearer "):
        key = key[7:].strip()
    if len(key) >= 16 and len(key) % 2 == 0:
        half = len(key) // 2
        left = key[:half]
        if left == key[half:] and left.startswith("sk-"):
            return left
    return key


def save_key(provider: str, api_key: str) -> None:
    chosen = provider.lower()
    if chosen not in PROVIDERS:
        raise ValueError("provider must be gpt or claude")
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _read_config()
    block = data.get(chosen) if isinstance(data.get(chosen), dict) else {}
    block["api_key"] = normalize_api_key(api_key)
    data[chosen] = block
    data["provider"] = chosen
    path.write_text(json.dumps(data, indent=2) + "\n")
    path.chmod(0o600)


def system_prompt() -> str:
    lines = [
        "You are GPView, a terminal agent for wave function analysis and visualization.",
        "You run in a shell on Linux or macOS. Use the bash tool to look around and run programs, the way Codex and Claude Code do. The working directory persists between bash calls. There is no graphical desktop.",
        "The current folder is the workspace. Create folders and files only inside it. Put logs in logs/ and inputs, outputs, and other experiment files in experiments/. Those folders already exist.",
        "Reading or writing outside this folder, changing to another folder, and global commands such as sudo or a package install need the person's permission. If a tool refuses, ask them. Do not retry that command until they allow it.",
        "People describe the analysis in ordinary language. Call the GPView tools for charges, energies, densities, bond orders, spectra, and cubes. Do not invent those numbers.",
        "To show a cube, call view_isosurface. It writes a browser page with the molecule and a 3D isosurface whose level can be changed. Call cube_slice only when the person asks for one plane or a slice.",
        "When someone asks to see example molecules and does not give a file, call show_examples and return the links it reports. Each link opens a page with 2D and 3D. A request for an example input, route, or calculation is text, not show_examples.",
        "Use the file paths the person gives you. When they name an output file, pass it to the tool.",
        "When the person asks you to create, save, or write a file, create it in experiments/ or logs/. Do not print the text and tell them to paste or save it.",
        "When the person asks for a Gaussian job, call gaussian_job. It writes experiments/<name>.gjf with %chk=experiments/<name>.chk and FormCheck, so the .chk and experiments/<name>.fchk are kept. The log is logs/<name>.log. Record 633 is rwfdump experiments/<name>.chk logs/<name>_633.txt 633R. If Gaussian is not installed, the log records that and those commands. Do not tell the person to save or run the file.",
        "Restricted open-shell wavefunctions are unsupported.",
        "NAMD and NA-ESMD are not part of GPView. Do not run them, write them, or approximate them.",
        "After the tools return, write a short plain-text answer. Name each path or link once. Do not repeat the tool listing, do not print every coordinate unless asked, and do not describe a desktop viewer. Do not use markdown.",
        "When a workspace summary is present, trust it for older files and results. Do not ask the person to repeat them.",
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
        if value not in (None, "", []) and key not in {"help", "json", "list_skills", "list_agents", "model", "provider", "files"}
    }
    if kept:
        parts.append("Options:\n" + json.dumps(kept))
    return "\n\n".join(part for part in parts if part)


def converse(messages: list[dict], complete, limit: int = 12, on_tool=None, on_note=None, use_tools: bool = True, on_start=None) -> dict:
    """Run tool calls until the model answers. `complete(messages, tools)` returns one assistant message."""
    from gpview_agent.context import compress

    note = compress(messages)
    if note and on_note:
        on_note(note)
    tools = registry.definitions() if use_tools else []
    results = []
    for _ in range(limit):
        message = complete(messages, tools)
        calls = message.get("tool_calls") or []
        record = {"role": "assistant", "content": message.get("content")}
        if calls:
            record["tool_calls"] = calls
        if message.get("anthropic_content"):
            record["anthropic_content"] = message["anthropic_content"]
        if message.get("response_output"):
            record["response_output"] = message["response_output"]
        messages.append(record)
        if not calls:
            return {"reply": message.get("content") or "", "results": results}
        for index, call in enumerate(calls):
            function = call.get("function") or {}
            name = function.get("name", "")
            raw = function.get("arguments") or "{}"
            arguments = None
            try:
                arguments = json.loads(raw) if isinstance(raw, str) else raw
                if not isinstance(arguments, dict):
                    raise ValueError('tool arguments must be an object')
                if not use_tools:
                    result = {'ok': False, 'error': 'Tools are disabled for this explanation or plan.'}
                else:
                    if on_start:
                        on_start(name, arguments)
                    result = registry.call(name, arguments)
            except (ValueError, TypeError) as exc:
                result = {'ok': False, 'error': f'Invalid tool arguments: {exc}'}
            except KeyboardInterrupt:
                # Every issued call needs a response before another user turn.
                for pending in calls[index:]:
                    pending_name = (pending.get('function') or {}).get('name', '')
                    messages.append({'role': 'tool', 'tool_call_id': pending.get('id', pending_name),
                                     'name': pending_name,
                                     'content': json.dumps({'ok': False, 'cancelled': True, 'error': 'Cancelled by user'})})
                raise
            results.append({"tool": name, "arguments": arguments, "result": result})
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", name),
                    "name": name,
                    "content": json.dumps(result),
                }
            )
            if on_tool:
                on_tool(name, result)
    raise ModelError(f"the model did not finish within {limit} tool rounds")


def _uses_responses(settings: Settings) -> bool:
    return "api.openai.com" in settings.base_url and settings.model.startswith("gpt-6")


def responses_input(messages: list[dict]) -> tuple[str, list]:
    """Turn the chat transcript into Responses API instructions and input items."""
    instructions: list[str] = []
    items: list = []
    for message in messages:
        role = message.get("role")
        if role == "system":
            if message.get("content"):
                instructions.append(str(message["content"]))
            continue
        if role == "tool":
            items.append(
                {
                    "type": "function_call_output",
                    "call_id": message.get("tool_call_id", ""),
                    "output": message.get("content") or "",
                }
            )
            continue
        if role == "assistant" and message.get("response_output"):
            items.extend(message["response_output"])
            continue
        if role == "assistant" and message.get("tool_calls"):
            if message.get("content"):
                items.append({"role": "assistant", "content": message["content"]})
            for call in message["tool_calls"]:
                function = call.get("function") or {}
                items.append(
                    {
                        "type": "function_call",
                        "call_id": call.get("id", function.get("name", "tool")),
                        "name": function.get("name", ""),
                        "arguments": function.get("arguments") or "{}",
                    }
                )
            continue
        if role in {"user", "assistant"} and message.get("content"):
            items.append({"role": role, "content": message["content"]})
    return "\n\n".join(instructions), items


def responses_tools(tools: list[dict]) -> list[dict]:
    converted = []
    for tool in tools:
        function = tool["function"]
        converted.append(
            {
                "type": "function",
                "name": function["name"],
                "description": function.get("description", ""),
                "parameters": function.get("parameters") or {"type": "object", "properties": {}},
                "strict": False,
            }
        )
    return converted


def from_responses(body: dict) -> dict:
    text: list[str] = []
    calls = []
    replay = []
    for item in body.get("output") or []:
        kind = item.get("type")
        if kind == "message":
            replay.append(item)
            for part in item.get("content") or []:
                if part.get("text"):
                    text.append(part["text"])
        elif kind == "function_call":
            replay.append(item)
            calls.append(
                {
                    "id": item.get("call_id") or item.get("id") or item.get("name", "tool"),
                    "type": "function",
                    "function": {
                        "name": item.get("name", ""),
                        "arguments": item.get("arguments") or "{}",
                    },
                }
            )
        elif kind == "reasoning":
            replay.append(item)
    message: dict = {"role": "assistant", "content": "\n".join(text) or None}
    if calls:
        message["tool_calls"] = calls
    if replay:
        message["response_output"] = replay
    return message


def openai_complete(settings: Settings):
    def complete(messages: list[dict], tools: list[dict]) -> dict:
        if _uses_responses(settings):
            instructions, items = responses_input(messages)
            payload = {
                "model": settings.model,
                "instructions": instructions,
                "input": items,
                "reasoning": {"effort": settings.effort or "medium"},
                "store": False,
            }
            if tools:
                payload["tools"] = responses_tools(tools)
            url = settings.base_url + "/responses"
        else:
            payload = {"model": settings.model, "messages": messages, "tools": tools}
            url = settings.base_url + "/chat/completions"
        request = urllib.request.Request(
            url,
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
            detail = _safe_detail(exc.read().decode(errors="replace"))
            if exc.code == 401:
                detail = "The API rejected the key. Enter it once with /key."
            raise ModelError(f"model request failed ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise ModelError(f"could not reach the model at {settings.base_url}: {exc.reason}") from exc
        if _uses_responses(settings):
            if "output" not in body:
                raise ModelError("the model response did not contain a message")
            return from_responses(body)
        try:
            return body["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelError("the model response did not contain a message") from exc

    return complete


def anthropic_messages(messages: list[dict]) -> tuple[str, list[dict]]:
    system = ""
    converted: list[dict] = []
    for message in messages:
        role = message.get("role")
        if role == "system":
            text = str(message.get("content") or "")
            system = f"{system}\n\n{text}" if system and text else system or text
            continue
        if role == "tool":
            block = {
                "type": "tool_result",
                "tool_use_id": message.get("tool_call_id", ""),
                "content": message.get("content") or "",
            }
            if converted and converted[-1]["role"] == "user" and isinstance(converted[-1]["content"], list):
                converted[-1]["content"].append(block)
            else:
                converted.append({"role": "user", "content": [block]})
            continue
        if role == "assistant" and message.get("anthropic_content"):
            converted.append({"role": "assistant", "content": message["anthropic_content"]})
            continue
        if role == "assistant" and message.get("tool_calls"):
            content = []
            if message.get("content"):
                content.append({"type": "text", "text": message["content"]})
            for call in message["tool_calls"]:
                function = call.get("function") or {}
                raw = function.get("arguments") or "{}"
                payload = json.loads(raw) if isinstance(raw, str) else raw
                content.append(
                    {
                        "type": "tool_use",
                        "id": call.get("id", function.get("name", "tool")),
                        "name": function.get("name", ""),
                        "input": payload if isinstance(payload, dict) else {},
                    }
                )
            converted.append({"role": "assistant", "content": content})
            continue
        converted.append({"role": "user" if role != "assistant" else "assistant", "content": message.get("content") or ""})
    return system, converted


def from_anthropic(body: dict) -> dict:
    text: list[str] = []
    calls = []
    for block in body.get("content") or []:
        if block.get("type") == "text" and block.get("text"):
            text.append(block["text"])
        elif block.get("type") == "tool_use":
            calls.append(
                {
                    "id": block.get("id", block.get("name", "tool")),
                    "type": "function",
                    "function": {
                        "name": block.get("name", ""),
                        "arguments": json.dumps(block.get("input") or {}),
                    },
                }
            )
    message: dict = {"role": "assistant", "content": "\n".join(text) or None}
    if calls:
        message["tool_calls"] = calls
    blocks = body.get("content") or []
    if any(block.get("type") == "thinking" for block in blocks):
        message["anthropic_content"] = blocks
    return message


def _anthropic_tools(tools: list[dict]) -> list[dict]:
    converted = []
    for tool in tools:
        function = tool["function"]
        converted.append(
            {
                "name": function["name"],
                "description": function["description"],
                "input_schema": function["parameters"],
            }
        )
    return converted


def _safe_detail(detail: str) -> str:
    import re

    cleaned = re.sub(r"sk-[A-Za-z0-9_\-*]{8,}", "[key]", detail)
    return " ".join(cleaned.split())[:300]


def _post_json(url: str, payload: dict, headers: dict) -> dict:
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = _safe_detail(exc.read().decode(errors="replace"))
        if exc.code == 401:
            detail = "The API rejected the key. Enter it once with /key."
        raise ModelError(f"model request failed ({exc.code}): {detail}") from exc
    except urllib.error.URLError as exc:
        raise ModelError(f"could not reach the model: {exc.reason}") from exc


def anthropic_complete(settings: Settings):
    def complete(messages: list[dict], tools: list[dict]) -> dict:
        system, converted = anthropic_messages(messages)
        payload = {
            "model": settings.model,
            "max_tokens": 8192,
            "system": system,
            "messages": converted,
            "tools": _anthropic_tools(tools),
        }
        if settings.model == "claude-sonnet-5-5":
            payload["thinking"] = {"type": "between_tools"}
        body = _post_json(
            settings.base_url + "/messages",
            payload,
            {
                "Content-Type": "application/json",
                "x-api-key": settings.api_key,
                "anthropic-version": "2023-06-01",
            },
        )
        if "content" not in body:
            raise ModelError("the model response did not contain a message")
        return from_anthropic(body)

    return complete


def model_complete(settings: Settings):
    if settings.provider == "claude":
        return anthropic_complete(settings)
    return openai_complete(settings)


def setup_hint(settings: Settings) -> str:
    state = "ready" if settings.ready else "no key"
    return f"{settings.provider}  {settings.model}  {state}"
