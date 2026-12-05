"""Shows the stroke being drawn in Draw mode, at the bottom centre of the screen. Never takes focus or clicks."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

SIZE = 220
MARGIN = 24


class DrawPad(QWidget):
    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(SIZE, SIZE)
        self.points: list[tuple[float, float]] = []

    def show_stroke(self, points) -> None:
        pts = [(float(x), float(y)) for x, y in points]
        if len(pts) < 2:
            self.points = []
            if self.isVisible():
                self.hide()
            return
        self.points = pts
        if not self.isVisible():
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                g = screen.availableGeometry()
                self.move(g.center().x() - SIZE // 2, g.bottom() - SIZE - MARGIN)
            self.show()
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt naming)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 22, 26, 170))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, 14)
        if len(self.points) >= 2:
            xs, ys = [q[0] for q in self.points], [q[1] for q in self.points]
            span = max(max(xs) - min(xs), max(ys) - min(ys), 1e-6)
            inner = SIZE - 40
            ox = 20 + (inner - (max(xs) - min(xs)) / span * inner) / 2
            oy = 20 + (inner - (max(ys) - min(ys)) / span * inner) / 2
            pen = QPen(QColor("#56ccf2"), 4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            pts = [QPointF(ox + (x - min(xs)) / span * inner, oy + (y - min(ys)) / span * inner) for x, y in self.points]
            for a, b in zip(pts, pts[1:]):
                p.drawLine(a, b)
        p.end()
