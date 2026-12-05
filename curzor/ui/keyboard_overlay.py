"""The on-screen keyboard (Keyboard mode). Bottom centre of the primary screen.

It never takes focus and lets clicks through, so typed text goes to the window the user was
typing in. It draws exactly the geometry in ``curzor.keyboard_layout``.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from curzor.keyboard_layout import HEIGHT, WIDTH, keys_for
from curzor.keyboard_mode import KeyboardView

SCREEN_FRACTION = 0.6
MAX_WIDTH = 1100
MARGIN = 16
GAP = 4


class KeyboardOverlay(QWidget):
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
        self.view: KeyboardView | None = None
        self.unit = 60.0
        self.resize(int(self.unit * WIDTH), int(self.unit * HEIGHT))

    def _place(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        g = screen.availableGeometry()
        w = min(MAX_WIDTH, int(g.width() * SCREEN_FRACTION))
        self.unit = w / WIDTH
        h = int(self.unit * HEIGHT)
        self.setFixedSize(w, h)
        self.move(g.center().x() - w // 2, g.bottom() - h - MARGIN)

    def show_view(self, view: KeyboardView | None) -> None:
        if view is None:
            self.view = None
            if self.isVisible():
                self.hide()
            return
        changed = view != self.view
        self.view = view
        if not self.isVisible():
            self._place()
            self.show()
        elif changed:
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt naming)
        v = self.view
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 22, 26, 200))
        p.drawRoundedRect(QRectF(self.rect()), 12, 12)
        if v is None:
            p.end()
            return
        u = self.unit
        f = QFont(self.font())
        f.setPointSizeF(max(8.0, u * 0.22))
        p.setFont(f)
        for k in keys_for(v.layer):
            label = k.label
            if k.kind == "suggest":
                i = int(k.value)
                if i >= len(v.suggestions):
                    continue
                label = v.suggestions[i]
            elif k.kind == "char" and k.value.isalpha() and v.shift != "off":
                label = k.value.upper()
            elif k.kind == "shift" and v.shift == "caps":
                label = "Caps"
            box = QRectF(k.x * u + GAP / 2, k.y * u + GAP / 2, k.w * u - GAP, k.h * u - GAP)
            if k == v.flash:
                fill = QColor("#27ae60")
            elif k == v.hovered:
                fill = QColor("#2f80ed")
            elif k.kind == "shift" and v.shift != "off":
                fill = QColor(70, 90, 120, 230)
            elif k.kind == "suggest":
                fill = QColor(45, 50, 58, 230)
            else:
                fill = QColor(55, 58, 64, 230)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(box, 6, 6)
            p.setPen(QColor("white"))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
        if v.pointer is not None:
            x, y = v.pointer
            p.setPen(QColor("white"))
            p.setBrush(QColor(255, 200, 0, 220))
            p.drawEllipse(QPointF(x * u, y * u), 6, 6)
        p.end()
