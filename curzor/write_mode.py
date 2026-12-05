"""Write mode (Phase D spike, experimental): write lower-case letters in the air to type them.

The pen is the point between the thumb and index fingertips, down while they are pinched (as in
Draw mode). A letter may take several strokes; it ends when the pen stays up for LETTER_PAUSE_S.
Then it is recognised and typed. A single straight stroke to the right is a space, to the left a
Backspace. Write mode never moves the mouse.
"""

from __future__ import annotations

from curzor.actions import Action, KeyChord, TypeText
from curzor.config import Settings
from curzor.gestures.letters import LetterRecognizer, line_gesture
from curzor.gestures.pinch import PinchDetector, PinchEvent
from curzor.hand import LM
from curzor.modes import FrameContext, Mode

LETTER_PAUSE_S = 0.6     # pen up this long ends the letter
MAX_LETTER_S = 8.0       # a letter taking longer is dropped
MAX_LETTER_POINTS = 800
MIN_LETTER_SIZE = 0.6    # hand sizes: smaller letters are ignored
RESULT_SHOW_S = 1.5


class WriteMode(Mode):
    name = "write"
    title = "Write"

    def __init__(self, settings: Settings, recognizer: LetterRecognizer) -> None:
        g = settings.gestures
        self.pen = PinchDetector(g.pinch_close, g.pinch_open, g.confirm_frames)
        self.recognizer = recognizer
        self.result = ""
        self._result_t = 0.0
        self._reset_letter()

    def _reset_letter(self) -> None:
        self.strokes: list[list[tuple[float, float]]] = []
        self.stroke: list[tuple[float, float]] = []
        self._palm = 0.0
        self._started: float | None = None
        self._lifted = 0.0
        self._dropped = False

    def enter(self, t: float) -> list[Action]:
        self.pen.reset()
        self._reset_letter()
        return []

    def exit(self, t: float) -> list[Action]:
        return self.enter(t)

    def busy(self) -> bool:
        return bool(self.stroke or self.strokes)

    def status(self) -> str:
        return "Writing" if self.busy() else "Pinch to write"

    def shown_result(self, t: float) -> str:
        return self.result if self.result and t - self._result_t <= RESULT_SHOW_S else ""

    def _show(self, text: str, t: float) -> None:
        self.result, self._result_t = text, t

    def update(self, ctx: FrameContext) -> list[Action]:
        f, t = ctx.hand, ctx.t
        if f is None:
            if ctx.lost:
                self.pen.reset()
                self._reset_letter()
            return []
        ratio = f.pinch_ratio("index")
        ev = self.pen.update(ratio, t)
        if ev == PinchEvent.PRESS:
            if self._started is None:
                self._started = t
            self.stroke = []
        closed = ratio is not None and ratio < self.pen.close  # opening fingers move the midpoint: no tail
        if self.pen.pressed and not self._dropped and closed:
            n = sum(len(s) for s in self.strokes) + len(self.stroke)
            if t - (self._started or t) > MAX_LETTER_S or n >= MAX_LETTER_POINTS:
                self._reset_letter()
                self._dropped = True  # wait for the pen to lift
            else:
                tip = (f.points[LM.THUMB_TIP, :2] + f.points[LM.INDEX_TIP, :2]) / 2.0
                self.stroke.append((float(tip[0]), float(tip[1])))
                self._palm = max(self._palm, f.palm_size)
        if ev == PinchEvent.RELEASE:
            if self._dropped:
                self._reset_letter()
            elif self.stroke:
                self.strokes.append(self.stroke)
                self.stroke = []
            self._lifted = t
        if not self.pen.pressed and self.strokes and t - self._lifted >= LETTER_PAUSE_S:
            return self._finish(t)
        return []

    def _finish(self, t: float) -> list[Action]:
        strokes, palm = self.strokes, self._palm
        self._reset_letter()
        xs = [p[0] for s in strokes for p in s]
        ys = [p[1] for s in strokes for p in s]
        if palm <= 0 or max(max(xs) - min(xs), max(ys) - min(ys)) < MIN_LETTER_SIZE * palm:
            return []
        line = line_gesture(strokes)
        if line == "space":
            self._show("Space", t)
            return [TypeText(" ")]
        if line == "backspace":
            self._show("Backspace", t)
            return [KeyChord(("backspace",))]
        m = self.recognizer.recognize(strokes)
        if m.letter is None:
            self._show("Not recognised", t)
            return []
        self._show(f"Wrote: {m.letter}", t)
        return [TypeText(m.letter)]
