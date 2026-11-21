"""Terminal interface for the GPView analysis agent."""

from __future__ import annotations

import getpass
import json
import shlex
import sys
from pathlib import Path

from gpview_agent.chat import (
    ModelError,
    converse,
    load_settings,
    model_complete,
    save_key,
    setup_hint,
    system_prompt,
    user_message,
)
from gpview_agent.loop import render, run_request
from gpview_agent.router import SPECIALISTS
from gpview_agent.skills_loader import load_skills

HELP = """\
usage: gpview [request] [files...] [options]
       gpview

With no arguments, start a chat. Otherwise run one request.

  gpview
  gpview "what is the charge and basis size in this fchk" molecule.fchk
  gpview "square this cube" orbital.cub --output density.cub
  gpview "Mayer bond order" alpha.txt overlap.txt --blocks 2,2,5

A connected model reads the request as natural language, calls the analysis
tools, and uses bash on this Linux or Mac machine.
Choose GPT or Claude and add your own key:

  gpview --add-key gpt
  gpview --add-key claude
  export OPENAI_API_KEY=...
  export ANTHROPIC_API_KEY=...

Without a key, one-shot requests fall back to keyword routing.

A token that names an existing file or directory is an input. The other
words are the request. Quote the request when it contains spaces.

options:
  --output PATH
  --factor NUMBER          scale factor for a cube
  --sigma NUMBER           broadening width, default 0.2
  --kind gaussian|lorentzian
  --atom1 N --atom2 N      atoms for a bond-length series, 1-based
  --blocks LIST            basis functions per atom, for example 2,2,5
  --section LABEL          one fchk section
  --record N --nbasis N    one rwfdump record
  --nstates N --quality N --orbital N
  --skill NAME             force one skill
  --model NAME             model for this conversation
  --provider gpt|claude    which API to call
  --add-key gpt|claude     save your own API key on this computer
  --file PATH              extra input; repeat the flag to add more
  --json
  --list-skills
  --list-agents
  -h, --help

session commands:
  /model              list models; the key is requested after you choose one
  /key  /provider gpt|claude
  /skills  /agents  /clear  /help  /quit
"""

VALUE_FLAGS = {
    "--output",
    "--factor",
    "--sigma",
    "--kind",
    "--atom1",
    "--atom2",
    "--blocks",
    "--section",
    "--record",
    "--nbasis",
    "--nstates",
    "--quality",
    "--orbital",
    "--skill",
    "--model",
    "--provider",
    "--file",
}
INT_FLAGS = {"--atom1", "--atom2", "--record", "--nbasis", "--nstates", "--quality", "--orbital"}
FLOAT_FLAGS = {"--factor", "--sigma"}
def _show_tool(name: str, result: dict) -> None:
    status = "ok" if result.get("ok") else "error"
    print(f"  {name}: {status}")
    for key, value in result.items():
        if key == "ok":
            continue
        text = value if isinstance(value, (str, int, float)) else json.dumps(value)
        text = str(text)
        if len(text) > 500:
            text = text[:500] + "..."
        print(f"    {key}: {text}")


def _run_chat(parsed: dict, settings, messages: list[dict]) -> int:
    messages.append({"role": "user", "content": user_message(parsed["message"], parsed["paths"], parsed["options"])})
    try:
        outcome = converse(messages, model_complete(settings), on_tool=_show_tool)
    except (OSError, ValueError, ModelError) as exc:
        print(f"gpview: {exc}", file=sys.stderr)
        return 1
    if parsed["options"].get("json"):
        print(json.dumps({"model": settings.model, **outcome}, indent=2))
    else:
        if outcome["reply"]:
            print(outcome["reply"])
    return 0


