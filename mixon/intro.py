"""Launch intro: the fsociety mask drawing itself, then the mixon tools title."""

import shutil
import sys
import time
from collections.abc import Callable, Sequence

from .term import RESET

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
    "              _                     __              __    ",
    "   ____ ___  (_)  ______  ____     / /_____  ____  / /____",
    "  / __ `__ \\/ / |/_/ __ \\/ __ \\   / __/ __ \\/ __ \\/ / ___/",
    " / / / / / / />  </ /_/ / / / /  / /_/ /_/ / /_/ / (__  ) ",
    "/_/ /_/ /_/_/_/|_|\\____/_/ /_/   \\__/\\____/\\____/_/____/  ",
]


# (r, g, b, bold)
Color = tuple[int, int, int, bool]
# lines of art + a function giving the colour of each character
Block = tuple[list[str], Callable[[str, int, str], Color]]
# (row, column, character, colour, appear time)
Cell = tuple[int, int, str, Color, float]

INTRO_BG = "\033[48;2;0;0;0m"


# colours as (r, g, b, bold)
FRAME_RED = (150, 0, 0, False)  # X border


MASK_WHITE = (235, 235, 235, False)  # the mask


TEXT_WHITE = (255, 255, 255, True)  # "fsociety"


TITLE_RED = (230, 0, 0, True)  # "mixon tools"


INTRO_FPS = 144  # frames per second (only changed characters are redrawn)


INTRO_FADE = 0.18  # seconds each character takes to fade in


INTRO_FADE_STEPS = 8


def _intro_esc(color: Color, level: float) -> str:
    r, g, b, bold = color
    k = 0.15 + 0.85 * level
    return f"\033[{'1;' if bold else ''}38;2;{int(r * k)};{int(g * k)};{int(b * k)}m"


def _intro_trim(lines: list[str]) -> list[str]:
    """Drop the common left indent and trailing spaces so centring is exact."""
    body = [ln for ln in lines if ln.strip()]
    lead = min((len(ln) - len(ln.lstrip(" ")) for ln in body), default=0)
    return [ln[lead:].rstrip() for ln in lines]


def _intro_layout(blocks: Sequence[Block], cols: int, rows: int) -> list[Cell]:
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


def _intro_play(blocks: Sequence[Block], duration: float, hold: float) -> None:
    cols, rows = shutil.get_terminal_size((120, 40))
    spread = max(0.05, duration - INTRO_FADE)
    cells = [(y, x, ch, color, f * spread) for y, x, ch, color, f in _intro_layout(blocks, cols, rows)]

    sys.stdout.write(INTRO_BG + "\033[2J")
    sys.stdout.flush()
    shown = {}  # cell index -> fade step already drawn
    nxt = 0  # first cell not yet started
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


def _intro_squeeze(lines: list[str], max_h: int, max_w: int) -> list[str]:
    """Shrink art to fit the terminal by evenly dropping rows / columns."""
    h = len(lines)
    w = max(len(ln) for ln in lines)
    if h > max_h:
        lines = [lines[int(i * h / max_h)] for i in range(max_h)]
    if w > max_w:
        keep = [int(i * w / max_w) for i in range(max_w)]
        lines = ["".join(ln[k] if k < len(ln) else " " for k in keep) for ln in lines]
    return lines


def _intro_mask_color(line: str, col: int, ch: str) -> Color:
    return FRAME_RED if ch == "X" and (col < 2 or col >= len(line) - 2 or set(line) == {"X"}) else MASK_WHITE


def play_intro() -> None:
    """Mask + fsociety logo drawing itself (1.9 s), then the red mixon tools title."""
    cols, rows = shutil.get_terminal_size((120, 40))
    # the whole mask is always shown; on a small window it is squeezed to fit
    mask = _intro_squeeze(MASK_ART, max(8, rows - len(FSOCIETY_ART) - 1), cols - 1)
    logo = _intro_squeeze(FSOCIETY_ART, len(FSOCIETY_ART), cols - 1)
    blocks = [(mask, _intro_mask_color), ([""], lambda *_: MASK_WHITE), (logo, lambda *_: TEXT_WHITE)]
    _intro_play(blocks, duration=1.9, hold=0.5)
    title = _intro_squeeze(MIXON_ART, rows, cols - 1)
    _intro_play([(title, lambda *_: TITLE_RED)], duration=1.0, hold=1.5)
    sys.stdout.write(RESET + "\033[2J\033[H")
    sys.stdout.flush()
