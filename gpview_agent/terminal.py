"""Portable terminal input and a small single-line editor; no GUI dependency."""
from __future__ import annotations

import codecs
import os
import re
import sys
import time
import unicodedata


def cells(text: str) -> int:
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in ('W','F') else 1 for c in text)


def clip(text: str, width: int) -> str:
    result, used = [], 0
    for char in text:
        count = cells(char)
        if used+count > max(0,width):
            break
        result.append(char)
        used += count
    return ''.join(result)


def plain(text: str) -> str:
    text = re.sub(r'\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)', '', str(text))
    text = re.sub(r'\x1b(?:\[[0-?]*[ -/]*[@-~]|O.|.)', '', text)
    return ''.join(c for c in text if c.isprintable() or c in '\n\t')


class Editor:
    def __init__(self, history=()):
        self.text, self.cursor = '', 0
        self.history = list(history)
        self.index = len(self.history)
        self.draft = ''

    def insert(self, text):
        text = plain(text).replace('\t',' ').replace('\n',' ')
        self.text = self.text[:self.cursor]+text+self.text[self.cursor:]
        self.cursor += len(text)

    def key(self, key):
        if key in ('\r','\n'):
            return 'submit'
        if key == '\x03':
            raise KeyboardInterrupt
        if key == '\x04' and not self.text:
            raise EOFError
        if key in ('\x10','\x0e'):
            if self.index == len(self.history):
                self.draft = self.text
            self.index = max(0,min(len(self.history),self.index+(-1 if key=='\x10' else 1)))
            self.text = self.history[self.index] if self.index < len(self.history) else self.draft
            self.cursor = len(self.text)
        elif key in ('\x1b[D','\x1bOD'):
            self.cursor = max(0,self.cursor-1)
            while self.cursor and unicodedata.combining(self.text[self.cursor]):
                self.cursor -= 1
        elif key in ('\x1b[C','\x1bOC'):
            self.cursor = min(len(self.text),self.cursor+1)
            while self.cursor < len(self.text) and unicodedata.combining(self.text[self.cursor]):
                self.cursor += 1
        elif key in ('\x01','\x1b[H','\x1bOH','\x1b[1~'):
            self.cursor = 0
        elif key in ('\x05','\x1b[F','\x1bOF','\x1b[4~'):
            self.cursor = len(self.text)
        elif key in ('\x7f','\x08') and self.cursor:
            end = self.cursor
            self.key('\x1b[D')
            self.text = self.text[:self.cursor]+self.text[end:]
        elif key in ('\x04','\x1b[3~') and self.cursor < len(self.text):
            start = self.cursor
            self.key('\x1b[C')
            self.text = self.text[:start]+self.text[self.cursor:]
            self.cursor = start
        elif key == '\x15':
            self.text = self.text[self.cursor:]
            self.cursor = 0
        elif key == '\x0b':
            self.text = self.text[:self.cursor]
        elif key == '\x17':
            left = self.text[:self.cursor].rstrip()
            start = left.rfind(' ')+1 if left else 0
            self.text = self.text[:start]+self.text[self.cursor:]
            self.cursor = start
        elif key.startswith('\x00paste:'):
            self.insert(key[len('\x00paste:'):])
        elif not key.startswith('\x1b'):
            self.insert(key)
        return None


def composer_window(text, cursor, width):
    cursor = max(0,min(len(text),cursor))
    start = 0
    while cells(text[start:cursor]) > max(1,width-1):
        start += 1
    return clip(text[start:],width), cells(text[start:cursor])


class KeyDecoder:
    def __init__(self):
        self.pending = ''
        self.pasting = False

    @property
    def waiting_escape(self):
        return self.pending.startswith('\x1b') and not self.pasting

    def feed(self, text):
        self.pending += text
        events = []
        while self.pending:
            if self.pasting:
                end = self.pending.find('\x1b[201~')
                if end < 0:
                    break
                pasted = self.pending[:end].replace('\r\n','\n').replace('\r','\n')
                events.append('\x00paste:'+plain(pasted).replace('\n',' '))
                self.pending = self.pending[end+6:]
                self.pasting = False
            elif self.pending.startswith('\x1b[200~'):
                self.pending = self.pending[6:]
                self.pasting = True
            elif self.pending.startswith('\x1b'):
                match = re.match(r'\x1b(?:\[[0-?]*[ -/]*[@-~]|O.)',self.pending)
                if not match:
                    if len(self.pending) > 1 and self.pending[1] not in ('[','O'):
                        events.append(self.pending[:2]);self.pending=self.pending[2:]
                        continue
                    break
                events.append(match[0]);self.pending=self.pending[match.end():]
            elif not self.pending[0].isprintable():
                events.append(self.pending[0]);self.pending=self.pending[1:]
            else:
                match = re.match(r'[^\x00-\x1f\x7f]+',self.pending)
                if match:
                    events.append(match[0]);self.pending=self.pending[match.end():]
                else:
                    self.pending=self.pending[1:]
        return events

    def flush_escape(self):
        pending, self.pending = self.pending, ''
        return ['\x1b'] if pending == '\x1b' else []


class KeyReader:
    def __enter__(self):
        self.decoder = codecs.getincrementaldecoder('utf-8')('replace')
        self.fd = sys.stdin.fileno()
        self.old = None
        if os.name != 'nt':
            import termios, tty
            self.old = termios.tcgetattr(self.fd)
            # Preserve keys already queued while the previous result was being painted.
            tty.setraw(self.fd, when=termios.TCSANOW)
        return self

    def __exit__(self, *_):
        if self.old is not None:
            import termios
            termios.tcsetattr(self.fd,termios.TCSADRAIN,self.old)

    def read(self, timeout=None):
        if os.name == 'nt':
            import msvcrt
            deadline = time.monotonic()+timeout if timeout is not None else None
            while deadline is not None and not msvcrt.kbhit():
                if time.monotonic() >= deadline:
                    return None
                time.sleep(.01)
            char = msvcrt.getwch()
            if char in ('\x00','\xe0'):
                return {'H':'\x1b[A','P':'\x1b[B','K':'\x1b[D','M':'\x1b[C',
                        'G':'\x1b[H','O':'\x1b[F','S':'\x1b[3~','I':'\x1b[5~','Q':'\x1b[6~'}.get(msvcrt.getwch(),'')
            if 0xd800 <= ord(char) <= 0xdbff:
                following = msvcrt.getwch()
                return (char+following).encode('utf-16','surrogatepass').decode('utf-16','replace')
            return char
        if timeout is not None:
            import select
            if not select.select([self.fd],[],[],timeout)[0]:
                return None
        data = os.read(self.fd,4096)
        if not data:
            raise EOFError
        return self.decoder.decode(data)
