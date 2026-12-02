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
    on_normal_terminal,
    restore_terminal,
    save_terminal,
    wipe_terminal,
)
from .tools import install_hint
from .ui import wait_for_quit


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


def _tool_session(code: str, item: dict, path: str | None) -> None:
    """Clean page with the repo link -> the real tool, started at once -> quit bar."""
    state = save_terminal()
    problem = ""  # message shown when the tool could not start
    if not path:
        repo_line()
        status, problem = "not installed", f"{item['label']} is not installed."
    else:
        # started with no arguments, exactly as typing its name in a terminal:
        # the tool shows its own banner / help / console
        cmd, executable = tool_argv(item, path, [])
        # fresh page: the repo link on top, then only the tool's own output
        wipe_terminal()
        repo_line()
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
        restore_terminal(state)  # the tool may have left the terminal broken
    if problem:
        print()
        hint = f" {GRAY}{install_hint(item, code)}{RESET}" if status == "not installed" else ""
        print(f"  {RED}[!] {problem}{RESET}{hint}")
    wait_for_quit(status=f"{item['name']} · {status}")


def run_tool(code: str, item: dict, path: str | None) -> None:
    """run -> tool -> quit -> clean main menu: the one flow every tool goes through."""
    on_normal_terminal(_tool_session, code, item, path)
