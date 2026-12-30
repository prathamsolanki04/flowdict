"""Generate icon.ico from FlowDict's microphone glyph (PNG-in-ICO).

Run:  .venv\\Scripts\\python.exe make_icon.py
"""

from __future__ import annotations

import os
import struct

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QBuffer, QIODevice, QRectF  # noqa: E402
from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

BG = QColor("#7c8cff")


def draw(size: int) -> QPixmap:
    """Draw the tray glyph scaled to `size` (based on the 64px design)."""
    from PyQt6.QtCore import Qt, QPointF

    s = size / 64.0
    pm = QPixmap(size, size)
    pm.fill(QColor(0, 0, 0, 0))

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(BG)
    p.drawRoundedRect(QRectF(4 * s, 4 * s, 56 * s, 56 * s), 14 * s, 14 * s)

    pen = QPen(QColor("#ffffff"))
    pen.setWidthF(4.5 * s)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    # Capsule
    p.drawRoundedRect(QRectF(24 * s, 13 * s, 16 * s, 24 * s), 8 * s, 8 * s)
    # Stand
    p.drawLine(QPointF(19 * s, 28 * s), QPointF(19 * s, 34 * s))
    p.drawLine(QPointF(45 * s, 28 * s), QPointF(45 * s, 34 * s))
    p.drawLine(QPointF(19 * s, 34 * s), QPointF(45 * s, 34 * s))
    p.drawLine(QPointF(32 * s, 34 * s), QPointF(32 * s, 44 * s))
    p.drawLine(QPointF(24 * s, 44 * s), QPointF(40 * s, 44 * s))
    p.end()
    return pm


def main() -> None:
    app = QApplication([])  # noqa: F841

    sizes = [16, 24, 32, 48, 64, 128, 256]
    pngs: list[bytes] = []
    for sz in sizes:
        pm = draw(sz)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        pm.save(buf, "PNG")
        pngs.append(bytes(buf.data()))
        buf.close()

    # ICO container with PNG-compressed entries (supported since Vista)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")
    with open(out, "wb") as f:
        f.write(struct.pack("<HHH", 0, 1, len(pngs)))
        offset = 6 + 16 * len(pngs)
        for sz, data in zip(sizes, pngs):
            dim = 0 if sz >= 256 else sz
            f.write(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32,
                                len(data), offset))
            offset += len(data)
        for data in pngs:
            f.write(data)
    print(f"wrote {out} ({os.path.getsize(out)} bytes, {len(pngs)} sizes)")


if __name__ == "__main__":
    main()
