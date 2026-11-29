"""Session composer. Typing / lists agent commands above the prompt."""

from __future__ import annotations

import os
import shutil
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from .terminal import Editor, KeyDecoder, KeyReader, cells, clip, plain, composer_window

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
# The alternate screen is ours. Mouse tracking stays off so a drag selects text and the terminal can copy it.
# Alternate scroll turns the wheel into arrow keys. Page Up, Page Down, and those arrows scroll the conversation.
ENTER_SCREEN = "\033[?1049h\033[?1007h\033[?2004h\033[2J\033[H"
EXIT_SCREEN = "\033[?25h\033[?1007l\033[?2004l\033[?1049l"


def short_directory(path: Path | None = None) -> str:
    current = path or Path.cwd()
    text = str(current)
    home = str(Path.home())
    if text == home:
        return "~"
    if text.startswith(home + "/"):
        return "~" + text[len(home) :]
    return text


def wrap_line(line: str, width: int) -> list[str]:
    """Break one transcript line into rows that fit the screen."""
    width = max(8, width)
    user = line.startswith("\x01")
    body = plain(line[1:] if user else line).expandtabs(4)
    parts = []
    while cells(body) > width:
        prefix = clip(body, width)
        cut = prefix.rfind(' ')
        if cut < len(prefix)//2:
            cut = len(prefix)
        parts.append(body[:cut].rstrip())
        body = body[cut:].lstrip()
    parts.append(body)
    return ['\x01'+part for part in parts] if user else parts


def transcript_window(transcript: list[str], width: int, height: int, scroll: int) -> tuple[list[str], int]:
    """Return the visible rows and a scroll offset clamped to the wrapped text."""
    wrapped: list[str] = []
    for line in transcript:
        wrapped.extend(wrap_line(line, max(8, width - 2)))
    if height <= 0:
        return [], 0
    max_scroll = max(0, len(wrapped) - height)
    scroll = max(0, min(scroll, max_scroll))
    end = len(wrapped) - scroll
    start = max(0, end - height)
    return wrapped[start:end], scroll


