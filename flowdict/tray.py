"""System tray icon and menu."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from flowdict import APP_NAME

if TYPE_CHECKING:  # pragma: no cover - typing only
    from PyQt6.QtWidgets import QApplication

    from flowdict.controller import Controller


def build_icon(color: str = "#7c8cff") -> QIcon:
    """Draw a simple microphone glyph so no image assets are needed."""
    size = 64
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Rounded square background
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    painter.drawRoundedRect(4, 4, size - 8, size - 8, 14, 14)

    # Microphone: capsule + stand
    painter.setPen(QColor("#ffffff"))
    pen = painter.pen()
    pen.setWidthF(4.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(
        int(size / 2 - 8), 13, 16, 24, 8, 8
    )  # capsule
    painter.drawLine(int(size / 2 - 13), 28, int(size / 2 - 13), 34)
    painter.drawLine(int(size / 2 + 13), 28, int(size / 2 + 13), 34)
    painter.drawLine(int(size / 2 - 13), 34, int(size / 2 + 13), 34)
    painter.drawLine(int(size / 2), 34, int(size / 2), 44)  # stand
    painter.drawLine(int(size / 2 - 8), 44, int(size / 2 + 8), 44)  # base
    painter.end()
    return QIcon(pixmap)


class Tray:
    """Thin wrapper around QSystemTrayIcon driven by the controller."""

    def __init__(self, app: "QApplication", controller: "Controller") -> None:
        self.app = app
        self.controller = controller
        self.tray = QSystemTrayIcon(build_icon(), app)
        self.tray.setToolTip(APP_NAME)

        menu = QMenu()
        self.status_action = QAction("Starting…", menu)
        self.status_action.setEnabled(False)
        menu.addAction(self.status_action)
        menu.addSeparator()

        settings_action = QAction("Settings…", menu)
        settings_action.triggered.connect(controller.open_settings)
        menu.addAction(settings_action)

        menu.addSeparator()
        quit_action = QAction("Quit", menu)
        quit_action.triggered.connect(app.quit)
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_activated)
        self.tray.show()

        controller.status_changed.connect(self.set_status)

        # Make it obvious the app is alive (tray icon can be hidden in
        # the overflow area on first run).
        from PyQt6.QtCore import QTimer

        hotkey = controller.settings.hotkey.upper()
        QTimer.singleShot(
            900,
            lambda: self.tray.showMessage(
                f"{APP_NAME} is running",
                f"Hold {hotkey} anywhere to dictate. Right-click the "
                "tray icon for Settings.",
                QSystemTrayIcon.MessageIcon.Information,
                5000,
            ),
        )

    # ------------------------------------------------------------------
    def set_status(self, status: str) -> None:
        self.status_action.setText(status)
        self.tray.setToolTip(f"{APP_NAME} — {status}")

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.controller.open_settings()

    def notify(self, title: str, message: str,
               level: str = "info") -> None:
        icon = {
            "info": QSystemTrayIcon.MessageIcon.Information,
            "warning": QSystemTrayIcon.MessageIcon.Warning,
            "error": QSystemTrayIcon.MessageIcon.Critical,
        }.get(level, QSystemTrayIcon.MessageIcon.Information)
        self.tray.showMessage(title, message, icon, 4000)
