"""Diagnostic log: mixontoolfiles/mixontool_diag.log with levels and rotation."""

import logging
import os
from logging.handlers import RotatingFileHandler

from .config import LOG_FILE, LOG_MAX_BYTES

log = logging.getLogger("mixontool")


def setup_logging() -> None:
    """Log to mixontoolfiles/mixontool_diag.log (rotated at 512 KB, one backup).

    Level INFO by default; set MIXONTOOL_DEBUG=1 to also log DEBUG details.
    """
    if log.handlers:
        return
    log.setLevel(logging.DEBUG if os.environ.get("MIXONTOOL_DEBUG") else logging.INFO)
    log.propagate = False
    try:
        handler: logging.Handler = RotatingFileHandler(
            LOG_FILE, maxBytes=LOG_MAX_BYTES, backupCount=1, encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()      # no writable files folder: no log, no crash
    handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)-7s %(message)s",
                                           "%Y-%m-%d %H:%M:%S"))
    log.addHandler(handler)
