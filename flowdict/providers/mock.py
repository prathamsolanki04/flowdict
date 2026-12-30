"""Offline mock provider: no model, no network.

Used to exercise the whole hotkey → record → insert pipeline (and the
UI) without downloading anything.
"""

from __future__ import annotations

import numpy as np

from flowdict.providers.base import STTProvider


class MockProvider(STTProvider):
    name = "mock"
    label = "Mock (no model, for testing)"

    def transcribe(self, audio: np.ndarray, sample_rate: int,
                   language: str | None = None) -> str:
        duration = audio.size / float(sample_rate or 1)
        return (
            f"[mock transcription: {duration:.1f}s of audio captured]"
        )

    def availability(self) -> tuple[bool, str]:
        return True, "Ready — returns placeholder text"
