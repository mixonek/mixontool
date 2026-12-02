"""Finding tool binaries: PATH, common folders, remembered paths and a bounded disk scan."""

import contextlib
import json
import os
import shutil
import sysconfig
import threading
import time
from collections import deque
from collections.abc import Iterable
from pathlib import Path

from .config import IS_NT, PATHS_FILE
from .log import log
from .tools import TOOLS_27, install_hint

_EXE = ".exe" if IS_NT else ""


# git clones keep the upstream entry script (sqlmap.py, enum4linux.pl, ...)
_SCRIPT_EXTS = () if IS_NT else (".py", ".pl", ".sh")


_SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "__pycache__",
    ".cache",
    ".npm",
    ".rustup",
    ".gradle",
    ".m2",
    ".mozilla",
    ".thunderbird",
    ".vscode",
    ".vscode-server",
    ".Trash",
    "Trash",
    "site-packages",
    "dist-packages",
}


_SCAN_DEPTH = 6


def _fname_key(name: str) -> str:
    return name.lower() if IS_NT else name


def _name_variants(name: str) -> set[str]:
    if IS_NT:
        # every file passes os.access(X_OK) on Windows, so only real executables count
        return {_fname_key(name + _EXE)}
    return {name} | {name + ext for ext in _SCRIPT_EXTS}


def _is_exec_file(path: str | os.PathLike[str]) -> bool:
    try:
        return os.path.isfile(path) and os.access(path, os.X_OK)
    except (OSError, ValueError):
        return False


def _common_bin_dirs() -> list[Path]:
    dirs: list[Path] = []
    if IS_NT:
        pf = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        pf86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        for base in (pf, pf86):
            for sub in ("", "Nmap", "Wireshark", "Metasploit", "Burp Suite", r"Git\usr\bin", r"Git\bin"):
                dirs.append(Path(base) / sub)
        la = os.environ.get("LOCALAPPDATA", "")
        if la:
            dirs.append(Path(la) / "Programs")
            dirs.append(Path(la) / "Programs" / "BurpSuiteCommunity")
            dirs.append(Path(la) / "Microsoft" / "WinGet" / "Links")  # winget portable apps
        dirs.append(Path.home() / ".local" / "bin")  # pipx
        dirs.append(Path.home() / "scoop" / "shims")
        dirs.append(Path(r"C:\ProgramData\chocolatey\bin"))
        dirs.append(Path(os.environ.get("SYSTEMDRIVE", "C:") + "\\") / "metasploit-framework" / "bin")
    else:
        dirs += [
            Path(p)
            for p in (
                "/usr/bin",
                "/usr/local/bin",
                "/bin",
                "/sbin",
                "/usr/sbin",
                "/usr/local/sbin",
                "/snap/bin",
                "/opt/metasploit-framework/bin",
            )
        ]
        for home in _home_dirs():
            dirs.append(home / ".local" / "bin")
            dirs.append(home / "go" / "bin")
            dirs.append(home / ".cargo" / "bin")
    # where pip / pipx put console scripts (sherlock, sqlmap, theHarvester, netexec)
    for scheme in (None, f"{os.name}_user"):
        try:
            p = sysconfig.get_path("scripts", scheme) if scheme else sysconfig.get_path("scripts")
        except (KeyError, ValueError):
            p = None
        if p and Path(p) not in dirs:
            dirs.append(Path(p))
    return dirs


def _home_dirs() -> list[Path]:
    homes = [Path.home()]
    # started with sudo: also look in the invoking user's home
    sudo_user = os.environ.get("SUDO_USER")
    if sudo_user and not IS_NT:
        h = Path(os.path.expanduser(f"~{sudo_user}"))
        if h.is_absolute() and h not in homes:
            homes.append(h)
    return homes


def _scan_roots() -> list[Path]:
    if IS_NT:
        raw = _home_dirs() + [
            Path(os.environ[v])
            for v in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)")
            if os.environ.get(v)
        ]
    else:
        # home first: tools cloned from GitHub live there; /usr is huge and mostly
        # already covered by PATH, so it goes last in the time budget
        raw = [*_home_dirs(), Path("/opt"), Path("/usr/local"), Path("/snap"), Path("/usr")]
    roots: list[Path] = []
    for r in raw:
        try:
            r = r.resolve()
        except (OSError, RuntimeError):
            continue
        if not r.is_dir():
            continue
        if any(r == x or x in r.parents for x in roots):
            continue
        roots.append(r)
    return roots


def deep_scan(names: list[str], budget: float = 6.0) -> dict[str, str]:
    """One breadth-first walk that locates many binaries at once (time-bounded).

    Returns {binary name: path}.
    """
    wanted: dict[str, str] = {}
    for n in names:
        for v in _name_variants(n):
            wanted.setdefault(v, n)
    found: dict[str, str] = {}
    logical = set(wanted.values())
    if not logical:
        return found
    roots = _scan_roots()
    root_set = {str(r) for r in roots}
    deadline = time.monotonic() + budget
    for root in roots:
        queue = deque([(str(root), 0)])
        while queue:
            if time.monotonic() > deadline or len(found) >= len(logical):
                return found
            d, depth = queue.popleft()
            try:
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                if (
                                    depth < _SCAN_DEPTH
                                    and e.name not in _SKIP_DIRS
                                    and e.path not in root_set
                                ):
                                    queue.append((e.path, depth + 1))
                                continue
                            name = wanted.get(_fname_key(e.name))
                            if name and name not in found and e.is_file() and os.access(e.path, os.X_OK):
                                found[name] = e.path
                        except OSError:
                            continue
            except OSError:
                continue
    return found


