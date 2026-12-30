"""Cloud transcription via the OpenAI audio API (pluggable, key required).

Implemented with the standard library only — no `openai` package needed.
The key comes from settings (`openai_api_key`) or the OPENAI_API_KEY
environment variable.
"""

from __future__ import annotations

import io
import json
import os
import uuid
import wave
from typing import TYPE_CHECKING

import numpy as np

from flowdict.providers.base import ProviderError, STTProvider

if TYPE_CHECKING:  # pragma: no cover - typing only
    from flowdict.config import Settings

TRANSCRIPTIONS_URL = "https://api.openai.com/v1/audio/transcriptions"


def _audio_to_wav_bytes(audio: np.ndarray, sample_rate: int) -> bytes:
    """Encode float32 [-1, 1] mono audio as 16-bit PCM WAV."""
    pcm = np.clip(audio, -1.0, 1.0)
    pcm = (pcm * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


class OpenAIProvider(STTProvider):
    name = "openai"
    label = "OpenAI Whisper (cloud)"

    def _api_key(self) -> str:
        key = (self.settings.openai_api_key or "").strip() or os.environ.get(
            "OPENAI_API_KEY", ""
        ).strip()
        if not key:
            raise ProviderError(
                "No OpenAI API key set. Add one in Settings, or set the "
                "OPENAI_API_KEY environment variable."
            )
        return key

    # ------------------------------------------------------------------
    def availability(self) -> tuple[bool, str]:
        key = (self.settings.openai_api_key or "").strip() or os.environ.get(
            "OPENAI_API_KEY", ""
        ).strip()
        if key:
            return True, "Ready — audio is sent to OpenAI when you dictate"
        return False, "Needs an API key (Settings → API key)"

    def transcribe(self, audio: np.ndarray, sample_rate: int,
                   language: str | None = None) -> str:
        if audio.size == 0:
            return ""
        key = self._api_key()
        wav = _audio_to_wav_bytes(audio, sample_rate)

        boundary = uuid.uuid4().hex
        fields: list[tuple[str, str]] = [("model", self.settings.openai_model)]
        if language:
            fields.append(("language", language))

        parts: list[bytes] = []
        for name, value in fields:
            parts.append(
                (
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                    f"{value}\r\n"
                ).encode()
            )
        parts.append(
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; '
                'filename="speech.wav"\r\n'
                "Content-Type: audio/wav\r\n\r\n"
            ).encode()
        )
        parts.append(wav)
        parts.append(b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        body = b"".join(parts)

        import urllib.error
        import urllib.request

        request = urllib.request.Request(
            TRANSCRIPTIONS_URL,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            raise ProviderError(
                f"OpenAI API error {exc.code}: {detail or exc.reason}"
            ) from exc
        except Exception as exc:
            raise ProviderError(
                f"Could not reach the OpenAI API (network error): {exc}"
            ) from exc

        text = str(payload.get("text", "")).strip()
        return text
