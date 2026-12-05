"""Camera preview: shows what Curzor sees, the tracked hand, and the active region."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from curzor.config import Settings
from curzor.engine import EngineStatus
from curzor.hand import HandFeatures
from curzor.pipeline import FrameReport

# MediaPipe hand skeleton
CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]


ROLE_MATCH = 0.08  # max wrist distance (image heights) to tie a drawn hand to a role


def role_label(f: HandFeatures, status: EngineStatus) -> str:
    """'cursor' or 'helper' for a drawn hand, by matching its wrist to the engine's roles."""
    x, y = f.norm_points[0]
    best, label = ROLE_MATCH, ""
    for name, w in (("cursor", status.cursor_wrist), ("helper", status.helper_wrist)):
        if w is not None:
            d = ((x - w[0]) ** 2 + (y - w[1]) ** 2) ** 0.5
            if d < best:
                best, label = d, name
    return label


class PreviewWindow(QWidget):
    closed = Signal()

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.setWindowTitle("Curzor - camera preview")
        self.settings = settings
        self.image = QLabel("Waiting for the camera...")
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setMinimumSize(480, 360)
        self.info = QLabel("")
        layout = QVBoxLayout(self)
        layout.addWidget(self.image, 1)
        layout.addWidget(self.info)
        self.resize(680, 560)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.closed.emit()
        super().closeEvent(event)

    def show_report(self, r: FrameReport) -> None:
        s = r.status
        self.info.setText(
            f"Mode: {s.mode_title}   Gesture: {s.gesture}   Pose: {s.pose}   Hand: {s.handedness or '-'}   "
            f"Helper: {s.helper_pose if s.helper_present else '-'}   "
            f"{r.fps:.0f} fps   {r.latency_ms:.0f} ms")
        if r.frame is None or not self.isVisible():
            return
        frame = r.frame
        mirror = self.settings.camera.mirror
        rgb = np.ascontiguousarray(frame[:, ::-1, ::-1] if mirror else frame[:, :, ::-1])
        h, w = rgb.shape[:2]
        img = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.settings.cursor
        p.setPen(QPen(QColor(47, 128, 237), 2, Qt.PenStyle.DashLine))
        p.drawRect(QRectF((c.region_center_x - c.region_width / 2) * w, (c.region_center_y - c.region_height / 2) * h,
                          c.region_width * w, c.region_height * h))
        for obs in r.hands:
            f = HandFeatures.from_observation(obs, mirror)
            pts = [QPointF(x * w, y * h) for x, y in f.norm_points]
            p.setPen(QPen(QColor(255, 255, 255, 220), 2))
            for a, b in CONNECTIONS:
                p.drawLine(pts[a], pts[b])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(47, 128, 237))
            for pt in pts:
                p.drawEllipse(pt, 3.5, 3.5)
            ax, ay = f.anchor_norm(c.anchor)
            p.setBrush(QColor(255, 196, 0))
            p.drawEllipse(QPointF(ax * w, ay * h), 6, 6)
            g = self.settings.gestures
            p.setPen(QColor("white"))
            role = role_label(f, s)
            if role:
                p.drawText(QPointF(pts[0].x() + 8, pts[0].y() + 36), role.upper())
            p.drawText(QPointF(pts[0].x() + 8, pts[0].y() + 18),
                       f"index {f.pinch_ratio('index'):.2f}  middle {f.pinch_ratio('middle'):.2f}  "
                       f"(click < {g.pinch_close:.2f})")
        p.end()
        self.image.setPixmap(QPixmap.fromImage(img).scaled(
            self.image.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
