"""A small always-on-top status display. It never takes focus and never receives clicks."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from curzor.bindings import DEFAULT as DEFAULT_PROFILE
from curzor.pipeline import FrameReport

MARGIN = 16


def hands_text(dominant: bool, helper: bool) -> str:
    """Two-hand mode: which of the two hands Curzor sees right now."""
    if dominant and helper:
        return "2 hands"
    if dominant:
        return "dominant"
    if helper:
        return "helper only"
    return "no hands"


class Hud(QWidget):
    def __init__(self, corner: str = "bottom_right") -> None:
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
        self.setFixedSize(220, 64)
        self.corner = corner
        self.mode = "Cursor"
        self.gesture = "Starting..."
        self.detail = ""
        self.progress = 0.0
        self.paused = False
        self.place()

    def place(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        g = screen.availableGeometry()
        x = g.left() + MARGIN if "left" in self.corner else g.right() - self.width() - MARGIN
        y = g.top() + MARGIN if "top" in self.corner else g.bottom() - self.height() - MARGIN
        self.move(x, y)

    def set_corner(self, corner: str) -> None:
        self.corner = corner
        self.place()

    def show_report(self, r: FrameReport) -> None:
        self.mode = r.status.mode_title
        self.paused = r.status.mode == "paused"
        self.gesture = r.status.gesture if r.status.hand_present or self.paused else "No hand"
        if r.status.dwell_progress > 0.2:
            self.gesture = f"Dwell click {r.status.dwell_progress:.0%}"
        if r.status.last_shape:
            self.gesture = r.status.last_shape
        if r.status.command_prompt:
            self.gesture = r.status.command_prompt  # "Repeat to close window": the user must see this
        self.detail = f"{r.fps:4.0f} fps   {r.latency_ms:3.0f} ms"
        if r.status.profile and r.status.profile != DEFAULT_PROFILE:
            self.detail += f"   {r.status.profile}"
        if r.status.two_hands:
            self.detail += "   " + hands_text(r.status.hand_present, r.status.helper_present)
        if r.status.last_motion:
            self.detail += f"   Helper: {r.status.last_motion}"
        for who, finger in (("Cursor hand", r.status.dominant_pinch), ("Helper", r.status.helper_pinch)):
            if finger:
                self.detail += f"   {who}: {finger} pinch"
        self.progress = max(r.status.pause_progress, r.status.menu_progress, r.status.dwell_progress)
        self.update()

    def show_message(self, mode: str, text: str) -> None:
        self.mode, self.gesture, self.detail, self.progress = mode, text, "", 0.0
        self.paused = mode == "Paused"
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt naming)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 22, 26, 200))
        p.drawRoundedRect(rect, 10, 10)
        accent = QColor("#8a8f98") if self.paused else QColor("#2f80ed")
        p.setBrush(accent)
        p.drawRoundedRect(QRectF(8, 10, 6, rect.height() - 20), 3, 3)
        p.setPen(QColor("white"))
        f = QFont(self.font())
        f.setPointSizeF(10.5)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(22, 8, rect.width() - 30, 20), Qt.AlignmentFlag.AlignLeft, f"{self.mode} · {self.gesture}")
        f.setBold(False)
        f.setPointSizeF(9)
        p.setFont(f)
        p.setPen(QColor(200, 205, 212))
        p.drawText(QRectF(22, 30, rect.width() - 30, 18), Qt.AlignmentFlag.AlignLeft, self.detail)
        if self.progress > 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 60))
            bar = QRectF(22, rect.height() - 12, rect.width() - 34, 4)
            p.drawRoundedRect(bar, 2, 2)
            p.setBrush(QColor("white"))
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * self.progress, 4), 2, 2)
        p.end()
