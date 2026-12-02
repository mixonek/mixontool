#!/usr/bin/env python3
"""MIXONTOOL - terminal launcher for security tools.

Run:  python mixontool.py   (or launch.sh / launch.bat)
All the code lives in the mixon/ package next to this file.
"""

import sys

from mixon.app import main
from mixon.term import TERM_SANE

if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.stdout.write("\033[?1049l" + TERM_SANE + "\n")
        sys.stdout.flush()
