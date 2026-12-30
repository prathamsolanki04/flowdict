"""FlowDict entry point.

Usage:
    python main.py               # start the tray app
    python main.py --settings    # open settings on start
    python main.py --selftest    # run headless checks and exit
"""

from __future__ import annotations

import argparse
import sys

from flowdict import APP_NAME
from flowdict.config import load_settings


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="flowdict")
    parser.add_argument("--settings", action="store_true",
                        help="open the settings window on start")
    parser.add_argument("--selftest", action="store_true",
                        help="run offline self-checks and exit")
    parser.add_argument("--speech", action="store_true",
                        help="with --selftest: include a real Whisper "
                             "round-trip test (downloads the model)")
    return parser.parse_args()


def run_selftest(speech: bool = False) -> int:
    from selftest import main as selftest_main

    return selftest_main(speech=speech)


def _acquire_single_instance() -> tuple[int | None, bool]:
    """Create a named mutex so only one FlowDict runs.

    Kernel-level mutexes are atomic — unlike a lock *file*, two copies
    started in the same second can never both slip through.

    Returns:
        (handle, already_running). Keep `handle` alive for the whole
        process lifetime; closing it releases the mutex.
    """
    import ctypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                 ctypes.c_wchar_p]
    k32.CreateMutexW.restype = ctypes.c_void_p
    ERROR_ALREADY_EXISTS = 183

    handle = k32.CreateMutexW(None, False, r"Local\FlowDict_SingleInstance")
    already = ctypes.get_last_error() == ERROR_ALREADY_EXISTS
    if already and handle:
        k32.CloseHandle(handle)
        return None, True
    if not handle:
        return None, False  # fail open rather than refuse to start
    return handle, False


def gui_main(open_settings: bool) -> int:
    # Imported lazily so --selftest works without a display.
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication, QMessageBox

    from flowdict.controller import Controller
    from flowdict.log import get_logger
    from flowdict.settings_ui import SettingsDialog
    from flowdict.tray import Tray

    log = get_logger()

    # Route uncaught exceptions into the log (Qt would otherwise
    # print them where nobody looks, or swallow them).
    def _excepthook(exc_type, exc, tb) -> None:
        log.critical("unhandled exception", exc_info=(exc_type, exc, tb))
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = _excepthook

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)

    # Single instance: a named mutex is atomic at the kernel level, so
    # two copies started within the same second can never both pass.
    _mutex_handle, already_running = _acquire_single_instance()
    if already_running:
        QMessageBox.information(
            None, APP_NAME, f"{APP_NAME} is already running (tray icon)."
        )
        return 0

    settings = load_settings()
    log.info("starting (settings: hotkey=%r provider=%s model=%s)",
             settings.hotkey, settings.provider, settings.model_size)
    controller = Controller(settings)
    tray = Tray(app, controller)

    controller.error_occurred.connect(
        lambda title, message: tray.notify(title, message, "error")
    )

    settings_window: SettingsDialog | None = None

    def open_settings_window() -> None:
        nonlocal settings_window
        if settings_window is not None and settings_window.isVisible():
            settings_window.raise_()
            settings_window.activateWindow()
            return
        settings_window = SettingsDialog(
            controller.settings, controller
        )
        settings_window.show()
        settings_window.raise_()
        settings_window.activateWindow()

    controller.settings_requested.connect(open_settings_window)

    app.aboutToQuit.connect(controller.shutdown)
    controller.start()

    if open_settings:
        QTimer.singleShot(300, open_settings_window)

    code = app.exec()
    # _mutex_handle stays referenced for the whole session; the OS
    # releases the mutex automatically when the process exits.
    return code


def main() -> int:
    args = _parse_args()
    if args.selftest:
        return run_selftest(speech=args.speech)
    return gui_main(args.settings)


if __name__ == "__main__":
    sys.exit(main())
