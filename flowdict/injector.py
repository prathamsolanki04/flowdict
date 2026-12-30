"""Inserting dictated text into whatever app currently has focus.

Two modes:

* paste  — copy text to the clipboard, send Ctrl+V, then restore the
  user's previous clipboard after a short delay (only if it still holds
  our text). Fast and reliable in almost every app.
* type   — send the text as synthetic keystrokes (Unicode). Slower for
  long texts, but never touches the clipboard.
"""

from __future__ import annotations

import threading
import time
from typing import Callable

from pynput.keyboard import Controller, Key

from flowdict.log import get_logger

log = get_logger()


class InjectionError(RuntimeError):
    """Raised when text could not be delivered to the focused window."""


_controller: Controller | None = None


def _kb() -> Controller:
    global _controller
    if _controller is None:
        _controller = Controller()
    return _controller


def _send_paste() -> None:
    kb = _kb()
    with kb.pressed(Key.ctrl):
        kb.press("v")
        kb.release("v")


def _send_text(text: str) -> None:
    log.debug("typing text directly (%d chars)", len(text))
    _kb().type(text)


def insert_text(text: str, mode: str = "paste",
                restore_delay: float = 0.8) -> None:
    """Deliver `text` to the focused application.

    Raises:
        InjectionError: when the clipboard or keystroke path fails.
    """
    if not text:
        return

    if mode == "type":
        try:
            _send_text(text)
        except Exception as exc:
            raise InjectionError(f"Could not type text: {exc}") from exc
        return

    if mode != "paste":
        raise InjectionError(f"Unknown injection mode: {mode!r}")

    try:
        import pyperclip

        previous = pyperclip.paste()
    except Exception as exc:
        raise InjectionError(f"Clipboard unavailable: {exc}") from exc

    try:
        pyperclip.copy(text)
        # Web-based apps (browsers, Electron chatboxes) often read the
        # clipboard asynchronously — give them a beat before Ctrl+V.
        time.sleep(0.07)
        _send_paste()
    except Exception as exc:
        log.error("paste failed: %s", exc)
        raise InjectionError(f"Could not paste text: {exc}") from exc
    log.debug("paste sent (%d chars)", len(text))

    # Restore the old clipboard shortly after — but only if the app
    # actually took our text (the paste landed) and the user hasn't
    # copied something new in the meantime.
    threading.Timer(
        restore_delay,
        lambda: _restore_clipboard_safe(previous, text, get=pyperclip.paste,
                                        set_=pyperclip.copy),
    ).start()


def _restore_clipboard_safe(previous: str, current: str,
                            get: Callable[[], str],
                            set_: Callable[[str], None]) -> None:
    try:
        if get() == current:
            set_(previous)
    except Exception:
        pass
