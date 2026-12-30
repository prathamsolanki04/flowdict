"""Offline self-checks for FlowDict (no microphone, no GUI needed).

Run:  python main.py --selftest
      python main.py --selftest --speech   (also downloads the Whisper
                                            model and transcribes a
                                            synthetic sentence)
"""

from __future__ import annotations

import argparse
import io
import sys
import wave

import numpy as np

PASS = 0
FAIL = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"  [ok]   {name}" + (f" — {detail}" if detail else ""))
    else:
        FAIL += 1
        print(f"  [FAIL] {name}" + (f" — {detail}" if detail else ""))


def test_config() -> None:
    print("config:")
    from flowdict.config import Settings, load_settings

    s = Settings(hotkey="ctrl+alt+space", model_size="small", language="de")
    restored = Settings.from_dict(s.to_dict())
    check("settings round-trip", restored == s)

    loaded = load_settings()  # must never raise, even if file is broken
    check("load_settings never raises", isinstance(loaded, Settings))

    check("language_code auto → None", Settings().language_code is None)
    check("language_code de → 'de'",
          Settings(language="de").language_code == "de")


def test_hotkey() -> None:
    print("hotkey:")
    from flowdict.hotkey import HotkeyError, parse_combo

    check("f8", parse_combo("f8") == ["f8"])
    check("Ctrl+Alt+Space",
          parse_combo("Ctrl+Alt+Space") == ["ctrl", "alt", "space"])
    check("ctrl+win+d", parse_combo("ctrl+win+d") == ["ctrl", "win", "d"])
    check("dedupe", parse_combo("ctrl+ctrl+a") == ["ctrl", "a"])
    try:
        parse_combo("not-a-key")
    except HotkeyError:
        check("invalid combo raises", True)
    else:
        check("invalid combo raises", False, "no exception raised")


def test_providers() -> None:
    print("providers:")
    from flowdict.config import Settings
    from flowdict.providers import REGISTRY, create_provider

    settings = Settings()
    for key in REGISTRY:
        provider = create_provider(
            Settings(provider=key)
        )
        ok, detail = provider.availability()
        check(f"provider {key} constructs", True, detail if not ok else "")
        check(f"provider {key} name matches",
              provider.name == key)

    # mock end-to-end (no model, no network)
    mock = create_provider(Settings(provider="mock"))
    audio = np.zeros(32000, dtype=np.float32)  # 2 s of silence
    text = mock.transcribe(audio, 16000, None)
    check("mock transcribes", "2.0s" in text, text)

    # openai wav encoding
    from flowdict.providers.openai_api import _audio_to_wav_bytes

    pcm = _audio_to_wav_bytes(np.zeros(16000, dtype=np.float32), 16000)
    with wave.open(io.BytesIO(pcm), "rb") as wf:
        check("wav encoding", wf.getframerate() == 16000
              and wf.getnchannels() == 1 and wf.getnframes() == 16000)

    # missing key → clear error, not a crash
    from flowdict.providers import ProviderError
    from flowdict.providers.openai_api import OpenAIProvider

    try:
        OpenAIProvider(Settings(provider="openai")).transcribe(
            np.zeros(1600, dtype=np.float32), 16000
        )
    except ProviderError as exc:
        check("openai without key raises ProviderError",
              "key" in str(exc).lower(), str(exc)[:60])
    else:
        check("openai without key raises ProviderError", False)


def test_hotkey_listener() -> None:
    print("hotkey listener:")
    from pynput.keyboard import Key, KeyCode

    from flowdict.hotkey import HotkeyListener

    # --- deterministic: feed key events straight into the handlers ---
    events: list[str] = []
    hl = HotkeyListener(
        "ctrl+alt+space",
        on_press=lambda: events.append("down"),
        on_release=lambda: events.append("up"),
    )
    hl._handle_press(Key.ctrl_l)
    hl._handle_press(Key.alt_l)
    check("combo not complete until last key", events == [], str(events))
    hl._handle_press(Key.space)
    check("full combo fires press", events == ["down"], str(events))
    hl._handle_press(KeyCode(char="a"))  # unrelated key while active
    check("extra key ignored", events == ["down"], str(events))
    hl._handle_release(Key.space)
    check("release of combo key fires release", events == ["down", "up"],
          str(events))
    hl._handle_release(Key.ctrl_l)
    hl._handle_release(Key.alt_l)
    check("stays idle after combo fully released", events == ["down", "up"],
          str(events))

    # --- synthetic events through the real pynput hook ---------------
    import time as _time

    from pynput.keyboard import Controller

    events2: list[str] = []
    hl2 = HotkeyListener(
        "f8",
        on_press=lambda: events2.append("down"),
        on_release=lambda: events2.append("up"),
    )
    try:
        hl2.start()
        _time.sleep(0.4)
        kb = Controller()
        kb.press(Key.f8)
        _time.sleep(0.15)
        kb.release(Key.f8)
        _time.sleep(0.4)
    finally:
        hl2.stop()
    check("real hook sees (synthetic) F8 press+release",
          events2 == ["down", "up"], str(events2))


