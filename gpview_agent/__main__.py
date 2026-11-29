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
from gpview_agent import __version__
from gpview_agent.intent import choose_agent, classify_intent
from gpview_agent.loop import render, run_request
from gpview_agent.router import SPECIALISTS, route
from gpview_agent.screen import SessionView
from gpview_agent.skills_loader import load_skills, steps_of

HELP = """\
usage: gpview [request] [files...] [options]
       gpview

With no arguments, start a chat. Otherwise run one request.

  gpview
  gpview gateway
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

Talk to the same agent from Slack or another tool:

  gpview gateway setup
  gpview gateway status
  gpview gateway
  gpview gateway install

Without a key, one-shot requests fall back to keyword routing.

A token that names an existing file or directory is an input. The other
words are the request. Quote the request when it contains spaces.

options:
  --output PATH
  --factor NUMBER          scale factor for a cube
  --sigma NUMBER           broadening width, default 0.01
  --kind gaussian|lorentzian
  --atom1 N --atom2 N      atoms for a bond-length series, 1-based
  --blocks LIST            basis functions per atom, for example 2,2,5
  --overlap PATH           AO overlap matrix for charge transfer
  --mode NAME              charge-transfer, sctnm, square, rms, absolute, diagonal
  --atomic-numbers LIST    atomic numbers for heavy-atom charge transfer
  --heavy                  keep only heavy atoms in charge transfer
  --section LABEL          one fchk section
  --record N --nbasis N    one rwfdump record
  --nstates N --quality N --orbital N
  --job NAME --engine numpy|scalar --batch-size N
  --atoms 2,1,3 --frame N  ordered geometry measurements, one-based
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
    "--overlap",
    "--mode",
    "--atomic-numbers",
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
    "--atoms", "--frame", "--job", "--engine", "--batch-size",
}
INT_FLAGS = {"--atom1", "--atom2", "--record", "--nbasis", "--nstates", "--quality", "--orbital", "--frame", "--batch-size"}
FLOAT_FLAGS = {"--factor", "--sigma"}
_TOOL_SKIP = {"ok", "atoms", "examples", "note", "colors", "bonds"}


def _tool_text(name: str, result: dict) -> str:
    """One short status. Coordinate tables and duplicate records stay out of the transcript."""
    status = "ok" if result.get("ok") else "error"
    lines = [f"  {name}: {status}"]
    for key, value in result.items():
        if key in _TOOL_SKIP:
            continue
        if isinstance(value, list) and value and all(isinstance(item, (str, int, float)) for item in value) and len(value) <= 6:
            text = ", ".join(str(item) for item in value)
        elif isinstance(value, (str, int, float)):
            text = str(value)
        else:
            continue
        if len(text) > 240:
            text = text[:240] + "..."
        lines.append(f"    {key}: {text.replace(chr(10), chr(10) + '    ')}")
    if status == "error" and "error" not in result:
        lines.append("    error: the tool failed")
    return "\n".join(lines)


def _agent_brief(agent: str, skill_name: str | None = None) -> str:
    """The one skill this request uses. The other skills stay out of the reply."""
    spec = SPECIALISTS.get(agent)
    if spec is None:
        return ""
    skills = load_skills()
    skill = skills.get(skill_name or "")
    if skill is None:
        return spec["purpose"]
    lines = [skill["description"]]
    lines.extend(steps_of(skill["body"])[:4])
    return "\n".join(lines)


def _run_chat(parsed: dict, settings, messages: list[dict], write=print, intent: str = "act", agent: str | None = None) -> int:
    from gpview_agent.workspace import prepare, ready

    if not ready():
        try:
            prepare()
        except OSError as exc:
            write(f"gpview: cannot use this folder: {exc}")
            return 1
    text = user_message(parsed["message"], parsed["paths"], parsed["options"])
    routed, skill_name = route(parsed["message"], parsed["paths"])
    agent = agent or routed
    brief = _agent_brief(agent, skill_name)
    text += f"\n\nRoute: {intent}. Agent: {agent}. Skill: {skill_name}."
    if brief:
        text += "\n" + brief
    ran_examples = False
    ran_job = False
    if intent in {"act", "fix"}:
        from gpview_agent.tools.gaussian import job_for_message

        spec = job_for_message(parsed["message"], parsed["paths"])
        if spec:
            from gpview_agent.registry import registry

            result = registry.call("gaussian_job", spec)
            write(_tool_text("gaussian_job", result))
            ran_job = True
            text += (
                "\ngaussian_job already ran. Report the gjf path and the log path from that result. "
                "Do not say the file was not created. Do not use markdown.\n"
                + json.dumps(result)
            )
    if intent in {"act", "fix"} and skill_name == "molecule-examples" and not parsed["paths"]:
        try:
            report = run_request(parsed["message"], [], {"skill": skill_name, "output": parsed["options"].get("output")})
        except (OSError, ValueError) as exc:
            write(f"gpview: {exc}")
            return 1
        for item in report["results"]:
            write(_tool_text(item["tool"], item["result"]))
        ran_examples = True
        text += (
            "\nshow_examples already ran. Repeat the index link and each molecule link in plain text. "
            "Do not say the tool could not run. Do not use markdown.\n"
            + json.dumps(report["results"])
        )
    if ran_job:
        pass
    elif intent == "answer":
        text += "\nExplain the process. Do not call tools and do not invent numbers."
    elif intent == "plan":
        text += "\nList the steps. Do not run them."
    elif intent == "fix":
        text += (
            "\nThe last attempt failed. Correct it and finish. "
            "If a file is missing, create it with bash in experiments/ or logs/. Do not tell the person to paste it."
        )
    elif not ran_examples:
        text += (
            "\nCall the tools and report the numbers they return. "
            "If they asked for a file, write it in experiments/ or logs/ and confirm that path. "
            "A Gaussian job is the gaussian_job tool. "
            "If they asked for a Gaussian job, run it and write logs/<name>.log, including the error when Gaussian is missing. "
            "Do not tell them to paste or save it, and do not tell them to run it themselves."
        )
    messages.append({"role": "user", "content": text})

    def on_tool(name: str, result: dict) -> None:
        write(_tool_text(name, result))

    try:
        outcome = converse(
            messages,
            model_complete(settings),
            on_tool=on_tool,
            on_note=write,
            use_tools=intent in {"act", "fix"} and not ran_examples and not ran_job,
        )
    except (OSError, ValueError, ModelError) as exc:
        write(f"gpview: {exc}")
        return 1
    if parsed["options"].get("json"):
        write(json.dumps({"model": settings.model, **outcome}, indent=2))
    elif outcome["reply"]:
        write(outcome["reply"])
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
        elif token == "--heavy":
            options["heavy"] = True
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
    if isinstance(options.get("atomic_numbers"), str):
        options["atomic_numbers"] = [int(part) for part in options["atomic_numbers"].split(",") if part]
    if isinstance(options.get('atoms'), str):
        options['atoms'] = [int(part) for part in options['atoms'].split(',')]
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
        "sigma": options.get("sigma", 0.01),
        "kind": options.get("kind", "gaussian"),
        "atom1": options.get("atom1"),
        "atom2": options.get("atom2"),
        "section": options.get("section"),
        "skill": options.get("skill"),
        "record": options.get("record"),
        "nbasis": options.get("nbasis"),
        "nstates": options.get("nstates", 1),
        "quality": options.get("quality", 2),
        "orbital": options.get("orbital", 1),
        "blocks": options.get("blocks"),
        "overlap": options.get("overlap"),
        "mode": options.get("mode"),
        "atomic_numbers": options.get("atomic_numbers"),
        "heavy": options.get("heavy", False),
        'atoms': options.get('atoms'), 'frame': options.get('frame', 1),
        'job': options.get('job'), 'engine': options.get('engine', 'numpy'),
        'batch_size': options.get('batch_size', 1024),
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


def _model_lines(settings) -> list[str]:
    lines = []
    for index, (_provider, model) in enumerate(MODELS, start=1):
        mark = "  *" if model == settings.model else ""
        lines.append(f"  {index}  {model}{mark}")
    return lines


def _apply_model(settings, choice: str):
    provider, model = resolve_model_choice(choice)
    return load_settings(model, provider)


def _read_key(settings, say=print, read_secret=None):
    """Ask for the key for the model already chosen. Enter skips. The key is not printed."""
    say(f"Paste the {settings.provider} key for {settings.model}. It stays hidden. Press Enter to skip.")
    secret = (read_secret or (lambda: getpass.getpass("key: ")))()
    if not secret.strip():
        return settings
    save_key(settings.provider, secret.strip())
    settings = load_settings(settings.model, settings.provider)
    say("Saved.")
    return settings


def _select_model(settings, choice: str, say=print, read_secret=None):
    """Apply a /model choice. An empty choice leaves the current model and does not ask for a key."""
    if not choice.strip():
        say(setup_hint(settings))
        return settings
    settings = _apply_model(settings, choice)
    say(setup_hint(settings))
    if not settings.ready:
        settings = _read_key(settings, say, read_secret)
        say(setup_hint(settings))
    return settings


def _shortcuts() -> str:
    return "\n".join(
        [
            "Agents",
            "  /            commands. The list filters as you type.",
            "  /agents      choose structure, cube, spectra, wavefunction, or density",
            "  /answer      explain",
            "  /plan        list the steps",
            "  /act         run the tools",
            "  /fix         repair a failed step",
            "  /model       choose the model",
            "  /effort      low, medium, or high",
            "  /gateway     Slack and the inbox. Setup is gpview gateway setup.",
            "  pgup pgdn    scroll the conversation. Up and down do the same when the line is empty.",
            "  drag         select text in the chat and copy it with the terminal.",
            "",
            "A normal request is routed before the model speaks.",
            "answer explains, plan lists steps, act runs tools, and fix repairs a failure.",
            "New files stay in this folder: logs/ for logs, experiments/ for everything else.",
            "A command that leaves this folder, or a global command, asks for permission.",
            "? closes this.",
        ]
    )


def session() -> int:
    from gpview_agent.workspace import prepare, set_approver

    settings = load_settings()
    messages = [{"role": "system", "content": system_prompt()}]
    pending_intent = None
    chosen_agent = None
    with SessionView(__version__) as screen:
        def say(text: str) -> None:
            screen.add(text)
            screen.draw(settings)

        def read_secret() -> str:
            return screen.secret(settings)

        try:
            folder = prepare()
        except OSError as exc:
            say(f"Cannot create logs/ and experiments/ in this folder: {exc}")
            folder = None
        if folder is not None:
            set_approver(lambda reason: screen.confirm(settings, reason))
            say(f"Working in {folder}. Logs go in logs/. Experiments go in experiments/.")

        while True:
            try:
                line = screen.ask(settings)
            except EOFError:
                return 0
            except KeyboardInterrupt:
                continue
            command = line.strip()
            if not command:
                continue
            if command in {"/quit", "/exit", "quit", "exit"}:
                return 0
            if command in {"?", "/?"} or command in {"/help", "help"}:
                say(_shortcuts() if command in {"?", "/?"} else HELP.rstrip())
                continue
            if command == "/skills":
                say("\n".join(f"{skill['name']}: {skill['description']}" for skill in load_skills().values()))
                continue
            if command == "/agents":
                say("\n".join(f"{name}: {spec['purpose']}" for name, spec in SPECIALISTS.items()))
                continue
            if command == "/gateway" or command.startswith("/gateway "):
                from gpview_agent.gateway import status_text

                say(status_text())
                continue
            if command == "/clear":
                messages[:] = [{"role": "system", "content": system_prompt()}]
                pending_intent = None
                chosen_agent = None
                screen.transcript.clear()
                continue
            if command == "/effort" or command.startswith("/effort "):
                choice = command[len("/effort"):].strip()
                if choice not in {"low", "medium", "high"}:
                    say("Reasoning effort: low, medium, or high.")
                    continue
                settings.effort = choice
                say(f"Reasoning effort {choice}.")
                continue
            route_name = command.split(" ", 1)[0]
            if route_name in {"/answer", "/plan", "/act", "/fix"}:
                pending_intent = route_name[1:]
                rest = command[len(route_name):].strip()
                if not rest:
                    say(f"Next request will {pending_intent}.")
                    continue
                command = rest
            agent_name = command.split(" ", 1)[0][1:]
            if command.startswith("/") and agent_name in SPECIALISTS:
                chosen_agent = agent_name
                rest = command.split(" ", 1)[1].strip() if " " in command else ""
                say(f"{chosen_agent}: {SPECIALISTS[chosen_agent]['purpose']}")
                if not rest:
                    continue
                command = rest
            if command == "/model" or command.startswith("/model "):
                chosen = command[6:].strip()
                if not chosen:
                    say("\n".join(_model_lines(settings)))
                    try:
                        chosen = screen.ask(settings).strip()
                    except EOFError:
                        return 0
                    except KeyboardInterrupt:
                        continue
                if not chosen:
                    continue
                try:
                    settings = _select_model(settings, chosen, say, read_secret)
                except ValueError as exc:
                    say(str(exc))
                except (EOFError, KeyboardInterrupt):
                    continue
                continue
            if command == "/provider" or command.startswith("/provider "):
                chosen = command[len("/provider"):].strip()
                if not chosen:
                    say("gpt or claude")
                    continue
                try:
                    settings = load_settings(provider=chosen)
                except ValueError as exc:
                    say(str(exc))
                    continue
                say(setup_hint(settings))
                continue
            if command == "/key" or command.startswith("/key "):
                chosen = command[len("/key"):].strip()
                if chosen and chosen != settings.provider:
                    try:
                        settings = load_settings(provider=chosen)
                    except ValueError as exc:
                        say(str(exc))
                        continue
                try:
                    settings = _read_key(settings, say, read_secret)
                except ValueError as exc:
                    say(str(exc))
                    continue
                except (EOFError, KeyboardInterrupt):
                    continue
                say(setup_hint(settings))
                continue
            if command.startswith("/") and command.split()[0].count("/") == 1:
                say("Unknown command. Type / to list commands, or ? for help.")
                continue
            if not settings.ready:
                say("Use /model to choose a model.")
                continue
            parsed = parse_request(command)
            intent = pending_intent or classify_intent(parsed["message"], parsed["paths"])
            pending_intent = None
            agent = choose_agent(parsed["message"], parsed["paths"], chosen_agent)
            screen.add(command, role="user")
            screen.add(f"{intent} · {agent}")
            screen.busy = True
            screen.draw(settings)

            def write(text: str, _screen=screen, _settings=settings) -> None:
                _screen.busy = False
                _screen.add(text)
                _screen.draw(_settings)

            try:
                code = _run_chat(parsed, settings, messages, write, intent, agent)
            except (OSError, ValueError) as exc:
                write(f"gpview: {exc}")
                code = 1
            if code and intent != "fix":
                screen.add("fix · " + agent)
                screen.busy = True
                screen.draw(settings)
                try:
                    _run_chat(parsed, settings, messages, write, "fix", agent)
                except (OSError, ValueError) as exc:
                    write(f"gpview: {exc}")
            screen.busy = False
            screen.draw(settings)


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
    if args and args[0] == "gateway":
        from gpview_agent.gateway import main as gateway_main

        return gateway_main(args[1:])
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
