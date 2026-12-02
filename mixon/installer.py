"""Installing tools with the system package manager or pipx/pip, without a shell."""

import os
import shlex
import shutil
import sys
import time

from .config import IS_NT
from .discovery import get_installed_stats, refresh_installed
from .log import log
from .probe import probe_tool
from .process import run_foreground, was_interrupted
from .term import (
    BLUE,
    BLUE_DIM,
    BOLD,
    GRAY,
    GREEN,
    RED,
    RESET,
    WHITE,
    YELLOW,
    wipe_terminal,
)
from .tools import TOOLS_27, detect_pkg_manager
from .ui import hr, wait_for_quit


def install_steps(cmd: str) -> list[list[str]]:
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


def resolve_step(argv: list[str]) -> list[str]:
    if argv[0] == "sudo" and (IS_NT or os.geteuid() == 0 or not shutil.which("sudo")):
        argv = argv[1:]                       # already root / no sudo: run directly
    if argv and argv[0] in ("pip", "pip3") and not shutil.which(argv[0]):
        argv = [sys.executable, "-m", "pip"] + argv[1:]
    return argv


def run_install_single(code, item, cmd, mgr) -> bool:
    print(f"\n  {BLUE}Installing latest {item['label']}...{RESET}")
    print(f"  {GRAY}CMD: {cmd}{RESET}")
    if cmd.startswith(("Install ", "Available on")):
        print(f"  {YELLOW}[!] Manual install for '{mgr}': {cmd}{RESET}")
        log.info("install [%s] %s skipped (manual)", code, item["name"])
        return False
    try:
        rc, last_exc = 1, None
        for argv in install_steps(cmd):
            argv = resolve_step(argv)
            if not argv:
                continue
            try:
                rc, last_exc = run_foreground(argv), None
            except OSError as exc:            # e.g. pipx not installed -> next fallback
                rc, last_exc = 127, exc
                continue
            if was_interrupted(rc):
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
        uses_apt = any("apt" in argv[:2] for _, _, cmd in targets for argv in install_steps(cmd))
        if mgr == "apt" and uses_apt:
            print(f"  {BLUE}[*] Refreshing APT index...{RESET}")
            try:
                if was_interrupted(run_foreground(resolve_step(["sudo", "apt", "update"]))):
                    print(f"\n  {RED}[!] Installation aborted.{RESET}")
                    raise KeyboardInterrupt
            except OSError:
                log.warning("apt update could not be started", exc_info=True)
        for idx, (code, item, cmd) in enumerate(targets, 1):
            print(f"\n  {BLUE}[{idx}/{len(targets)}]{RESET}", end="")
            if run_install_single(code, item, cmd, mgr):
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
