#!/usr/bin/env python3
"""MIXONTOOL - terminal security multitool. Created by mixon.

https://github.com/mixonek/mixontool
Written in Python.
"""

import contextlib
import json
import logging
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import sysconfig
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from logging.handlers import RotatingFileHandler
from pathlib import Path


log = logging.getLogger("mixontool")


def _enable_vt() -> None:
    """Windows: (re)enable ANSI escape processing on the console."""
    if os.name != "nt":
        return
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.GetStdHandle(-11)                 # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if k32.GetConsoleMode(h, ctypes.byref(mode)):
            k32.SetConsoleMode(h, mode.value | 0x0004 | 0x0001)  # VT processing + processed output
            return
    except Exception:
        log.debug("SetConsoleMode(VT) failed, falling back to os.system('')", exc_info=True)
    os.system("")


def _console_input_mode(value=None):
    """Windows: read (value=None) or restore the console input mode."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.GetStdHandle(-10)                 # STD_INPUT_HANDLE
        if value is None:
            mode = ctypes.c_uint32()
            return mode.value if k32.GetConsoleMode(h, ctypes.byref(mode)) else None
        k32.SetConsoleMode(h, value)
    except Exception:
        log.debug("console input mode not available", exc_info=True)
    return None


if os.name == "nt":
    _enable_vt()
    for _stream in (sys.stdout, sys.stdin):
        # a replaced stream (IDE, pipe wrapper) may not support reconfigure()
        with contextlib.suppress(AttributeError):
            _stream.reconfigure(encoding="utf-8", errors="replace")

REPO_URL = "https://github.com/mixonek/mixontool"
HERE = Path(__file__).resolve().parent
# All files MIXONTOOL generates (logs, tool output files)
# go into this folder so the repo root stays clean.
FILES_DIR = HERE / "mixontoolfiles"
# read-only install: run anyway, just without the log / remembered paths
with contextlib.suppress(OSError):
    FILES_DIR.mkdir(exist_ok=True)
LOG_FILE = FILES_DIR / "mixontool_diag.log"
LOG_MAX_BYTES = 512 * 1024
PATHS_FILE = FILES_DIR / "tool_paths.json"
_IS_NT = os.name == "nt"

# ---------------------------------------------------------------------------
#  COLORS
# ---------------------------------------------------------------------------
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
    return len(ANSI_RE.sub("", s))


def term_size() -> tuple[int, int]:
    s = shutil.get_terminal_size((120, 34))
    return s.columns, s.lines


CLEAN_PAGE = "\033[H\033[2J\033[3J"   # cursor home + clear screen + clear scrollback


def wipe_terminal() -> None:
    """Clear the screen AND the scrollback, so nothing old can be scrolled back to.

    Used everywhere MIXONTOOL changes page: before a tool starts, when going
    back to the main menu and between its own screens.
    """
    sys.stdout.write("\033[0m" + CLEAN_PAGE)
    sys.stdout.flush()
    if _IS_NT:
        os.system("cls")                   # legacy consoles ignore ESC[3J
        sys.stdout.write(CLEAN_PAGE)
        sys.stdout.flush()


def hide_cursor() -> None:
    sys.stdout.write("\033[?25l"); sys.stdout.flush()


def show_cursor() -> None:
    sys.stdout.write("\033[?25h"); sys.stdout.flush()


def enter_alt_screen() -> None:
    # separate screen buffer with no scrollback (like vim/htop/less)
    sys.stdout.write("\033[?1049h\033[2J\033[H"); sys.stdout.flush()


def leave_alt_screen() -> None:
    # restore the terminal exactly as it was before launch
    sys.stdout.write("\033[?1049l"); sys.stdout.flush()


def _win_is_fullscreen() -> bool:
    """Windows: does the foreground window cover its whole monitor?"""
    import ctypes
    from ctypes import wintypes

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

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
    if os.name == "nt":
        try:
            import ctypes
            u32 = ctypes.windll.user32
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                u32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
            # F11 is a toggle: pressing it in a window that is already fullscreen
            # (e.g. second launch in the same window) would leave fullscreen
            if not _win_is_fullscreen():
                VK_F11 = 0x7A
                u32.keybd_event(VK_F11, 0, 0, 0)
                u32.keybd_event(VK_F11, 0, 2, 0)  # KEYEVENTF_KEYUP
        except Exception:
            log.debug("fullscreen request failed", exc_info=True)
    else:
        done = False
        if shutil.which("wmctrl"):
            done = _quiet_run(["wmctrl", "-r", ":ACTIVE:", "-b", "add,fullscreen"])
        if not done and shutil.which("xdotool"):
            # windowstate --add is idempotent; F11 is only a toggle fallback
            done = (_quiet_run(["xdotool", "getactivewindow", "windowstate", "--add", "FULLSCREEN"])
                    or _quiet_run(["xdotool", "getactivewindow", "key", "F11"]))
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


def _quiet_run(argv: list[str], timeout: float = 2.0) -> bool:
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=timeout, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def setup_logging() -> None:
    """Log to mixontoolfiles/mixontool_diag.log (rotated at 512 KB, one backup).

    Level INFO by default; set MIXONTOOL_DEBUG=1 to also log DEBUG details.
    """
    if log.handlers:
        return
    log.setLevel(logging.DEBUG if os.environ.get("MIXONTOOL_DEBUG") else logging.INFO)
    log.propagate = False
    try:
        handler: logging.Handler = RotatingFileHandler(
            LOG_FILE, maxBytes=LOG_MAX_BYTES, backupCount=1, encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()      # no writable files folder: no log, no crash
    handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)-7s %(message)s",
                                           "%Y-%m-%d %H:%M:%S"))
    log.addHandler(handler)


@lru_cache(maxsize=1)
def detect_pkg_manager() -> str:
    for mgr in ("apt", "dnf", "yum", "pacman", "apk", "brew", "choco"):
        if shutil.which(mgr):
            return mgr
    return "unknown"


# ---------------------------------------------------------------------------
#  FRAME HELPERS  (borders, lines and the $ prompt are plain white)
# ---------------------------------------------------------------------------
FRAME = WHITE


def frame_text(chars: str) -> str:
    return FRAME + chars + RESET


# ---------------------------------------------------------------------------
#  ASCII ART
#  MENU_ART    -> shown on the main menu (original big banner, white)
# ---------------------------------------------------------------------------
MENU_ART = [
    '                       .                                                s                                  .. ',
    '                      @88>                                             :8                            x .d88"  ',
    '   ..    .     :      %8P      uL   ..          u.      u.    u.      .88           u.          u.    5888R   ',
    " .888: x888  x888.     .     .@88b  @88R  ...ue888b   x@88k u@88c.   :888ooo  ...ue888b   ...ue888b   '888R   ",
    '~`8888~\'888X`?888f`  .@88u  \'"Y888k/"*P   888R Y888r ^"8888""8888" -*8888888  888R Y888r  888R Y888r   888R   ',
    "  X888  888X '888>  ''888E`    Y888L      888R I888>   8888  888R    8888     888R I888>  888R I888>   888R   ",
    "  X888  888X '888>    888E      8888      888R I888>   8888  888R    8888     888R I888>  888R I888>   888R   ",
    "  X888  888X '888>    888E      `888N     888R I888>   8888  888R    8888     888R I888>  888R I888>   888R   ",
    '  X888  888X \'888>    888E   .u./"888&   u8888cJ888    8888  888R   .8888Lu= u8888cJ888  u8888cJ888    888R   ',
    ' "*88%""*88" \'888!`   888&  d888" Y888*"  "*888*P"    "*88*" 8888"  ^%888*    "*888*P"    "*888*P"    .888B . ',
    '   `~    "    `"`     R888" ` "Y   Y"       \'Y"         ""   \'Y"      \'Y"       \'Y"         \'Y"       ^*888%  ',
    '                       ""                                                                               "%    ',
]

SUBTITLE = REPO_URL


# ---------------------------------------------------------------------------
#  BOOT ANIMATION  (fsociety mask intro -> red mixon tools)
# ---------------------------------------------------------------------------
MASK_ART = r"""
XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
XX                                                                          XX
XX   MMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMM   XX
XX   MMMMMMMMMMMMMMMMMMMMMssssssssssssssssssssssssssMMMMMMMMMMMMMMMMMMMMM   XX
XX   MMMMMMMMMMMMMMMMss'''                          '''ssMMMMMMMMMMMMMMMM   XX
XX   MMMMMMMMMMMMyy''                                    ''yyMMMMMMMMMMMM   XX
XX   MMMMMMMMyy''                                            ''yyMMMMMMMM   XX
XX   MMMMMy''                                                    ''yMMMMM   XX
XX   MMMy'                                                          'yMMM   XX
XX   Mh'                                                              'hM   XX
XX   -                                                                  -   XX
XX                                                                          XX
XX   ::                                                                ::   XX
XX   MMhh.        ..hhhhhh..                      ..hhhhhh..        .hhMM   XX
XX   MMMMMh   ..hhMMMMMMMMMMhh.                .hhMMMMMMMMMMhh..   hMMMMM   XX
XX   ---MMM .hMMMMdd:::dMMMMMMMhh..        ..hhMMMMMMMd:::ddMMMMh. MMM---   XX
XX   MMMMMM MMmm''      'mmMMMMMMMMyy.  .yyMMMMMMMMmm'      ''mmMM MMMMMM   XX
XX   ---mMM ''             'mmMMMMMMMM  MMMMMMMMmm'             '' MMm---   XX
XX   yyyym'    .              'mMMMMm'  'mMMMMm'              .    'myyyy   XX
XX   mm''    .y'     ..yyyyy..  ''''      ''''  ..yyyyy..     'y.    ''mm   XX
XX           MN    .sMMMMMMMMMss.   .    .   .ssMMMMMMMMMs.    NM           XX
XX           N`    MMMMMMMMMMMMMN   M    M   NMMMMMMMMMMMMM    `N           XX
XX            +  .sMNNNNNMMMMMN+   `N    N`   +NMMMMMNNNNNMs.  +            XX
XX              o+++     ++++Mo    M      M    oM++++     +++o              XX
XX                                oo      oo                                XX
XX           oM                 oo          oo                 Mo           XX
XX         oMMo                M              M                oMMo         XX
XX       +MMMM                 s              s                 MMMM+       XX
XX      +MMMMM+            +++NNNN+        +NNNN+++            +MMMMM+      XX
XX     +MMMMMMM+       ++NNMMMMMMMMN+    +NMMMMMMMMNN++       +MMMMMMM+     XX
XX     MMMMMMMMMNN+++NNMMMMMMMMMMMMMMNNNNMMMMMMMMMMMMMMNN+++NNMMMMMMMMM     XX
XX     yMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMy     XX
XX   m  yMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMy  m   XX
XX   MMm yMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMy mMM   XX
XX   MMMm .yyMMMMMMMMMMMMMMMM     MMMMMMMMMM     MMMMMMMMMMMMMMMMyy. mMMM   XX
XX   MMMMd   ''''hhhhh       odddo          obbbo        hhhh''''   dMMMM   XX
XX   MMMMMd             'hMMMMMMMMMMddddddMMMMMMMMMMh'             dMMMMM   XX
XX   MMMMMMd              'hMMMMMMMMMMMMMMMMMMMMMMh'              dMMMMMM   XX
XX   MMMMMMM-               ''ddMMMMMMMMMMMMMMdd''               -MMMMMMM   XX
XX   MMMMMMMM                   '::dddddddd::'                   MMMMMMMM   XX
XX   MMMMMMMM-                                                  -MMMMMMMM   XX
XX   MMMMMMMMM                                                  MMMMMMMMM   XX
XX   MMMMMMMMMy                                                yMMMMMMMMM   XX
XX   MMMMMMMMMMy.                                            .yMMMMMMMMMM   XX
XX   MMMMMMMMMMMMy.                                        .yMMMMMMMMMMMM   XX
XX   MMMMMMMMMMMMMMy.                                    .yMMMMMMMMMMMMMM   XX
XX   MMMMMMMMMMMMMMMMs.                                .sMMMMMMMMMMMMMMMM   XX
XX   MMMMMMMMMMMMMMMMMMss.           ....           .ssMMMMMMMMMMMMMMMMMM   XX
XX   MMMMMMMMMMMMMMMMMMMMNo         oNNNNo         oNMMMMMMMMMMMMMMMMMMMM   XX
XX                                                                          XX
XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
""".strip("\n").splitlines()

FSOCIETY_ART = r"""
    .o88o.                               o8o                .
    888 `"                               `"'              .o8
   o888oo   .oooo.o  .ooooo.   .ooooo.  oooo   .ooooo.  .o888oo oooo    ooo
    888    d88(  "8 d88' `88b d88' `"Y8 `888  d88' `88b   888    `88.  .8'
    888    `"Y88b.  888   888 888        888  888ooo888   888     `88..8'
    888    o.  )88b 888   888 888   .o8  888  888    .o   888 .    `888'
   o888o   8""888P' `Y8bod8P' `Y8bod8P' o888o `Y8bod8P'   "888"      d8'
                                                                .o...P'
""".strip("\n").splitlines()

MIXON_ART = [
    '              _                     __              __    ',
    '   ____ ___  (_)  ______  ____     / /_____  ____  / /____',
    '  / __ `__ \\/ / |/_/ __ \\/ __ \\   / __/ __ \\/ __ \\/ / ___/',
    ' / / / / / / />  </ /_/ / / / /  / /_/ /_/ / /_/ / (__  ) ',
    '/_/ /_/ /_/_/_/|_|\\____/_/ /_/   \\__/\\____/\\____/_/____/  ',
]

