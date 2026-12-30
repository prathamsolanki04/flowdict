"""Interactive diagnostics for FlowDict.

Run:  .venv\\Scripts\\python.exe diagnose.py            (full check)
      .venv\\Scripts\\python.exe diagnose.py --paste    (+ paste-into-focus test)
      .venv\\Scripts\\python.exe diagnose.py --transcribe (+ speak → text)

It walks through the three links of the chain — hotkey, microphone,
insertion — and prints exactly where dictation breaks.
"""

from __future__ import annotations

import argparse
import ctypes
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PASS = "  [OK]  "
FAIL = "  [FAIL]"
INFO = "  [..]  "


def ok(msg: str) -> None:
    print(PASS + msg)


def bad(msg: str) -> None:
    print(FAIL + msg)


def info(msg: str) -> None:
    print(INFO + msg)


# ----------------------------------------------------------------------
def check_other_instances() -> int:
    """Return the PID of a live FlowDict instance found in the lock file."""
    lock = Path.home() / ".flowdict.lock"
    if not lock.exists():
        return 0
    pid = 0
    try:
        for line in lock.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.strip().isdigit():
                pid = int(line.strip())
                break
    except OSError:
        return 0
    if pid and _pid_alive(pid):
        return pid
    return 0


def _pid_alive(pid: int) -> bool:
    # NEVER use os.kill(pid, 0) on Windows — it calls TerminateProcess!
    k32 = ctypes.windll.kernel32
    handle = k32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    code = ctypes.c_ulong()
    got = k32.GetExitCodeProcess(handle, ctypes.byref(code))
    k32.CloseHandle(handle)
    return bool(got) and code.value == 259  # STILL_ACTIVE


# ----------------------------------------------------------------------
def test_hotkey(combo: str, timeout: float = 12.0) -> bool:
    from flowdict.hotkey import HotkeyListener

    print(f"\nHOTKEY TEST — press and HOLD '{combo.upper()}' for one "
          f"second, then release it (you have {int(timeout)}s):")
    events: list[tuple[str, float]] = []
    t0 = time.monotonic()
    listener = HotkeyListener(
        combo,
        on_press=lambda: events.append(("press", time.monotonic() - t0)),
        on_release=lambda: events.append(("release", time.monotonic() - t0)),
    )
    try:
        listener.start()
    except Exception as exc:
        bad(f"could not start keyboard listener: {exc}")
        return False
    try:
        while time.monotonic() - t0 < timeout and not any(
            kind == "release" for kind, _ in events
        ):
            time.sleep(0.05)
    finally:
        listener.stop()

    if events:
        for kind, when in events:
            ok(f"saw {kind} at +{when:.2f}s")
        if any(k == "press" for k, _ in events):
            ok("hotkey chain works — the app WILL see this key")
            return True
    bad(f"'{combo}' never reached the listener in {int(timeout)}s")
    info("possible causes:")
    info("- laptop Fn-lock: try Fn+F8, or switch the hotkey in Settings")
    info("- another program swallows the key (some overlays/drivers)")
    info("- typo in the configured combo (run with the app's Settings)")
    return False


# ----------------------------------------------------------------------
def record_mic(seconds: float = 3.0, device: str = ""):
    import numpy as np

    from flowdict.audio import MicRecorder

    try:
        import sounddevice as sd
    except Exception as exc:
        bad(f"sounddevice unavailable: {exc}")
        return None

    if device:
        info(f"configured mic: {device}")
    else:
        default_in = sd.default.device[0]
        devices = sd.query_devices()
        dev = devices[default_in] if default_in >= 0 else None
        if dev is None:
            bad("no default input device — plug in or enable a microphone")
            return None
        info(f"system default mic: {dev['name']}")

    print(f"\nMIC TEST — speak normally for {seconds:.0f} seconds now:")
    rec = MicRecorder(device=device)
    try:
        rec.start()
    except Exception as exc:
        bad(str(exc))
        return None
    time.sleep(seconds)
    audio = rec.stop()

    peak = float(abs(audio).max()) if audio.size else 0.0
    rms = float(np.sqrt((audio ** 2).mean())) if audio.size else 0.0
    duration = audio.size / float(rec.sample_rate)
    if peak >= 0.01:
        ok(f"mic hears you: {duration:.1f}s captured, peak {peak:.3f}, "
           f"rms {rms:.4f}")
        return audio
    bad(f"mic recorded near-silence: peak {peak:.4f}, rms {rms:.4f}")
    info("check: Windows Settings → Privacy → Microphone; mic muted; "
         "wrong device — run with --scan to find one that hears, then "
         "pick it in FlowDict Settings → Microphone")
    return audio