def test_audio_shape() -> None:
    print("audio:")
    from flowdict.audio import SAMPLE_RATE, MicRecorder

    rec = MicRecorder()
    check("sample rate 16k", SAMPLE_RATE == 16000)
    check("stop without start → empty",
          rec.stop().size == 0 and rec.stop().dtype == np.float32)
    check("not recording initially", not rec.is_recording)


def test_gui_shapes() -> None:
    """Construct every widget headless to catch import/API errors."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    print("gui (offscreen):")
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])

    from flowdict.controller import Controller
    from flowdict.config import Settings
    from flowdict.overlay import OverlayWindow
    from flowdict.settings_ui import KeyCaptureDialog, SettingsDialog
    from flowdict.tray import build_icon

    controller = Controller(Settings(provider="mock"))
    check("controller constructs", True)

    overlay = OverlayWindow()
    overlay.show_recording()
    overlay.show_processing()
    overlay.show_error("test")
    overlay.hide_overlay()
    check("overlay states work", True)

    dialog = KeyCaptureDialog("f8")
    dialog.close()
    check("key capture dialog builds", True)

    win = SettingsDialog(Settings(provider="mock"), controller)
    win.close()
    check("settings dialog builds", True)

    check("tray icon builds", not build_icon().isNull())
    controller.shutdown()


def test_speech_roundtrip() -> None:
    """Optional: synthesize speech with Windows SAPI and transcribe it."""
    print("speech round-trip (downloads model on first run):")
    if sys.platform != "win32":
        check("windows speech test", False, "Windows only")
        return

    sentence = "Hello FlowDict, this is a dictation test."
    wav_path = _synthesize(sentence)
    if wav_path is None:
        check("speech synthesis", False, "SAPI synthesis failed")
        return
    check("speech synthesis", True, wav_path)

    import numpy as np

    with wave.open(wav_path, "rb") as wf:
        rate = wf.getframerate()
        channels = wf.getnchannels()
        raw = wf.readframes(wf.getnframes())
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)

    from flowdict.config import Settings
    from flowdict.providers import create_provider

    provider = create_provider(Settings(provider="local_whisper"))
    ok, detail = provider.availability()
    print(f"         provider: {detail}")
    text = provider.transcribe(audio, rate, "en")
    print(f"         heard: {text!r}")
    check("transcription contains 'dictation'",
          "dictation" in text.lower(), text)


def _synthesize(sentence: str) -> str | None:
    """Use PowerShell + System.Speech to write a WAV (no extra deps)."""
    import subprocess
    import tempfile
    from pathlib import Path

    out = Path(tempfile.gettempdir()) / "flowdict_selftest.wav"
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{out}'); "
        f"$s.Speak('{sentence}'); $s.Dispose()"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            check=True, capture_output=True, timeout=60,
        )
    except Exception:
        return None
    return str(out) if out.exists() else None


def main(speech: bool = False) -> int:
    if sys.stdout is None:
        # Frozen windowed build has no console — write the report to a
        # file so it can still be read after `FlowDict.exe --selftest`.
        import os
        import tempfile

        path = os.path.join(tempfile.gettempdir(), "flowdict_selftest.txt")
        sys.stdout = open(path, "w", encoding="utf-8")
        print(f"no console — report written to {path}")
    elif hasattr(sys.stdout, "reconfigure"):
        # Windows consoles default to cp1252; our output uses UTF-8.
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--speech", action="store_true",
                        help="also run a real Whisper transcription test")
    # When imported from main.py, argv already carries main.py's flags;
    # only parse our own flag in that case.
    args, _unknown = parser.parse_known_args()
    speech = speech or args.speech

    print("FlowDict self-test")
    test_config()
    test_hotkey()
    test_hotkey_listener()
    test_providers()
    test_audio_shape()
    test_gui_shapes()
    if speech:
        test_speech_roundtrip()

    print(f"\n{PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
