"""Developer tool: redraw the pictures in docs/images used by the README.

Usage (from the repo root): python tools/make_readme_images.py

banner.svg, how-it-works.svg, features.svg and gestures.png are illustrations, the hands drawn
from the synthetic hand used in the tests. camera-view.png and tray-menu.png are the real app windows rendered offscreen, the camera view with that simulated hand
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


# ---------------------------------------------------------------- designed SVGs (illustrations)
from tests.handgen import make_hand, ASPECT
from curzor.ui.preview import CONNECTIONS

FONT = "font-family=\"Segoe UI, Inter, Helvetica, Arial, sans-serif\""


def hand_svg(pose, cx, cy, scale, bone="#c7d2fe", joint="#ffffff", tip=None, tip_color="#ffc400", width=4.0):
    lm = make_hand(pose, x=0.5, y=0.75, size=0.32, pinch_gap=0.02).landmarks
    pts = [((x * ASPECT - 0.5 * ASPECT) * scale + cx, (y - 0.5) * scale + cy) for x, y, _ in lm]
    out = []
    for a, b in CONNECTIONS:
        out.append(f'<line x1="{pts[a][0]:.1f}" y1="{pts[a][1]:.1f}" x2="{pts[b][0]:.1f}" y2="{pts[b][1]:.1f}" '
                   f'stroke="{bone}" stroke-width="{width}" stroke-linecap="round"/>')
    for x, y in pts:
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{width * 0.9:.1f}" fill="{joint}"/>')
    if tip is not None:
        x, y = pts[tip]
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{width * 2.6:.1f}" fill="{tip_color}"/>')
    return "\n".join(out), pts


def banner():
    W, H = 1200, 360
    hand, pts = hand_svg("point", 900, 225, 370, tip=8)
    tx, ty = pts[8]
    cursor = (f'<g transform="translate({tx + 70:.0f},{ty - 70:.0f})">'
              '<path d="M0 0 L0 46 L12 34 L21 54 L29 50 L20 31 L36 31 Z" fill="#ffffff" stroke="#111827" stroke-width="2.5" stroke-linejoin="round"/></g>'
              f'<path d="M{tx + 14:.0f} {ty - 12:.0f} Q {tx + 40:.0f} {ty - 60:.0f} {tx + 64:.0f} {ty - 66:.0f}" '
              'stroke="#ffc400" stroke-width="3" fill="none" stroke-dasharray="6 7" stroke-linecap="round"/>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Curzor: control your PC with your hand">
<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1e1b4b"/><stop offset="1" stop-color="#2563eb"/></linearGradient></defs>
<rect width="{W}" height="{H}" rx="24" fill="url(#bg)"/>
<g opacity="0.08" fill="#ffffff">{"".join(f'<circle cx="{40 + 48 * i}" cy="{40 + 48 * j}" r="2"/>' for i in range(25) for j in range(7))}</g>
<text x="70" y="150" {FONT} font-size="84" font-weight="800" fill="#ffffff">Curzor</text>
<text x="74" y="200" {FONT} font-size="28" fill="#e0e7ff">Control your Windows PC with your hand.</text>
<text x="74" y="240" {FONT} font-size="22" fill="#c7d2fe">Just a webcam. No extra hardware. Fully offline.</text>
<g {FONT} font-size="17" font-weight="600">
<rect x="74" y="272" width="150" height="38" rx="19" fill="#ffc400"/><text x="149" y="297" text-anchor="middle" fill="#1e1b4b">Point to move</text>
<rect x="236" y="272" width="140" height="38" rx="19" fill="#ffffff" opacity="0.92"/><text x="306" y="297" text-anchor="middle" fill="#1e1b4b">Tap to click</text>
<rect x="388" y="272" width="170" height="38" rx="19" fill="#ffffff" opacity="0.92"/><text x="473" y="297" text-anchor="middle" fill="#1e1b4b">Private by design</text>
</g>
{hand}
{cursor}
</svg>'''


def how_it_works():
    W, H = 1200, 290
    steps = [("Webcam", "sees your hand", "cam"), ("Hand tracking", "21 points, on your PC", "hand"),
             ("Gesture", "point, tap, scroll…", "tap"), ("Mouse", "moves, clicks, types", "mouse")]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="How Curzor works: webcam, hand tracking, gesture, mouse">',
           f'<rect width="{W}" height="{H}" rx="20" fill="#f8fafc" stroke="#e2e8f0"/>',
           f'<text x="{W / 2}" y="40" text-anchor="middle" {FONT} font-size="22" font-weight="700" fill="#1e293b">How it works</text>']
    for i, (title, sub, icon) in enumerate(steps):
        cx = 150 + i * 300
        out.append(f'<circle cx="{cx}" cy="125" r="56" fill="#ffffff" stroke="#2563eb" stroke-width="3"/>')
        if icon == "cam":
            out.append(f'<rect x="{cx - 30}" y="105" width="60" height="40" rx="8" fill="#2563eb"/><circle cx="{cx}" cy="125" r="12" fill="#ffffff"/><circle cx="{cx}" cy="125" r="6" fill="#1e1b4b"/>')
        elif icon == "hand":
            h, _ = hand_svg("open", cx, 128, 120, bone="#2563eb", joint="#1e3a8a", width=2.2)
            out.append(h)
        elif icon == "tap":
            h, _ = hand_svg("pinch_index", cx, 128, 120, bone="#94a3b8", joint="#334155", tip=8, width=2.2)
            out.append(h)
        else:
            out.append(f'<g transform="translate({cx - 14},{100})"><path d="M0 0 L0 46 L12 34 L21 54 L29 50 L20 31 L36 31 Z" fill="#2563eb" stroke="#1e1b4b" stroke-width="2" stroke-linejoin="round"/></g>')
        out.append(f'<text x="{cx}" y="212" text-anchor="middle" {FONT} font-size="19" font-weight="700" fill="#1e293b">{title}</text>')
        out.append(f'<text x="{cx}" y="236" text-anchor="middle" {FONT} font-size="15" fill="#64748b">{sub}</text>')
        if i < 3:
            out.append(f'<path d="M{cx + 72} 125 L{cx + 222} 125" stroke="#93c5fd" stroke-width="4" stroke-linecap="round"/>'
                       f'<path d="M{cx + 212} 115 L{cx + 226} 125 L{cx + 212} 135" fill="none" stroke="#93c5fd" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')
    out.append(f'<text x="{W / 2}" y="{H - 16}" text-anchor="middle" {FONT} font-size="13" fill="#64748b">No video ever leaves your computer</text>')
    out.append("</svg>")
    return "\n".join(out)


def features():
    cards = [("☝", "Fingertip cursor", "The cursor follows the tip\nof your index finger"),
             ("👌", "Tap to click", "Index on thumb clicks;\nhold it to drag"),
             ("↕", "Scroll and right-click", "Two fingers up scrolls;\nmiddle tap right-clicks"),
             ("⌨", "On-screen keyboard", "Point at keys and tap,\nwith word suggestions"),
             ("✋", "Your own gestures", "Teach a pose or a shape\nand choose what it does"),
             ("🔒", "Offline and private", "Tracking runs on your PC;\nno networking code")]
    W, cw, ch, gap = 1200, 376, 150, 36
    H = 2 * ch + gap + 40
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Features">']
    colors = ["#2563eb", "#7c3aed", "#0891b2", "#059669", "#d97706", "#db2777"]
    for k, (icon, title, sub) in enumerate(cards):
        x = 20 + (k % 3) * (cw + 16)
        y = 20 + (k // 3) * (ch + gap)
        c = colors[k]
        out.append(f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="18" fill="#ffffff" stroke="#e2e8f0" stroke-width="2"/>')
        out.append(f'<rect x="{x}" y="{y}" width="8" height="{ch}" rx="4" fill="{c}"/>')
        out.append(f'<circle cx="{x + 56}" cy="{y + 56}" r="30" fill="{c}" opacity="0.12"/>')
        out.append(f'<text x="{x + 56}" y="{y + 67}" text-anchor="middle" font-size="30" fill="{c}" {FONT}>{icon}</text>')
        out.append(f'<text x="{x + 102}" y="{y + 64}" {FONT} font-size="21" font-weight="700" fill="#1e293b">{title}</text>')
        for j, line in enumerate(sub.split("\n")):
            out.append(f'<text x="{x + 30}" y="{y + 108 + j * 24}" {FONT} font-size="16" fill="#475569">{line}</text>')
    out.append("</svg>")
    return "\n".join(out)



def svgs() -> None:
    for name, fn in [("banner", banner), ("how-it-works", how_it_works), ("features", features)]:
        with open(f"docs/images/{name}.svg", "w", encoding="utf-8") as fh:
            fh.write(fn())


if __name__ == "__main__":
    gestures()
    windows()
    svgs()
