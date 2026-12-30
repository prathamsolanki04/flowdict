"""Local speech recognition with faster-whisper (CTranslate2).

Everything runs on this machine: the model is downloaded once from
Hugging Face on first use, then works fully offline.
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

import numpy as np

from flowdict.providers.base import ProviderError, STTProvider

if TYPE_CHECKING:  # pragma: no cover - typing only
    from faster_whisper import WhisperModel

# Cache loaded models by size so switching sizes in settings reloads once,
# and repeated dictations never pay the load cost twice.
_MODELS: dict[str, "WhisperModel"] = {}
_MODELS_LOCK = threading.Lock()


class LocalWhisperProvider(STTProvider):
    name = "local_whisper"
    label = "Local Whisper (offline)"

    def __init__(self, settings) -> None:
        super().__init__(settings)
        self._import_error: str | None = None
        try:
            import faster_whisper  # noqa: F401  (probe import cost early)
        except ImportError as exc:  # pragma: no cover - env dependent
            self._import_error = (
                "faster-whisper is not installed. Run: pip install faster-whisper"
            )
            del exc

    # ------------------------------------------------------------------
    def _model(self) -> "WhisperModel":
        if self._import_error:
            raise ProviderError(self._import_error)
        size = self.settings.model_size
        with _MODELS_LOCK:
            model = _MODELS.get(size)
            if model is None:
                try:
                    from faster_whisper import WhisperModel

                    # device/compute_type "auto" picks CUDA when present
                    # and falls back to CPU otherwise.
                    model = WhisperModel(size, device="auto", compute_type="auto")
                except Exception as exc:  # download / runtime failures
                    raise ProviderError(
                        f"Could not load the Whisper '{size}' model: {exc}"
                    ) from exc
                _MODELS[size] = model
        return model

    # ------------------------------------------------------------------
    def availability(self) -> tuple[bool, str]:
        if self._import_error:
            return False, self._import_error
        import os

        # Heuristic: faster-whisper caches models under the HF cache dir.
        cache = os.environ.get(
            "HF_HOME", os.path.join(os.path.expanduser("~"), ".cache", "huggingface")
        )
        hub = os.path.join(cache, "hub")
        downloaded = os.path.isdir(hub) and any(
            name.startswith("models--Systran--faster-whisper-")
            for name in os.listdir(hub)
        )
        if downloaded:
            return True, f"Ready — model '{self.settings.model_size}' cached"
        return True, (
            f"Model '{self.settings.model_size}' downloads on first dictation "
            "(one-time, needs internet)"
        )

    def warmup(self) -> None:
        try:
            self._model()
        except ProviderError:
            pass  # warm-up is best-effort; real errors surface on dictation

    # ------------------------------------------------------------------
    def transcribe(self, audio: np.ndarray, sample_rate: int,
                   language: str | None = None) -> str:
        if audio.size == 0:
            return ""
        # Sanity: refuse garbage input early with a clear message.
        if audio.dtype != np.float32:
            audio = audio.astype(np.float32, copy=False)

        model = self._model()
        try:
            segments, _info = model.transcribe(
                audio,
                language=language,
                beam_size=5,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 400},
                condition_on_previous_text=False,
            )
            parts = [seg.text.strip() for seg in segments]
        except Exception as exc:
            raise ProviderError(f"Transcription failed: {exc}") from exc

        text = " ".join(p for p in parts if p).strip()
        return text

    def close(self) -> None:
        with _MODELS_LOCK:
            _MODELS.clear()
