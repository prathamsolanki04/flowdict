"""Application controller: orchestrates hotkey, microphone, provider,
overlay and text insertion.

Threading model:
* pynput hotkey callbacks arrive on the keyboard listener thread and
  only emit Qt signals (thread-safe); the real work runs on the Qt main
  thread via queued connections.
* Transcription runs in a QThread worker so the UI and the hotkey stay
  responsive while a model loads or a request is in flight.
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QThread, QTimer, pyqtSignal

from flowdict.audio import AudioError, MicRecorder
from flowdict.config import Settings, save_settings
from flowdict.hotkey import HotkeyListener
from flowdict.injector import InjectionError, insert_text
from flowdict.log import get_logger
from flowdict.overlay import OverlayWindow
from flowdict.providers import ProviderError, create_provider

if TYPE_CHECKING:  # pragma: no cover - typing only
    from flowdict.providers import STTProvider

log = get_logger()


def play_beep(kind: str = "start") -> None:
    """Short start/stop/error chirp (Windows only, best-effort)."""
    try:
        import winsound

        freq, dur = {
            "start": (880, 90),
            "stop": (620, 90),
            "error": (220, 180),
            "done": (1040, 70),
        }.get(kind, (880, 90))

        def _beep() -> None:
            try:
                winsound.Beep(freq, dur)
            except Exception:
                pass

        threading.Thread(target=_beep, daemon=True).start()
    except ImportError:
        pass  # not Windows — silence is fine


class TranscribeWorker(QThread):
    """Runs provider.transcribe() off the main thread."""

    done = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, provider: "STTProvider", audio, sample_rate: int,
                 language, parent=None) -> None:
        super().__init__(parent)
        self._provider = provider
        self._audio = audio
        self._sample_rate = sample_rate
        self._language = language

    def run(self) -> None:  # pragma: no cover - exercised at runtime
        try:
            text = self._provider.transcribe(
                self._audio, self._sample_rate, self._language
            )
        except ProviderError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # defensive: never crash the app
            self.failed.emit(f"Unexpected transcription error: {exc}")
        else:
            self.done.emit(text)


class WarmupWorker(QThread):
    """Pre-loads the model after startup so first dictation is quick."""

    finished_ok = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, provider: "STTProvider", parent=None) -> None:
        super().__init__(parent)
        self._provider = provider

    def run(self) -> None:  # pragma: no cover - exercised at runtime
        try:
            self._provider.warmup()
        except Exception as exc:
            self.failed.emit(str(exc))
        else:
            self.finished_ok.emit()


class Controller(QObject):
    status_changed = pyqtSignal(str)
    settings_requested = pyqtSignal()
    error_occurred = pyqtSignal(str, str)  # title, message

    # emitted from the pynput thread, consumed on the Qt main thread
    _hotkey_down = pyqtSignal()
    _hotkey_up = pyqtSignal()

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.recorder = MicRecorder(device=settings.input_device)
        self.overlay = OverlayWindow()
        self.provider: "STTProvider" = create_provider(settings)
        self.hotkey = HotkeyListener(
            settings.hotkey,
            on_press=self._hotkey_down.emit,
            on_release=self._hotkey_up.emit,
        )

        self._state = "idle"  # idle | recording | processing
        self._worker: TranscribeWorker | None = None
        self._warmup: WarmupWorker | None = None

        # queued connections: run on the Qt main thread
        self._hotkey_down.connect(self._start_recording)
        self._hotkey_up.connect(self._stop_recording)

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    def start(self) -> None:
        try:
            self.hotkey.start()
        except Exception as exc:
            log.error("hotkey registration failed: %s", exc)
            self.status_changed.emit(f"Hotkey failed: {exc}")
            self.error_occurred.emit(
                "Hotkey error",
                f"Could not register {self.settings.hotkey}: {exc}",
            )
        else:
            log.info("FlowDict started — hotkey=%r provider=%s",
                     self.hotkey.combo, self.provider.name)
            self.status_changed.emit(
                f"Ready — hold {self.settings.hotkey.upper()} to dictate"
            )
        # Defer model warm-up so startup stays snappy.
        QTimer.singleShot(1200, self._warmup_provider)

    def shutdown(self) -> None:
        log.info("shutting down")
        try:
            self.hotkey.stop()
        except Exception:
            pass
        if self.recorder.is_recording:
            self.recorder.stop()
        self.overlay.hide_overlay()
        try:
            self.provider.close()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # dictation state machine
    # ------------------------------------------------------------------
    def _start_recording(self) -> None:
        if self._state != "idle":
            log.debug("hotkey pressed but ignored (state=%s)", self._state)
            return  # e.g. still transcribing — ignore the extra press
        try:
            self.recorder.start()
        except AudioError as exc:
            log.error("mic open failed: %s", exc)
            self._fail(str(exc))
            return
        self._state = "recording"
        log.info("recording started")
        self.overlay.show_recording()
        self.status_changed.emit("Recording…")
        if self.settings.play_sounds:
            play_beep("start")

    def _stop_recording(self) -> None:
        if self._state != "recording":
            log.debug("hotkey released but state=%s (not recording)", self._state)
            return
        audio = self.recorder.stop()
        duration = audio.size / float(self.recorder.sample_rate)
        peak = float(abs(audio).max()) if audio.size else 0.0
        log.info("recording stopped: %.2fs, peak level %.4f", duration, peak)
        if self.settings.play_sounds:
            play_beep("stop")

        if audio.size < self.recorder.sample_rate // 4:
            # Under a quarter second: almost certainly a mis-tap.
            log.info("dictation too short (%.2fs) — ignored", duration)
            self._state = "idle"
            self.overlay.hide_overlay()
            self.status_changed.emit(
                f"Ready — hold {self.settings.hotkey.upper()} to dictate"
            )
            return

        if peak < 0.005:
            # Recorded but heard nothing — almost always a mic problem.
            log.warning("audio captured but level near silence "
                        "(peak=%.4f) — wrong/muted microphone?", peak)

        self._state = "processing"
        self.overlay.show_processing()
        self.status_changed.emit("Transcribing…")

        worker = TranscribeWorker(
            self.provider, audio, self.recorder.sample_rate,
            self.settings.language_code, parent=self,
        )
        worker.done.connect(self._on_transcribed)
        worker.failed.connect(self._fail)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    # ------------------------------------------------------------------
    def _on_transcribed(self, text: str) -> None:
        self._worker = None
        log.info("transcription result: %r", text[:200])
        if not text.strip():
            self._state = "idle"
            self.overlay.show_notice(
                "Didn't catch any speech — check your microphone"
            )
            self.status_changed.emit(
                f"Ready — hold {self.settings.hotkey.upper()} to dictate"
            )
            return
        try:
            insert_text(
                text,
                mode=self.settings.injection_mode,
                restore_delay=self.settings.clipboard_restore_delay,
            )
        except InjectionError as exc:
            log.error("insertion failed: %s", exc)
            self._fail(str(exc), copy_to_clipboard=text)
            return

        self._state = "idle"
        words = len(text.split())
        log.info("inserted %d words via %s", words,
                 self.settings.injection_mode)
        self.overlay.show_done(words)
        self.status_changed.emit(
            f"Ready — last dictation: {words} word{'s' if words != 1 else ''}"
        )
        if self.settings.play_sounds:
            play_beep("done")

    def _fail(self, message: str, copy_to_clipboard: str | None = None) -> None:
        log.error("failure: %s", message)
        self._state = "idle"
        self._worker = None
        self.overlay.show_error(message)
        self.status_changed.emit(f"Error: {message}")
        if self.settings.play_sounds:
            play_beep("error")
        if copy_to_clipboard:
            # Text exists but couldn't be delivered — put it on the
            # clipboard so the user can paste it manually.
            try:
                import pyperclip

                pyperclip.copy(copy_to_clipboard)
                message += " (text copied to clipboard)"
            except Exception:
                pass
        self.error_occurred.emit("FlowDict", message)

    # ------------------------------------------------------------------
    def _warmup_provider(self) -> None:
        provider = self.provider
        worker = WarmupWorker(provider, parent=self)
        worker.finished_ok.connect(
            lambda: self._warmup_done(worker, provider, None)
        )
        worker.failed.connect(
            lambda err: self._warmup_done(worker, provider, err)
        )
        worker.finished.connect(worker.deleteLater)
        self._warmup = worker
        worker.start()

    def _warmup_done(self, worker: WarmupWorker, provider, err) -> None:
        if provider is not self.provider:
            return  # user switched providers meanwhile
        self._warmup = None
        if err:
            log.warning("warmup failed: %s", err)
            self.status_changed.emit(f"Model problem: {err}")
        elif self._state == "idle":
            log.info("model warmup complete")
            self.status_changed.emit(
                f"Ready — hold {self.settings.hotkey.upper()} to dictate"
            )

    # ------------------------------------------------------------------
    # settings
    # ------------------------------------------------------------------
    def open_settings(self) -> None:
        self.settings_requested.emit()

    def apply_settings(self, new: Settings) -> None:
        """Persist and hot-apply new settings (no restart needed)."""
        log.info("applying settings: hotkey=%r provider=%s model=%s "
                 "language=%s injection=%s",
                 new.hotkey, new.provider, new.model_size, new.language,
                 new.injection_mode)
        old_hotkey = self.settings.hotkey
        old_provider = self.settings.provider
        old_model = self.settings.model_size
        old_device = self.settings.input_device
        self.settings = new
        try:
            save_settings(new)
        except OSError as exc:
            self.error_occurred.emit("Settings", f"Could not save: {exc}")

        if new.hotkey != old_hotkey:
            try:
                self.hotkey.set_combo(new.hotkey)
            except Exception as exc:
                self.error_occurred.emit("Hotkey", str(exc))

        if new.input_device != old_device:
            self.recorder.device = new.input_device
            log.info("input device → %r", new.input_device or "system default")

        if (new.provider != old_provider) or (
            new.provider == "local_whisper" and new.model_size != old_model
        ):
            old = self.provider
            self.provider = create_provider(new)
            try:
                old.close()
            except Exception:
                pass
            self._warmup_provider()

        if self._state == "idle":
            self.status_changed.emit(
                f"Ready — hold {new.hotkey.upper()} to dictate"
            )
