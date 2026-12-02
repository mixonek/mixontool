"""Interactive widgets: raw key reader, the quit command line and drawing helpers."""

import codecs
import os
import sys
import time
from collections import deque
from collections.abc import Callable

from .log import log
from .term import BOLD, GRAY, RESET, WHITE, frame_text, show_cursor, term_size, vis_len


class KeyReader:
    """Raw, lossless single-key reader (POSIX: os.read on the tty; Windows: msvcrt).

    POSIX reads go straight to the file descriptor (never through sys.stdin's
    internal buffer), and every byte read is queued, so fast typing or a key
    arriving together with Enter can never get stuck or lost.
    """

    def __init__(self) -> None:
        """Create a reader; call start() before reading keys."""
        self.enabled = False
        self.fd: int | None = None
        self.old: list | None = None
        self.pending: deque[str] = deque()
        self.decoder: codecs.IncrementalDecoder | None = None

    def start(self) -> bool:
        """Switch the terminal to single-key input; False when stdin is not a terminal."""
        if not sys.stdin.isatty():
            return False
        if sys.platform == "win32":
            self.enabled = True
            return True
        try:
            import termios
            import tty

            self.fd = sys.stdin.fileno()
            self.old = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)
            self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
            self.enabled = True
            return True
        except Exception:
            return False

    def stop(self) -> None:
        """Restore the terminal mode saved by start()."""
        if self.enabled and sys.platform != "win32" and self.fd is not None and self.old is not None:
            try:
                import termios

                termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)
            except Exception:
                log.debug("could not restore tty mode", exc_info=True)
        self.pending.clear()
        self.enabled = False

    def flush(self) -> None:
        """Drop stale keys typed before this screen appeared."""
        self.pending.clear()
        if sys.platform == "win32":
            import msvcrt

            while msvcrt.kbhit():
                msvcrt.getwch()
        elif self.fd is not None:
            try:
                import termios

                termios.tcflush(self.fd, termios.TCIFLUSH)
            except Exception:
                log.debug("could not flush tty input", exc_info=True)

    def get(self, timeout: float) -> str | None:
        """Next key (one character) or None after `timeout` seconds."""
        if self.pending:
            return self.pending.popleft()
        if sys.platform == "win32":
            import msvcrt

            end = time.monotonic() + timeout
            while True:
                if msvcrt.kbhit():
                    ch = msvcrt.getwch()
                    if ch in ("\x00", "\xe0"):  # arrows / F-keys / PgUp...: prefix + code
                        wait = time.monotonic() + 0.05
                        while not msvcrt.kbhit() and time.monotonic() < wait:
                            time.sleep(0.001)
                        if msvcrt.kbhit():
                            msvcrt.getwch()
                        continue
                    return ch
                if time.monotonic() >= end:
                    return None
                time.sleep(0.005)
        import select

        if self.fd is None or self.decoder is None:
            return None

        try:
            r, _, _ = select.select([self.fd], [], [], max(0.0, timeout))
        except (OSError, ValueError):
            return None
        if not r:
            return None
        try:
            data = os.read(self.fd, 1024)
        except OSError:
            return None
        if not data:  # terminal closed: report it as Ctrl+D
            return "\x04"
        self.pending.extend(self.decoder.decode(data))
        return self.pending.popleft() if self.pending else None

    def skip_escape(self) -> None:
        """Consume the rest of an ANSI escape sequence (arrow keys, F-keys...)
        without eating any real key that was typed after it."""
        k = self.get(0.02)
        if k in ("[", "O"):
            for _ in range(16):
                k = self.get(0.02)
                if k is None or "@" <= k <= "~":
                    break