def parse_request(line: str) -> dict:
    """Split one command line into a message, input paths, and options."""
    try:
        tokens = shlex.split(line)
    except ValueError as exc:
        raise ValueError(f"could not read that line: {exc}") from exc
    options: dict = {"files": []}
    positionals: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token in {"-h", "--help"}:
            options["help"] = True
        elif token == "--json":
            options["json"] = True
        elif token == "--list-skills":
            options["list_skills"] = True
        elif token == "--list-agents":
            options["list_agents"] = True
        elif token in VALUE_FLAGS:
            index += 1
            if index >= len(tokens):
                raise ValueError(f"{token} needs a value")
            value: object = tokens[index]
            if token in INT_FLAGS:
                value = int(tokens[index])
            elif token in FLOAT_FLAGS:
                value = float(tokens[index])
            if token == "--file":
                options["files"].append(str(value))
            else:
                options[token[2:].replace("-", "_")] = value
        elif token.startswith("-"):
            raise ValueError(f"unknown option {token}")
        else:
            positionals.append(token)
        index += 1
    paths: list[str] = []
    words: list[str] = []
    for token in positionals:
        if Path(token).exists():
            paths.append(token)
        else:
            words.append(token)
    paths.extend(options.pop("files"))
    message = " ".join(words) or "Identify this input and run the matching analysis."
    blocks = options.get("blocks")
    if isinstance(blocks, str):
        options["blocks"] = [int(part) for part in blocks.split(",") if part]
    return {"message": message, "paths": paths, "options": options}


def _print_skills() -> None:
    for skill in load_skills().values():
        print(f"{skill['name']}: {skill['description']}")


def _print_agents() -> None:
    for name, spec in SPECIALISTS.items():
        print(f"{name}: {spec['purpose']} skills={', '.join(spec['skills'])}")


def execute(parsed: dict) -> int:
    options = parsed["options"]
    if options.get("help"):
        print(HELP, end="")
        return 0
    if options.get("list_skills"):
        _print_skills()
        return 0
    if options.get("list_agents"):
        _print_agents()
        return 0
    tool_options = {
        "output": options.get("output"),
        "factor": options.get("factor"),
        "sigma": options.get("sigma", 0.2),
        "kind": options.get("kind"),
        "atom1": options.get("atom1"),
        "atom2": options.get("atom2"),
        "section": options.get("section"),
        "skill": options.get("skill"),
        "record": options.get("record"),
        "nbasis": options.get("nbasis"),
        "nstates": options.get("nstates", 0),
        "quality": options.get("quality", 2),
        "orbital": options.get("orbital", 1),
        "blocks": options.get("blocks"),
    }
    settings = load_settings(options.get("model"), options.get("provider"))
    if settings.ready:
        messages = [{"role": "system", "content": system_prompt()}]
        return _run_chat(parsed, settings, messages)
    try:
        report = run_request(parsed["message"], parsed["paths"], tool_options)
    except (OSError, ValueError) as exc:
        print(f"gpview: {exc}", file=sys.stderr)
        return 1
    if options.get("json"):
        print(json.dumps(report, indent=2))
    else:
        print(render(report), end="")
    return 0


MODELS = (
    ("gpt", "gpt-6.2-sol"),
    ("gpt", "gpt-6.1-sol"),
    ("gpt", "gpt-6.2-astra"),
    ("claude", "claude-sonnet-5-5"),
    ("claude", "claude-opus-5-5"),
)


def resolve_model_choice(choice: str) -> tuple[str, str]:
    """Map a /model answer to a provider and a model id."""
    text = choice.strip()
    if text.isdigit():
        index = int(text)
        if not 1 <= index <= len(MODELS):
            raise ValueError(f"Choose 1 through {len(MODELS)}, or type a model id.")
        return MODELS[index - 1]
    lowered = text.lower()
    for provider, model in MODELS:
        if lowered == model:
            return provider, model
    if lowered.startswith("gpt"):
        return "gpt", text
    if lowered.startswith("claude"):
        return "claude", text
    raise ValueError("Choose a number from /model, or type a model id such as gpt-6.2-astra.")


def _print_models(settings) -> None:
    for index, (_provider, model) in enumerate(MODELS, start=1):
        mark = "  *" if model == settings.model else ""
        print(f"  {index}  {model}{mark}")


def _apply_model(settings, choice: str):
    provider, model = resolve_model_choice(choice)
    return load_settings(model, provider)


