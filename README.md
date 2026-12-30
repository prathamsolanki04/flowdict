# FlowDict

A local, offline voice-dictation app for Windows — hold a hotkey, speak,
release, and your words are inserted into whatever app has focus.
Inspired by Wispr Flow, but free, private, and running entirely on your
machine.

```
hold F8 → speak → release → text appears in the focused window
```

## Features (MVP)

- **Push-to-talk anywhere** — global hotkey (default `F8`, fully
  configurable: combos like `Ctrl+Alt+Space` work too)
- **100% local transcription** — [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
  (CTranslate2) with automatic CUDA/CPU selection; audio never leaves
  your PC. Model is downloaded once on first use, then works offline.
- **Live status pill** — floating overlay shows `Listening… 2.3s` while
  you record, then `Transcribing…`, then `✓ Inserted N words`. It never
  steals keyboard focus, so insertion always lands in the right window.
- **Pluggable speech engines** — `local_whisper` (offline),
  `openai` (cloud, bring your own key), `mock` (testing). Adding a new
  engine is one small class.
- **Two insertion modes** — *clipboard paste* (fast, restores your old
  clipboard afterwards) or *type directly* (no clipboard use).
- **Tray app with settings UI** — hotkey capture dialog, model size,
  dictation language (25 languages / auto-detect), sounds on/off.
- **Start/stop chirps**, mis-tap protection (dictations under 0.25 s are
  ignored), single-instance lock.

## Requirements

- Windows 10/11 (macOS/Linux mostly work — the hotkey/injection layers
  are cross-platform; only the sounds are Windows-specific)
- Python 3.11+
- Internet for the one-time model download (and only if you use the
  cloud provider)

## Install

```powershell
cd flowdict
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```powershell
python main.py            # starts in the tray
python main.py --settings # open settings immediately
python main.py --selftest # headless checks (no mic/GUI needed)
python main.py --selftest --speech  # optional: full round-trip with a
                                    # real Whisper model (downloads ~145 MB)
```

### Packaged app (no Python needed)

`build-app.bat` builds a standalone Windows app and installs it:

```powershell
build-app.bat
```

This generates `icon.ico`, runs PyInstaller (`FlowDict.spec`, onedir,
windowed), copies the build to `%LOCALAPPDATA%\Programs\FlowDict`, and
creates **Start Menu + Desktop shortcuts**. The packaged app:

- runs as `FlowDict.exe` — no Python, venv, or terminal required
- passes the same 32-check self-test (`FlowDict.exe --selftest`,
  report written to `%TEMP%\flowdict_selftest.txt`)
- reuses your existing settings (`%APPDATA%\FlowDict\`) and Whisper
  model cache — no re-download, no reconfiguration
- is a single-instance app (kernel mutex: a second launch shows
  "FlowDict is already running")

The `dist\` folder is a build artifact and can be deleted; rebuilds
regenerate it.

### First run

1. Double-click `FlowDict`'s tray icon (or right-click → *Settings…*).
2. The status line tells you the model will download on first dictation
   (~145 MB for *base*).
3. Click into any text field, **hold `F8`**, speak, **release**.

### Settings

| Setting | What it does |
|---|---|
| Push-to-talk | Click *Change…* and press the new combination |
| Speech engine | Local Whisper / OpenAI cloud / Mock |
| Model size | tiny (fast) → medium (accurate); CPU-friendly sizes first |
| Dictation language | Auto-detect or pin one language for accuracy |
| Insertion method | Clipboard paste vs. direct typing |
| Sounds | Start/stop/error chirps |
| OpenAI API key | Only used when the cloud engine is selected |

Settings are stored in `%APPDATA%\FlowDict\config.json`.

## How it works

```
pynput hook thread ──signals──► Controller (Qt main thread)
                                     │  state machine: idle → recording
             MicRecorder ◄───────────┤  (sounddevice, 16 kHz mono float32)
                                     │  → processing
        TranscribeWorker (QThread) ──┤     provider.transcribe(audio)
                                     │  → idle
           insert_text() ◄───────────┘     clipboard paste / keystrokes
                                     │
                          OverlayWindow (focus-free status pill)
```

- **hotkey.py** — custom combo matcher on top of pynput's low-level
  hook: press = start, first release = stop.
- **providers/** — `STTProvider` ABC: `audio → text`. Swap engines
  without touching the rest of the app.
- **controller.py** — single state machine; ignores hotkey presses
  while transcribing, so dictations never overlap.
- **injector.py** — paste mode copies text, sends `Ctrl+V`, then
  restores your previous clipboard (only if the paste landed and you
  haven't copied anything since).

## Project layout

```
flowdict/
├── main.py               # entry point (tray app, --selftest)
├── selftest.py           # offline checks
├── diagnose.py           # interactive hotkey/mic diagnostics
├── make_icon.py          # generates icon.ico for the packaged app
├── FlowDict.spec         # PyInstaller build recipe
├── build-app.bat         # build + install + shortcuts (one command)
├── requirements.txt
└── flowdict/
    ├── config.py         # Settings dataclass + JSON persistence
    ├── hotkey.py         # push-to-talk global hotkey
    ├── audio.py          # microphone capture
    ├── injector.py       # text insertion (paste/type)
    ├── overlay.py        # status pill (never steals focus)
    ├── tray.py           # tray icon + menu
    ├── settings_ui.py    # settings window + key capture dialog
    ├── controller.py     # state machine + QThread workers
    └── providers/
        ├── base.py       # STTProvider interface
        ├── local_whisper.py
        ├── openai_api.py
        └── mock.py
```

## Roadmap (not yet implemented)

- Live preview while speaking; smart spacing around the caret
- Personal dictionary (custom names/jargon)
- Snippets (voice shortcuts → expanded text)
- AI cleanup pass (filler removal, mid-sentence corrections, punctuation)
  — the provider interface already leaves room for a post-processing step
- Auto-start with Windows; per-app profiles

## Privacy

Audio is captured only while the hotkey is held, and (with the default
provider) is transcribed on your machine. No account, no telemetry, no
network calls — the cloud provider is opt-in and clearly labeled.

## License

MIT
