"""Paths and constants shared by every module."""

import contextlib
import os
import sys
from pathlib import Path

REPO_URL = "https://github.com/mixonek/mixontool"


def _root() -> Path:
    """Folder of the program: next to mixontool.exe when built, else the project folder."""
    if getattr(sys, "frozen", False):  # PyInstaller build: __file__ is in a temporary folder
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


ROOT = _root()


# All files MIXONTOOL generates (logs, tool output files)
# go into this folder so the repo root stays clean.
FILES_DIR = ROOT / "mixontoolfiles"


# read-only install: run anyway, just without the log / remembered paths
with contextlib.suppress(OSError):
    FILES_DIR.mkdir(exist_ok=True)


LOG_FILE = FILES_DIR / "mixontool_diag.log"


LOG_MAX_BYTES = 512 * 1024


PATHS_FILE = FILES_DIR / "tool_paths.json"


IS_NT = os.name == "nt"
