"""Installing tools with the system package manager or pipx/pip, without a shell."""

import os
import shlex
import shutil
import sys
import time
from pathlib import Path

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
from .tools import MANUAL_PREFIXES, TOOLS_27, detect_pkg_manager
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


# winget exit codes, from winget-cli doc/windows/package-manager/winget/returnCodes.md
WINGET_ALREADY = {
    0x8A150061,  # APPINSTALLER_CLI_ERROR_PACKAGE_ALREADY_INSTALLED
    0x8A15010D,  # APPINSTALLER_CLI_ERROR_INSTALL_ALREADY_INSTALLED
    0x8A15002B,
}  # APPINSTALLER_CLI_ERROR_UPDATE_NOT_APPLICABLE
WINGET_REBOOT = {0x8A150109}  # APPINSTALLER_CLI_ERROR_INSTALL_REBOOT_REQUIRED_TO_FINISH

LINUX_MANAGERS = {"sudo", "apt", "apt-get", "dnf", "yum", "pacman", "apk", "brew"}
WINDOWS_MANAGERS = {"winget", "scoop", "choco"}


def is_manual(cmd: str) -> bool:
    """True when the install "command" is a note for the user, not something to run."""
    return cmd.startswith(MANUAL_PREFIXES)


def is_admin() -> bool:
    """Administrator on Windows / root on Linux and macOS."""
    if sys.platform == "win32":
        try:
            import ctypes

            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            log.debug("IsUserAnAdmin failed", exc_info=True)
            return False
    return os.geteuid() == 0


def wrong_os(argv: list[str]) -> bool:
    """A Linux package manager on Windows or a Windows one on Linux/macOS."""
    name = Path(argv[0]).stem.lower()
    return name in (LINUX_MANAGERS if IS_NT else WINDOWS_MANAGERS)


def resolve_step(argv: list[str]) -> list[str]:
    """Turn one install step into the exact argv to run on this machine."""
    if argv[0] == "sudo" and (sys.platform == "win32" or os.geteuid() == 0 or not shutil.which("sudo")):
        argv = argv[1:]  # already root / no sudo: run directly
    if argv and argv[0] in ("pip", "pip3") and not shutil.which(argv[0]):
        argv = [sys.executable, "-m", "pip", *argv[1:]]
    if IS_NT and argv:
        # Windows only finds *.exe by bare name; Scoop is a .cmd shim, so use the full path
        full = shutil.which(argv[0])
        if full:
            argv = [full, *argv[1:]]
    return argv


def _winget_code(rc: int) -> int:
    return rc & 0xFFFFFFFF


def _scoop_bucket(argv: list[str]) -> None:
    """`scoop install extras/x` needs the bucket added first (needs git)."""
    if len(argv) < 3 or argv[1] != "install" or "/" not in argv[2]:
        return
    bucket = argv[2].split("/", 1)[0]
    step = resolve_step(["scoop", "bucket", "add", bucket])
    print(f"  {GRAY}scoop bucket add {bucket}{RESET}")
    try:
        rc = run_foreground(step)
    except OSError:
        log.warning("scoop bucket add %s could not start", bucket, exc_info=True)
        return
    if was_interrupted(rc):
        raise KeyboardInterrupt
    if rc != 0:  # also when the bucket already exists
        log.info("scoop bucket add %s exit=%s", bucket, rc)
        if not shutil.which("git"):
            print(f"  {YELLOW}[!] Scoop needs git for the '{bucket}' bucket: scoop install git{RESET}")


