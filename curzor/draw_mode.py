"""Draw mode (Phase C): draw a shape in the air with the cursor hand to run its command.

The pen is the point between the thumb and index fingertips; it is down while they are pinched.
When the pen lifts, the stroke is matched against the shapes and a DrawEvent is queued for the
bindings. Draw mode never moves the mouse or clicks.
"""

from __future__ import annotations

from dataclasses import dataclass

from curzor.actions import Action
from curzor.config import Settings
from curzor.gestures.pinch import PinchDetector, PinchEvent
from curzor.gestures.strokes import MIN_POINTS, Recognizer
from curzor.hand import LM
from curzor.modes import FrameContext, Mode

MIN_STROKE_SIZE = 1.0   # hand sizes: smaller strokes are ignored
MAX_STROKE_S = 6.0      # longer strokes are dropped
MAX_STROKE_POINTS = 600
RESULT_SHOW_S = 1.5


@dataclass(frozen=True)
class DrawEvent:
    name: str


class DrawMode(Mode):
    name = "draw"
    title = "Draw"

    def __init__(self, settings: Settings, recognizer: Recognizer) -> None:
        g = settings.gestures
        self.pen = PinchDetector(g.pinch_close, g.pinch_open, g.confirm_frames)
        self.recognizer = recognizer
        self.stroke: list[tuple[float, float]] = []
        self._palm = 0.0
        self._started = 0.0
        self._dropped = False   # the stroke ran too long: wait for the pen to lift
        self._events: list[DrawEvent] = []
        self.result = ""
        self._result_t = 0.0
        self.capture_only = False  # recording a new shape: keep strokes, recognise nothing
        self.captured: tuple[int, tuple[tuple[float, float], ...]] = (0, ())

    def _reset_stroke(self) -> None:
        self.stroke, self._palm, self._dropped = [], 0.0, False

    def enter(self, t: float) -> list[Action]:
        self.pen.reset()
        self._reset_stroke()
        return []

    def exit(self, t: float) -> list[Action]:
        self.pen.reset()
        self._reset_stroke()
        return []

    def take_events(self) -> list[DrawEvent]:
        out, self._events = self._events, []
        return out

    def status(self) -> str:
        return "Drawing" if self.stroke else "Pinch to draw"

    def shown_result(self, t: float) -> str:
        return self.result if self.result and t - self._result_t <= RESULT_SHOW_S else ""

    def busy(self) -> bool:
        return bool(self.stroke)

    def update(self, ctx: FrameContext) -> list[Action]:
        f = ctx.hand
        if f is None:
            if ctx.lost:
                self.pen.reset()
                self._reset_stroke()
            return []
        ratio = f.pinch_ratio("index")
        ev = self.pen.update(ratio, ctx.t)
        if ev == PinchEvent.PRESS:
            self._reset_stroke()
            self._started = ctx.t
        closed = ratio is not None and ratio < self.pen.close  # opening fingers move the midpoint: no tail
        if self.pen.pressed and not self._dropped and closed:
            if ctx.t - self._started > MAX_STROKE_S or len(self.stroke) >= MAX_STROKE_POINTS:
                self.stroke, self._dropped = [], True
            else:
                tip = (f.points[LM.THUMB_TIP, :2] + f.points[LM.INDEX_TIP, :2]) / 2.0
                self.stroke.append((float(tip[0]), float(tip[1])))
                self._palm = max(self._palm, f.palm_size)
        if ev == PinchEvent.RELEASE:
            self._finish(ctx.t)
        return []

    def _finish(self, t: float) -> None:
        pts, palm = self.stroke, self._palm
        self._reset_stroke()
        if len(pts) < MIN_POINTS or palm <= 0:
            return
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        if max(max(xs) - min(xs), max(ys) - min(ys)) < MIN_STROKE_SIZE * palm:
            return
        if self.capture_only:
            self.captured = (self.captured[0] + 1, tuple(pts))
            return
        m = self.recognizer.recognize(pts)
        self.result, self._result_t = (f"Drew: {m.name}" if m.name else "Not recognised"), t
        if m.name:
            self._events.append(DrawEvent(m.name))