def _read_key(settings):
    """Ask for the key for the model already chosen. Enter skips. The key is not printed."""
    print(f"Paste the {settings.provider} key for {settings.model}. It stays hidden. Press Enter to skip.")
    secret = getpass.getpass("key: ")
    if not secret.strip():
        return settings
    save_key(settings.provider, secret.strip())
    settings = load_settings(settings.model, settings.provider)
    print("Saved.")
    return settings


def _select_model(settings, choice: str):
    """Apply a /model choice. An empty choice leaves the current model and does not ask for a key."""
    if not choice.strip():
        print(setup_hint(settings))
        return settings
    settings = _apply_model(settings, choice)
    print(setup_hint(settings))
    if not settings.ready:
        settings = _read_key(settings)
        print(setup_hint(settings))
    return settings


def session() -> int:
    settings = load_settings()
    print("gpview")
    print(setup_hint(settings))
    messages = [{"role": "system", "content": system_prompt()}]
    while True:
        try:
            line = input("gpview> ")
        except EOFError:
            print()
            return 0
        except KeyboardInterrupt:
            print()
            continue
        command = line.strip()
        if not command:
            continue
        if command in {"/quit", "/exit", "quit", "exit"}:
            return 0
        if command in {"/help", "help"}:
            print(HELP, end="")
            continue
        if command == "/skills":
            _print_skills()
            continue
        if command == "/agents":
            _print_agents()
            continue
        if command == "/clear":
            messages[:] = [{"role": "system", "content": system_prompt()}]
            print("Cleared.")
            continue
        if command == "/model" or command.startswith("/model "):
            chosen = command[6:].strip()
            if not chosen:
                _print_models(settings)
                try:
                    chosen = input("model: ")
                except (EOFError, KeyboardInterrupt):
                    print()
                    continue
            try:
                settings = _select_model(settings, chosen)
            except ValueError as exc:
                print(exc)
            except (EOFError, KeyboardInterrupt):
                print()
            continue
        if command == "/provider" or command.startswith("/provider "):
            chosen = command[len("/provider"):].strip()
            if not chosen:
                print("gpt or claude")
                continue
            try:
                settings = load_settings(provider=chosen)
            except ValueError as exc:
                print(f"gpview: {exc}", file=sys.stderr)
                continue
            print(setup_hint(settings))
            continue
        if command == "/key" or command.startswith("/key "):
            chosen = command[len("/key"):].strip()
            if chosen and chosen != settings.provider:
                try:
                    settings = load_settings(provider=chosen)
                except ValueError as exc:
                    print(f"gpview: {exc}", file=sys.stderr)
                    continue
            try:
                settings = _read_key(settings)
            except ValueError as exc:
                print(f"gpview: {exc}", file=sys.stderr)
                continue
            except (EOFError, KeyboardInterrupt):
                print()
                continue
            print(setup_hint(settings))
            continue
        if not settings.ready:
            print("Use /model to choose a model.")
            continue
        try:
            _run_chat(parse_request(command), settings, messages)
        except (OSError, ValueError) as exc:
            print(f"gpview: {exc}", file=sys.stderr)


def _add_key(args: list[str]) -> int:
    provider = args[1] if len(args) > 1 else "gpt"
    if not sys.stdin.isatty():
        print("gpview: add a key from an interactive terminal", file=sys.stderr)
        return 1
    secret = getpass.getpass(f"{provider} API key: ")
    if not secret.strip():
        print("No key was saved.")
        return 1
    try:
        save_key(provider, secret.strip())
    except ValueError as exc:
        print(f"gpview: {exc}", file=sys.stderr)
        return 2
    print(f"Saved the {provider} key on this computer.")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "--add-key":
        return _add_key(args)
    if not args:
        if sys.stdin.isatty():
            return session()
        print(HELP, end="")
        return 0
    try:
        parsed = parse_request(" ".join(shlex.quote(arg) for arg in args))
    except (OSError, ValueError) as exc:
        print(f"gpview: {exc}", file=sys.stderr)
        return 2
    return execute(parsed)


if __name__ == "__main__":
    sys.exit(main())