def scan_mics(seconds: float = 2.0) -> None:
    """Record briefly from every input device and report who hears."""
    import numpy as np

    from flowdict.audio import list_input_devices
    import sounddevice as sd

    devices = list_input_devices()
    print(f"\nMIC SCAN — recording {seconds:.0f}s from each of "
          f"{len(devices)} input device(s)…")
    for name, index in devices:
        try:
            rec = sd.rec(int(seconds * 16000), samplerate=16000, channels=1,
                         dtype="float32", device=index)
            sd.wait()
            peak = float(np.abs(rec).max())
            rms = float(np.sqrt((rec ** 2).mean()))
            verdict = "HEARS ✓" if peak >= 0.01 else "silence"
            print(f"  [{index:>2}] {name[:48]:48s} peak={peak:.4f}  {verdict}")
        except Exception as exc:
            print(f"  [{index:>2}] {name[:48]:48s} unavailable ({exc})")
    print("\nPick a 'HEARS' device in FlowDict: Settings → Microphone.")


# ----------------------------------------------------------------------
def test_transcribe(audio, settings) -> None:
    print("\nTRANSCRIPTION TEST:")
    from flowdict.providers import create_provider

    provider = create_provider(settings)
    usable, detail = provider.availability()
    if not usable:
        bad(f"provider not usable: {detail}")
        return
    info(f"provider: {provider.name} — {detail}")
    t0 = time.monotonic()
    try:
        text = provider.transcribe(audio, 16000, settings.language_code)
    except Exception as exc:
        bad(f"transcription failed: {exc}")
        return
    ok(f"heard in {time.monotonic() - t0:.1f}s: {text!r}")


def test_paste() -> None:
    print("\nPASTE TEST — 3 seconds to click into the window you want "
          "the text to land in (e.g. the chat box):")
    for remaining in (3, 2, 1):
        info(f"  {remaining}…")
        time.sleep(1)
    import pyperclip

    from flowdict.injector import _send_paste

    marker = "FlowDict paste test"
    pyperclip.copy(marker)
    time.sleep(0.07)
    _send_paste()
    ok(f"sent Ctrl+V with: {marker!r}")
    info("did it appear in the window you focused? If not, the target "
         "app ignores synthetic paste — switch Insertion method to "
         "'Type directly' in Settings.")


# ----------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--paste", action="store_true",
                        help="also test Ctrl+V into the focused window")
    parser.add_argument("--transcribe", action="store_true",
                        help="also run the recorded audio through the model")
    parser.add_argument("--scan", action="store_true",
                        help="test every input device and print who hears")
    parser.add_argument("--skip-hotkey", action="store_true")
    args = parser.parse_args()

    from flowdict.config import load_settings

    settings = load_settings()
    print("FlowDict diagnostics")
    print(f"  config: hotkey={settings.hotkey!r} provider={settings.provider} "
          f"model={settings.model_size} language={settings.language} "
          f"injection={settings.injection_mode}")
    print(f"  config file: {Path.home() / '.flowdict.lock'} (lock) "
          f"and %APPDATA%\\FlowDict\\config.json")

    pid = check_other_instances()
    if pid:
        info(f"a FlowDict instance is running (PID {pid}) — good; dictation "
             "hotkeys are handled there, not in this window")
    else:
        info("no running FlowDict instance detected — start it with: "
             "python main.py")

    from flowdict.providers import provider_choices

    for key, label, usable, detail in provider_choices(settings):
        (ok if usable else bad)(f"{label}: {detail}")

    hotkey_ok = True
    if not args.skip_hotkey:
        hotkey_ok = test_hotkey(settings.hotkey)

    if args.scan:
        scan_mics()
        return 0

    audio = record_mic(3.0, settings.input_device)

    transcribe_ok = True
    if args.transcribe and audio is not None:
        test_transcribe(audio, settings)

    if args.paste:
        test_paste()

    print("\nSUMMARY")
    (ok if hotkey_ok else bad)("hotkey")
    (ok if audio is not None and audio.size else bad)("microphone")
    print("\nIf all checks pass but dictation still fails in one app, "
          "read %APPDATA%\\FlowDict\\flowdict.log")
    return 0 if hotkey_ok and audio is not None else 1


if __name__ == "__main__":
    sys.exit(main())
