"""The current folder is the workspace. Leaving it, or changing the system, needs permission."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

from gpview_agent.registry import ToolError

_root: Path | None = None
_cwd: Path | None = None
_ready = False
_approver = None

_PATH_KEYS = {"path", "output", "gradient", "density", "overlap", "other", "alpha", "beta", "x_plus_y", "x_minus_y"}
_GLOBAL = {
    "sudo",
    "su",
    "apt",
    "apt-get",
    "dnf",
    "yum",
    "pacman",
    "brew",
    "systemctl",
    "shutdown",
    "reboot",
    "passwd",
    "useradd",
    "mount",
    "umount",
    "mkfs",
    "visudo",
    "chown",
}
_HARMLESS = {"/dev/null", "/dev/stdout", "/dev/stderr", "/dev/stdin", "/dev/tty"}


def ready() -> bool:
    return _ready and _root is not None and _root.is_dir()


def root() -> Path:
    if _root is not None and _root.is_dir():
        return _root
    return Path.cwd().resolve()


def shell_cwd() -> Path:
    if _cwd is not None and _cwd.is_dir():
        return _cwd
    return root()


def prepare(path: Path | None = None) -> Path:
    """Use this folder, and make logs/ and experiments/ inside it."""
    global _root, _cwd, _ready
    chosen = (path or Path.cwd()).expanduser().resolve()
    chosen.mkdir(parents=True, exist_ok=True)
    (chosen / "logs").mkdir(exist_ok=True)
    (chosen / "experiments").mkdir(exist_ok=True)
    _root = chosen
    _cwd = chosen
    _ready = True
    return chosen


def experiments() -> Path | None:
    if not ready():
        return None
    directory = root() / "experiments"
    directory.mkdir(exist_ok=True)
    return directory


def set_approver(approver) -> None:
    global _approver
    _approver = approver


def reset() -> None:
    global _root, _cwd, _ready, _approver
    _root = None
    _cwd = None
    _ready = False
    _approver = None


def inside(path: Path, base: Path | None = None) -> bool:
    resolved = _resolve(path, base or shell_cwd())
    folder = root()
    return resolved == folder or folder in resolved.parents


def place(path: Path) -> Path:
    """Move a default output into experiments/ when it would leave the workspace."""
    if not ready() or inside(path):
        return path
    folder = experiments()
    assert folder is not None
    return folder / path.name


def note_cwd(path: Path) -> None:
    """Follow a command into a subdirectory, or into a folder the person allowed."""
    global _cwd
    reported = path.expanduser().resolve()
    if not reported.is_dir():
        return
    if inside(reported):
        _cwd = reported
        return
    prepare(reported)


def guard_arguments(arguments: dict) -> None:
    if not ready():
        return
    for key, value in arguments.items():
        if key not in _PATH_KEYS or not isinstance(value, str) or not value.strip():
            continue
        path = Path(value)
        if not inside(path):
            _authorize(f"{key} is outside the current folder: {path}")


def resolve_arguments(arguments: dict) -> dict:
    """Scientific tools follow the same directory as the shell, including symlinks."""
    return {key: str(_resolve(Path(value), shell_cwd()))
            if key in _PATH_KEYS and isinstance(value, str) and value.strip() else value
            for key, value in arguments.items()}


def guard_command(command: str, cwd: Path) -> None:
    reasons = []
    for tokens in _segments(command):
        name = Path(tokens[0]).name
        if name in _GLOBAL or (name in {"pip", "pip3"} and "install" in tokens) or (name == "npm" and "-g" in tokens):
            reasons.append(f"global command {name}")
        for token in _path_tokens(tokens):
            if token in _HARMLESS:
                continue
            path = _resolve(Path(token), cwd)
            if not inside(path, cwd):
                reasons.append(f"outside the current folder: {token}")
    if reasons:
        _authorize("; ".join(reasons))


def _authorize(reason: str) -> None:
    if _approver is None:
        raise ToolError(f"{reason}. Ask the person before doing that.")
    if not _approver(reason):
        raise ToolError("The person denied that.")


def _resolve(path: Path, base: Path) -> Path:
    expanded = path.expanduser()
    if not expanded.is_absolute():
        expanded = base / expanded
    return expanded.resolve()


def _segments(command: str) -> list[list[str]]:
    groups = []
    for part in re.split(r"&&|\|\||;|\n", command):
        try:
            tokens = shlex.split(part)
        except ValueError:
            tokens = part.split()
        while tokens and "=" in tokens[0] and not tokens[0].startswith(("=", "-")):
            tokens = tokens[1:]
        if tokens:
            groups.append(tokens)
    return groups


def _path_tokens(tokens: list[str]) -> list[str]:
    found = []
    previous = ""
    for token in tokens:
        if ">" in token and token.rsplit(">", 1)[1]:
            found.append(token.rsplit(">", 1)[1])
            previous = token
            continue
        looks = token.startswith(("/", "~", "../", "$HOME", "${HOME}")) or "/../" in token
        directed = previous in {">", ">>", "<", "cd"}
        if looks or (directed and token not in {">", ">>", "<", "|"}):
            found.append(token)
        previous = token
    return found
