"""Global push-to-talk hotkey via a low-level keyboard listener.

We roll our own combo matching (instead of pynput's GlobalHotKeys)
because push-to-talk needs both press *and* release events:

    press  → all combo keys held  → on_press callback (start recording)
    release→ any combo key lifted → on_release callback (stop recording)

Combo syntax (settings `hotkey`): "+".join(tokens), case-insensitive.
Examples: "f8", "ctrl+alt+space", "ctrl+shift+d", "win+.", "caps_lock".
"""

from __future__ import annotations

import threading
from typing import Callable

# Aliases accepted in the settings string → canonical modifier names.
_MODIFIER_ALIASES = {
    "ctrl": "ctrl", "control": "ctrl",
    "alt": "alt",
    "shift": "shift",
    "win": "win", "windows": "win", "super": "win", "cmd": "win",
    "meta": "win",
}


class HotkeyError(ValueError):
    """Raised for an unparsable hotkey string."""


def parse_combo(combo: str) -> list[str]:
    """'Ctrl+Alt+Space' → ['ctrl', 'alt', 'space'] (validated)."""
    tokens = [t.strip().lower() for t in combo.split("+") if t.strip()]
    if not tokens:
        raise HotkeyError(f"Empty hotkey: {combo!r}")
    parsed: list[str] = []
    for token in tokens:
        if token in _MODIFIER_ALIASES:
            parsed.append(_MODIFIER_ALIASES[token])
        elif len(token) == 1 and token.isalnum():
            parsed.append(token)
        elif token == "space" or token.startswith("f") and token[1:].isdigit():
            parsed.append(token)
        elif token in ("tab", "enter", "return", "esc", "escape",
                       "backspace", "delete", "up", "down", "left", "right",
                       "home", "end", "page_up", "page_down", "insert",
                       "caps_lock", "minus", "equal", "comma", "period",
                       "slash", "backslash", "semicolon", "apostrophe",
                       "bracket_left", "bracket_right", "grave"):
            parsed.append({"return": "enter", "esc": "escape",
                           "pageup": "page_up", "pagedown": "page_down"}
                          .get(token, token))
        else:
            raise HotkeyError(f"Unknown key in hotkey {combo!r}: {token!r}")
    # de-duplicate while keeping order
    seen: set[str] = set()
    out = []
    for t in parsed:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _event_token(key) -> str | None:
    """Map a pynput key event to a comparable token ('ctrl_l', 'a', 'f8')."""
    from pynput.keyboard import Key, KeyCode

    if isinstance(key, Key):
        name = key.name  # e.g. ctrl_l, cmd_r, space, f8
        if name in ("cmd", "cmd_l", "cmd_r"):
            return "win"
        if name in ("ctrl_l", "ctrl_r"):
            return "ctrl"
        if name in ("alt_l", "alt_r"):
            return "alt"
        if name in ("shift_l", "shift_r"):
            return "shift"
        if name == "enter":
            return "enter"
        if name == "escape":
            return "escape"
        return name
    if isinstance(key, KeyCode):
        if key.char:
            return key.char.lower()
        if key.vk is not None:  # fallback: try named keys by vk
            return None
    return None


def _covers(held: set[str], combo: list[str]) -> bool:
    """True when every combo token is currently held."""
    return all(token in held for token in combo)


class HotkeyListener:
    """Runs pynput's listener thread and fires start/stop callbacks."""

    def __init__(self, combo: str,
                 on_press: Callable[[], None],
                 on_release: Callable[[], None]) -> None:
        self._combo_tokens = parse_combo(combo)
        self._on_press = on_press
        self._on_release = on_release
        self._held: set[str] = set()
        self._active = False  # combo currently triggered recording
        self._lock = threading.Lock()
        self._listener = None

    # ------------------------------------------------------------------
    @property
    def combo(self) -> str:
        return "+".join(self._combo_tokens)

    @property
    def running(self) -> bool:
        return self._listener is not None and self._listener.running

    def set_combo(self, combo: str) -> None:
        """Swap the combo live (restarts the listener if running)."""
        tokens = parse_combo(combo)
        was_running = self.running
        if was_running:
            self.stop()
        self._combo_tokens = tokens
        self._held.clear()
        self._active = False
        if was_running:
            self.start()

    # ------------------------------------------------------------------
    def start(self) -> None:
        if self.running:
            return
        from pynput import keyboard

        self._listener = keyboard.Listener(
            on_press=self._handle_press,
            on_release=self._handle_release,
        )
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        listener, self._listener = self._listener, None
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass
        with self._lock:
            self._held.clear()
            self._active = False

    # ------------------------------------------------------------------
    def _handle_press(self, key) -> None:
        token = _event_token(key)
        if token is None:
            return
        with self._lock:
            self._held.add(token)
            if not self._active and _covers(self._held, self._combo_tokens):
                self._active = True
                fire = self._on_press
            else:
                fire = None
        if fire:
            fire()

    def _handle_release(self, key) -> None:
        token = _event_token(key)
        if token is not None:
            with self._lock:
                self._held.discard(token)
                # Stop as soon as any combo key is lifted — the natural
                # feel for push-to-talk with modifier combos.
                was_active = self._active
                still_held = _covers(self._held, self._combo_tokens)
                if was_active and not still_held:
                    self._active = False
                    fire = self._on_release
                else:
                    fire = None
        else:
            fire = None
        if fire:
            fire()
