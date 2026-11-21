"""Session composer. Typing / lists agent commands above the prompt."""

from __future__ import annotations

import os
import shutil
import sys
import termios
import tty
from pathlib import Path

MARK = (
    "      ····            ····",
    "   ··      ··      ··      ··",
    " ··          ··  ··          ··",
    "·              ··              ·",
    " ··          ··  ··          ··",
    "   ··      ··      ··      ··",
    "      ····            ····",
)
TAGLINE = "wave function analysis and visualization"


def short_directory(path: Path | None = None) -> str:
    current = path or Path.cwd()
    text = str(current)
    home = str(Path.home())
    if text == home:
        return "~"
    if text.startswith(home + "/"):
        return "~" + text[len(home) :]
    return text


def _put(row: list[str], column: int, text: str) -> None:
    width = len(row)
    if column >= width or not text:
        return
    end = min(width, column + len(text))
    row[column:end] = list(text[: end - column])


def render_frame(
    *,
    width: int,
    height: int,
    version: str,
    directory: str,
    model: str,
    state: str,
    transcript: list[str],
    effort: str = "medium",
    composer: str = "",
    menu: list[tuple[str, str]] | None = None,
    menu_index: int = 0,
) -> list[str]:
    width = max(20, width)
    height = max(8, height)
    rows = [[" "] * width for _ in range(height)]
    _put(rows[0], 1, f"GPView  {version}")
    _put(rows[0], max(1, width - len(directory) - 1), directory)

    body_top = 2
    body_bottom = height - 4
    body_height = max(0, body_bottom - body_top + 1)
    menu_items = menu or []
    menu_height = min(len(menu_items), body_height)
    transcript_height = body_height - menu_height
    if transcript and transcript_height > 0:
        shown = transcript[-transcript_height:]
        for offset, line in enumerate(shown):
            _put(rows[body_top + offset], 1, line)
    elif not menu_items and body_height >= len(MARK) + 2:
        top = body_top + max(0, (body_height - len(MARK) - 2) // 2)
        for offset, line in enumerate(MARK):
            _put(rows[top + offset], max(0, (width - len(line)) // 2), line)
        _put(rows[top + len(MARK) + 1], max(0, (width - len(TAGLINE)) // 2), TAGLINE)
    if menu_items:
        start = body_bottom - menu_height + 1
        for offset, (name, description) in enumerate(menu_items[-menu_height:]):
            source_index = len(menu_items) - menu_height + offset
            marker = "▸" if source_index == menu_index else " "
            _put(rows[start + offset], 1, f"{marker} {name:<16}{description}")

    _put(rows[height - 3], 0, "─" * width)
    _put(rows[height - 2], 1, "> " + composer)
    status = f"{model} {effort}  {state}    {directory}    /  ?"
    _put(rows[height - 1], 1, status)
    return ["".join(row).rstrip() for row in rows]


class SessionView:
    """Alternate-screen session. A non-terminal falls back to ordinary input."""

    def __init__(self, version: str) -> None:
        self.version = version
        self.transcript: list[str] = []
        self.enabled = sys.stdin.isatty() and sys.stdout.isatty()
        self.busy = False

    def __enter__(self) -> "SessionView":
        if self.enabled:
            sys.stdout.write("\033[?1049h\033[2J\033[H")
            sys.stdout.flush()
        return self

    def __exit__(self, *_exc) -> None:
        if self.enabled:
            sys.stdout.write("\033[?25h\033[?1049l")
            sys.stdout.flush()

    def add(self, text: str) -> None:
        for line in str(text).splitlines() or [""]:
            self.transcript.append(line)

    def draw(self, settings, composer: str = "", menu: list[tuple[str, str]] | None = None, menu_index: int = 0) -> None:
        if not self.enabled:
            return
        size = shutil.get_terminal_size(fallback=(80, 24))
        state = "working" if self.busy else ("ready" if settings.ready else "no key")
        frame = render_frame(
            width=size.columns,
            height=size.lines,
            version=self.version,
            directory=short_directory(),
            model=settings.model,
            state=state,
            transcript=self.transcript,
            effort=getattr(settings, "effort", "medium"),
            composer=composer,
            menu=menu,
            menu_index=menu_index,
        )
        sys.stdout.write("\033[H")
        for line in frame[:-2]:
            painted = f"\033[7m{line}\033[0m" if line.startswith(" ▸") or line.startswith("▸") else line
            sys.stdout.write("\033[2K" + painted + "\n")
        sys.stdout.write("\033[2K" + frame[-2] + "\n")
        sys.stdout.write("\033[2K\033[32m" + frame[-1] + "\033[0m")
        sys.stdout.write(f"\033[{size.lines - 1};{4 + len(composer)}H")
        sys.stdout.flush()

    def ask(self, settings) -> str:
        if not self.enabled:
            return input("gpview> ")
        from gpview_agent.commands import matching_commands

        buffer = ""
        selected = 0
        while True:
            menu = matching_commands(buffer)
            if menu and selected >= len(menu):
                selected = len(menu) - 1
            if selected < 0:
                selected = 0
            self.draw(settings, buffer, menu, selected)
            chunk = _read_chunk()
            if chunk in {"\x1b[A", "\x1bOA"} and menu:
                selected = max(0, selected - 1)
                continue
            if chunk in {"\x1b[B", "\x1bOB"} and menu:
                selected = min(len(menu) - 1, selected + 1)
                continue
            if chunk == "\x1b":
                buffer = ""
                selected = 0
                continue
            if chunk in {"\x03"}:
                raise KeyboardInterrupt
            if chunk in {"\x04"}:
                raise EOFError
            if chunk in {"\r", "\n"}:
                if menu and " " not in buffer:
                    return menu[selected][0]
                return buffer
            if chunk == "\t" and menu:
                buffer = menu[selected][0]
                selected = 0
                continue
            if chunk in {"\x7f", "\x08"}:
                buffer = buffer[:-1]
                selected = 0
                continue
            if buffer == "" and chunk == "?":
                return "?"
            typed = "".join(ch for ch in chunk if ch.isprintable())
            if typed:
                buffer += typed
                selected = 0

    def secret(self, settings) -> str:
        if not self.enabled:
            return input()
        self.draw(settings)
        import getpass

        return getpass.getpass("")


def _read_chunk() -> str:
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        data = os.read(fd, 16)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    return data.decode("utf-8", "replace")
