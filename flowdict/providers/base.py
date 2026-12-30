"""Speech-to-text provider interface.

Providers are deliberately small: raw audio in, text out. The rest of the
app never knows (or cares) whether transcription happens locally or in
the cloud — that is what makes the stack pluggable.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:  # pragma: no cover - typing only
    from flowdict.config import Settings


class ProviderError(RuntimeError):
    """Raised when a provider cannot transcribe (bad audio, missing
    dependency, network failure...). The UI shows the message."""


class STTProvider(ABC):
    """Base class for all transcription backends."""

    #: machine id used in settings ("local_whisper", "openai", "mock")
    name: str = "base"
    #: human-readable name shown in the settings UI
    label: str = "Base provider"

    def __init__(self, settings: "Settings") -> None:
        self.settings = settings

    @abstractmethod
    def transcribe(self, audio: np.ndarray, sample_rate: int,
                   language: str | None = None) -> str:
        """Turn a float32 mono waveform into text.

        Args:
            audio: 1-D float32 array in [-1.0, 1.0].
            sample_rate: Hz (FlowDict always records at 16 kHz).
            language: ISO 639-1 code, or None to auto-detect.

        Returns:
            The transcribed text (may be empty for silence).

        Raises:
            ProviderError: on any failure worth showing to the user.
        """

    def availability(self) -> tuple[bool, str]:
        """Return (usable, detail). Detail doubles as a status line."""
        return True, "Ready"

    def warmup(self) -> None:
        """Pre-load models/resources so the first dictation is fast."""

    def close(self) -> None:
        """Release resources (optional)."""
