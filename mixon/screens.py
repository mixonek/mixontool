"""Screens: main menu, tool screen, diagnostics and info."""

import os
import sys

from .config import LOG_FILE, REPO_URL
from .discovery import (
    deep_scan,
    get_installed_stats,
    installed_codes,
    mark_installed,
    remember_paths,
    set_installed,
)
from .installer import install_all_tools, install_selected_tools
from .log import log
from .probe import probe_many, probe_tool
from .runner import run_tool
from .term import (
    BLUE,
    BLUE_SOFT,
    BOLD,
    GRAY,
    GREEN,
    RED,
    RESET,
    WHITE,
    YELLOW,
    frame_text,
    hide_cursor,
    on_normal_terminal,
    show_cursor,
    term_size,
    wipe_terminal,
)
from .tools import (
    CAT_TITLES,
    COL_1_KEYS,
    COL_2_KEYS,
    COL_3_KEYS,
    TOOLS_27,
    install_hint,
)
from .ui import KeyReader, command_line, frame, hr, panel_lines, wait_for_quit

MENU_ART = [
    "                       .                                                s                                  .. ",
    '                      @88>                                             :8                            x .d88"  ',
    "   ..    .     :      %8P      uL   ..          u.      u.    u.      .88           u.          u.    5888R   ",
    " .888: x888  x888.     .     .@88b  @88R  ...ue888b   x@88k u@88c.   :888ooo  ...ue888b   ...ue888b   '888R   ",
    '~`8888~\'888X`?888f`  .@88u  \'"Y888k/"*P   888R Y888r ^"8888""8888" -*8888888  888R Y888r  888R Y888r   888R   ',
    "  X888  888X '888>  ''888E`    Y888L      888R I888>   8888  888R    8888     888R I888>  888R I888>   888R   ",
    "  X888  888X '888>    888E      8888      888R I888>   8888  888R    8888     888R I888>  888R I888>   888R   ",
    "  X888  888X '888>    888E      `888N     888R I888>   8888  888R    8888     888R I888>  888R I888>   888R   ",
    "  X888  888X '888>    888E   .u./\"888&   u8888cJ888    8888  888R   .8888Lu= u8888cJ888  u8888cJ888    888R   ",
    ' "*88%""*88" \'888!`   888&  d888" Y888*"  "*888*P"    "*88*" 8888"  ^%888*    "*888*P"    "*888*P"    .888B . ',
    '   `~    "    `"`     R888" ` "Y   Y"       \'Y"         ""   \'Y"      \'Y"       \'Y"         \'Y"       ^*888%  ',
    '                       ""                                                                               "%    ',
]


SUBTITLE = REPO_URL


COLW = 28


INNER = COLW * 3  # 84


def _pad_cell(segments: list[tuple[str, str]], width: int = COLW) -> str:
    vis = sum(len(t) for t, _ in segments)
    body = "".join(f"{c}{t}{RESET}" for t, c in segments)
    return body + " " * max(0, width - vis)


def _slot(code: str) -> list[tuple[str, str]]:
    tool = TOOLS_27[code]
    installed = code in installed_codes()
    name_col = WHITE  # names always white
    code_col = WHITE  # [12] numbers + brackets white
    dot = ("•", GREEN) if installed else ("•", RED)
    return [(" ", WHITE), (f"[{int(code)}]".ljust(5), code_col), (f"{tool['name']:<15}", name_col), dot]