INTRO_BG = "\033[48;2;0;0;0m"

# colours as (r, g, b, bold)
FRAME_RED = (150, 0, 0, False)        # X border
MASK_WHITE = (235, 235, 235, False)   # the mask
TEXT_WHITE = (255, 255, 255, True)    # "fsociety"
TITLE_RED = (230, 0, 0, True)         # "mixon tools"

INTRO_FPS = 144          # frames per second (only changed characters are redrawn)
INTRO_FADE = 0.18        # seconds each character takes to fade in
INTRO_FADE_STEPS = 8


def _intro_esc(color, level):
    r, g, b, bold = color
    k = 0.15 + 0.85 * level
    return f"\033[{'1;' if bold else ''}38;2;{int(r * k)};{int(g * k)};{int(b * k)}m"


def _intro_trim(lines):
    """Drop the common left indent and trailing spaces so centring is exact."""
    body = [ln for ln in lines if ln.strip()]
    lead = min((len(ln) - len(ln.lstrip(" ")) for ln in body), default=0)
    return [ln[lead:].rstrip() for ln in lines]


def _intro_layout(blocks, cols, rows):
    """[(y, x, char, color, appear_time_fraction)] with every block centred."""
    blocks = [(_intro_trim(b), c) for b, c in blocks]
    height = sum(len(b) for b, _ in blocks)
    top = max(1, (rows - height) // 2 + 1)
    cells = []
    row = 0
    for block, color_of in blocks:
        width = max((len(ln) for ln in block), default=0)
        left = max(1, (cols - width) // 2 + 1)
        for line in block:
            for col, ch in enumerate(line):
                if ch != " ":
                    # top-to-bottom wave, sweeping left to right inside each row
                    f = (row + 0.9 * col / max(1, width)) / max(1, height)
                    cells.append((top + row, left + col, ch, color_of(line, col, ch), f))
            row += 1
    cells.sort(key=lambda c: c[4])
    return cells


def _intro_play(blocks, duration, hold):
    cols, rows = shutil.get_terminal_size((120, 40))
    spread = max(0.05, duration - INTRO_FADE)
    cells = [(y, x, ch, color, f * spread) for y, x, ch, color, f in _intro_layout(blocks, cols, rows)]

    sys.stdout.write(INTRO_BG + "\033[2J")
    sys.stdout.flush()
    shown = {}             # cell index -> fade step already drawn
    nxt = 0                # first cell not yet started
    frame = 1.0 / INTRO_FPS
    start = time.monotonic()
    while True:
        now = time.monotonic() - start
        while nxt < len(cells) and cells[nxt][4] <= now:
            shown[nxt] = -1
            nxt += 1
        out = []
        done = []
        for i, last in shown.items():
            y, x, ch, color, t = cells[i]
            step = min(INTRO_FADE_STEPS, int((now - t) / INTRO_FADE * INTRO_FADE_STEPS) + 1)
            if step != last:
                if 1 <= y <= rows and 1 <= x <= cols:
                    out.append(f"\033[{y};{x}H{_intro_esc(color, step / INTRO_FADE_STEPS)}{ch}")
                shown[i] = step
            if step >= INTRO_FADE_STEPS:
                done.append(i)
        for i in done:
            del shown[i]
        if out:
            sys.stdout.write("".join(out))
            sys.stdout.flush()
        if nxt >= len(cells) and not shown:
            break
        time.sleep(max(0.0, frame - (time.monotonic() - start - now)))
    sys.stdout.write(RESET)
    sys.stdout.flush()
    time.sleep(hold)


def _intro_squeeze(lines, max_h, max_w):
    """Shrink art to fit the terminal by evenly dropping rows / columns."""
    h = len(lines)
    w = max(len(ln) for ln in lines)
    if h > max_h:
        lines = [lines[int(i * h / max_h)] for i in range(max_h)]
    if w > max_w:
        keep = [int(i * w / max_w) for i in range(max_w)]
        lines = ["".join(ln[k] if k < len(ln) else " " for k in keep) for ln in lines]
    return lines


def _intro_mask_color(line, col, ch):
    return FRAME_RED if ch == "X" and (col < 2 or col >= len(line) - 2 or set(line) == {"X"}) else MASK_WHITE


def play_intro():
    """Mask + fsociety logo drawing itself (1.9 s), then the red mixon tools title."""
    cols, rows = shutil.get_terminal_size((120, 40))
    # the whole mask is always shown; on a small window it is squeezed to fit
    mask = _intro_squeeze(MASK_ART, max(8, rows - len(FSOCIETY_ART) - 1), cols - 1)
    logo = _intro_squeeze(FSOCIETY_ART, len(FSOCIETY_ART), cols - 1)
    blocks = [(mask, _intro_mask_color), ([""], lambda *_: MASK_WHITE),
              (logo, lambda *_: TEXT_WHITE)]
    _intro_play(blocks, duration=1.9, hold=0.5)
    title = _intro_squeeze(MIXON_ART, rows, cols - 1)
    _intro_play([(title, lambda *_: TITLE_RED)], duration=1.0, hold=1.5)
    sys.stdout.write(RESET + "\033[2J\033[H")
    sys.stdout.flush()


def _play_intro() -> None:
    hide_cursor()
    try:
        play_intro()
    except KeyboardInterrupt:
        raise
    except Exception as exc:               # never let the intro block the start
        log.error("intro failed: %r", exc)
        sys.stdout.write(RESET + "\033[2J\033[H")
        sys.stdout.flush()


def boot_animation() -> None:
    enable_fullscreen()
    # tool discovery (PATH + remembered paths + disk scan for the rest) runs
    # in the background while the intro plays, so the menu dots are right
    # from the first frame without adding any startup delay
    scanner = threading.Thread(target=_background_discovery, args=(5.0,), daemon=True)
    scanner.start()
    wipe_terminal()
    _play_intro()
    scanner.join(timeout=1.5)
    if not INSTALLED_CACHE:
        refresh_installed()
    show_cursor()
    log.info("session start | OS=%s | pkg_mgr=%s", os.name, detect_pkg_manager())


# ---------------------------------------------------------------------------
#  TOOL DISCOVERY
# ---------------------------------------------------------------------------
_EXE = ".exe" if _IS_NT else ""
# git clones keep the upstream entry script (sqlmap.py, enum4linux.pl, ...)
_SCRIPT_EXTS = () if _IS_NT else (".py", ".pl", ".sh")
_SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".cache", ".npm",
              ".rustup", ".gradle", ".m2", ".mozilla", ".thunderbird", ".vscode",
              ".vscode-server", ".Trash", "Trash", "site-packages", "dist-packages"}
_SCAN_DEPTH = 6


def _fname_key(name: str) -> str:
    return name.lower() if _IS_NT else name


def _name_variants(name: str) -> set[str]:
    if _IS_NT:
        # every file passes os.access(X_OK) on Windows, so only real executables count
        return {_fname_key(name + _EXE)}
    return {name} | {name + ext for ext in _SCRIPT_EXTS}


def _is_exec_file(path) -> bool:
    try:
        return os.path.isfile(path) and os.access(path, os.X_OK)
    except (OSError, ValueError):
        return False


def _common_bin_dirs() -> list[Path]:
    dirs: list[Path] = []
    if _IS_NT:
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        for base in (pf, pf86):
            for sub in ("", "Nmap", "Wireshark", "Metasploit", "Burp Suite",
                        r"Git\usr\bin", r"Git\bin"):
                dirs.append(Path(base) / sub)
        la = os.environ.get("LOCALAPPDATA", "")
        if la:
            dirs.append(Path(la) / "Programs")
        dirs.append(Path.home() / "scoop" / "shims")
        dirs.append(Path(r"C:\ProgramData\chocolatey\bin"))
        dirs.append(Path(os.environ.get("SystemDrive", "C:") + "\\") / "metasploit-framework" / "bin")
    else:
        dirs += [Path(p) for p in (
            "/usr/bin", "/usr/local/bin", "/bin", "/sbin", "/usr/sbin",
            "/usr/local/sbin", "/snap/bin", "/opt/metasploit-framework/bin")]
        for home in _home_dirs():
            dirs.append(home / ".local" / "bin")
            dirs.append(home / "go" / "bin")
            dirs.append(home / ".cargo" / "bin")
    # where pip / pipx put console scripts (sherlock, sqlmap, theHarvester, netexec)
    for scheme in (None, f"{os.name}_user"):
        try:
            p = sysconfig.get_path("scripts", scheme) if scheme else sysconfig.get_path("scripts")
        except (KeyError, ValueError):
            p = None
        if p and Path(p) not in dirs:
            dirs.append(Path(p))
    return dirs


def _home_dirs() -> list[Path]:
    homes = [Path.home()]
    # started with sudo: also look in the invoking user's home
    sudo_user = os.environ.get("SUDO_USER")
    if sudo_user and not _IS_NT:
        h = Path(os.path.expanduser(f"~{sudo_user}"))
        if h.is_absolute() and h not in homes:
            homes.append(h)
    return homes


def _scan_roots() -> list[Path]:
    if _IS_NT:
        raw = _home_dirs() + [Path(os.environ[v]) for v in
                              ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)") if os.environ.get(v)]
    else:
        # home first: tools cloned from GitHub live there; /usr is huge and mostly
        # already covered by PATH, so it goes last in the time budget
        raw = _home_dirs() + [Path("/opt"), Path("/usr/local"), Path("/snap"), Path("/usr")]
    roots: list[Path] = []
    for r in raw:
        try:
            r = r.resolve()
        except (OSError, RuntimeError):
            continue
        if not r.is_dir():
            continue
        if any(r == x or x in r.parents for x in roots):
            continue
        roots.append(r)
    return roots


def deep_scan(names: list[str], budget: float = 6.0) -> dict[str, str]:
    """One breadth-first walk that locates many binaries at once (time-bounded).

    Returns {binary name: path}.
    """
    wanted: dict[str, str] = {}
    for n in names:
        for v in _name_variants(n):
            wanted.setdefault(v, n)
    found: dict[str, str] = {}
    logical = set(wanted.values())
    if not logical:
        return found
    roots = _scan_roots()
    root_set = {str(r) for r in roots}
    deadline = time.monotonic() + budget
    for root in roots:
        queue = deque([(str(root), 0)])
        while queue:
            if time.monotonic() > deadline or len(found) >= len(logical):
                return found
            d, depth = queue.popleft()
            try:
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                if depth < _SCAN_DEPTH and e.name not in _SKIP_DIRS \
                                        and e.path not in root_set:
                                    queue.append((e.path, depth + 1))
                                continue
                            name = wanted.get(_fname_key(e.name))
                            if name and name not in found and e.is_file() and os.access(e.path, os.X_OK):
                                found[name] = e.path
                        except OSError:
                            continue
            except OSError:
                continue
    return found


# Paths found outside PATH (disk scan) are remembered in mixontoolfiles/,
# so such tools show as installed in the menu on every launch.
_KNOWN_LOCK = threading.RLock()
_KNOWN: dict[str, str] | None = None


def _valid_known(name: str, path: str) -> bool:
    return (isinstance(path, str) and os.path.isabs(path)
            and _fname_key(os.path.basename(path)) in _name_variants(name)
            and _is_exec_file(path))


def _known_paths() -> dict[str, str]:
    global _KNOWN
    with _KNOWN_LOCK:
        if _KNOWN is None:
            data = {}
            try:
                raw = json.loads(PATHS_FILE.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    data = {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, str)}
            except FileNotFoundError:
                pass                       # first run: nothing remembered yet
            except (OSError, ValueError):
                log.warning("%s is unreadable, starting with no remembered paths", PATHS_FILE.name,
                            exc_info=True)
            _KNOWN = data
        return _KNOWN


def _save_known() -> None:
    with _KNOWN_LOCK:
        data = dict(_known_paths())
        tmp = PATHS_FILE.with_name(PATHS_FILE.name + ".tmp")
        try:
            tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
            os.replace(tmp, PATHS_FILE)
        except OSError:
            log.warning("could not save %s", PATHS_FILE.name, exc_info=True)
            with contextlib.suppress(OSError):
                tmp.unlink()


def remember_paths(hits: dict[str, str]) -> None:
    with _KNOWN_LOCK:
        known = _known_paths()
        changed = False
        for name, path in hits.items():
            if known.get(name) != path and _valid_known(name, path):
                known[name] = path
                changed = True
        if changed:
            _save_known()


def _forget_path(name: str) -> None:
    with _KNOWN_LOCK:
        if _known_paths().pop(name, None) is not None:
            _save_known()


def find_binary(candidates: list[str], deep: bool = False) -> str | None:
    # 1) PATH
    for name in candidates:
        found = shutil.which(name)
        if found:
            return found
    # 2) common install locations
    exts = (".exe", ".bat", ".cmd") if _IS_NT else ("",)
    for d in _common_bin_dirs():
        for name in candidates:
            for ext in exts:
                cand = d / f"{name}{ext}"
                if _is_exec_file(cand):
                    return str(cand)
    # 3) paths found by an earlier disk scan
    known = _known_paths()
    for name in candidates:
        p = known.get(name)
        if p:
            if _valid_known(name, p):
                return p
            _forget_path(name)
    # 4) full-machine scan (only when explicitly requested)
    if deep:
        hits = deep_scan(candidates, budget=3.0)
        if hits:
            remember_paths(hits)
            for name in candidates:
                if name in hits:
                    return hits[name]
    return None


def _background_discovery(budget: float) -> None:
    try:
        refresh_installed()
        missing = [b for c, item in TOOLS_27.items() if c not in INSTALLED_CACHE for b in item["bins"]]
        if missing:
            hits = deep_scan(missing, budget)
            if hits:
                remember_paths(hits)
                refresh_installed()
    except Exception as exc:  # never let discovery break the UI
        log.error("background discovery failed: %r", exc, exc_info=True)


def _python_installer_cmd(pipx_pkg, pip_pkg) -> str:
    pkg = pipx_pkg or pip_pkg
    if not pkg:
        return ""
    if pipx_pkg:
        return (
            f"(pipx install --force {pipx_pkg} "
            f"|| pip install --upgrade --break-system-packages {pkg} "
            f"|| pip install --upgrade {pkg})"
        )
    return f"(pip install --upgrade --break-system-packages {pkg} || pip install --upgrade {pkg})"


def install_hint(item: dict) -> str:
    mgr = detect_pkg_manager()
    pkg_map = item.get("pkg", {})
    if mgr in pkg_map:
        return pkg_map[mgr]
    py_cmd = _python_installer_cmd(item.get("pipx"), item.get("pip"))
    if py_cmd:
        return py_cmd
    return pkg_map.get("default", f"Install latest '{item['bins'][0]}' via system package manager")


# ---------------------------------------------------------------------------
#  TOOL REGISTRY  -  OSINT/Recon | Web/Password | Exploit/System
# ---------------------------------------------------------------------------
TOOLS_27 = {
    # OSINT & RECON (01-09)
    "01": {"name": "theharvester", "label": "theHarvester", "bins": ["theHarvester", "theharvester"],
           "ver_args": ["--version"], "desc": "Passive OSINT: emails, subdomains, hosts.",
           "example": "-d example.com -b crtsh", "pipx": "theHarvester", "pip": "theHarvester",
           "pkg": {"apt": "sudo apt install -y theharvester",
                   "pacman": "sudo pacman -S --needed --noconfirm theharvester"}},
    "02": {"name": "amass", "label": "Amass", "bins": ["amass"], "ver_args": ["version"],
           "desc": "Attack surface mapping, subdomain enum.", "example": "enum -passive -d example.com",
           "pkg": {"apt": "sudo apt install -y amass",
                   "pacman": "sudo pacman -S --needed --noconfirm amass",
                   "default": "Install latest amass via package manager or official release"}},
    "03": {"name": "recon-ng", "label": "Recon-ng", "bins": ["recon-ng"], "ver_args": ["--version"],
           "desc": "Modular reconnaissance framework.", "example": "",
           "pkg": {"apt": "sudo apt install -y recon-ng",
                   "pacman": "sudo pacman -S --needed --noconfirm recon-ng",
                   "default": "Install latest recon-ng via OS package manager"}},
    "04": {"name": "sherlock", "label": "Sherlock OSINT", "bins": ["sherlock"], "ver_args": ["--version"],
           "desc": "Find social accounts by username.", "example": "--version",
           "pipx": "sherlock-project", "pip": "sherlock-project",
           "pkg": {"apt": "sudo apt install -y sherlock",
                   "pacman": "sudo pacman -S --needed --noconfirm sherlock"}},
    "05": {"name": "nmap", "label": "Nmap", "bins": ["nmap"], "ver_args": ["--version"],
           "desc": "Network discovery and service scan.", "example": "-sV -T4 scanme.nmap.org",
           "pkg": {"apt": "sudo apt install -y nmap",
                   "dnf": "sudo dnf install -y nmap", "pacman": "sudo pacman -S --needed --noconfirm nmap",
                   "default": "Install latest nmap via OS package manager"}},
    "06": {"name": "masscan", "label": "Masscan", "bins": ["masscan"], "ver_args": ["--version"], "root": True,
           "desc": "Fast TCP port and IP range scanner.", "example": "--version",
           "pkg": {"apt": "sudo apt install -y masscan",
                   "dnf": "sudo dnf install -y masscan", "pacman": "sudo pacman -S --needed --noconfirm masscan",
                   "default": "Install latest masscan via OS package manager"}},
    "07": {"name": "enum4linux", "label": "Enum4linux", "bins": ["enum4linux", "enum4linux-ng"],
           "ver_args": ["-h"], "desc": "SMB / Samba enumeration.", "example": "-h",
           "pkg": {"apt": "sudo apt install -y enum4linux",
                   "pacman": "sudo pacman -S --needed --noconfirm enum4linux",
                   "default": "Install latest enum4linux via OS package manager"}},
    "08": {"name": "wireshark", "label": "Wireshark / Tshark", "bins": ["tshark", "wireshark"],
           "ver_args": ["--version"], "desc": "Packet capture / protocol analyzer.", "example": "-D",
           "pkg": {"apt": "sudo apt install -y tshark wireshark",
                   "dnf": "sudo dnf install -y wireshark-cli wireshark",
                   "pacman": "sudo pacman -S --needed --noconfirm wireshark-cli wireshark-qt",
                   "default": "Install latest wireshark/tshark via OS package manager"}},
    "09": {"name": "tcpdump", "label": "tcpdump", "bins": ["tcpdump"], "ver_args": ["--version"],
           "desc": "CLI packet sniffer / traffic filter.", "example": "-D",
           "pkg": {"apt": "sudo apt install -y tcpdump",
                   "dnf": "sudo dnf install -y tcpdump", "pacman": "sudo pacman -S --needed --noconfirm tcpdump",
                   "default": "Install latest tcpdump via OS package manager"}},
    # WEB & PASSWORD (10-18)
    "10": {"name": "sqlmap", "label": "SQLmap", "bins": ["sqlmap"], "ver_args": ["--version"],
           "desc": "SQL injection detection and testing.", "example": "--version",
           "pipx": "sqlmap", "pip": "sqlmap",
           "pkg": {"apt": "sudo apt install -y sqlmap",
                   "dnf": "sudo dnf install -y sqlmap", "pacman": "sudo pacman -S --needed --noconfirm sqlmap"}},
    "11": {"name": "nikto", "label": "Nikto", "bins": ["nikto"], "ver_args": ["-Version"],
           "desc": "Web server configuration scanner.", "example": "-h http://example.com",
           "pkg": {"apt": "sudo apt install -y nikto",
                   "pacman": "sudo pacman -S --needed --noconfirm nikto",
                   "default": "Install latest nikto via OS package manager"}},
    "12": {"name": "gobuster", "label": "Gobuster", "bins": ["gobuster"], "ver_args": ["version"],
           "desc": "Directory / DNS brute-forcer.",
           "example": "dir -u http://example.com -w /usr/share/wordlists/dirb/common.txt",
           "pkg": {"apt": "sudo apt install -y gobuster",
                   "pacman": "sudo pacman -S --needed --noconfirm gobuster",
                   "default": "Install latest gobuster via OS package manager"}},
    "13": {"name": "burpsuite", "label": "Burp Suite", "bins": ["burpsuite"], "ver_args": None,
           "desc": "Web app security testing proxy.", "example": "",
           "pkg": {"apt": "sudo apt install -y burpsuite",
                   "pacman": "sudo pacman -S --needed --noconfirm burpsuite",
                   "default": "Install latest Burp Suite from official vendor package"}},
    "14": {"name": "hydra", "label": "THC Hydra", "bins": ["hydra"], "ver_args": ["-h"],
           "desc": "Network login testing (SSH/FTP/HTTP).", "example": "-h",
           "pkg": {"apt": "sudo apt install -y hydra",
                   "dnf": "sudo dnf install -y hydra", "pacman": "sudo pacman -S --needed --noconfirm hydra",
                   "default": "Install latest hydra via OS package manager"}},
    "15": {"name": "johntheripper", "label": "John the Ripper", "bins": ["john"],
           "ver_args": ["--list=build-info"], "desc": "Password auditing / hash cracker.",
           "example": "--test",
           "pkg": {"apt": "sudo apt install -y john",
                   "dnf": "sudo dnf install -y john", "pacman": "sudo pacman -S --needed --noconfirm john",
                   "default": "Install latest john via OS package manager"}},
    "16": {"name": "hashcat", "label": "Hashcat", "bins": ["hashcat"], "ver_args": ["--version"],
           "desc": "Password hash recovery / auditing.", "example": "--benchmark",
           "pkg": {"apt": "sudo apt install -y hashcat",
                   "dnf": "sudo dnf install -y hashcat", "pacman": "sudo pacman -S --needed --noconfirm hashcat",
                   "default": "Install latest hashcat via OS package manager"}},
    "17": {"name": "aircrack-ng", "label": "Aircrack-ng", "bins": ["aircrack-ng"], "ver_args": ["--help"],
           "desc": "802.11 wireless auditing suite.", "example": "--help",
           "pkg": {"apt": "sudo apt install -y aircrack-ng",
                   "dnf": "sudo dnf install -y aircrack-ng", "pacman": "sudo pacman -S --needed --noconfirm aircrack-ng",
                   "default": "Install latest aircrack-ng via OS package manager"}},
    "18": {"name": "crackmapexec", "label": "NetExec / CME", "bins": ["nxc", "crackmapexec"],
           "ver_args": ["--version"], "desc": "SMB / LDAP / WinRM auditing.", "example": "--help",
           "pipx": "netexec", "pip": "netexec",
           "pkg": {"apt": "sudo apt install -y netexec",
                   "pacman": "sudo pacman -S --needed --noconfirm netexec"}},
    # EXPLOIT & SYSTEM (19-27)
    "19": {"name": "metasploit", "label": "Metasploit", "bins": ["msfconsole"], "ver_args": None,
           "desc": "Exploitation / auxiliary framework.", "example": "-q",
           "pkg": {"apt": "sudo apt install -y metasploit-framework",
                   "pacman": "sudo pacman -S --needed --noconfirm metasploit",
                   "default": "Install latest metasploit-framework via official packages"}},
    "20": {"name": "setoolkit", "label": "SE Toolkit", "bins": ["setoolkit"], "ver_args": None, "root": True,
           "desc": "Social engineering testing framework.", "example": "",
           "pkg": {"apt": "sudo apt install -y set",
                   "default": "Install latest setoolkit via distribution package"}},
    "21": {"name": "thefatrat", "label": "TheFatRat", "bins": ["fatrat", "thefatrat"], "ver_args": None, "root": True,
           "desc": "Payload generation (authorized lab).", "example": "",
           "pkg": {"default": "Install latest from trusted upstream repo in isolated lab"}},
    "22": {"name": "radare2", "label": "Radare2", "bins": ["r2", "radare2"], "ver_args": ["-v"],
           "desc": "Reverse engineering / binary analysis.", "example": "-v",
           "pkg": {"apt": "sudo apt install -y radare2",
                   "dnf": "sudo dnf install -y radare2", "pacman": "sudo pacman -S --needed --noconfirm radare2",
                   "default": "Install latest radare2 via OS package manager"}},
    "23": {"name": "binwalk", "label": "Binwalk", "bins": ["binwalk"], "ver_args": ["-h"],
           "desc": "Firmware analysis / extraction.", "example": "-h",
           "pkg": {"apt": "sudo apt install -y binwalk",
                   "dnf": "sudo dnf install -y binwalk", "pacman": "sudo pacman -S --needed --noconfirm binwalk",
                   "default": "Install latest binwalk via OS package manager"}},
    "24": {"name": "journalctl", "label": "journalctl", "bins": ["journalctl"], "ver_args": ["--version"],
           "desc": "Systemd journal log viewer.", "example": "-n 20 --no-pager",
           "pkg": {"apt": "sudo apt install -y systemd",
                   "dnf": "sudo dnf install -y systemd", "pacman": "sudo pacman -S --needed --noconfirm systemd",
                   "default": "Available on systemd-based Linux"}},
    "25": {"name": "systemctl", "label": "systemctl", "bins": ["systemctl"], "ver_args": ["--version"],
           "desc": "Systemd service / unit manager.", "example": "--failed",
           "pkg": {"apt": "sudo apt install -y systemd",
                   "dnf": "sudo dnf install -y systemd", "pacman": "sudo pacman -S --needed --noconfirm systemd",
                   "default": "Available on systemd-based Linux"}},
    "26": {"name": "ss", "label": "ss", "bins": ["ss"], "ver_args": ["-V"],
           "desc": "Socket statistics / listening ports.", "example": "-tulnp",
           "pkg": {"apt": "sudo apt install -y iproute2",
                   "dnf": "sudo dnf install -y iproute", "pacman": "sudo pacman -S --needed --noconfirm iproute2",
                   "default": "Install latest iproute2"}},
    "27": {"name": "ip", "label": "ip", "bins": ["ip"], "ver_args": ["-V"],
           "desc": "Interfaces, addresses, routing.", "example": "addr show",
           "pkg": {"apt": "sudo apt install -y iproute2",
                   "dnf": "sudo dnf install -y iproute", "pacman": "sudo pacman -S --needed --noconfirm iproute2",
                   "default": "Install latest iproute2"}},
}

COL_1_KEYS = ["01", "02", "03", "04", "05", "06", "07", "08", "09"]
COL_2_KEYS = ["10", "11", "12", "13", "14", "15", "16", "17", "18"]
COL_3_KEYS = ["19", "20", "21", "22", "23", "24", "25", "26", "27"]
CAT_TITLES = ["OSINT & Recon", "Web & Password", "Exploit & System"]


# Cache of installed tool codes so the menu never hits the disk
# on every frame (that was the cause of the ~2fps lag).
INSTALLED_CACHE: set[str] = set()


def refresh_installed() -> set[str]:
    global INSTALLED_CACHE
    INSTALLED_CACHE = {c for c, item in TOOLS_27.items() if find_binary(item["bins"])}
    return INSTALLED_CACHE


_OUT_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-Z\\-_]")
_VERSION_RE = re.compile(r"\d+\.\d+")
# output that means "the binary exists but is broken" (not a real version/help text)
_BROKEN_RE = re.compile(
    r"error while loading shared libraries|Traceback \(most recent call last\)|"
    r"ModuleNotFoundError|ImportError: |No module named|bad interpreter|"
    r"cannot execute binary|Exec format error|: command not found", re.I)


