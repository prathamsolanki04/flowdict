"""Provider registry.

`create_provider` is the only entry point the rest of the app uses; it
keeps provider selection driven purely by settings.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from flowdict.providers.base import ProviderError, STTProvider
from flowdict.providers.local_whisper import LocalWhisperProvider
from flowdict.providers.mock import MockProvider
from flowdict.providers.openai_api import OpenAIProvider

if TYPE_CHECKING:  # pragma: no cover - typing only
    from flowdict.config import Settings

REGISTRY: dict[str, type[STTProvider]] = {
    cls.name: cls
    for cls in (LocalWhisperProvider, OpenAIProvider, MockProvider)
}


def create_provider(settings: "Settings") -> STTProvider:
    """Instantiate the provider named in settings (falls back to local)."""
    cls = REGISTRY.get(settings.provider, LocalWhisperProvider)
    return cls(settings)


def provider_choices(settings: "Settings") -> list[tuple[str, str, bool, str]]:
    """Return (key, label, available, detail) for every registered provider."""
    choices = []
    for key, cls in REGISTRY.items():
        try:
            ok, detail = cls(settings).availability()
        except Exception as exc:  # pragma: no cover - defensive
            ok, detail = False, str(exc)
        choices.append((key, cls.label, ok, detail))
    return choices


__all__ = [
    "REGISTRY",
    "ProviderError",
    "STTProvider",
    "create_provider",
    "provider_choices",
]
