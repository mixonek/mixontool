"""Terminal control: colours, screen wiping, alternate screen, fullscreen and terminal state."""

import contextlib
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from typing import Any, TypeVar

from .config import IS_NT
from .log import log


def enable_vt() -> None:
    """Windows: (re)enable ANSI escape processing on the console."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        k32 = ctypes.windll.kernel32
        h = k32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if k32.GetConsoleMode(h, ctypes.byref(mode)):
            k32.SetConsoleMode(h, mode.value | 0x0004 | 0x0001)  # VT processing + processed output
            return
    except Exception:
        log.debug("SetConsoleMode(VT) failed, falling back to os.system('')", exc_info=True)
    os.system("")


def console_input_mode(value: int | None = None) -> int | None:
    """Windows: read (value=None) or restore the console input mode."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        k32 = ctypes.windll.kernel32
        h = k32.GetStdHandle(-10)  # STD_INPUT_HANDLE
        if value is None:
            mode = ctypes.c_uint32()
            return mode.value if k32.GetConsoleMode(h, ctypes.byref(mode)) else None
        k32.SetConsoleMode(h, value)
    except Exception:
        log.debug("console input mode not available", exc_info=True)
    return None


if sys.platform == "win32":
    enable_vt()
    for _stream in (sys.stdout, sys.stdin):
        # a replaced stream (IDE, pipe wrapper) may not support reconfigure()
        with contextlib.suppress(AttributeError):
            _stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]


RESET = "\033[0m"


BOLD = "\033[1m"


WHITE = "\033[97m"


GRAY = "\033[38;2;140;150;165m"


BLUE = "\033[38;2;90;170;255m"


BLUE_DIM = "\033[38;2;55;110;195m"


BLUE_SOFT = "\033[38;2;150;200;255m"


GREEN = "\033[38;2;60;220;120m"


YELLOW = "\033[38;2;245;205;70m"


RED = "\033[38;2;245;85;85m"


ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def vis_len(s: str) -> int:
    """Length of `s` as shown on screen (colour codes not counted)."""
    return len(ANSI_RE.sub("", s))


def term_size() -> tuple[int, int]:
    """(columns, rows) of the terminal."""
    s = shutil.get_terminal_size((120, 34))
    return s.columns, s.lines


CLEAN_PAGE = "\033[H\033[2J\033[3J"  # cursor home + clear screen + clear scrollback


def wipe_terminal() -> None:
    """Clear the screen AND the scrollback, so nothing old can be scrolled back to.

    Used everywhere MIXONTOOL changes page: before a tool starts, when going
    back to the main menu and between its own screens.
    """
    sys.stdout.write("\033[0m" + CLEAN_PAGE)
    sys.stdout.flush()
    if IS_NT:
        os.system("cls")  # legacy consoles ignore ESC[3J
        sys.stdout.write(CLEAN_PAGE)
        sys.stdout.flush()


def hide_cursor() -> None:
    """Hide the text cursor."""
    sys.stdout.write("\033[?25l")
    sys.stdout.flush()


def show_cursor() -> None:
    """Show the text cursor."""
    sys.stdout.write("\033[?25h")
    sys.stdout.flush()


def enter_alt_screen() -> None:
    # separate screen buffer with no scrollback (like vim/htop/less)
    """Switch to the alternate screen (no scrollback), like vim or htop."""
    sys.stdout.write("\033[?1049h\033[2J\033[H")
    sys.stdout.flush()


def leave_alt_screen() -> None:
    # restore the terminal exactly as it was before launch
    """Back to the normal screen the program was started in."""
    sys.stdout.write("\033[?1049l")
    sys.stdout.flush()


def win_is_fullscreen() -> bool:
    """Windows: does the foreground window cover its whole monitor?"""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    u32 = ctypes.windll.user32
    u32.GetForegroundWindow.restype = wintypes.HWND
    u32.MonitorFromWindow.restype = wintypes.HANDLE
    u32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    hwnd = u32.GetForegroundWindow()
    rect = wintypes.RECT()
    if not hwnd or not u32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return False
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if not u32.GetMonitorInfoW(u32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi)):  # NEAREST
        return False
    m = mi.rcMonitor
    return rect.left <= m.left and rect.top <= m.top and rect.right >= m.right and rect.bottom >= m.bottom


