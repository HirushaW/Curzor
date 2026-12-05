"""Draw mode — docs/phase-c/draw-mode.md."""

import math
import random

from curzor.actions import ButtonDown, Click, KeyChord, MoveTo, RecordingSink, Scroll
from curzor.bindings import Dispatcher, default_bindings, trigger_of, valid_trigger
from curzor.config import Settings
from curzor.cursor.mapper import Rect
from curzor.draw_mode import DrawEvent
from curzor.engine import Engine
from curzor.gestures.strokes import Recognizer, builtin_templates
from tests.handgen import make_hand

FPS = 30
DT = 1 / FPS
ASPECT = 640 / 480


def rig(two_hands=False, menu=False):
    s = (Settings().with_value("camera", "mirror", False).with_value("tracking", "two_hands", two_hands)
         .with_value("gestures", "mode_menu", menu))
    sink = RecordingSink()
    eng = Engine(s, sink, screen=lambda: Rect(0, 0, 1920, 1080),
                 dispatcher=Dispatcher(default_bindings(), foreground_app=lambda: "notepad.exe"),
                 shapes=Recognizer(builtin_templates()))
    return eng, sink


class Pen:
    def __init__(self, eng):
        self.eng, self.t = eng, 0.0

    def frame(self, pose, x=0.5, y=0.6):
        st = self.eng.process([make_hand(pose, x=x, y=y)], self.t)
        self.t += DT
        return st

    def rest(self, seconds=0.3, x=0.5, y=0.6):
        st = None
        for _ in range(round(seconds * FPS)):
            st = self.frame("relaxed", x, y)
        return st

    def stroke(self, path):
        """path: (x, y) wrist positions in image units, drawn with the pinch held."""
        x0, y0 = path[0]
        self.rest(0.2, x0, y0)
        for _ in range(4):  # pinch confirms before moving
            self.frame("pinch_index", x0, y0)
        for x, y in path:
            self.frame("pinch_index", x, y)
        x1, y1 = path[-1]
        return self.rest(0.3, x1, y1)


def circle_path(cx=0.5, cy=0.6, r=0.15, n=60):
    return [(cx + r * math.cos(2 * math.pi * k / n) / ASPECT, cy + r * math.sin(2 * math.pi * k / n))
            for k in range(n + 1)]


def square_path(cx=0.5, cy=0.6, h=0.15, per_side=15):
    c = [(-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1)]
    out = []
    for (ax, ay), (bx, by) in zip(c, c[1:]):
        for k in range(per_side):
            f = k / per_side
            out.append((cx + h * (ax + (bx - ax) * f) / ASPECT, cy + h * (ay + (by - ay) * f)))
    return out + [(cx - h / ASPECT, cy - h)]


def keys(sink):
    return [a.keys for a in sink.actions if isinstance(a, KeyChord)]


def mouse(sink):
    return [a for a in sink.actions if isinstance(a, (Click, ButtonDown, Scroll, MoveTo))]


def test_circle_runs_the_circle_binding_once():
    eng, sink = rig()
    eng.set_mode("draw")
    st = Pen(eng).stroke(circle_path())
    assert keys(sink) == [("win", "shift", "s")]
    assert st.mode == "draw" and st.last_shape == "Drew: circle"


def test_square_runs_the_square_binding():
    eng, sink = rig()
    eng.set_mode("draw")
    Pen(eng).stroke(square_path())
    assert keys(sink) == [("win", "up")]  # window.maximize


def test_scribble_runs_nothing_and_says_so():
    rng = random.Random(11)
    x, y, path = 0.5, 0.6, []
    for _ in range(60):
        x, y = x + rng.gauss(0, 0.02), y + rng.gauss(0, 0.02)
        path.append((x, y))
    assert Recognizer(builtin_templates()).recognize([(px * ASPECT, py) for px, py in path]).name is None
    eng, sink = rig()
    eng.set_mode("draw")
    st = Pen(eng).stroke(path)
    assert keys(sink) == [] and st.last_shape == "Not recognised"


def test_tiny_stroke_is_ignored_silently():
    eng, sink = rig()
    eng.set_mode("draw")
    st = Pen(eng).stroke(circle_path(r=0.03))
    assert keys(sink) == [] and st.last_shape == ""


def test_losing_the_hand_or_pausing_mid_stroke_runs_nothing():
    eng, sink = rig()
    eng.set_mode("draw")
    pen = Pen(eng)
    path = circle_path()
    pen.rest(0.2, *path[0])
    for p in [path[0]] * 4 + path:  # a whole circle, pen still down...
        pen.frame("pinch_index", *p)
    for _ in range(15):  # ...then the hand is gone 0.5 s
        eng.process([], pen.t)
        pen.t += DT
    pen.rest(0.3, *path[-1])  # the hand comes back open: the old stroke must not count
    for p in [path[0]] * 4 + path:
        pen.frame("pinch_index", *p)
    eng.toggle_pause()
    eng.toggle_pause()
    pen.rest(0.3, *path[-1])
    assert keys(sink) == []


def test_draw_mode_never_touches_the_mouse():
    eng, sink = rig()
    eng.set_mode("draw")
    pen = Pen(eng)
    pen.stroke(circle_path())
    pen.rest(0.5, 0.3, 0.4)
    for _ in range(20):
        pen.frame("pinch_middle")
    for _ in range(20):
        pen.frame("two")
    assert mouse(sink) == []


def test_menu_left_switches_to_draw_and_centre_fist_cancels():
    from tests.test_mode_menu import Driver, rig as menu_rig

    eng, _ = menu_rig()
    d = Driver(eng)
    highlight, st = d.choose(-0.25, 0)
    assert highlight == "draw" and st.mode == "draw" and st.mode_title == "Draw"
    highlight, st = d.choose(0, 0)
    assert highlight == "" and st.mode == "draw"


def test_draw_triggers():
    assert trigger_of(DrawEvent("circle")) == "draw.circle"
    assert valid_trigger("draw.circle") and valid_trigger("draw.my_c")
    assert not valid_trigger("draw.") and not valid_trigger("draw.a b") and not valid_trigger("draw.x.y")


def test_overlong_stroke_is_dropped():
    from curzor.draw_mode import MAX_STROKE_S

    eng, sink = rig()
    eng.set_mode("draw")
    pen = Pen(eng)
    path = circle_path(n=round((MAX_STROKE_S + 1) * FPS))
    pen.stroke(path)  # one slow circle taking longer than the limit
    assert keys(sink) == []


def test_capture_mode_records_strokes_without_running_them():
    eng, sink = rig()
    eng.set_mode("draw")
    eng.capture_strokes(True)
    pen = Pen(eng)
    st = pen.stroke(circle_path())
    assert keys(sink) == [] and st.captured_id == 1 and len(st.captured_stroke) >= 30
    st = pen.stroke(square_path())
    assert st.captured_id == 2
    eng.capture_strokes(False)
    pen.stroke(circle_path())
    assert keys(sink) == [("win", "shift", "s")]


def test_opening_the_pinch_adds_no_tail_to_the_stroke():
    eng, _ = rig()
    eng.set_mode("draw")
    eng.capture_strokes(True)
    st = Pen(eng).stroke(square_path(h=0.15))
    xs = [p[0] for p in st.captured_stroke]
    ys = [p[1] for p in st.captured_stroke]
    assert max(xs) - min(xs) <= 0.3 + 0.01 and max(ys) - min(ys) <= 0.3 + 0.01
