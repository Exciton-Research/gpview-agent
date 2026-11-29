"""The computer is a bash session on Linux or macOS."""

from __future__ import annotations

import shlex
import os
import signal
import subprocess
from pathlib import Path

from gpview_agent.registry import ToolError, ok, registry
from gpview_agent.workspace import guard_command, note_cwd, shell_cwd


def bash(arguments: dict) -> dict:
    """Run one bash command. The working directory carries over to the next call."""
    command = str(arguments.get("command", "")).strip()
    if not command:
        raise ToolError("command is empty")
    folded = " ".join(command.lower().replace("_", " ").replace("-", " ").split())
    if "na esmd" in folded or "naesmd" in command.lower() or " namd" in f" {folded} ":
        raise ToolError("NAMD and NA-ESMD are not part of GPView")
    cwd = shell_cwd()
    if arguments.get("cwd"):
        requested = Path(str(arguments["cwd"])).expanduser()
        if not requested.is_absolute():
            requested = cwd / requested
        if not requested.is_dir():
            raise ToolError(f"not a directory: {requested}")
        guard_command(f"cd {shlex.quote(str(requested))}", cwd)
        note_cwd(requested)
        cwd = shell_cwd()
    guard_command(command, cwd)
    timeout = min(int(arguments.get("timeout", 60)), 120)
    if timeout < 1:
        raise ToolError('timeout must be at least 1 second')
    if not Path('/bin/bash').is_file():
        raise ToolError('The bash tool requires /bin/bash on Linux or macOS. Scientific tools work without bash.')
    wrapped = f"{command}\n__rc=$?\nprintf '\\n__GPVIEW_CWD__%s\\n' \"$PWD\"\nexit $__rc"
    process = subprocess.Popen(
            ["/bin/bash", "-lc", wrapped],
            cwd=cwd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.communicate()
        if isinstance(exc, KeyboardInterrupt):
            raise
        raise ToolError(f"command timed out after {timeout}s; the process group was stopped") from exc
    output = stdout + stderr
    marker = "\n__GPVIEW_CWD__"
    if marker in output:
        output, _, tail = output.rpartition(marker)
        reported = tail.strip().splitlines()[0] if tail.strip() else ""
        if reported and Path(reported).is_dir():
            note_cwd(Path(reported))
    return ok(
        {
            "command": command,
            "cwd": str(shell_cwd()),
            'ok': process.returncode == 0,
            **({'error': f'command exited with status {process.returncode}'} if process.returncode else {}),
            "code": process.returncode,
            "output": output[:8000],
        }
    )


def _register() -> None:
    registry.register(
        "bash",
        "computer",
        "Run a bash command in the current folder. Put new logs in logs/ and experiment files in experiments/. The working directory persists. Leaving this folder, or a global command such as sudo or a package install, needs the person's permission. There is no graphical desktop.",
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
