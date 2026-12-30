"""Settings: a small JSON file stored in %APPDATA%\\FlowDict\\config.json."""

from __future__ import annotations

import dataclasses
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

APP_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "FlowDict"
CONFIG_PATH = APP_DIR / "config.json"

# Built-in language choices offered in the settings UI (ISO 639-1 codes).
LANGUAGES: dict[str, str] = {
    "auto": "Auto-detect",
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "nl": "Dutch",
    "ru": "Russian",
    "uk": "Ukrainian",
    "pl": "Polish",
    "tr": "Turkish",
    "hi": "Hindi",
    "bn": "Bengali",
    "ur": "Urdu",
    "ar": "Arabic",
    "he": "Hebrew",
    "zh": "Chinese",
    "ja": "Japanese",
    "ko": "Korean",
    "vi": "Vietnamese",
    "id": "Indonesian",
    "ta": "Tamil",
    "te": "Telugu",
    "th": "Thai",
}

MODEL_SIZES: dict[str, str] = {
    "tiny": "Tiny (~75 MB, fastest)",
    "base": "Base (~145 MB, balanced)",
    "small": "Small (~480 MB, better)",
    "medium": "Medium (~1.5 GB, best on CPU)",
}

INJECTION_MODES: dict[str, str] = {
    "paste": "Clipboard paste (fast, reliable)",
    "type": "Type directly (no clipboard use)",
}


@dataclass
class Settings:
    hotkey: str = "f8"  # push-to-talk, e.g. "f8", "ctrl+alt+space", "ctrl+win+d"
    provider: str = "local_whisper"  # local_whisper | openai | mock
    model_size: str = "base"
    language: str = "auto"
    injection_mode: str = "paste"
    play_sounds: bool = True
    input_device: str = ""  # mic device name; "" = system default
    openai_api_key: str = ""  # used only by the openai provider
    openai_model: str = "whisper-1"
    clipboard_restore_delay: float = 0.8  # seconds before restoring old clipboard

    # ------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Settings":
        known = {f.name for f in dataclasses.fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})

    @property
    def language_code(self) -> str | None:
        """None means 'let the model auto-detect'."""
        return None if self.language == "auto" else self.language


def load_settings() -> Settings:
    """Read settings from disk, falling back to defaults on any problem."""
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return Settings.from_dict(raw)
    except (OSError, ValueError):
        pass
    return Settings()


def save_settings(settings: Settings) -> None:
    """Persist settings atomically (write temp file, then replace)."""
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(settings.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    tmp.replace(CONFIG_PATH)
