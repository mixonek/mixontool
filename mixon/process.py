"""Running child processes: foreground tools with Ctrl+C passthrough, captured probes."""

import os
import signal
import subprocess
import sys
from types import FrameType
from typing import Any

from .config import IS_NT
from .log import log


def _sigint_passthrough(signum: int, frame: FrameType | None) -> None:
    """While a child owns the terminal, Ctrl+C belongs to the child only."""


def run_foreground(argv: list[str], **kw: Any) -> int:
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


def exit_code(rc: int) -> int:
    """Exit code as the tool meant it: Windows reports -1 as 4294967295."""
    return rc - (1 << 32) if sys.platform == "win32" and rc >= (1 << 31) else rc


def was_interrupted(rc: int) -> bool:
    """True when exit code `rc` means the process was stopped with Ctrl+C."""
    if IS_NT:
        return rc in (0xC000013A, -1073741510)  # STATUS_CONTROL_C_EXIT
    return rc in (-signal.SIGINT, 128 + signal.SIGINT)


def kill_tree(proc: subprocess.Popen) -> None:
    """Kill a probe process together with everything it started."""
    try:
        if sys.platform == "win32":
            proc.kill()
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, ProcessLookupError):
        try:
            proc.kill()
        except OSError:
            log.debug("could not kill pid %s", proc.pid, exc_info=True)


def capture(argv: list[str], timeout: float) -> tuple[int, str]:
    """Run argv detached from the terminal (no stdin, own process group) and
    return (exit code, stdout+stderr). Kills the whole group on timeout."""
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
    if IS_NT:
        kw["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kw["start_new_session"] = True
    proc = subprocess.Popen(argv, **kw)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except BaseException:
        kill_tree(proc)
        try:
            proc.communicate(timeout=1.0)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            log.debug("probe %s did not exit after kill", argv[0], exc_info=True)
        raise
    return proc.returncode, (out or b"").decode("utf-8", errors="replace")