def _put(row: list[str], column: int, text: str) -> None:
    for char in text:
        size = cells(char)
        if size == 0:
            previous = column-1
            while previous >= 0 and row[previous] == '':
                previous -= 1
            if previous >= 0:
                row[previous] += char
            continue
        if column+size > len(row):
            break
        row[column] = char
        if size == 2:
            row[column+1] = ''
        column += size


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
    scroll: int = 0,
    cursor: int | None = None,
) -> list[str]:
    width = max(20, width)
    height = max(8, height)
    directory, model, composer = plain(directory), plain(model), plain(composer)
    rows = [[" "] * width for _ in range(height)]
    _put(rows[0], 1, f"GPView  {version}")
    title = f"GPView  {version}"
    available = max(0, width-cells(title)-3)
    shown_directory = directory
    while cells(shown_directory) > max(0,available-1):
        shown_directory = shown_directory[1:]
    if shown_directory != directory and available:
        shown_directory = '…'+shown_directory
    _put(rows[0], max(cells(title)+2, width-cells(shown_directory)-1), shown_directory)

    body_top = 2
    body_bottom = height - 4
    body_height = max(0, body_bottom - body_top + 1)
    menu_items = menu or []
    menu_height = min(len(menu_items), body_height)
    transcript_height = body_height - menu_height
    if transcript and transcript_height > 0:
        shown, scroll = transcript_window(transcript, width, transcript_height, scroll)
        for offset, line in enumerate(shown):
            if line.startswith("\x01"):
                rows[body_top + offset][0] = "\x01"
                _put(rows[body_top + offset], 1, line[1:])
            else:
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
    shown_composer, _ = composer_window(composer, len(composer) if cursor is None else cursor, width-4)
    _put(rows[height - 2], 1, "> " + shown_composer)
    state = clip(plain(state), max(5,width//2))
    model_label = clip(f'{model} {effort}', max(1,width-cells(state)-4))
    status = f"{model_label}  {state}"
    if cells(status)+12 < width:
        status += '    '+clip(directory, width-cells(status)-10)+'    /  ?'
    if scroll:
        status += "  pgup pgdn"
    _put(rows[height - 1], 1, status)
    return ["".join(row).rstrip() for row in rows]


class SessionView:
    """Alternate-screen session. A non-terminal falls back to ordinary input."""

    def __init__(self, version: str) -> None:
        self.version = version
        self.transcript: list[str] = []
        self.scroll = 0
        self.enabled = sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get('TERM') != 'dumb'
        self.busy = False
        self.activity = 'working'
        self.started = 0.
        self.history = []
        self._lock = threading.RLock()

    def __enter__(self) -> "SessionView":
        if self.enabled:
            sys.stdout.write(ENTER_SCREEN)
            sys.stdout.flush()
        return self

    def __exit__(self, *_exc) -> None:
        if self.enabled:
            sys.stdout.write(EXIT_SCREEN)
            sys.stdout.flush()

    def add(self, text: str, role: str = "agent") -> None:
        mark = "\x01" if role == "user" else ""
        for line in plain(str(text)).splitlines() or [""]:
            self.transcript.append(mark + line)
        self.scroll = 0

    def draw(self, settings, composer: str = "", menu: list[tuple[str, str]] | None = None, menu_index: int = 0, cursor=None) -> None:
        with self._lock:
            self._draw(settings,composer,menu,menu_index,cursor)

    def _draw(self, settings, composer="", menu=None, menu_index=0, cursor=None):
        if not self.enabled:
            return
        size = shutil.get_terminal_size(fallback=(80, 24))
        body = max(0, size.lines - 5)
        menu_height = min(len(menu or []), body)
        _shown, self.scroll = transcript_window(self.transcript, size.columns, max(0, body - menu_height), self.scroll)
        state = f'{self.activity} · {time.monotonic()-self.started:.0f}s' if self.busy else ('ready' if settings.ready else 'offline')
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
            scroll=self.scroll,
            cursor=cursor,
        )
        sys.stdout.write("\033[H")
        for line in frame[:-2]:
            if line.startswith("\x01"):
                painted = "\033[36m" + line[1:] + "\033[0m"
            elif line.startswith(" ▸") or line.startswith("▸"):
                painted = f"\033[7m{line}\033[0m"
            else:
                painted = line
            sys.stdout.write("\033[2K" + painted + "\n")
        sys.stdout.write("\033[2K" + frame[-2] + "\n")
        sys.stdout.write("\033[2K\033[32m" + frame[-1] + "\033[0m")
        _, caret = composer_window(composer,len(composer) if cursor is None else cursor,size.columns-4)
        sys.stdout.write(f"\033[{size.lines - 1};{min(size.columns,4+caret)}H")
        sys.stdout.flush()

    @contextmanager
    def working(self, settings, label='Thinking'):
        self.activity, self.started, self.busy = label, time.monotonic(), True
        stop = threading.Event()
        def repaint():
            while not stop.wait(.4):
                if self.busy:
                    self.draw(settings)
        thread = threading.Thread(target=repaint,daemon=True)
        if self.enabled:
            thread.start()
        try:
            self.draw(settings)
            yield
        finally:
            stop.set()
            if self.enabled:
                thread.join(timeout=1)
            self.busy = False
            self.draw(settings)

    def ask(self, settings, *, remember=True, menu_enabled=True) -> str:
        if not self.enabled:
            return input("gpview> ")
        from gpview_agent.commands import matching_commands
        editor, decoder, selected = Editor(self.history if remember else []), KeyDecoder(), 0
        with KeyReader() as reader:
            while True:
                menu = matching_commands(editor.text) if menu_enabled else []
                selected = max(0,min(selected,len(menu)-1)) if menu else 0
                self.draw(settings,editor.text,menu,selected,cursor=editor.cursor)
                chunk = reader.read(.06 if decoder.waiting_escape else None)
                events = decoder.flush_escape() if chunk is None else decoder.feed(chunk)
                for key in events:
                    if key == '\x1b':
                        editor.text, editor.cursor, selected = '', 0, 0
                        continue
                    if _scroll_key(key) or (key in ('\x1b[A','\x1bOA','\x1b[B','\x1bOB') and not menu):
                        direction = _scroll_key(key) or ('up' if key.endswith('A') else 'down')
                        step = size_page(settings) if _scroll_key(key) else 1
                        self.scroll = max(0,self.scroll+(step if direction=='up' else -step))
                        continue
                    if menu and key in ('\x1b[A','\x1bOA','\x1b[B','\x1bOB'):
                        selected = max(0,min(len(menu)-1,selected+(-1 if key.endswith('A') else 1)))
                        continue
                    if key == '\t' and menu:
                        editor.text = menu[selected][0]
                        editor.cursor, selected = len(editor.text), 0
                        continue
                    if editor.key(key) == 'submit':
                        answer = menu[selected][0] if menu and ' ' not in editor.text else editor.text
                        if remember and answer and not answer.startswith('/key'):
                            self.history = (self.history+[answer])[-100:]
                        return answer
    def confirm(self, settings, question: str) -> bool:
        """Ask before an operation outside the current folder or a global command."""
        self.add(question)
        self.add("Allow this? y or n")
        was_busy, self.busy = self.busy, False
        try:
            answer = self.ask(settings, remember=False, menu_enabled=False)
        except (EOFError, KeyboardInterrupt):
            answer = ""
        finally:
            self.busy = was_busy
        allowed = answer.strip().lower() in {"y", "yes"}
        self.add("allowed" if allowed else "denied")
        self.draw(settings)
        return allowed

    def secret(self, settings) -> str:
        self.draw(settings)
        import getpass

        return getpass.getpass("")


def size_page(settings) -> int:
    height = shutil.get_terminal_size(fallback=(80, 24)).lines
    return max(1, height - 6)


def _sequences(chunk: str) -> list[str]:
    decoder = KeyDecoder()
    return decoder.feed(chunk)+decoder.flush_escape()


def _scroll_key(chunk: str) -> str:
    if chunk == "\x1b[5~" or chunk.startswith("\x1b[<64;"):
        return "up"
    if chunk == "\x1b[6~" or chunk.startswith("\x1b[<65;"):
        return "down"
    return ""


def _read_chunk() -> str:
    with KeyReader() as reader:
        while True:
            chunk = reader.read()
            if chunk:
                return chunk
