"""The computer is a bash session on Linux or macOS."""

from __future__ import annotations

import subprocess
from pathlib import Path

from gpview_agent.registry import ToolError, ok, registry

_cwd = Path.cwd()


def bash(arguments: dict) -> dict:
    """Run one bash command. The working directory carries over to the next call."""
    global _cwd
    command = str(arguments.get("command", "")).strip()
    if not command:
        raise ToolError("command is empty")
    folded = " ".join(command.lower().replace("_", " ").replace("-", " ").split())
    if "na esmd" in folded or "naesmd" in command.lower() or " namd" in f" {folded} ":
        raise ToolError("NAMD and NA-ESMD are not part of GPView")
    if arguments.get("cwd"):
        requested = Path(str(arguments["cwd"])).expanduser()
        if not requested.is_dir():
            raise ToolError(f"not a directory: {requested}")
        _cwd = requested.resolve()
    elif not _cwd.is_dir():
        _cwd = Path.cwd()
    timeout = min(int(arguments.get("timeout", 60)), 120)
    wrapped = f"{command}\n__rc=$?\nprintf '\\n__GPVIEW_CWD__%s\\n' \"$PWD\"\nexit $__rc"
    try:
        completed = subprocess.run(
            ["/bin/bash", "-lc", wrapped],
            cwd=_cwd,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise ToolError(f"command timed out after {timeout}s") from exc
    output = completed.stdout + completed.stderr
    marker = "\n__GPVIEW_CWD__"
    if marker in output:
        output, _, tail = output.rpartition(marker)
        reported = tail.strip().splitlines()[0] if tail.strip() else ""
        if reported and Path(reported).is_dir():
            _cwd = Path(reported)
    return ok(
        {
            "command": command,
            "cwd": str(_cwd),
            "code": completed.returncode,
            "output": output[:8000],
        }
    )


def _register() -> None:
    registry.register(
        "bash",
        "computer",
        "Run a bash command on this Linux or macOS machine. The working directory persists, so cd stays in effect. Use this to list, read, write, and run programs. There is no graphical desktop.",
        {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "One bash -lc command, for example ls, cat, or python3."},
                "cwd": {"type": "string", "description": "Start this command in this directory."},
                "timeout": {"type": "integer", "description": "Seconds before the command is stopped. Maximum 120."},
            },
            "required": ["command"],
        },
        bash,
    )


_register()
