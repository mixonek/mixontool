"""Program start: boot sequence and the main loop."""

import os
import sys
import threading

from .config import REPO_URL
from .discovery import background_discovery, installed_codes, refresh_installed
from .intro import play_intro
from .log import log, setup_logging
from .screens import (
    main_menu,
    run_diagnostics_report,
    run_tool_launcher,
    show_info_screen,
)
from .term import (
    GRAY,
    RESET,
    WHITE,
    enable_fullscreen,
    enter_alt_screen,
    hide_cursor,
    leave_alt_screen,
    show_cursor,
    wipe_terminal,
)
from .tools import TOOLS_27, detect_pkg_manager


def start_intro() -> None:
    """Play the launch intro; a broken intro never stops the program."""
    hide_cursor()
    try:
        play_intro()
    except KeyboardInterrupt:
        raise
    except Exception as exc:  # never let the intro block the start
        log.error("intro failed: %r", exc)
        sys.stdout.write(RESET + "\033[2J\033[H")
        sys.stdout.flush()


def boot_animation() -> None:
    """Fullscreen, background tool scan and the intro, then the first menu."""
    enable_fullscreen()
    # tool discovery (PATH + remembered paths + disk scan for the rest) runs
    # in the background while the intro plays, so the menu dots are right
    # from the first frame without adding any startup delay
    scanner = threading.Thread(target=background_discovery, args=(5.0,), daemon=True)
    scanner.start()
    wipe_terminal()
    start_intro()
    scanner.join(timeout=1.5)
    if not installed_codes():
        refresh_installed()
    show_cursor()
    log.info("session start | OS=%s | pkg_mgr=%s", os.name, detect_pkg_manager())


def main() -> None:
    """Run MIXONTOOL until the user quits (Q, quit, Ctrl+C or EOF in the menu)."""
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
            except KeyboardInterrupt:  # Ctrl+C inside a sub-screen -> back to menu
                log.info("screen [%s] interrupted -> menu", cmd)
    except (KeyboardInterrupt, EOFError):
        log.info("session interrupted / EOF")
    finally:
        show_cursor()
        leave_alt_screen()
        wipe_terminal()  # leave a clean terminal behind
        print(f"  {WHITE}mixontool{RESET}  {GRAY}{REPO_URL}{RESET}")