def run_install_single(code: str, item: dict, cmd: str, mgr: str) -> bool:
    """Run the install chain for one tool and report what really happened.

    Steps are tried in order until one exits with 0; every exit code is
    checked and the result is confirmed by looking for the tool afterwards.
    """
    print(f"\n  {BLUE}Installing latest {item['label']}...{RESET}")
    print(f"  {GRAY}CMD: {cmd}{RESET}")
    if is_manual(cmd):
        print(f"  {YELLOW}[!] Manual install for '{mgr}': {cmd}{RESET}")
        log.info("install [%s] %s skipped (manual)", code, item["name"])
        return False
    try:
        rc, last_exc, reboot, uac_noted = 1, None, False, False
        for argv in install_steps(cmd):
            if wrong_os(argv):
                log.error("install [%s] step %s is not for this OS, skipped", code, argv[0])
                continue
            kind = Path(argv[0]).stem.lower()
            if kind == "winget" and not uac_noted and not is_admin():
                print(
                    f"  {GRAY}[i] Windows may ask for administrator rights (UAC) to finish this install.{RESET}"
                )
                uac_noted = True
            if kind == "scoop":
                _scoop_bucket(argv)
            argv = resolve_step(argv)
            if not argv:
                continue
            try:
                rc, last_exc = run_foreground(argv), None
            except OSError as exc:  # e.g. pipx not installed -> next fallback
                rc, last_exc = 127, exc
                continue
            if was_interrupted(rc):
                raise KeyboardInterrupt
            if kind == "winget" and _winget_code(rc) in WINGET_ALREADY:
                rc = 0  # already installed / nothing newer: not an error
            elif kind == "winget" and _winget_code(rc) in WINGET_REBOOT:
                rc, reboot = 0, True
            if rc == 0:
                break
            log.info("install [%s] step %s exit=%s, trying the next one", code, kind, rc)
        info = probe_tool(code, item)
        if rc == 0 and info["installed"] and info["working"] is not False:
            print(f"  {GREEN}[+] {item['name']} ready ({info['version']}).{RESET}")
            if reboot:
                print(f"  {YELLOW}[i] Restart Windows to finish this installation.{RESET}")
            log.info("install [%s] %s ok", code, item["name"])
            return True
        if rc == 0 and not info["installed"]:
            # the installer succeeded but its folder is not on this session's PATH yet
            print(
                f"  {YELLOW}[~] {item['name']} install finished, but it is not found yet: "
                f"open a new terminal and start MIXONTOOL again.{RESET}"
            )
            log.warning("install [%s] %s exit 0 but not found", code, item["name"])
            return False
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


def install_selected_tools(targets: list[tuple[str, dict, str]], force: bool = False) -> None:
    """Install every (code, item, cmd) target; one failure never stops the rest.

    Tools that are already installed and working are skipped unless `force`
    (an explicit reinstall of that one tool).
    """
    mgr = detect_pkg_manager()
    if not targets:
        print(f"\n  {GREEN}[+] Nothing to install.{RESET}")
        time.sleep(0.7)
        return
    print()
    ok = fail = skipped = 0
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
            if not force:
                info = probe_tool(code, item)
                if info["installed"] and info["working"]:
                    print(
                        f"\n  {GREEN}[=] {item['name']} is already installed ({info['version']}), skipped.{RESET}"
                    )
                    skipped += 1
                    continue
            try:
                done = run_install_single(code, item, cmd, mgr)
            except KeyboardInterrupt:
                raise
            except Exception as exc:  # a bug or odd system state: report it, go on
                log.exception("install [%s] %s crashed", code, item["name"])
                print(
                    f"  {RED}[-] {item['name']}: unexpected error ({exc}); continuing with the rest.{RESET}"
                )
                done = False
            if done:
                ok += 1
            else:
                fail += 1
    except KeyboardInterrupt:  # Ctrl+C stops the whole batch
        fail = len(targets) - ok - skipped
    refresh_installed()  # keep the menu's installed-count accurate
    print(hr(78))
    print(
        f"  {GREEN}Succeeded:{RESET} {WHITE}{ok}{RESET}   {RED}Failed/Manual:{RESET} {WHITE}{fail}{RESET}"
        + (f"   {GRAY}Already installed:{RESET} {WHITE}{skipped}{RESET}" if skipped else "")
    )
    print(hr(78))
    wait_for_quit("type quit to continue", rule=False)


def install_all_tools() -> None:
    """Info -> [A]: list every missing tool, confirm, then install them all."""
    wipe_terminal()
    installed, missing = get_installed_stats()
    print()
    print(f"  {WHITE}{BOLD}MIXONTOOL BULK INSTALLER (ALL 27 TOOLS){RESET}")
    print(hr(78))
    print(
        f"  {WHITE}Installed:{RESET} {BLUE}{installed}/{len(TOOLS_27)}{RESET}    "
        f"{WHITE}Missing:{RESET} {YELLOW}{len(missing)}{RESET}"
    )
    print(hr(78))
    if not missing:
        print(f"\n  {GREEN}[+] All 27 tools already installed!{RESET}\n")
        wait_for_quit()
        return
    for code, item, cmd in missing:
        print(
            f"   {BLUE}|-{RESET} {WHITE}{'[' + str(int(code)) + ']':<5}{RESET}{WHITE}{item['name']:<14}{RESET} {GRAY}({cmd[:46]}){RESET}"
        )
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