# Paths found outside PATH (disk scan) are remembered in mixontoolfiles/,
# so such tools show as installed in the menu on every launch.
_KNOWN_LOCK = threading.RLock()


_KNOWN: dict[str, str] | None = None


def _valid_known(name: str, path: str) -> bool:
    return (
        isinstance(path, str)
        and os.path.isabs(path)
        and _fname_key(os.path.basename(path)) in _name_variants(name)
        and _is_exec_file(path)
    )


def _known_paths() -> dict[str, str]:
    global _KNOWN
    with _KNOWN_LOCK:
        if _KNOWN is None:
            data = {}
            try:
                raw = json.loads(PATHS_FILE.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    data = {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, str)}
            except FileNotFoundError:
                pass  # first run: nothing remembered yet
            except (OSError, ValueError):
                log.warning(
                    "%s is unreadable, starting with no remembered paths", PATHS_FILE.name, exc_info=True
                )
            _KNOWN = data
        return _KNOWN


def _save_known() -> None:
    with _KNOWN_LOCK:
        data = dict(_known_paths())
        tmp = PATHS_FILE.with_name(PATHS_FILE.name + ".tmp")
        try:
            tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
            os.replace(tmp, PATHS_FILE)
        except OSError:
            log.warning("could not save %s", PATHS_FILE.name, exc_info=True)
            with contextlib.suppress(OSError):
                tmp.unlink()


def remember_paths(hits: dict[str, str]) -> None:
    """Store tool paths found by the disk scan so the next start finds them at once."""
    with _KNOWN_LOCK:
        known = _known_paths()
        changed = False
        for name, path in hits.items():
            if known.get(name) != path and _valid_known(name, path):
                known[name] = path
                changed = True
        if changed:
            _save_known()


def _forget_path(name: str) -> None:
    with _KNOWN_LOCK:
        if _known_paths().pop(name, None) is not None:
            _save_known()


def find_binary(candidates: list[str], deep: bool = False) -> str | None:
    # 1) PATH
    """Full path of the first of `candidates` found, or None.

    Order: PATH, common install folders, remembered paths, then (only with
    `deep`) a time-bounded scan of the disk."""
    for name in candidates:
        found = shutil.which(name)
        if found:
            return found
    # 2) common install locations
    exts = (".exe", ".bat", ".cmd") if IS_NT else ("",)
    for d in _common_bin_dirs():
        for name in candidates:
            for ext in exts:
                cand = d / f"{name}{ext}"
                if _is_exec_file(cand):
                    return str(cand)
    # 3) paths found by an earlier disk scan
    known = _known_paths()
    for name in candidates:
        p = known.get(name)
        if p:
            if _valid_known(name, p):
                return p
            _forget_path(name)
    # 4) full-machine scan (only when explicitly requested)
    if deep:
        hits = deep_scan(candidates, budget=3.0)
        if hits:
            remember_paths(hits)
            for name in candidates:
                if name in hits:
                    return hits[name]
    return None


# Codes of the tools that are installed. The menu reads it on every redraw, so
# it is kept in memory; it is replaced atomically, so threads never see a
# half-updated set.
_installed: frozenset[str] = frozenset()
_installed_lock = threading.Lock()


def installed_codes() -> frozenset[str]:
    """Codes ("01".."27") of the tools currently known to be installed."""
    return _installed


def set_installed(codes: Iterable[str]) -> None:
    """Replace the whole set of installed tool codes."""
    global _installed
    _installed = frozenset(codes)


def mark_installed(code: str, present: bool) -> None:
    """Add or remove one tool code."""
    global _installed
    with _installed_lock:
        _installed = _installed | {code} if present else _installed - {code}


def refresh_installed() -> frozenset[str]:
    """Re-check which tools are installed (fast checks, no disk scan)."""
    set_installed(c for c, item in TOOLS_27.items() if find_binary(item["bins"]))
    return installed_codes()


def background_discovery(budget: float) -> None:
    """Fast check, then a disk scan for whatever is still missing (runs at start)."""
    try:
        refresh_installed()
        have = installed_codes()
        missing = [b for c, item in TOOLS_27.items() if c not in have for b in item["bins"]]
        if missing:
            hits = deep_scan(missing, budget)
            if hits:
                remember_paths(hits)
                refresh_installed()
    except Exception as exc:  # never let discovery break the UI
        log.error("background discovery failed: %r", exc, exc_info=True)


def get_installed_stats() -> tuple[int, list[tuple[str, dict, str]]]:
    """(number installed, [(code, item, install command) for every missing tool])."""
    have = refresh_installed()
    installed = 0
    missing: list[tuple[str, dict, str]] = []
    for code in sorted(TOOLS_27):
        item = TOOLS_27[code]
        if code in have:
            installed += 1
        else:
            missing.append((code, item, install_hint(item, code)))
    return installed, missing
