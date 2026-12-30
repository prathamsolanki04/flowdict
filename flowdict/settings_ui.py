"""Settings window, including a 'press your shortcut' key capture dialog."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from flowdict.config import (
    INJECTION_MODES,
    LANGUAGES,
    MODEL_SIZES,
    Settings,
)
from flowdict.hotkey import HotkeyError, parse_combo
from flowdict.providers import provider_choices

if TYPE_CHECKING:  # pragma: no cover - typing only
    from flowdict.controller import Controller


# ----------------------------------------------------------------------
# key capture
# ----------------------------------------------------------------------
_QT_KEY_TOKENS = {
    Qt.Key.Key_Space: "space",
    Qt.Key.Key_Return: "enter",
    Qt.Key.Key_Enter: "enter",
    Qt.Key.Key_Escape: "escape",
    Qt.Key.Key_Tab: "tab",
    Qt.Key.Key_Backspace: "backspace",
    Qt.Key.Key_Delete: "delete",
    Qt.Key.Key_Up: "up",
    Qt.Key.Key_Down: "down",
    Qt.Key.Key_Left: "left",
    Qt.Key.Key_Right: "right",
    Qt.Key.Key_Home: "home",
    Qt.Key.Key_End: "end",
    Qt.Key.Key_PageUp: "page_up",
    Qt.Key.Key_PageDown: "page_down",
    Qt.Key.Key_Insert: "insert",
    Qt.Key.Key_CapsLock: "caps_lock",
    Qt.Key.Key_Minus: "minus",
    Qt.Key.Key_Equal: "equal",
    Qt.Key.Key_Comma: "comma",
    Qt.Key.Key_Period: "period",
    Qt.Key.Key_Slash: "slash",
    Qt.Key.Key_Backslash: "backslash",
    Qt.Key.Key_Semicolon: "semicolon",
    Qt.Key.Key_Apostrophe: "apostrophe",
    Qt.Key.Key_QuoteLeft: "grave",
    Qt.Key.Key_BracketLeft: "bracket_left",
    Qt.Key.Key_BracketRight: "bracket_right",
}


def _qt_key_token(key: Qt.Key) -> str | None:
    k = int(key)
    if int(Qt.Key.Key_A) <= k <= int(Qt.Key.Key_Z):
        return chr(ord("a") + k - int(Qt.Key.Key_A))
    if int(Qt.Key.Key_0) <= k <= int(Qt.Key.Key_9):
        return str(k - int(Qt.Key.Key_0))
    if int(Qt.Key.Key_F1) <= k <= int(Qt.Key.Key_F24):
        return f"f{k - int(Qt.Key.Key_F1) + 1}"
    return _QT_KEY_TOKENS.get(key)


class KeyCaptureDialog(QDialog):
    """Modal dialog that records the next key combination pressed."""

    def __init__(self, current: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Change shortcut")
        self.setModal(True)
        self.captured: str | None = None
        self._modifiers: set[str] = set()

        layout = QVBoxLayout(self)
        label = QLabel(
            f"Current: <b>{current.upper()}</b><br><br>"
            "Press the new key combination…<br>"
            "<small>(Escape cancels)</small>"
        )
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)

        self._preview = QLabel("")
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview.setStyleSheet("font-size: 20px; font-weight: bold;")
        layout.addWidget(self._preview)

        self.grabKeyboard()

    # ------------------------------------------------------------------
    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()

        if key in (Qt.Key.Key_Escape,) and not self._modifiers:
            self.reject()
            return
        if key in (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift,
                   Qt.Key.Key_Meta):
            self._modifiers.update(self._modifier_tokens(key))
            self._preview.setText(" + ".join(sorted(self._modifiers)) + " + …")
            return

        token = _qt_key_token(key)
        if token is None:
            super().keyPressEvent(event)
            return

        combo_tokens = [*sorted(self._modifiers), token]
        combo = "+".join(combo_tokens)
        try:
            parse_combo(combo)  # validate before accepting
        except HotkeyError:
            super().keyPressEvent(event)
            return

        self.captured = combo
        self._preview.setText(combo.upper())
        self.releaseKeyboard()
        # Give the user a beat to see what was captured.
        from PyQt6.QtCore import QTimer

        QTimer.singleShot(250, self.accept)

    @staticmethod
    def _modifier_tokens(qt_key: Qt.Key) -> list[str]:
        return {
            Qt.Key.Key_Control: ["ctrl"],
            Qt.Key.Key_Alt: ["alt"],
            Qt.Key.Key_Shift: ["shift"],
            Qt.Key.Key_Meta: ["win"],
        }.get(qt_key, [])

    def keyReleaseEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        for token in self._modifier_tokens(key):
            self._modifiers.discard(token)
        super().keyReleaseEvent(event)

    def done(self, r) -> None:  # noqa: N802
        self.releaseKeyboard()
        super().done(r)


# ----------------------------------------------------------------------
# settings window
# ----------------------------------------------------------------------
class SettingsDialog(QDialog):
    """Reads/writes a Settings object and applies it via the controller."""

    def __init__(self, settings: Settings, controller: "Controller",
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("FlowDict Settings")
        self.setModal(False)
        self._controller = controller

        form = QFormLayout()

        # Shortcut ------------------------------------------------------
        hotkey_row = QHBoxLayout()
        self._hotkey_edit = QLineEdit(settings.hotkey)
        self._hotkey_edit.setReadOnly(True)
        self._hotkey_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        change_btn = QPushButton("Change…")
        change_btn.clicked.connect(self._capture_hotkey)
        hotkey_row.addWidget(self._hotkey_edit)
        hotkey_row.addWidget(change_btn)
        form.addRow("Push-to-talk:", hotkey_row)

        # Microphone ----------------------------------------------------
        from flowdict.audio import list_input_devices

        self._mic_combo = QComboBox()
        self._mic_combo.addItem("System default", "")
        for name, _index in list_input_devices():
            self._mic_combo.addItem(name, name)
        form.addRow("Microphone:", self._mic_combo)

        # Provider ------------------------------------------------------
        self._provider_combo = QComboBox()
        for key, label, ok, _detail in provider_choices(settings):
            suffix = "" if ok else "  ⚠"
            self._provider_combo.addItem(f"{label}{suffix}", key)
        self._provider_combo.currentIndexChanged.connect(
            self._provider_changed
        )
        form.addRow("Speech engine:", self._provider_combo)

        # Model size ----------------------------------------------------
        self._model_combo = QComboBox()
        for key, label in MODEL_SIZES.items():
            self._model_combo.addItem(label, key)
        form.addRow("Model size:", self._model_combo)

        # Language ------------------------------------------------------
        self._lang_combo = QComboBox()
        for code, label in LANGUAGES.items():
            self._lang_combo.addItem(label, code)
        form.addRow("Dictation language:", self._lang_combo)

        # Injection -----------------------------------------------------
        self._injection_combo = QComboBox()
        for key, label in INJECTION_MODES.items():
            self._injection_combo.addItem(label, key)
        form.addRow("Insertion method:", self._injection_combo)

        # Sounds --------------------------------------------------------
        self._sounds_check = QCheckBox("Play start/stop sounds")
        form.addRow("", self._sounds_check)

        # API key (cloud provider only) ---------------------------------
        self._api_key_edit = QLineEdit(settings.openai_api_key)
        self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key_edit.setPlaceholderText("sk-… (cloud provider only)")
        form.addRow("OpenAI API key:", self._api_key_edit)

        # Provider status ----------------------------------------------
        self._status_label = QLabel("")
        self._status_label.setWordWrap(True)
        self._status_label.setStyleSheet("color: #888;")
        form.addRow("Status:", self._status_label)

        # Buttons -------------------------------------------------------
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

        self._load(settings)
        self.adjustSize()

    # ------------------------------------------------------------------
    def _load(self, s: Settings) -> None:
        self._hotkey_edit.setText(s.hotkey)
        index = self._mic_combo.findData(s.input_device)
        if index < 0 and s.input_device:
            self._mic_combo.addItem(f"{s.input_device} (not connected)",
                                    s.input_device)
            index = self._mic_combo.findData(s.input_device)
        self._mic_combo.setCurrentIndex(max(index, 0))
        index = self._provider_combo.findData(s.provider)
        self._provider_combo.setCurrentIndex(max(index, 0))
        index = self._model_combo.findData(s.model_size)
        self._model_combo.setCurrentIndex(max(index, 0))
        index = self._lang_combo.findData(s.language)
        self._lang_combo.setCurrentIndex(max(index, 0))
        index = self._injection_combo.findData(s.injection_mode)
        self._injection_combo.setCurrentIndex(max(index, 0))
        self._sounds_check.setChecked(s.play_sounds)
        self._api_key_edit.setText(s.openai_api_key)
        self._refresh_status()

    def _current_settings(self) -> Settings:
        return Settings(
            hotkey=self._hotkey_edit.text().strip() or "f8",
            input_device=self._mic_combo.currentData() or "",
            provider=self._provider_combo.currentData() or "local_whisper",
            model_size=self._model_combo.currentData() or "base",
            language=self._lang_combo.currentData() or "auto",
            injection_mode=self._injection_combo.currentData() or "paste",
            play_sounds=self._sounds_check.isChecked(),
            openai_api_key=self._api_key_edit.text().strip(),
            openai_model=self._controller.settings.openai_model,
            clipboard_restore_delay=(
                self._controller.settings.clipboard_restore_delay
            ),
        )

    def _refresh_status(self) -> None:
        probe = self._current_settings()
        for key, _label, ok, detail in provider_choices(probe):
            if key == probe.provider:
                color = "#2a9d54" if ok else "#c44"
                self._status_label.setText(
                    f'<span style="color:{color}">{"✓" if ok else "✗"}</span> '
                    f"{detail}"
                )
                break
        is_local = probe.provider == "local_whisper"
        self._model_combo.setEnabled(is_local)
        self._api_key_edit.setEnabled(probe.provider == "openai")

    def _provider_changed(self, _index: int) -> None:
        self._refresh_status()

    # ------------------------------------------------------------------
    def _capture_hotkey(self) -> None:
        dialog = KeyCaptureDialog(self._hotkey_edit.text(), self)
        if dialog.exec() and dialog.captured:
            self._hotkey_edit.setText(dialog.captured)

    def _save(self) -> None:
        settings = self._current_settings()
        try:
            parse_combo(settings.hotkey)
        except HotkeyError as exc:
            self._status_label.setText(f'<span style="color:#c44">✗ {exc}</span>')
            return
        self._controller.apply_settings(settings)
        self.accept()
