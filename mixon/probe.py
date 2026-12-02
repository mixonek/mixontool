"""Checking that a found tool really runs and reading its version."""

import re
import subprocess
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor

from .discovery import find_binary
from .process import capture
from .tools import TOOLS_27, install_hint

_OUT_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-Z\\-_]")


_VERSION_RE = re.compile(r"\d+\.\d+")


# output that means "the binary exists but is broken" (not a real version/help text)
_BROKEN_RE = re.compile(
    r"error while loading shared libraries|Traceback \(most recent call last\)|"
    r"ModuleNotFoundError|ImportError: |No module named|bad interpreter|"
    r"cannot execute binary|Exec format error|: command not found",
    re.I,
)


def extract_version_line(output: str) -> str:
    """The most useful line of a --version / --help output (max 46 chars)."""
    lines = [ln.strip() for ln in _OUT_ANSI_RE.sub("", output).splitlines() if ln.strip()]
    for ln in lines[:12]:  # prefer a line that actually carries a version
        if _VERSION_RE.search(ln):
            return ln[:46]
    return lines[0][:46] if lines else "OK"


def probe_tool(code: str, item: dict, deep: bool = False, path: str | None = None) -> dict:
    """Find a tool and check that it really runs.

    "working" is True (it answered its version/help call), False (missing or
    broken) or None (found but not verified: GUI/slow tools are not launched,
    or the check timed out).
    """
    path = path or find_binary(item["bins"], deep=deep)
    hint = install_hint(item, code)
    base = {"code": code, "name": item["name"], "label": item["label"], "hint": hint, "path": path}
    if not path:
        return {**base, "installed": False, "working": False, "version": "not installed"}
    ver_args = item.get("ver_args", ["--version"])
    if ver_args is None:  # GUI / interactive / slow tool: don't launch it
        return {**base, "installed": True, "working": None, "version": "installed (not launched)"}
    try:
        rc, combined = capture([path, *list(ver_args)], timeout=4.0)
    except subprocess.TimeoutExpired:
        return {**base, "installed": True, "working": None, "version": "present (timeout on check)"}
    except (OSError, ValueError) as exc:
        return {**base, "installed": True, "working": False, "version": f"os_error: {exc}"}
    broken = rc in (126, 127) or rc < 0 or bool(_BROKEN_RE.search(combined))
    working = bool(combined.strip()) and not broken
    return {
        **base,
        "installed": True,
        "working": working,
        "version": extract_version_line(combined) if working else f"err(exit={rc})",
    }


def probe_many(targets: Mapping[str, str | None], deep: bool = False) -> dict[str, dict]:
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