def enable_fullscreen() -> None:
    """Best-effort make the terminal window go fullscreen on launch."""
    before = term_size()
    if sys.platform == "win32":
        try:
            import ctypes

            u32 = ctypes.windll.user32
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                u32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
            # F11 is a toggle: pressing it in a window that is already fullscreen
            # (e.g. second launch in the same window) would leave fullscreen
            if not win_is_fullscreen():
                VK_F11 = 0x7A
                u32.keybd_event(VK_F11, 0, 0, 0)
                u32.keybd_event(VK_F11, 0, 2, 0)  # KEYEVENTF_KEYUP
        except Exception:
            log.debug("fullscreen request failed", exc_info=True)
    else:
        done = False
        if shutil.which("wmctrl"):
            done = quiet_run(["wmctrl", "-r", ":ACTIVE:", "-b", "add,fullscreen"])
        if not done and shutil.which("xdotool"):
            # windowstate --add is idempotent; F11 is only a toggle fallback
            done = quiet_run(
                ["xdotool", "getactivewindow", "windowstate", "--add", "FULLSCREEN"]
            ) or quiet_run(["xdotool", "getactivewindow", "key", "F11"])
        if not done:
            sys.stdout.write("\033[10;1t\033[9;1t")  # xterm/VTE fullscreen, else maximize
            sys.stdout.flush()
    # wait until the window has finished resizing, so the intro is centred
    # on the final size (no change within ~0.4s -> nothing to wait for)
    deadline = time.monotonic() + 1.2
    last, stable = before, 0
    while time.monotonic() < deadline:
        time.sleep(0.05)
        now = term_size()
        stable = stable + 1 if now == last else 0
        last = now
        if (now != before and stable >= 3) or (now == before and time.monotonic() > deadline - 0.8):
            break


def quiet_run(argv: list[str], timeout: float = 2.0) -> bool:
    """Run a helper command silently; True when it exited with 0."""
    try:
        return (
            subprocess.run(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
                check=False,
            ).returncode
            == 0
        )
    except (OSError, subprocess.SubprocessError):
        return False


FRAME = WHITE


def frame_text(chars: str) -> str:
    """`chars` in the frame colour (white)."""
    return FRAME + chars + RESET


# modes a crashed or careless tool can leave switched on.
# No ESC[?1049l here: in the normal screen many terminals (Windows Terminal,
# xterm) still restore the cursor saved at ESC[?1049h, which jumped the cursor
# back up and made the next line overwrite the tool's output.
# (termios attributes on Linux/macOS, console input mode on Windows)
TermState = tuple[list | None, int | None]
T = TypeVar("T")

TERM_SANE = (
    "\033[0m"  # colours / attributes
    # reset the scroll region; ESC[r also moves the cursor to the top of the
    # window in every real terminal, so the position is saved (ESC 7) and put
    # back (ESC 8) -- without that the quit bar overwrote the tool's output
    "\0337\033[r\0338"
    "\033[?25h"  # cursor visible
    "\033[?7h"  # line wrap
    "\033[?1000l\033[?1002l\033[?1003l\033[?1006l\033[?1015l"  # mouse tracking
    "\033[?2004l"  # bracketed paste
    "\033[?1l\033>"  # normal cursor keys / keypad
    "\033(B"
)  # ASCII character set


def save_terminal() -> TermState:
    """Snapshot of the terminal settings, restored by restore_terminal()."""
    saved = None
    if sys.platform != "win32" and sys.stdin.isatty():
        try:
            import termios

            saved = termios.tcgetattr(sys.stdin.fileno())
        except Exception:
            saved = None
    return saved, console_input_mode()


def restore_terminal(state: TermState) -> None:
    """Undo whatever a tool changed: echo / raw mode, console modes, ANSI state."""
    saved, saved_nt = state
    if saved is not None and sys.platform != "win32":
        try:
            import termios

            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, saved)
        except Exception:
            log.debug("could not restore terminal settings", exc_info=True)
    if saved_nt is not None:
        console_input_mode(saved_nt)
    enable_vt()  # a tool may have switched ANSI colours off
    sys.stdout.write(TERM_SANE)
    sys.stdout.flush()


def on_normal_terminal(fn: Callable[..., T], *a: Any, **k: Any) -> T:
    """Run fn on the real terminal on a completely clean page.

    Before: leave the UI screen and wipe the terminal (incl. scrollback), so no
    old commands or text are visible. After: wipe again, so tool output never
    lingers behind the menu or after MIXONTOOL exits.
    """
    state = save_terminal()
    leave_alt_screen()
    show_cursor()
    wipe_terminal()
    try:
        return fn(*a, **k)
    finally:
        restore_terminal(state)
        wipe_terminal()
        sys.stdout.flush()
        enter_alt_screen()
        hide_cursor()