def command_line(prompt: str, accept: Callable[[str], bool] | None = None, right: str = "") -> str:
    """One-line prompt that waits for `quit` (or a command `accept` allows).

    `quit` is matched case-insensitively with surrounding spaces ignored.
    Anything else is silently wiped from the line and the prompt keeps
    waiting. Ctrl+C, Ctrl+D and EOF count as `quit`. `right` is an optional
    status text pinned to the right end of the same line.
    Returns "quit" or the accepted command (stripped, lowercase).
    """

    def ok(v: str) -> bool:
        return v == "quit" or (accept is not None and accept(v))

    reader = KeyReader()
    if not reader.start():  # stdin is not a terminal
        while True:
            try:
                v = input(prompt).strip().lower()
            except (EOFError, KeyboardInterrupt):
                return "quit"
            if ok(v):
                return v
    reader.flush()
    show_cursor()
    buf = ""

    def room() -> int:
        cols = term_size()[0]
        r = vis_len(right) + 3 if right and vis_len(prompt) + vis_len(right) + 8 < cols else 0
        return cols - r - vis_len(prompt) - 2

    def draw() -> None:
        out = "\r\033[2K" + prompt + WHITE + buf + RESET
        cols = term_size()[0]
        if right and vis_len(prompt) + vis_len(right) + 8 < cols:
            # status at the right edge, then the cursor back behind the typed text
            out += f"\033[{cols - vis_len(right) - 1}G{right}{RESET}\033[{vis_len(prompt) + len(buf) + 1}G"
        sys.stdout.write(out)
        sys.stdout.flush()

    draw()
    try:
        while True:
            k = reader.get(0.2)
            if k is None:
                continue
            if k in ("\r", "\n"):
                v = buf.strip().lower()
                if ok(v):
                    sys.stdout.write("\r\033[2K")
                    sys.stdout.flush()
                    return v
                buf = ""  # not a command: wipe it, keep waiting
            elif k in ("\x03", "\x04"):
                return "quit"
            elif k == "\x1b":
                reader.skip_escape()
                continue
            elif k in ("\x7f", "\b"):
                buf = buf[:-1]
            elif k == "\x15":  # Ctrl+U: clear the line
                buf = ""
            elif k.isprintable() and len(buf) < room():
                buf += k  # never wraps, so the line can always be wiped
            else:
                continue
            draw()
    except KeyboardInterrupt:
        return "quit"
    finally:
        reader.stop()


def wait_for_quit(hint: str = "type quit to return to the menu", status: str = "", rule: bool = True) -> None:
    """Block until the user types `quit` (Ctrl+C / EOF also leave).

    Shown as a white separator line followed by one bar: the hint and the
    input on the left, an optional status (e.g. "nmap · exit 0") on the right.
    """
    if rule:
        width = max(10, term_size()[0] - 4)  # ends exactly under the status text
        sys.stdout.write(f"\n  {frame_text('─' * width)}\n")
    right = f"{GRAY}{status}{RESET}" if status else ""
    command_line(f"  {GRAY}{hint}{RESET} {WHITE}›{RESET} ", right=right)


def hr(width: int) -> str:
    """A white horizontal line, indented like the rest of the UI."""
    return "  " + frame_text("─" * width)


def panel_lines(title: str, rows: list[str], footer: list[str], width: int = 66) -> list[str]:
    """White-bordered panel as a list of lines."""
    lb = frame_text("│")
    rb = frame_text("│")

    def row_line(content: str) -> str:
        return f"  {lb} {content}" + " " * max(0, width - 1 - vis_len(content)) + rb

    out = [
        "  " + frame_text("┌" + "─" * width + "┐"),
        row_line(f"{WHITE}{BOLD}{title}{RESET}"),
        "  " + frame_text("├" + "─" * width + "┤"),
    ]
    out += [row_line(r) for r in rows]
    out.append("  " + frame_text("├" + "─" * width + "┤"))
    out += [row_line(r) for r in footer]
    out.append("  " + frame_text("└" + "─" * width + "┘"))
    return out


def frame(lines: list[str]) -> str:
    """Join panel lines into one home-anchored frame that clears what is below."""
    return "\033[H" + "\n".join(ln + "\033[K" for ln in lines) + "\033[0J"
