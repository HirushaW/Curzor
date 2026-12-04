"""Tray and window icons, drawn in code so no image files need to be bundled."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

COLORS = {
    "active": QColor("#2f80ed"),
    "paused": QColor("#8a8f98"),
    "error": QColor("#d64545"),
    "off": QColor("#5b5f66"),
}


def make_icon(state: str = "active", size: int = 64) -> QIcon:
    color = COLORS.get(state, COLORS["active"])
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(2, 2, size - 4, size - 4), size * 0.22, size * 0.22)
    # A cursor arrow
    s = size / 64.0
    path = QPainterPath(QPointF(20 * s, 14 * s))
    for x, y in ((20, 48), (29, 40), (35, 53), (41, 50), (35, 37), (47, 37)):
        path.lineTo(QPointF(x * s, y * s))
    path.closeSubpath()
    p.setBrush(QColor("white"))
    p.drawPath(path)
    if state == "paused":
        p.setPen(QPen(QColor("white"), 5 * s))
        p.drawLine(QPointF(48 * s, 10 * s), QPointF(48 * s, 24 * s))
        p.drawLine(QPointF(56 * s, 10 * s), QPointF(56 * s, 24 * s))
    p.end()
    return QIcon(pm)
