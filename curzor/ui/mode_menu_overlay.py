"""The mode menu, drawn in the middle of the primary screen. It never takes focus or clicks."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from curzor.gestures.mode_menu import ITEM_TITLES, ITEMS

SIZE = 300
BOX_W, BOX_H = 110, 44
# Where each direction's box sits, as offsets of its centre from the menu centre.
_OFFSETS = {"up": (0, -95), "right": (95, 0), "down": (0, 95), "left": (-95, 0)}


class ModeMenuOverlay(QWidget):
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
        self.highlight = ""

    def _place(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            g = screen.availableGeometry()
            self.move(g.center().x() - SIZE // 2, g.center().y() - SIZE // 2)

    def show_state(self, open_: bool, highlight: str) -> None:
        if not open_:
            if self.isVisible():
                self.hide()
            return
        changed = highlight != self.highlight
        self.highlight = highlight
        if not self.isVisible():
            self._place()
            self.show()
        elif changed:
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt naming)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = SIZE / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 22, 26, 120))
        p.drawEllipse(QRectF(c - 14, c - 14, 28, 28))
        f = QFont(self.font())
        f.setPointSizeF(11)
        f.setBold(True)
        p.setFont(f)
        for direction, item in ITEMS.items():
            dx, dy = _OFFSETS[direction]
            box = QRectF(c + dx - BOX_W / 2, c + dy - BOX_H / 2, BOX_W, BOX_H)
            on = item == self.highlight
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#2f80ed") if on else QColor(20, 22, 26, 210))
            p.drawRoundedRect(box, 10, 10)
            p.setPen(QColor("white") if on else QColor(210, 214, 220))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, ITEM_TITLES[item])
        p.setPen(QColor(230, 232, 236))
        f.setBold(False)
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.drawText(QRectF(0, SIZE - 22, SIZE, 20), Qt.AlignmentFlag.AlignCenter, "Move toward a mode and make a fist (fist here = cancel)")
        p.end()
