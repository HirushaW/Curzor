"""Developer tool: redraw the pictures in docs/images used by the README.

Usage (from the repo root): python tools/make_readme_images.py

gestures.png is an illustration drawn from the synthetic hand used in the tests; camera-view.png and
tray-menu.png are the real app windows rendered offscreen, the camera view with that simulated hand
on a plain background instead of a webcam image.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def gestures() -> None:
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyArrowPatch
    from tests.handgen import make_hand, ASPECT
    from curzor.ui.preview import CONNECTIONS
    TIPS = {4, 8, 12, 16, 20}
    cards = [("point", "Point and move", "Cursor follows the\nindex fingertip", 8, "move"),
             ("pinch_index", "Tap index on thumb", "Left click\n(hold to drag)", 8, None),
             ("pinch_middle", "Tap middle on thumb", "Right click", 12, None),
             ("two", "Two fingers up, move", "Scroll", None, "updown"),
             ("fist", "Fist", "Clutch: cursor stops\nwhile you move back", None, None),
             ("open", "Open hand, hold 1.5 s", "Pause / resume", None, None)]
    fig, axes = plt.subplots(1, 6, figsize=(13.2, 3.3), dpi=150)
    blue, ink = "#2f80ed", "#1f2937"
    for ax, (pose, title, what, hi, motion) in zip(axes, cards):
        lm = make_hand(pose, x=0.5, y=0.75, size=0.32, pinch_gap=0.02).landmarks
        xs, ys = lm[:, 0] * ASPECT, lm[:, 1]
        for a, b in CONNECTIONS:
            ax.plot([xs[a], xs[b]], [ys[a], ys[b]], color="#9aa4b2", lw=2.2, solid_capstyle="round", zorder=1)
        ax.scatter(xs, ys, s=14, color=ink, zorder=2)
        if hi is not None:
            ax.scatter([xs[hi]], [ys[hi]], s=150, color="#ffc400", edgecolor=ink, lw=1, zorder=3)
        if motion == "move":
            ax.add_patch(FancyArrowPatch((xs[8] + .05, ys[8] - .02), (xs[8] + .2, ys[8] - .08),
                         arrowstyle="-|>", mutation_scale=14, color=blue, lw=2, zorder=4))
        if motion == "updown":
            m = (xs[8] + xs[12]) / 2 + .2
            ax.add_patch(FancyArrowPatch((m, ys[8] + .12), (m, ys[8] - .08), arrowstyle="<|-|>",
                         mutation_scale=14, color=blue, lw=2, zorder=4))
        ax.set_xlim(ASPECT * 0.5 - 0.42, ASPECT * 0.5 + 0.42); ax.set_ylim(0.85, 0.05)
        ax.set_aspect("equal"); ax.axis("off")
        ax.set_title(title, fontsize=10.5, color=ink, fontweight="bold", pad=4)
        ax.text(0.5, -0.04, what, transform=ax.transAxes, ha="center", va="top", fontsize=9.5, color=blue)
    fig.text(0.5, 0.005, "Illustration drawn from hand-landmark geometry (palm towards the camera). Yellow dot: the point that counts.",
             ha="center", fontsize=8, color="#6b7280")
    plt.subplots_adjust(left=0.01, right=0.99, top=0.88, bottom=0.2, wspace=0.05)
    fig.savefig("docs/images/gestures.png", facecolor="white")


def windows() -> None:
    import numpy as np
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QPoint
    app = QApplication([])
    f = app.font(); f.setPointSize(10); app.setFont(f)
    from curzor.config import Settings
    from curzor.engine import EngineStatus
    from curzor.pipeline import FrameReport
    from curzor import paths
    from curzor.ui.controller import Controller
    from tests.handgen import make_hand
    s = Settings().with_value("ui", "show_tutorial", False)
    c = Controller(app, s, __import__("pathlib").Path("/tmp/shot-settings.json"), paths.model_path(), dry_run=True)
    # camera view: grey gradient stands in for the camera image (no real photo)
    h, w = 480, 640
    frame = np.tile(np.linspace(70, 40, h, dtype=np.uint8)[:, None, None], (1, w, 3))
    st = EngineStatus("cursor", "Cursor", "Move", True, "point", 0.0, "Right")
    hand = make_hand("point", x=0.55, y=0.78, size=0.22)
    r = FrameReport(status=st, fps=29.8, latency_ms=14.0, frame=frame, hands=[hand], camera_fps=29.8)
    c.show_preview(); c.preview.resize(680, 600); app.processEvents()
    c.preview.show_report(r); app.processEvents()
    c.preview.grab().save("docs/images/camera-view.png")
    c._menu.adjustSize(); c._menu.popup(QPoint(0, 0)); app.processEvents()
    c._menu.grab().save("docs/images/tray-menu.png"); c._menu.hide()
    c.shutdown()


if __name__ == "__main__":
    gestures()
    windows()
