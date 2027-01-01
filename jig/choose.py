"""How a person answers jig: they choose from a short list, with the arrow keys and Enter or with a number.

Every question of jig comes from here, and only a terminal can answer one."""

import os
import select
import signal
import sys
import time
import unicodedata
from contextlib import contextmanager, suppress

from .run import Refused

try:
    import termios
except ImportError:
    termios = None

UP, DOWN, ENTER, LEAVE, UNKNOWN = "up", "down", "enter", "leave", ""
ARROWS = {b"[A": UP, b"OA": UP, b"[B": DOWN, b"OB": DOWN}
# How long the rest of an arrow key may take. Without a rest, it was the key Esc.
REST = 0.1
# Nobody has read a list this soon, so such an Enter was for what was there before.
EARLY = 0.3
# With more choices than this, one digit does not say which.
ONE_KEY = 9


def person(refusal):
    """Refuses without a terminal, because then it is no person who answers."""
    if not sys.stdin.isatty():
        raise Refused(refusal)


def visible(text):
    """A text in which a terminal obeys nothing but tabs and new lines. Every other sign that steers it or that
    nobody can see is written out, such as \\x1b, so that a person notices it. Pure."""
    odd = ("Cc", "Cf", "Cs", "Zl", "Zp")
    return "".join(
        c.encode("unicode_escape").decode() if c not in "\t\n" and unicodedata.category(c) in odd else c for c in text
    )


def plain(text):
    """The same in one row. Pure."""
    return " ".join(visible(text).split())


def pick(question, choices, start):
    """Asks a question, and returns the number of the choice, counted from 0, or None if the person left.
    The mark begins at the choice `start`."""
    choices = [plain(c) for c in choices]
    print(f"\n{plain(question)}", flush=True)
    columns, height = _size()
    moves = termios and sys.stdout.isatty() and (os.environ.get("TERM") or "dumb") != "dumb" and columns >= 20
    if not moves or len(rows(choices, start, columns)) >= height:
        return _typed(choices)
    at, typed = start, ""
    with _keys() as fd:
        drawn, began = _draw(rows(choices, at, columns)), time.monotonic()
        while (key := _key(fd)) != ENTER or time.monotonic() - began < EARLY:
            if key == LEAVE:
                return None
            if key in (UP, DOWN):
                at, typed = max(0, at - 1) if key == UP else min(len(choices) - 1, at + 1), ""
            elif key.isdigit():
                typed += key
                there = 0 < int(typed) <= len(choices)
                if there or len(choices) > ONE_KEY:
                    at = int(typed) - 1 if there else start
                if there and len(choices) <= ONE_KEY:
                    break
                typed = typed if there else ""
            drawn = _draw(rows(choices, at, _size()[0]), drawn)
    _draw([(text, False) for text, marked in rows(choices, at, _size()[0]) if marked], drawn)
    return at


def line(prompt):
    """One line that the person types, in any language, or None if there is none."""
    if termios:
        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    print(prompt, end="", flush=True)
    said = b""
    with suppress(OSError):
        said = sys.stdin.buffer.readline()
    return plain(said.decode(sys.stdin.encoding or "utf-8", "replace")) if said else None


def _typed(choices):
    """The same for a terminal in which nothing can be drawn again. Here, Enter alone takes nothing."""
    for n, c in enumerate(choices, 1):
        print(f"  {n}. {c}")
    while True:
        said = line(f"A number from 1 to {len(choices)} and Enter, or q to change nothing: ")
        if said in (None, "q"):
            return None
        if said.isdecimal() and 0 < int(said) <= len(choices):
            return int(said) - 1


