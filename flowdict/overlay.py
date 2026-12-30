"""The little floating pill that shows dictation state.

Critical detail: the overlay must never steal keyboard focus, otherwise
the text would be inserted into the wrong window. Hence
`WindowDoesNotAcceptFocus` + `WA_ShowWithoutActivating`.
"""

from __future__ import annotations

import time

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPaintEvent
from PyQt6.QtWidgets import QApplication, QWidget

_STATE_COLORS = {
    "recording": QColor(255, 70, 70),
    "processing": QColor(255, 196, 0),
    "done": QColor(80, 200, 120),
    "error": QColor(255, 90, 90),
    "notice": QColor(120, 180, 255),
}


class OverlayWindow(QWidget):
    """Small always-on-top status pill, bottom-center of the screen."""

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._state = "recording"
        self._message = "Listening…"
        self._started_at = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self.update)

        font = QFont()
        font.setPointSize(11)
        font.setWeight(QFont.Weight.DemiBold)
        self.setFont(font)
        self.setFixedHeight(44)
        self.resize(240, 44)

    # ------------------------------------------------------------------
    def show_recording(self) -> None:
        self._state = "recording"
        self._message = "Listening…"
        self._started_at = time.monotonic()
        self._timer.start()
        self._show_pill()

    def show_processing(self) -> None:
        self._state = "processing"
        self._message = "Transcribing…"
        self._timer.stop()
        self.update()
        self._show_pill()

    def show_done(self, words: int) -> None:
        self._state = "done"
        self._message = f"✓ Inserted {words} word{'s' if words != 1 else ''}"
        self._timer.stop()
        self.update()
        self._show_pill()
        QTimer.singleShot(1200, self.hide_overlay)

    def show_error(self, message: str) -> None:
        self._state = "error"
        self._message = message
        self._timer.stop()
        self.update()
        self._show_pill()
        QTimer.singleShot(4000, self.hide_overlay)

    def show_notice(self, message: str, ms: int = 3500) -> None:
        """Informational message (blue) — shown, then auto-hides."""
        self._state = "notice"
        self._message = message
        self._timer.stop()
        self.update()
        self._show_pill()
        QTimer.singleShot(ms, self.hide_overlay)

    def hide_overlay(self) -> None:
        self._timer.stop()
        self.hide()

    # ------------------------------------------------------------------
    def _show_pill(self) -> None:
        """Recompute size for the message and center on the screen."""
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        # Width scales with text; clamp so errors don't fill the screen.
        width = max(240, min(560, int(len(self._message) * 9) + 80))
        self.resize(width, 44)
        x = area.left() + (area.width() - width) // 2
        y = area.bottom() - self.height() - 64
        self.move(x, y)
        self.show()
        self.raise_()
        self.update()

    # ------------------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(18, 18, 22, 235))
        painter.drawRoundedRect(self.rect(), 22, 22)

        color = _STATE_COLORS.get(self._state, QColor(200, 200, 200))
        dot_x, dot_y, dot_r = 22, self.height() // 2, 6
        painter.setBrush(color)
        painter.drawEllipse(dot_x, dot_y - dot_r, dot_r * 2, dot_r * 2)

        painter.setPen(QColor(240, 240, 245))
        text = self._message
        if self._state == "recording":
            elapsed = time.monotonic() - self._started_at
            text = f"{self._message}  {elapsed:.1f}s"
        painter.drawText(
            dot_x + dot_r * 2 + 12,
            0,
            self.width() - dot_x - dot_r * 2 - 22,
            self.height(),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            text,
        )
        painter.end()