def _extract_version_line(output: str) -> str:
    lines = [ln.strip() for ln in _OUT_ANSI_RE.sub("", output).splitlines() if ln.strip()]
    for ln in lines[:12]:              # prefer a line that actually carries a version
        if _VERSION_RE.search(ln):
            return ln[:46]
    return lines[0][:46] if lines else "OK"


def _kill_tree(proc: subprocess.Popen) -> None:
    try:
        if _IS_NT:
            proc.kill()
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, ProcessLookupError):
        try:
            proc.kill()
        except OSError:
            log.debug("could not kill pid %s", proc.pid, exc_info=True)


def _capture(argv: list[str], timeout: float) -> tuple[int, str]:
    """Run argv detached from the terminal (no stdin, own process group) and
    return (exit code, stdout+stderr). Kills the whole group on timeout."""
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
    if _IS_NT:
        kw["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kw["start_new_session"] = True
    proc = subprocess.Popen(argv, **kw)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except BaseException:
        _kill_tree(proc)
        try:
            proc.communicate(timeout=1.0)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            log.debug("probe %s did not exit after kill", argv[0], exc_info=True)
        raise
    return proc.returncode, (out or b"").decode("utf-8", errors="replace")


def probe_tool(code: str, item: dict, deep: bool = False, path: str | None = None) -> dict:
    """Find a tool and check that it really runs.

    "working" is True (it answered its version/help call), False (missing or
    broken) or None (found but not verified: GUI/slow tools are not launched,
    or the check timed out).
    """
    path = path or find_binary(item["bins"], deep=deep)
    hint = install_hint(item)
    base = {"code": code, "name": item["name"], "label": item["label"], "hint": hint, "path": path}
    if not path:
        return {**base, "installed": False, "working": False, "version": "not installed"}
    ver_args = item.get("ver_args", ["--version"])
    if ver_args is None:                      # GUI / interactive / slow tool: don't launch it
        return {**base, "installed": True, "working": None, "version": "installed (not launched)"}
    try:
        rc, combined = _capture([path] + list(ver_args), timeout=4.0)
    except subprocess.TimeoutExpired:
        return {**base, "installed": True, "working": None, "version": "present (timeout on check)"}
    except (OSError, ValueError) as exc:
        return {**base, "installed": True, "working": False, "version": f"os_error: {exc}"}
    broken = rc in (126, 127) or rc < 0 or bool(_BROKEN_RE.search(combined))
    working = bool(combined.strip()) and not broken
    return {**base, "installed": True, "working": working,
            "version": _extract_version_line(combined) if working else f"err(exit={rc})"}


def probe_many(targets: dict[str, str | None], deep: bool = False) -> dict[str, dict]:
    """Probe several tools in parallel. targets = {code: known path or None}."""
    if not targets:
        return {}
    ex = ThreadPoolExecutor(max_workers=min(8, len(targets)))
    try:
        futs = {c: ex.submit(probe_tool, c, TOOLS_27[c], deep, p) for c, p in targets.items()}
        return {c: f.result() for c, f in futs.items()}
    except BaseException:
        ex.shutdown(wait=False, cancel_futures=True)
        raise
    finally:
        ex.shutdown(wait=True)


def get_installed_stats() -> tuple[int, list[tuple[str, dict, str]]]:
    refresh_installed()
    installed = 0
    missing: list[tuple[str, dict, str]] = []
    for code in sorted(TOOLS_27):
        item = TOOLS_27[code]
        if code in INSTALLED_CACHE:
            installed += 1
        else:
            missing.append((code, item, install_hint(item)))
    return installed, missing


# ---------------------------------------------------------------------------
#  NON-BLOCKING KEY READER  (menu and command lines)
# ---------------------------------------------------------------------------
class KeyReader:
    """Raw, lossless single-key reader (POSIX: os.read on the tty; Windows: msvcrt).

    POSIX reads go straight to the file descriptor (never through sys.stdin's
    internal buffer), and every byte read is queued, so fast typing or a key
    arriving together with Enter can never get stuck or lost.
    """

    def __init__(self):
        self.enabled = False
        self.fd = None
        self.old = None
        self.pending: deque[str] = deque()
        self.decoder = None

    def start(self) -> bool:
        if not sys.stdin.isatty():
            return False
        if os.name == "nt":
            self.enabled = True
            return True
        try:
            import codecs, termios, tty
            self.fd = sys.stdin.fileno()
            self.old = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)
            self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
            self.enabled = True
            return True
        except Exception:
            return False

    def stop(self) -> None:
        if self.enabled and os.name != "nt" and self.old is not None:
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
        if os.name == "nt":
            import msvcrt
            while msvcrt.kbhit():
                msvcrt.getwch()
        elif self.fd is not None:
            try:
                import termios
                termios.tcflush(self.fd, termios.TCIFLUSH)
            except Exception:
                log.debug("could not flush tty input", exc_info=True)

    def get(self, timeout: float):
        if self.pending:
            return self.pending.popleft()
        if os.name == "nt":
            import msvcrt
            end = time.monotonic() + timeout
            while True:
                if msvcrt.kbhit():
                    ch = msvcrt.getwch()
                    if ch in ("\x00", "\xe0"):     # arrows / F-keys / PgUp...: prefix + code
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
        if not data:                        # terminal closed: report it as Ctrl+D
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