def build_menu(buffer: str, with_prompt: bool, msg: str = "") -> str:
    """The main menu frame as one string (home-anchored, clears to the end)."""
    cols, _ = term_size()
    installed = len(installed_codes())  # in memory -> no disk access per frame

    frame_w = INNER + 2
    art_w = max(len(row) for row in MENU_ART)
    block_w = max(art_w, frame_w)
    outer = max(0, (cols - block_w) // 2)
    bl = outer + (block_w - frame_w) // 2  # box left column (0-based)
    indent = " " * bl
    bar = frame_text("│")  # white vertical box edge

    lines: list[str] = []

    # original big banner, white, centered over the whole block
    for row in MENU_ART:
        pad = max(0, (block_w - len(row)) // 2)
        room = max(0, cols - 1 - outer - pad)  # cut instead of wrapping into a mess
        lines.append(" " * (outer + pad) + WHITE + row[:room] + RESET)
    sub_pad = max(0, (block_w - len(SUBTITLE)) // 2)
    lines.append(" " * (outer + sub_pad) + WHITE + SUBTITLE + RESET)
    lines.append("")

    # top border
    lines.append(indent + frame_text("┌" + "─" * INNER + "┐"))

    # controls row
    ctrl = [
        ("  ", WHITE),
        ("[I]", WHITE),
        (" Info   ", WHITE),
        ("[D]", WHITE),
        (" Diag   ", WHITE),
        ("[Q]", WHITE),
        (" Exit", WHITE),
    ]
    right = f"Tools {installed}/27 "
    cvis = sum(len(t) for t, _ in ctrl) + len(right)
    body = (
        "".join(f"{c}{t}{RESET}" for t, c in ctrl) + " " * max(0, INNER - cvis) + f"{BLUE_SOFT}{right}{RESET}"
    )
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
    for _i in range(3):
        und += "  " + "─" * (COLW - 3) + " "
    und = frame_text(und[:INNER])
    lines.append(indent + bar + und + bar)

    # tool rows
    for r in range(9):
        row_body = (
            _pad_cell(_slot(COL_1_KEYS[r]))
            + _pad_cell(_slot(COL_2_KEYS[r]))
            + _pad_cell(_slot(COL_3_KEYS[r]))
        )
        lines.append(indent + bar + row_body + bar)

    # bottom border
    lines.append(indent + frame_text("└" + "─" * INNER + "┘"))

    if with_prompt:
        cursor = "▏"
        lines.append("")
        lines.append(indent + f"{frame_text('$')} {WHITE}{buffer}{RESET}{BLUE}{cursor}{RESET}")
        hint = f"{RED}{msg}{RESET}" if msg else f"{GRAY}type 1-27, I, D or Q / quit and press Enter{RESET}"
        lines.append(indent + "  " + hint)

    # assemble with per-line clear-to-EOL; clear-below at end
    out = "\033[H" + "\n".join(ln + "\033[K" for ln in lines) + "\033[0J"
    return out


def normalize_cmd(text: str) -> str | None:
    """'i' / 'D' / ' 5 ' / '05' / 'quit' -> canonical command, or None if invalid."""
    t = text.strip().lower()
    if t in ("i", "d", "q"):
        return t
    if t == "quit":  # same as Q: leave the program at once
        return "q"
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
            cmd = normalize_cmd(raw)
            if cmd:
                return cmd
            print(f"  {RED}Unknown option - type 1-27, I, D or Q / quit.{RESET}")

    reader.flush()
    buffer, msg = "", ""
    hide_cursor()
    drawn = None
    try:
        while True:
            # static white UI: redraw only on input, a resize or new tool status
            size = term_size()
            state = (buffer, msg, size, installed_codes())
            if state != drawn:
                if drawn is None or drawn[2] != size:
                    wipe_terminal()
                sys.stdout.write(build_menu(buffer, True, msg))
                sys.stdout.flush()
                drawn = state
            key = reader.get(0.1)
            while key is not None:  # handle every queued key this frame
                if key in ("\r", "\n"):
                    if buffer:
                        cmd = normalize_cmd(buffer)
                        if cmd:
                            return cmd
                        msg = f"'{buffer}' is not an option - type 1-27, I, D or Q / quit"
                        buffer = ""
                elif key in ("\x7f", "\b"):
                    buffer, msg = buffer[:-1], ""
                elif key == "\x03":
                    raise KeyboardInterrupt
                elif key == "\x04":
                    raise EOFError
                elif key == "\x1b":  # ANSI escape sequence (arrows etc.)
                    reader.skip_escape()
                elif len(buffer) < 4 and (key in "0123456789" or key.lower() in "iduqt"):
                    buffer, msg = buffer + key.lower(), ""
                key = reader.get(0)
    finally:
        reader.stop()
        show_cursor()


def run_diagnostics_report() -> None:
    """Diagnostics: check all 27 tools in parallel, then offer install/fix."""
    while True:
        wipe_terminal()
        print()
        print(f"  {WHITE}{BOLD}ENVIRONMENT & TOOL DIAGNOSTICS{RESET}")
        print(hr(88))
        print(
            f"  {WHITE}Platform:{RESET} {BLUE}{sys.platform} ({os.name}){RESET}   "
            f"{WHITE}Log:{RESET} {GRAY}{LOG_FILE.name}{RESET}"
        )
        print(hr(88))
        print(f"  {GRAY}Scanning the whole system for every tool...{RESET}")
        # fast pass first (PATH + common dirs + remembered paths, probed in parallel),
        # then ONE deep scan for whatever is still missing
        codes = sorted(TOOLS_27)
        quick = probe_many(dict.fromkeys(codes))
        missing_bins: list[str] = []
        for code, inf in quick.items():
            if not inf["path"]:
                missing_bins += TOOLS_27[code]["bins"]
        deep_hits = deep_scan(missing_bins) if missing_bins else {}
        if deep_hits:
            remember_paths(deep_hits)  # menu shows them as installed from now on
            refill = {}
            for code in codes:
                if not quick[code]["path"]:
                    hit = next((deep_hits[b] for b in TOOLS_27[code]["bins"] if b in deep_hits), None)
                    if hit:
                        refill[code] = hit
            quick.update(probe_many(refill))
        set_installed(c for c, inf in quick.items() if inf["path"])
        results, actionable = [], []
        for code in codes:
            info = quick[code]
            results.append(info)
            if info["installed"] and info["working"]:
                badge, vcol = f"{GREEN}OK     {RESET}", WHITE
            elif info["installed"] and info["working"] is None:
                badge, vcol = f"{BLUE}FOUND  {RESET}", GRAY  # present, not verified
            elif info["installed"]:
                badge, vcol = f"{YELLOW}WARN   {RESET}", YELLOW
                actionable.append((code, TOOLS_27[code], info["hint"]))
            else:
                badge, vcol = f"{RED}MISSING{RESET}", GRAY
                actionable.append((code, TOOLS_27[code], info["hint"]))
            print(
                f"  {WHITE}{'[' + str(int(code)) + ']':<5}{RESET}{WHITE}{info['name']:<15}{RESET} {badge}  {vcol}{info['version']:<46}{RESET}"
            )
        okc = sum(1 for r in results if r["installed"] and r["working"])
        miss = sum(1 for r in results if not r["installed"])
        warn = sum(1 for r in results if r["installed"] and r["working"] is False)
        unchecked = sum(1 for r in results if r["installed"] and r["working"] is None)
        log.info(
            "diagnostics ok=%d/%d missing=%d warn=%d unchecked=%d", okc, len(TOOLS_27), miss, warn, unchecked
        )
        print(hr(88))
        print(
            f"  {GREEN}Working:{RESET} {WHITE}{okc}/{len(TOOLS_27)}{RESET}   "
            f"{RED}Missing:{RESET} {WHITE}{miss}{RESET}   {YELLOW}Warn:{RESET} {WHITE}{warn}{RESET}   "
            f"{BLUE}Found, not checked:{RESET} {WHITE}{unchecked}{RESET}"
        )
        print(hr(88))
        if not actionable:
            if unchecked:
                print(
                    f"  {GREEN}[+] Everything installed{RESET} {GRAY}({unchecked} found but not checked){RESET}"
                )
            else:
                print(f"  {GREEN}[+] Everything installed and working!{RESET}")
            print()
            wait_for_quit()
            return
        print(
            f"  {WHITE}Actions:{RESET} {GREEN}all{RESET}=install/fix all  |  "
            f"{BLUE}1-27{RESET}=one tool  |  {BLUE}quit{RESET}=return"
        )
        choice = command_line(
            f"  {BLUE}Select: {RESET}",
            accept=lambda v: v == "all" or (v.isdigit() and normalize_cmd(v) in TOOLS_27),
        )
        if choice == "quit":
            return
        if choice == "all":
            on_normal_terminal(install_selected_tools, actionable)
        else:
            norm = normalize_cmd(choice) or ""  # accept() above only lets valid numbers through
            on_normal_terminal(
                install_selected_tools,
                [(norm, TOOLS_27[norm], install_hint(TOOLS_27[norm], norm))],
                force=True,
            )


def show_info_screen() -> None:
    """Info & creator panel; [A] installs every missing tool."""
    installed, missing = get_installed_stats()
    rows = [
        f"{WHITE}Creator:{RESET}      {BLUE}mixon{RESET}",
        f"{WHITE}Created with:{RESET} {BLUE}Python{RESET}",
        f"{WHITE}Status:{RESET}       {BLUE}{installed}/{len(TOOLS_27)}{RESET} {WHITE}installed ({len(missing)} missing){RESET}",
        f"{GRAY}For authorized security testing / educational use only.{RESET}",
    ]
    footer = [f"{WHITE}[A] Install all tools     [quit] Return{RESET}"]
    wipe_terminal()
    sys.stdout.write(frame(["", *panel_lines("MIXONTOOL  -  INFO & CREATOR", rows, footer)]) + "\n\n")
    if command_line(f"  {WHITE}${RESET} ", accept=lambda v: v == "a") == "a":
        on_normal_terminal(install_all_tools)


def run_tool_launcher(code: str) -> None:
    """Tool screen: find the tool, show its status, then run / install / quit."""
    item = TOOLS_27[code]
    wipe_terminal()
    print(f"\n  {WHITE}{BOLD}[{int(code)}] {item['label']}{RESET}")
    print(f"  {GRAY}Searching your system for {item['label']}...{RESET}")
    sys.stdout.flush()
    info = probe_tool(code, item, deep=True)  # search the whole machine
    path = info["path"]
    if path:
        mark_installed(code, True)  # found (maybe by disk scan) -> green dot in menu
    else:
        mark_installed(code, False)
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
            on_normal_terminal(install_selected_tools, [(code, item, info["hint"])], force=True)
    else:
        print(f"  {WHITE}Status:{RESET}      {RED}NOT FOUND IN PATH{RESET}")
        print(f"  {WHITE}Install:{RESET}     {WHITE}{info['hint']}{RESET}")
        print()
        print(f"  {WHITE}Install now? [I]      Main menu [quit]{RESET}")
        if command_line(f"  {WHITE}${RESET} ", accept=lambda v: v == "i") == "i":
            on_normal_terminal(install_selected_tools, [(code, item, info["hint"])])
