#!/usr/bin/env python3
import os
import shutil
import subprocess
import sys
import time

if os.name == "nt":
    os.system("")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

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

RESET = "\033[0m"
BG = "\033[48;2;0;0;0m"

# colours as (r, g, b, bold)
FRAME_RED = (150, 0, 0, False)        # X border
MASK_WHITE = (235, 235, 235, False)   # the mask
TEXT_WHITE = (255, 255, 255, True)    # "fsociety"
TITLE_RED = (230, 0, 0, True)         # "mixon tools"

FPS = 144          # frames per second (only changed characters are redrawn)
FADE = 0.18        # seconds each character takes to fade in
FADE_STEPS = 8


def esc(color, level):
    r, g, b, bold = color
    k = 0.15 + 0.85 * level
    return f"\033[{'1;' if bold else ''}38;2;{int(r * k)};{int(g * k)};{int(b * k)}m"


def trim(lines):
    """Drop the common left indent and trailing spaces so centring is exact."""
    body = [ln for ln in lines if ln.strip()]
    lead = min((len(ln) - len(ln.lstrip(" ")) for ln in body), default=0)
    return [ln[lead:].rstrip() for ln in lines]


def layout(blocks, cols, rows):
    """[(y, x, char, color, appear_time_fraction)] with every block centred."""
    blocks = [(trim(b), c) for b, c in blocks]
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


def play(blocks, duration, hold):
    cols, rows = shutil.get_terminal_size((120, 40))
    spread = max(0.05, duration - FADE)
    cells = [(y, x, ch, color, f * spread) for y, x, ch, color, f in layout(blocks, cols, rows)]

    sys.stdout.write(BG + "\033[2J")
    sys.stdout.flush()
    shown = {}             # cell index -> fade step already drawn
    nxt = 0                # first cell not yet started
    frame = 1.0 / FPS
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
            step = min(FADE_STEPS, int((now - t) / FADE * FADE_STEPS) + 1)
            if step != last:
                if 1 <= y <= rows and 1 <= x <= cols:
                    out.append(f"\033[{y};{x}H{esc(color, step / FADE_STEPS)}{ch}")
                shown[i] = step
            if step >= FADE_STEPS:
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


def squeeze(lines, max_h, max_w):
    """Shrink art to fit the terminal by evenly dropping rows / columns."""
    h = len(lines)
    w = max(len(ln) for ln in lines)
    if h > max_h:
        lines = [lines[int(i * h / max_h)] for i in range(max_h)]
    if w > max_w:
        keep = [int(i * w / max_w) for i in range(max_w)]
        lines = ["".join(ln[k] if k < len(ln) else " " for k in keep) for ln in lines]
    return lines


def mask_color(line, col, ch):
    return FRAME_RED if ch == "X" and (col < 2 or col >= len(line) - 2 or set(line) == {"X"}) else MASK_WHITE


def _quiet(argv):
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=2, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _win_is_fullscreen():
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


def _windows_fullscreen():
    try:
        import ctypes
        u32 = ctypes.windll.user32
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            u32.ShowWindow(hwnd, 3)                      # SW_MAXIMIZE (classic console)
        if not _win_is_fullscreen():                     # F11 is a toggle: only when not fullscreen yet
            u32.keybd_event(0x7A, 0, 0, 0)
            u32.keybd_event(0x7A, 0, 2, 0)
    except Exception:
        pass


def _linux_fullscreen():
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        if shutil.which("wmctrl") and _quiet(["wmctrl", "-r", ":ACTIVE:", "-b", "add,fullscreen"]):
            return
        if shutil.which("xdotool") and (
                _quiet(["xdotool", "getactivewindow", "windowstate", "--add", "FULLSCREEN"])
                or _quiet(["xdotool", "getactivewindow", "key", "F11"])):
            return
    sys.stdout.write("\033[10;1t\033[9;1t")              # xterm/VTE: fullscreen, else maximize
    sys.stdout.flush()


def go_fullscreen():
    before = shutil.get_terminal_size((120, 40))
    if os.name == "nt":
        _windows_fullscreen()
    else:
        _linux_fullscreen()
    # wait for the window to finish resizing, so centring uses the final size
    deadline = time.monotonic() + 1.2
    last, stable = before, 0
    while time.monotonic() < deadline:
        time.sleep(0.05)
        now = shutil.get_terminal_size((120, 40))
        stable = stable + 1 if now == last else 0
        last = now
        if now != before and stable >= 3:
            break
        if now == before and time.monotonic() > deadline - 0.7:
            break                                        # nothing changed: start right away


def play_intro():
    """Mask + fsociety logo drawing itself (1.9 s), then the red mixon tools title."""
    cols, rows = shutil.get_terminal_size((120, 40))
    # the whole mask is always shown; on a small window it is squeezed to fit
    mask = squeeze(MASK_ART, max(8, rows - len(FSOCIETY_ART) - 1), cols - 1)
    logo = squeeze(FSOCIETY_ART, len(FSOCIETY_ART), cols - 1)
    blocks = [(mask, mask_color), ([""], lambda *_: MASK_WHITE),
              (logo, lambda *_: TEXT_WHITE)]
    play(blocks, duration=1.9, hold=0.5)
    title = squeeze(MIXON_ART, rows, cols - 1)
    play([(title, lambda *_: TITLE_RED)], duration=1.0, hold=1.5)
    sys.stdout.write(RESET + "\033[2J\033[H")
    sys.stdout.flush()


def main():
    go_fullscreen()
    sys.stdout.write("\033[?1049h\033[?25l")   # own screen, hidden cursor
    try:
        play_intro()
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write(RESET + "\033[2J\033[H\033[?25h\033[?1049l")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