def rows(choices, at, columns):
    """What is on the screen: each row with whether it is marked, and none as wide as the terminal. Pure."""
    found, digits = [], len(str(len(choices)))
    for n, c in enumerate(choices):
        head = f"{'>' if n == at else ' '} {n + 1:>{digits}}. "
        for i, text in enumerate(_wrapped(c, columns - 1 - len(head))):
            found.append(((" " * len(head) if i else head) + text, n == at))
    number = "a number" if len(choices) <= ONE_KEY else "a number and Enter"
    keys = f"Up, Down, and Enter, or {number}. Esc or q changes nothing"
    return found + [(text, False) for text in _wrapped(keys, columns - 1)]


def _wrapped(text, width):
    """A text in rows of at most this width, parted at blanks where there are any. Pure."""
    found = [""]
    for c in text:
        if _cells(found[-1] + c) > width:
            if c == " ":
                found.append("")
                continue
            head, blank, rest = found[-1].rpartition(" ")
            found[-1:] = [head, rest] if blank else [found[-1], ""]
        found[-1] += c
    return found


def _cells(text):
    """How wide a terminal shows a text. Letters of some languages take two places, and accents none. Pure."""
    return sum(
        0 if unicodedata.category(c) in ("Mn", "Me") else 2 if unicodedata.east_asian_width(c) in "WF" else 1
        for c in text
    )


def _size():
    """The columns and the rows of the terminal, which can change at any time."""
    with suppress(OSError, ValueError):
        size = os.get_terminal_size(sys.stdout.fileno())
        if size.columns and size.lines:
            return size
    return os.terminal_size((80, 24))


def _draw(new, old=()):
    """Draws rows in the place of the old ones, and returns their texts."""
    columns = _size()[0]
    # A terminal that became narrower has broken the old rows.
    up = sum(max(0, _cells(text) - 1) // columns + 1 for text in old)
    mark = ("", "") if os.environ.get("NO_COLOR") else ("\x1b[1m", "\x1b[0m")
    shown = "".join(f"{mark[0]}{text}{mark[1]}\n" if marked else f"{text}\n" for text, marked in new)
    print((f"\x1b[{up}A\r\x1b[J" if up else "") + shown, end="", flush=True)
    return [text for text, _ in new]


@contextmanager
def _keys():
    """Gives each key at once and unseen, and sets the terminal back at the end, whatever happens. What was
    typed before is thrown away."""
    assert termios
    fd = sys.stdin.fileno()
    before, now = termios.tcgetattr(fd), termios.tcgetattr(fd)
    now[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG | termios.IEXTEN)
    now[6][termios.VMIN], now[6][termios.VTIME] = 1, 0
    # These would end jig at once, and leave a terminal that shows nothing of what is typed.
    ends = [s for s in (signal.SIGTERM, signal.SIGHUP) if signal.getsignal(s) == signal.SIG_DFL]
    try:
        for s in ends:
            signal.signal(s, lambda number, _: sys.exit(128 + number))
        termios.tcsetattr(fd, termios.TCSAFLUSH, now)
        yield fd
    finally:
        with suppress(termios.error):
            termios.tcsetattr(fd, termios.TCSANOW, before)
        for s in ends:
            signal.signal(s, signal.SIG_DFL)


def _byte(fd):
    """The next byte, or nothing if the terminal is gone."""
    with suppress(OSError):
        return os.read(fd, 1)
    return b""


def _key(fd):
    """The next key. An arrow is several bytes, which can come in parts, and begins like the key Esc."""
    c = _byte(fd)
    if c in (b"", b"q", b"\x03", b"\x04"):  # The last two are Ctrl-C and Ctrl-D.
        return LEAVE
    if c in (b"\r", b"\n"):
        return ENTER
    if c != b"\x1b":
        return c.decode() if c.isdigit() else UNKNOWN
    rest = b""
    while select.select([fd], [], [], REST)[0]:
        c = _byte(fd)
        rest += c
        if not c or rest not in (b"[", b"O") and not (rest[:1] == b"[" and c in b"0123456789;"):
            break
    return LEAVE if rest in (b"", b"\x1b") else ARROWS.get(rest, UNKNOWN)
