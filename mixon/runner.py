"""The single run -> tool -> quit -> clean menu flow used by every tool."""

import os
import shutil
import sys

from .config import FILES_DIR, IS_NT, REPO_URL
from .log import log
from .process import exit_code, run_foreground, was_interrupted
from .term import (
    GRAY,
    RED,
    RESET,
    WHITE,
    frame_text,
    on_normal_terminal,
    restore_terminal,
    save_terminal,
    term_size,
    vis_len,
    wipe_terminal,
)
from .tools import install_hint
from .ui import command_line, wait_for_quit


def repo_line() -> None:
    """The one line shown above every tool: a link to the MIXONTOOL repo."""
    sys.stdout.write(f"{WHITE}{REPO_URL}{RESET}\n")
    sys.stdout.flush()


def tool_argv(item: dict, path: str, args: list[str]) -> tuple[list[str], str | None]:
    """Command line exactly as if the tool was typed by hand in a terminal.

    The tool sees its plain name as argv[0] (so its own usage / banner text
    is unchanged), while the binary that runs is the full path that was found.
    """
    if item.get("root") and sys.platform != "win32" and os.geteuid() != 0 and shutil.which("sudo"):
        return ["sudo", path, *args], None
    if IS_NT:
        return [path, *args], None
    return [os.path.basename(path), *args], path


# rows 1-3 while a tool runs: repo link, quit bar, separator line
HEADER_ROWS = 3
QUIT_HINT = "type quit to return to the menu"


def _pinned_header_fits() -> bool:
    """A pinned header needs a real terminal with room for the tool below it."""
    return sys.stdout.isatty() and term_size()[1] >= HEADER_ROWS + 5


def _quit_prompt() -> str:
    return f"  {GRAY}{QUIT_HINT}{RESET} {WHITE}›{RESET} "


def draw_header(status: str) -> None:
    """Draw the three header rows (link, quit bar with `status`, separator); cursor kept."""
    cols, _ = term_size()
    prompt = _quit_prompt()
    out = "\0337"  # save cursor
    out += f"\033[1;1H\033[2K{WHITE}{REPO_URL}{RESET}"
    out += f"\033[2;1H\033[2K{prompt}"
    if vis_len(prompt) + len(status) + 8 < cols:
        out += f"\033[2;{cols - len(status) - 1}H{GRAY}{status}{RESET}"
    out += f"\033[3;1H\033[2K  {frame_text('─' * max(10, cols - 4))}"
    out += "\0338"  # restore cursor
    sys.stdout.write(out)
    sys.stdout.flush()


def _start_page(name: str, pinned: bool) -> None:
    """Wiped page with the header on top; the tool gets the rows below it."""
    wipe_terminal()
    if not pinned:
        repo_line()
        return
    rows = term_size()[1]
    draw_header(f"{name} · running")
    # scroll region below the header, so the header stays on top while the tool runs
    sys.stdout.write(f"\033[{HEADER_ROWS + 1};{rows}r\033[{HEADER_ROWS + 1};1H")
    sys.stdout.flush()


def _wait_quit_on_header(status: str) -> None:
    """Redraw the header (a tool may have cleared the screen) and read quit on row 2."""
    draw_header(status)
    sys.stdout.write("\033[2;1H")
    sys.stdout.flush()
    command_line(_quit_prompt(), right=f"{GRAY}{status}{RESET}")


def _tool_session(code: str, item: dict, path: str | None) -> None:
    """Clean page, header on top (repo link, quit bar, line), the real tool below it."""
    state = save_terminal()
    pinned = _pinned_header_fits()
    problem = ""  # message shown when the tool could not start
    if not path:
        _start_page(item["name"], pinned)
        status, problem = "not installed", f"{item['label']} is not installed."
    else:
        # started with no arguments, exactly as typing its name in a terminal:
        # the tool shows its own banner / help / console
        cmd, executable = tool_argv(item, path, [])
        _start_page(item["name"], pinned)
        cwd = str(FILES_DIR) if FILES_DIR.is_dir() else None  # result files land in mixontoolfiles/
        try:
            # inherited terminal (no pipes): the tool draws its own banner, colours and prompt;
            # Ctrl+C goes to the tool only (e.g. aborts a msfconsole module), not to MIXONTOOL
            rc = run_foreground(cmd, cwd=cwd, executable=executable)
            status = "stopped (Ctrl+C)" if was_interrupted(rc) else f"exit {exit_code(rc)}"
        except FileNotFoundError:  # removed since it was found
            status, problem = "not installed", f"{item['label']} is not installed."
        except PermissionError:
            status, problem = (
                "permission denied",
                f"{item['label']} cannot be run: permission denied ({path}).",
            )
        except OSError as exc:  # e.g. wrong architecture / bad interpreter line
            status, problem = "cannot start", f"{item['label']} cannot be started: {exc}"
        (log.warning if problem else log.info)("tool [%s] %s %s", code, item["name"], status)
        # resets the scroll region too; the cursor stays where the tool left it
        restore_terminal(state)
    if problem:
        print()
        hint = f" {GRAY}{install_hint(item, code)}{RESET}" if status == "not installed" else ""
        print(f"  {RED}[!] {problem}{RESET}{hint}")
    if pinned:
        _wait_quit_on_header(f"{item['name']} · {status}")
    else:
        wait_for_quit(status=f"{item['name']} · {status}")


def run_tool(code: str, item: dict, path: str | None) -> None:
    """run -> tool -> quit -> clean main menu: the one flow every tool goes through."""
    on_normal_terminal(_tool_session, code, item, path)
