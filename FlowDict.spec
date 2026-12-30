# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for FlowDict (onedir build, windowed, with icon).

Rebuild with:  build-app.bat   (or: .venv\\Scripts\\python -m PyInstaller
                                --noconfirm FlowDict.spec)
"""

from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = [], [], []

# Packages that ship native DLLs or use dynamic imports — collect them
# explicitly so the frozen app finds them.
for _pkg in (
    "ctranslate2",      # Whisper engine (DLLs)
    "onnxruntime",      # VAD model runtime (DLLs)
    "av",               # PyAV (bundled FFmpeg libs)
    "faster_whisper",   # the STT wrapper itself
    "huggingface_hub",  # model downloads
    "tokenizers",
    "sounddevice",
    "sounddevice_data",  # PortAudio binary (may not exist -> guarded)
    "pyperclip",
):
    try:
        _d, _b, _h = collect_all(_pkg)
        datas += _d
        binaries += _b
        hiddenimports += _h
    except Exception:
        pass

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports + ["selftest"],
    hookspath=[],
    hooksconfig={},
    hooks=[],  # pyinstaller-hooks-contrib supplies PyQt6 etc. automatically
    excludes=["diagnose", "tkinter", "matplotlib", "numpy.f2py"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FlowDict",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,          # tray app: no console window
    disable_windowed_traceback=False,
    icon="icon.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="FlowDict",
)
