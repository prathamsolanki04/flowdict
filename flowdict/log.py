"""Central logging to %APPDATA%\\FlowDict\\flowdict.log.

Everything the controller does (hotkey events, recording, transcription,
insertion, errors) lands here — this is the first place to look when
dictation misbehaves. The file rotates once it passes ~300 KB.
"""

from __future__ import annotations

import logging
from pathlib import Path

from flowdict.config import APP_DIR

LOG_PATH = APP_DIR / "flowdict.log"
_MAX_BYTES = 300_000

_logger: logging.Logger | None = None


def get_logger() -> logging.Logger:
    global _logger
    if _logger is None:
        logger = logging.getLogger("flowdict")
        logger.setLevel(logging.DEBUG)
        handler: logging.Handler
        try:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            if LOG_PATH.exists() and LOG_PATH.stat().st_size > _MAX_BYTES:
                old = APP_DIR / "flowdict.old.log"
                old.unlink(missing_ok=True)
                LOG_PATH.replace(old)
            handler = logging.FileHandler(LOG_PATH, encoding="utf-8")
        except OSError:
            handler = logging.StreamHandler()  # fall back to console
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
        )
        logger.addHandler(handler)
        logger.propagate = False
        _logger = logger
    return _logger
