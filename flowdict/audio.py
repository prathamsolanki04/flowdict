"""Microphone capture: push-to-talk recording into a float32 waveform.

The input device is selectable (by name) because the Windows *default*
is not always a working microphone — a dead virtual device (webcam,
dock, disconnected headset) silently records pure silence.
"""

from __future__ import annotations

import threading

import numpy as np

from flowdict.log import get_logger

log = get_logger()

SAMPLE_RATE = 16_000  # Whisper's native rate — no resampling needed


class AudioError(RuntimeError):
    """Raised when the microphone cannot be opened or captured."""


def list_input_devices() -> list[tuple[str, int]]:
    """Return [(name, index)] for every device with input channels."""
    try:
        import sounddevice as sd
    except Exception:
        return []
    out = []
    try:
        for i, dev in enumerate(sd.query_devices()):
            if dev["max_input_channels"] > 0:
                out.append((str(dev["name"]), i))
    except Exception:
        return []
    return out


class MicRecorder:
    """Records mono audio while `start()` … `stop()` is active.

    Args:
        device: input device index or exact device name; empty/None
            means "system default".

    Safe to call start/stop from different threads (the Qt main thread
    and the pynput hotkey thread both do).
    """

    def __init__(self, sample_rate: int = SAMPLE_RATE,
                 device: str | int | None = None) -> None:
        self.sample_rate = sample_rate
        self.device = device
        self._lock = threading.Lock()
        self._stream = None
        self._blocks: list[np.ndarray] = []
        self._stream_rate = sample_rate  # actual capture rate (may differ)

    # ------------------------------------------------------------------
    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._stream is not None

    def _resolve_device(self) -> int | None:
        """Map a stored device name to an index (fresh each recording)."""
        if self.device in (None, ""):
            return None
        if isinstance(self.device, int):
            return self.device
        for name, index in list_input_devices():
            if name == self.device:
                return index
        log.warning("configured mic %r not found — using system default",
                    self.device)
        return None

    def start(self) -> None:
        with self._lock:
            if self._stream is not None:
                return
            try:
                import sounddevice as sd
            except Exception as exc:
                raise AudioError(
                    f"sounddevice is not available: {exc}"
                ) from exc

            self._blocks = []
            device_index = self._resolve_device()

            def callback(indata, frames, time_info, status) -> None:
                if status:
                    pass  # overflow/underflow: drop-and-continue is fine
                self._blocks.append(indata.copy())

            rate = self.sample_rate
            last_error: Exception | None = None
            for attempt_rate in (rate, None):  # None → device's own rate
                try:
                    kwargs = {}
                    if attempt_rate is not None:
                        kwargs["samplerate"] = attempt_rate
                    else:
                        dev = sd.query_devices(device_index)
                        kwargs["samplerate"] = int(dev["default_samplerate"])
                        attempt_rate = kwargs["samplerate"]
                    stream = sd.InputStream(
                        channels=1,
                        dtype="float32",
                        device=device_index,
                        callback=callback,
                        **kwargs,
                    )
                    stream.start()
                    self._stream = stream
                    self._stream_rate = attempt_rate
                    label = (sd.query_devices(device_index)["name"]
                             if device_index is not None else "system default")
                    log.info("mic opened: %s @ %d Hz", label, attempt_rate)
                    return
                except Exception as exc:
                    last_error = exc

            self._stream = None
            raise AudioError(
                f"Could not open the microphone: {last_error}. "
                "Check Windows privacy settings (Settings → Privacy → "
                "Microphone), that a mic is connected, and the microphone "
                "chosen in FlowDict's Settings."
            )

    def stop(self) -> np.ndarray:
        """Stop recording and return the captured mono waveform (16 kHz)."""
        with self._lock:
            stream, self._stream = self._stream, None
            blocks, self._blocks = self._blocks, []
            rate = self._stream_rate
        if stream is None:
            return np.zeros(0, dtype=np.float32)
        try:
            stream.stop()
            stream.close()
        except Exception:
            pass
        if not blocks:
            return np.zeros(0, dtype=np.float32)
        audio = np.concatenate(blocks, axis=0)
        if audio.ndim > 1:  # (frames, channels) → mono
            audio = audio.mean(axis=1)
        audio = np.ascontiguousarray(audio, dtype=np.float32)

        if rate and rate != self.sample_rate:
            # Linear resample to Whisper's 16 kHz.
            duration = audio.size / float(rate)
            target_size = int(round(duration * self.sample_rate))
            src_x = np.linspace(0.0, duration, num=audio.size, endpoint=False)
            dst_x = np.linspace(0.0, duration, num=target_size, endpoint=False)
            audio = np.interp(dst_x, src_x, audio).astype(np.float32)
            log.debug("resampled %d Hz → %d Hz", rate, self.sample_rate)
        return audio
