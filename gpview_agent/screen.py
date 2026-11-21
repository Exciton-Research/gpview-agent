"""Full-screen session. The layout follows a terminal agent: header, work area, composer, status."""

from __future__ import annotations

import shutil
import sys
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
) -> list[str]:
    width = max(20, width)
    height = max(8, height)
    rows = [[" "] * width for _ in range(height)]
    _put(rows[0], 1, f"GPView  {version}")
    _put(rows[0], max(1, width - len(directory) - 1), directory)

    body_top = 2
    body_bottom = height - 4
    body_height = max(0, body_bottom - body_top + 1)
    if transcript:
        shown = transcript[-body_height:]
        for offset, line in enumerate(shown):
            _put(rows[body_top + offset], 1, line)
    elif body_height >= len(MARK) + 2:
        top = body_top + max(0, (body_height - len(MARK) - 2) // 2)
        for offset, line in enumerate(MARK):
            _put(rows[top + offset], max(0, (width - len(line)) // 2), line)
        _put(rows[top + len(MARK) + 1], max(0, (width - len(TAGLINE)) // 2), TAGLINE)

    _put(rows[height - 3], 0, "─" * width)
    _put(rows[height - 2], 1, ">")
    status = f"{model}  {state}    {directory}    /model  /key  ?"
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

    def draw(self, settings) -> None:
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
        )
        sys.stdout.write("\033[H")
        for line in frame[:-2]:
            sys.stdout.write("\033[2K" + line + "\n")
        sys.stdout.write("\033[2K" + frame[-2] + "\n")
        sys.stdout.write("\033[2K\033[32m" + frame[-1] + "\033[0m")
        sys.stdout.write(f"\033[{size.lines - 1};4H")
        sys.stdout.flush()

    def ask(self, settings) -> str:
        if not self.enabled:
            return input("gpview> ")
        self.draw(settings)
        return input()

    def secret(self, settings) -> str:
        if not self.enabled:
            return input()
        self.draw(settings)
        import getpass

        return getpass.getpass("")