# ---------------------------------------------------------------------------
#  MAIN MENU RENDER  (white ASCII + text, white borders)
# ---------------------------------------------------------------------------
COLW = 28
INNER = COLW * 3  # 84


def _pad_cell(segments: list[tuple[str, str]], width: int = COLW) -> str:
    vis = sum(len(t) for t, _ in segments)
    body = "".join(f"{c}{t}{RESET}" for t, c in segments)
    return body + " " * max(0, width - vis)


def _slot(code: str) -> list[tuple[str, str]]:
    tool = TOOLS_27[code]
    installed = code in INSTALLED_CACHE
    name_col = WHITE                       # names always white
    code_col = WHITE                       # [12] numbers + brackets white
    dot = ("•", GREEN) if installed else ("•", RED)
    return [(" ", WHITE), (f"[{int(code)}]".ljust(5), code_col), (f"{tool['name']:<15}", name_col), dot]


def build_menu(buffer: str, with_prompt: bool, msg: str = "") -> str:
    cols, _ = term_size()
    installed = len(INSTALLED_CACHE)  # cached -> no disk access per frame

    frame_w = INNER + 2
    art_w = max(len(l) for l in MENU_ART)
    block_w = max(art_w, frame_w)
    outer = max(0, (cols - block_w) // 2)
    bl = outer + (block_w - frame_w) // 2  # box left column (0-based)
    indent = " " * bl
    bar = frame_text("│")                   # white vertical box edge

    lines: list[str] = []

    # original big banner, white, centered over the whole block
    for row in MENU_ART:
        pad = max(0, (block_w - len(row)) // 2)
        room = max(0, cols - 1 - outer - pad)    # cut instead of wrapping into a mess
        lines.append(" " * (outer + pad) + WHITE + row[:room] + RESET)
    sub_pad = max(0, (block_w - len(SUBTITLE)) // 2)
    lines.append(" " * (outer + sub_pad) + WHITE + SUBTITLE + RESET)
    lines.append("")

    # top border
    lines.append(indent + frame_text("┌" + "─" * INNER + "┐"))

    # controls row
    ctrl = [("  ", WHITE),
            ("[I]", WHITE), (" Info   ", WHITE),
            ("[D]", WHITE), (" Diag   ", WHITE),
            ("[Q]", WHITE), (" Exit", WHITE)]
    right = f"Tools {installed}/27 "
    cvis = sum(len(t) for t, _ in ctrl) + len(right)
    body = "".join(f"{c}{t}{RESET}" for t, c in ctrl) + " " * max(0, INNER - cvis) + f"{BLUE_SOFT}{right}{RESET}"
    lines.append(indent + bar + body + bar)

    # spacer
    lines.append(indent + bar + " " * INNER + bar)

    # category titles row (white)
    titles = ""
    for t in CAT_TITLES:
        titles += f"{WHITE}{BOLD}  {t}{RESET}" + " " * max(0, COLW - len(t) - 2)
    lines.append(indent + bar + titles + bar)

    # underline row under the three columns
    und = ""
    for i in range(3):
        und += "  " + "─" * (COLW - 3) + " "
    und = frame_text(und[:INNER])
    lines.append(indent + bar + und + bar)

    # tool rows
    for r in range(9):
        row_body = _pad_cell(_slot(COL_1_KEYS[r])) + _pad_cell(_slot(COL_2_KEYS[r])) + _pad_cell(_slot(COL_3_KEYS[r]))
        lines.append(indent + bar + row_body + bar)

    # bottom border
    lines.append(indent + frame_text("└" + "─" * INNER + "┘"))

    if with_prompt:
        cursor = "▏"
        lines.append("")
        lines.append(indent + f"{frame_text('$')} {WHITE}{buffer}{RESET}{BLUE}{cursor}{RESET}")
        hint = f"{RED}{msg}{RESET}" if msg else f"{GRAY}type 1-27, I, D or Q and press Enter{RESET}"
        lines.append(indent + "  " + hint)

    # assemble with per-line clear-to-EOL; clear-below at end
    out = "\033[H" + "\n".join(ln + "\033[K" for ln in lines) + "\033[0J"
    return out


def _normalize_cmd(text: str) -> str | None:
    """'i' / 'D' / ' 5 ' / '05' -> canonical command, or None if invalid."""
    t = text.strip().lower()
    if t in ("i", "d", "q"):
        return t
    if t.isascii() and t.isdigit() and 1 <= int(t) <= len(TOOLS_27):
        return f"{int(t):02d}"
    return None


def main_menu() -> str:
    """Returns a validated command: 'i', 'd', 'q' or a tool code '01'..'27'.

    Nothing runs until Enter is pressed, so a stray key never triggers an action.
    """
    reader = KeyReader()
    if not reader.start():
        wipe_terminal()
        sys.stdout.write(build_menu("", with_prompt=False))
        sys.stdout.write("\n\n")
        sys.stdout.flush()
        while True:
            try:
                raw = input("  $ ")
            except EOFError:
                return "q"
            cmd = _normalize_cmd(raw)
            if cmd:
                return cmd
            print(f"  {RED}Unknown option - type 1-27, I, D or Q.{RESET}")

    reader.flush()
    buffer, msg = "", ""
    hide_cursor()
    drawn = None
    try:
        while True:
            # static white UI: redraw only on input, a resize or new tool status
            size = term_size()
            state = (buffer, msg, size, frozenset(INSTALLED_CACHE))
            if state != drawn:
                if drawn is None or drawn[2] != size:
                    wipe_terminal()
                sys.stdout.write(build_menu(buffer, True, msg))
                sys.stdout.flush()
                drawn = state
            key = reader.get(0.1)
            while key is not None:               # handle every queued key this frame
                if key in ("\r", "\n"):
                    if buffer:
                        cmd = _normalize_cmd(buffer)
                        if cmd:
                            return cmd
                        msg = f"'{buffer}' is not an option - type 1-27, I, D or Q"
                        buffer = ""
                elif key in ("\x7f", "\b"):
                    buffer, msg = buffer[:-1], ""
                elif key == "\x03":
                    raise KeyboardInterrupt
                elif key == "\x04":
                    raise EOFError
                elif key == "\x1b":                # ANSI escape sequence (arrows etc.)
                    reader.skip_escape()
                elif len(buffer) < 3 and (key in "0123456789" or key.lower() in ("i", "d", "q")):
                    buffer, msg = buffer + key.lower(), ""
                key = reader.get(0)
    finally:
        reader.stop()
        show_cursor()


# ---------------------------------------------------------------------------
#  INSTALL / DIAGNOSTICS / INFO
# ---------------------------------------------------------------------------
def command_line(prompt: str, accept=None, right: str = "") -> str:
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
    if not reader.start():                 # stdin is not a terminal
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
                buf = ""                   # not a command: wipe it, keep waiting
            elif k in ("\x03", "\x04"):
                return "quit"
            elif k == "\x1b":
                reader.skip_escape()
                continue
            elif k in ("\x7f", "\b"):
                buf = buf[:-1]
            elif k == "\x15":              # Ctrl+U: clear the line
                buf = ""
            elif k.isprintable() and len(buf) < room():
                buf += k                   # never wraps, so the line can always be wiped
            else:
                continue
            draw()
    except KeyboardInterrupt:
        return "quit"
    finally:
        reader.stop()


def wait_for_quit(hint: str = "type quit to return to the menu", status: str = "",
                  rule: bool = True) -> None:
    """Block until the user types `quit` (Ctrl+C / EOF also leave).

    Shown as a white separator line followed by one bar: the hint and the
    input on the left, an optional status (e.g. "nmap · exit 0") on the right.
    """
    if rule:
        width = max(10, term_size()[0] - 4)      # ends exactly under the status text
        sys.stdout.write(f"\n  {frame_text('─' * width)}\n")
    right = f"{GRAY}{status}{RESET}" if status else ""
    command_line(f"  {GRAY}{hint}{RESET} {WHITE}›{RESET} ", right=right)


def hr(width: int) -> str:
    return "  " + frame_text("─" * width)


def _sigint_passthrough(signum, frame) -> None:
    """While a child owns the terminal, Ctrl+C belongs to the child only."""


def _run_foreground(argv: list[str], **kw) -> int:
    """Run argv attached to the terminal and wait for it.

    Ctrl+C reaches the child (same foreground process group) and the child
    decides what it means (msfconsole aborts the module, nmap quits, ...).
    MIXONTOOL itself ignores it meanwhile, so it never kills the child.
    A Python-level handler (not SIG_IGN) is used so the child gets the
    default SIGINT behaviour back on exec.
    """
    prev = signal.getsignal(signal.SIGINT)
    signal.signal(signal.SIGINT, _sigint_passthrough)
    try:
        proc = subprocess.Popen(argv, **kw)
        return proc.wait()
    finally:
        signal.signal(signal.SIGINT, prev if prev is not None else signal.default_int_handler)


def _was_interrupted(rc: int) -> bool:
    if _IS_NT:
        return rc in (0xC000013A, -1073741510)   # STATUS_CONTROL_C_EXIT
    return rc in (-signal.SIGINT, 128 + signal.SIGINT)


def _install_steps(cmd: str) -> list[list[str]]:
    """'(a || b || c)' -> [[a...], [b...], [c...]] (tried in order, no shell)."""
    body = cmd.strip()
    if body.startswith("(") and body.endswith(")"):
        body = body[1:-1]
    steps = []
    for part in body.split("||"):
        try:
            argv = shlex.split(part.strip())
        except ValueError:
            continue
        if argv:
            steps.append(argv)
    return steps


def _resolve_step(argv: list[str]) -> list[str]:
    if argv[0] == "sudo" and (_IS_NT or os.geteuid() == 0 or not shutil.which("sudo")):
        argv = argv[1:]                       # already root / no sudo: run directly
    if argv and argv[0] in ("pip", "pip3") and not shutil.which(argv[0]):
        argv = [sys.executable, "-m", "pip"] + argv[1:]
    return argv


def _run_install_single(code, item, cmd, mgr) -> bool:
    print(f"\n  {BLUE}Installing latest {item['label']}...{RESET}")
    print(f"  {GRAY}CMD: {cmd}{RESET}")
    if cmd.startswith(("Install ", "Available on")):
        print(f"  {YELLOW}[!] Manual install for '{mgr}': {cmd}{RESET}")
        log.info("install [%s] %s skipped (manual)", code, item["name"])
        return False
    try:
        rc, last_exc = 1, None
        for argv in _install_steps(cmd):
            argv = _resolve_step(argv)
            if not argv:
                continue
            try:
                rc, last_exc = _run_foreground(argv), None
            except OSError as exc:            # e.g. pipx not installed -> next fallback
                rc, last_exc = 127, exc
                continue
            if _was_interrupted(rc):
                raise KeyboardInterrupt
            if rc == 0:
                break
        info = probe_tool(code, item)
        if rc == 0 and info["installed"] and info["working"] is not False:
            print(f"  {GREEN}[+] {item['name']} ready ({info['version']}).{RESET}")
            log.info("install [%s] %s ok", code, item["name"])
            return True
        if rc == 0 and info["installed"]:
            # installed, but it does not run (missing library, broken interpreter...)
            print(f"  {YELLOW}[~] {item['name']} installed but not working ({info['version']}).{RESET}")
            log.warning("install [%s] %s installed, not working: %s", code, item["name"], info["version"])
            return False
        if info["installed"]:
            # the command failed; what is found is the copy that was already there
            print(f"  {RED}[-] {item['name']} install failed (exit={rc}); the existing copy was kept.{RESET}")
            log.warning("install [%s] %s failed exit=%s, existing copy kept", code, item["name"], rc)
            return False
        if last_exc is not None:
            print(f"  {RED}[-] OS error installing {item['name']}: {last_exc}{RESET}")
            log.error("install [%s] %s failed: %s", code, item["name"], last_exc)
            return False
        print(f"  {RED}[-] {item['name']} install failed (exit={rc}).{RESET}")
        log.error("install [%s] %s failed exit=%s", code, item["name"], rc)
        return False
    except KeyboardInterrupt:
        print(f"\n  {RED}[!] Installation aborted.{RESET}")
        log.warning("install [%s] %s aborted", code, item["name"])
        raise


def install_selected_tools(targets) -> None:
    mgr = detect_pkg_manager()
    if not targets:
        print(f"\n  {GREEN}[+] Nothing to install.{RESET}")
        time.sleep(0.7)
        return
    print()
    ok = fail = 0
    try:
        uses_apt = any("apt" in argv[:2] for _, _, cmd in targets for argv in _install_steps(cmd))
        if mgr == "apt" and uses_apt:
            print(f"  {BLUE}[*] Refreshing APT index...{RESET}")
            try:
                if _was_interrupted(_run_foreground(_resolve_step(["sudo", "apt", "update"]))):
                    print(f"\n  {RED}[!] Installation aborted.{RESET}")
                    raise KeyboardInterrupt
            except OSError:
                log.warning("apt update could not be started", exc_info=True)
        for idx, (code, item, cmd) in enumerate(targets, 1):
            print(f"\n  {BLUE}[{idx}/{len(targets)}]{RESET}", end="")
            if _run_install_single(code, item, cmd, mgr):
                ok += 1
            else:
                fail += 1
    except KeyboardInterrupt:                  # Ctrl+C stops the whole batch
        fail = len(targets) - ok
    refresh_installed()  # keep the menu's installed-count accurate
    print(hr(78))
    print(f"  {GREEN}Succeeded:{RESET} {WHITE}{ok}{RESET}   {RED}Failed/Manual:{RESET} {WHITE}{fail}{RESET}")
    print(hr(78))
    wait_for_quit("type quit to continue", rule=False)


def run_diagnostics_report() -> None:
    global INSTALLED_CACHE
    while True:
        wipe_terminal()
        print()
        print(f"  {WHITE}{BOLD}ENVIRONMENT & TOOL DIAGNOSTICS{RESET}")
        print(hr(88))
        print(f"  {WHITE}Platform:{RESET} {BLUE}{sys.platform} ({os.name}){RESET}   "
              f"{WHITE}Log:{RESET} {GRAY}{LOG_FILE.name}{RESET}")
        print(hr(88))
        print(f"  {GRAY}Scanning the whole system for every tool...{RESET}")
        # fast pass first (PATH + common dirs + remembered paths, probed in parallel),
        # then ONE deep scan for whatever is still missing
        codes = sorted(TOOLS_27)
        quick = probe_many({code: None for code in codes})
        missing_bins: list[str] = []
        for code, inf in quick.items():
            if not inf["path"]:
                missing_bins += TOOLS_27[code]["bins"]
        deep_hits = deep_scan(missing_bins) if missing_bins else {}
        if deep_hits:
            remember_paths(deep_hits)       # menu shows them as installed from now on
            refill = {}
            for code in codes:
                if not quick[code]["path"]:
                    hit = next((deep_hits[b] for b in TOOLS_27[code]["bins"] if b in deep_hits), None)
                    if hit:
                        refill[code] = hit
            quick.update(probe_many(refill))
        INSTALLED_CACHE = {c for c, inf in quick.items() if inf["path"]}
        results, actionable = [], []
        for code in codes:
            info = quick[code]
            results.append(info)
            if info["installed"] and info["working"]:
                badge, vcol = f"{GREEN}OK     {RESET}", WHITE
            elif info["installed"] and info["working"] is None:
                badge, vcol = f"{BLUE}FOUND  {RESET}", GRAY     # present, not verified
            elif info["installed"]:
                badge, vcol = f"{YELLOW}WARN   {RESET}", YELLOW
                actionable.append((code, TOOLS_27[code], info["hint"]))
            else:
                badge, vcol = f"{RED}MISSING{RESET}", GRAY
                actionable.append((code, TOOLS_27[code], info["hint"]))
            print(f"  {WHITE}{'[' + str(int(code)) + ']':<5}{RESET}{WHITE}{info['name']:<15}{RESET} {badge}  {vcol}{info['version']:<46}{RESET}")
        okc = sum(1 for r in results if r["installed"] and r["working"])
        miss = sum(1 for r in results if not r["installed"])
        warn = sum(1 for r in results if r["installed"] and r["working"] is False)
        unchecked = sum(1 for r in results if r["installed"] and r["working"] is None)
        log.info("diagnostics ok=%d/%d missing=%d warn=%d unchecked=%d", okc, len(TOOLS_27), miss, warn, unchecked)
        print(hr(88))
        print(f"  {GREEN}Working:{RESET} {WHITE}{okc}/{len(TOOLS_27)}{RESET}   "
              f"{RED}Missing:{RESET} {WHITE}{miss}{RESET}   {YELLOW}Warn:{RESET} {WHITE}{warn}{RESET}   "
              f"{BLUE}Found, not checked:{RESET} {WHITE}{unchecked}{RESET}")
        print(hr(88))
        if not actionable:
            if unchecked:
                print(f"  {GREEN}[+] Everything installed{RESET} {GRAY}({unchecked} found but not checked){RESET}")
            else:
                print(f"  {GREEN}[+] Everything installed and working!{RESET}")
            print()
            wait_for_quit()
            return
        print(f"  {WHITE}Actions:{RESET} {GREEN}all{RESET}=install/fix all  |  "
              f"{BLUE}1-27{RESET}=one tool  |  {BLUE}quit{RESET}=return")
        choice = command_line(f"  {BLUE}Select: {RESET}",
                              accept=lambda v: v == "all" or (v.isdigit() and _normalize_cmd(v) in TOOLS_27))
        if choice == "quit":
            return
        if choice == "all":
            _on_normal_terminal(install_selected_tools, actionable)
        else:
            norm = _normalize_cmd(choice)
            _on_normal_terminal(install_selected_tools, [(norm, TOOLS_27[norm], install_hint(TOOLS_27[norm]))])


def install_all_tools() -> None:
    wipe_terminal()
    installed, missing = get_installed_stats()
    print()
    print(f"  {WHITE}{BOLD}MIXONTOOL BULK INSTALLER (ALL 27 TOOLS){RESET}")
    print(hr(78))
    print(f"  {WHITE}Installed:{RESET} {BLUE}{installed}/{len(TOOLS_27)}{RESET}    "
          f"{WHITE}Missing:{RESET} {YELLOW}{len(missing)}{RESET}")
    print(hr(78))
    if not missing:
        print(f"\n  {GREEN}[+] All 27 tools already installed!{RESET}\n")
        wait_for_quit()
        return
    for code, item, cmd in missing:
        print(f"   {BLUE}|-{RESET} {WHITE}{'[' + str(int(code)) + ']':<5}{RESET}{WHITE}{item['name']:<14}{RESET} {GRAY}({cmd[:46]}){RESET}")
    print()
    try:
        answer = input(f"  {YELLOW}[?] Install all {len(missing)} missing tools? [y/N]: {RESET}")
    except EOFError:
        answer = ""
    if answer.strip().lower() not in {"y", "yes"}:
        print(f"\n  {BLUE_DIM}[!] Cancelled.{RESET}")
        time.sleep(0.6)
        return
    install_selected_tools(missing)


def _panel_lines(title: str, rows: list[str], footer: list[str], width: int = 66) -> list[str]:
    """White-bordered panel as a list of lines."""
    lb = frame_text("│")
    rb = frame_text("│")

    def row_line(content: str) -> str:
        return f"  {lb} {content}" + " " * max(0, width - 1 - vis_len(content)) + rb

    out = ["  " + frame_text("┌" + "─" * width + "┐"),
           row_line(f"{WHITE}{BOLD}{title}{RESET}"),
           "  " + frame_text("├" + "─" * width + "┤")]
    out += [row_line(r) for r in rows]
    out.append("  " + frame_text("├" + "─" * width + "┤"))
    out += [row_line(r) for r in footer]
    out.append("  " + frame_text("└" + "─" * width + "┘"))
    return out


def _frame(lines: list[str]) -> str:
    return "\033[H" + "\n".join(ln + "\033[K" for ln in lines) + "\033[0J"


def show_info_screen() -> None:
    installed, missing = get_installed_stats()
    rows = [
        f"{WHITE}Creator:{RESET}      {BLUE}mixon{RESET}",
        f"{WHITE}Created with:{RESET} {BLUE}Python{RESET}",
        f"{WHITE}Status:{RESET}       {BLUE}{installed}/{len(TOOLS_27)}{RESET} {WHITE}installed ({len(missing)} missing){RESET}",
        f"{GRAY}For authorized security testing / educational use only.{RESET}",
    ]
    footer = [f"{WHITE}[A] Install all tools     [quit] Return{RESET}"]
    wipe_terminal()
    sys.stdout.write(_frame([""] + _panel_lines("MIXONTOOL  -  INFO & CREATOR", rows, footer)) + "\n\n")
    if command_line(f"  {WHITE}${RESET} ", accept=lambda v: v == "a") == "a":
        _on_normal_terminal(install_all_tools)


# ---------------------------------------------------------------------------
#  TOOL LAUNCHER
# ---------------------------------------------------------------------------
# modes a crashed or careless tool can leave switched on.
# No ESC[?1049l here: in the normal screen many terminals (Windows Terminal,
# xterm) still restore the cursor saved at ESC[?1049h, which jumped the cursor
# back up and made the next line overwrite the tool's output.
TERM_SANE = ("\033[0m"              # colours / attributes
             "\033[r"               # scroll region
             "\033[?25h"            # cursor visible
             "\033[?7h"             # line wrap
             "\033[?1000l\033[?1002l\033[?1003l\033[?1006l\033[?1015l"   # mouse tracking
             "\033[?2004l"          # bracketed paste
             "\033[?1l\033>"        # normal cursor keys / keypad
             "\033(B")              # ASCII character set


def _save_terminal():
    """Snapshot of the terminal settings, restored by _restore_terminal()."""
    saved = None
    if not _IS_NT and sys.stdin.isatty():
        try:
            import termios
            saved = termios.tcgetattr(sys.stdin.fileno())
        except Exception:
            saved = None
    return saved, _console_input_mode()


def _restore_terminal(state) -> None:
    """Undo whatever a tool changed: echo / raw mode, console modes, ANSI state."""
    saved, saved_nt = state
    if saved is not None:
        try:
            import termios
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, saved)
        except Exception:
            log.debug("could not restore terminal settings", exc_info=True)
    if saved_nt is not None:
        _console_input_mode(saved_nt)
    _enable_vt()                           # a tool may have switched ANSI colours off
    sys.stdout.write(TERM_SANE)
    sys.stdout.flush()


def _on_normal_terminal(fn, *a, **k):
    """Run fn on the real terminal on a completely clean page.

    Before: leave the UI screen and wipe the terminal (incl. scrollback), so no
    old commands or text are visible. After: wipe again, so tool output never
    lingers behind the menu or after MIXONTOOL exits.
    """
    state = _save_terminal()
    leave_alt_screen()
    show_cursor()
    wipe_terminal()
    try:
        return fn(*a, **k)
    finally:
        _restore_terminal(state)
        wipe_terminal()
        sys.stdout.flush()
        enter_alt_screen()
        hide_cursor()


def _split_args(raw: str) -> list[str]:
    if not _IS_NT:
        return shlex.split(raw)
    # non-POSIX mode keeps the quotes in the token; strip them so the tool
    # receives  C:\my dir\x.txt  and not  "C:\my dir\x.txt"
    out = []
    for tok in shlex.split(raw, posix=False):
        if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "\"'":
            tok = tok[1:-1]
        out.append(tok)
    return out


def _repo_line() -> None:
    """The one line shown above every tool: a link to the MIXONTOOL repo."""
    sys.stdout.write(f"{WHITE}{REPO_URL}{RESET}\n")
    sys.stdout.flush()


def _tool_argv(item: dict, path: str, args: list[str]) -> tuple[list[str], str | None]:
    """Command line exactly as if the tool was typed by hand in a terminal.

    The tool sees its plain name as argv[0] (so its own usage / banner text
    is unchanged), while the binary that runs is the full path that was found.
    """
    if item.get("root") and not _IS_NT and os.geteuid() != 0 and shutil.which("sudo"):
        return ["sudo", path] + args, None
    if _IS_NT:
        return [path] + args, None
    return [os.path.basename(path)] + args, path


def _ask_tool_args(code: str, item: dict) -> list[str] | None:
    """Arguments for the tool (None = cancelled)."""
    _repo_line()
    print()
    print(f"  {WHITE}{BOLD}[{int(code)}] {item['label']}{RESET}")
    while True:
        try:
            raw = input(f"  {WHITE}Arguments{RESET} {GRAY}(Enter = none, x = cancel):{RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if raw.lower() == "x":
            return None
        try:
            return _split_args(raw) if raw else []
        except ValueError as exc:
            print(f"  {RED}[!] Argument error: {exc}{RESET}")


def _tool_session(code: str, item: dict, path: str | None) -> None:
    """Arguments -> clean page with the repo link -> the real tool -> quit bar."""
    state = _save_terminal()
    problem = ""                           # message shown when the tool could not start
    if not path:
        _repo_line()
        status, problem = "not installed", f"{item['label']} is not installed."
    else:
        args = _ask_tool_args(code, item)
        if args is None:
            return
        cmd, executable = _tool_argv(item, path, args)
        # fresh page: the repo link on top, then only the tool's own output
        wipe_terminal()
        _repo_line()
        cwd = str(FILES_DIR) if FILES_DIR.is_dir() else None   # result files land in mixontoolfiles/
        try:
            # inherited terminal (no pipes): the tool draws its own banner, colours and prompt;
            # Ctrl+C goes to the tool only (e.g. aborts a msfconsole module), not to MIXONTOOL
            rc = _run_foreground(cmd, cwd=cwd, executable=executable)
            status = "stopped (Ctrl+C)" if _was_interrupted(rc) else f"exit {rc}"
        except FileNotFoundError:          # removed since it was found
            status, problem = "not installed", f"{item['label']} is not installed."
        except PermissionError:
            status, problem = "permission denied", f"{item['label']} cannot be run: permission denied ({path})."
        except OSError as exc:             # e.g. wrong architecture / bad interpreter line
            status, problem = "cannot start", f"{item['label']} cannot be started: {exc}"
        (log.warning if problem else log.info)("tool [%s] %s %s", code, item["name"], status)
        _restore_terminal(state)           # the tool may have left the terminal broken
    if problem:
        print()
        hint = f" {GRAY}{install_hint(item)}{RESET}" if status == "not installed" else ""
        print(f"  {RED}[!] {problem}{RESET}{hint}")
    wait_for_quit(status=f"{item['name']} · {status}")


def run_tool(code: str, item: dict, path: str | None) -> None:
    """run -> tool -> quit -> clean main menu: the one flow every tool goes through."""
    _on_normal_terminal(_tool_session, code, item, path)


def run_tool_launcher(code: str) -> None:
    item = TOOLS_27[code]
    wipe_terminal()
    print(f"\n  {WHITE}{BOLD}[{int(code)}] {item['label']}{RESET}")
    print(f"  {GRAY}Searching your system for {item['label']}...{RESET}")
    sys.stdout.flush()
    info = probe_tool(code, item, deep=True)  # search the whole machine
    path = info["path"]
    if path:
        INSTALLED_CACHE.add(code)               # found (maybe by disk scan) -> green dot in menu
    else:
        INSTALLED_CACHE.discard(code)
    wipe_terminal()
    print()
    print(f"  {WHITE}{BOLD}[{int(code)}] {item['label']}{RESET}")
    print(hr(70))
    print(f"  {WHITE}Description:{RESET} {WHITE}{item['desc']}{RESET}")
    print(f"  {WHITE}Binaries:{RESET}    {BLUE}{', '.join(item['bins'])}{RESET}")
    if path:
        if info["working"] is False:
            state = f"{YELLOW}INSTALLED, NOT WORKING{RESET}"
        elif info["working"] is None:
            state = f"{GREEN}INSTALLED{RESET} {GRAY}(not checked){RESET}"
        else:
            state = f"{GREEN}INSTALLED{RESET}"
        print(f"  {WHITE}Status:{RESET}      {state} {GRAY}({path}){RESET}")
        print(f"  {WHITE}Version:{RESET}     {BLUE}{info['version']}{RESET}")
        print()
        print(f"  {WHITE}Run? [R]     Reinstall? [I]     Main menu [quit]{RESET}")
        choice = command_line(f"  {WHITE}${RESET} ", accept=lambda v: v in ("r", "i"))
        if choice == "r":
            run_tool(code, item, path)
        elif choice == "i":
            _on_normal_terminal(install_selected_tools, [(code, item, info["hint"])])
    else:
        print(f"  {WHITE}Status:{RESET}      {RED}NOT FOUND IN PATH{RESET}")
        print(f"  {WHITE}Install:{RESET}     {WHITE}{info['hint']}{RESET}")
        print()
        print(f"  {WHITE}Install now? [I]      Main menu [quit]{RESET}")
        if command_line(f"  {WHITE}${RESET} ", accept=lambda v: v == "i") == "i":
            _on_normal_terminal(install_selected_tools, [(code, item, info["hint"])])


# ---------------------------------------------------------------------------
#  MAIN LOOP
# ---------------------------------------------------------------------------
def main() -> None:
    setup_logging()
    enter_alt_screen()
    try:
        boot_animation()
        while True:
            cmd = main_menu()
            if cmd == "q":
                log.info("session exit")
                break
            try:
                if cmd == "i":
                    show_info_screen()
                elif cmd == "d":
                    run_diagnostics_report()
                elif cmd in TOOLS_27:
                    run_tool_launcher(cmd)
            except KeyboardInterrupt:           # Ctrl+C inside a sub-screen -> back to menu
                log.info("screen [%s] interrupted -> menu", cmd)
    except (KeyboardInterrupt, EOFError):
        log.info("session interrupted / EOF")
    finally:
        show_cursor()
        leave_alt_screen()
        wipe_terminal()                    # leave a clean terminal behind
        print(f"  {WHITE}mixontool{RESET}  {GRAY}{REPO_URL}{RESET}")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.stdout.write("\033[?1049l" + TERM_SANE + "\n")
        sys.stdout.flush()
