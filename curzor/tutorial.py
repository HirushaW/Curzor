"""Getting-started tutorial (Phase E): one step per basic gesture, each checked live.

Pure logic: it reads only the engine status of each frame, so it is tested without a camera.
Steps for gestures that are turned off in the settings are left out.
"""

from __future__ import annotations

from dataclasses import dataclass

from curzor.config import Settings
from curzor.engine import EngineStatus


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    text: str


SEE_S = 1.0
MOVE_S = 1.5
SCROLL_S = 0.5
CLUTCH_S = 0.2
DWELL_READY = 0.9


def steps_for(s: Settings) -> list[Step]:
    g = s.gestures
    out = [
        Step("see", "Show your hand", "Hold one hand up in front of the camera, palm towards it, about an arm's "
                                      "length away. The status in the corner says 'Move' when Curzor sees it."),
        Step("move", "Move the cursor", "Point with your index finger and move slowly. The cursor "
                                        "follows your index fingertip. Small movements are enough."),
        Step("click", "Click", "Tap your index fingertip on your thumb tip and open again. The cursor holds still "
                               "while you tap, so the click lands where you pointed."
                               + (" Holding them together drags." if g.drag_enabled else "")),
    ]
    if g.right_click_enabled:
        out.append(Step("right_click", "Right click", "Touch your thumb and middle fingertip together, then open."))
    if s.scroll.enabled:
        out.append(Step("scroll", "Scroll", "Raise your index and middle fingers together (a 'V' sign) and move "
                                            "your hand up or down."))
    if g.clutch_enabled:
        out.append(Step("clutch", "Clutch", "Make a fist: the cursor stops, so you can move your hand back "
                                            "to a comfortable place. Open your hand to carry on."))
    if g.dwell_click:
        out.append(Step("dwell", "Dwell click", "Move the cursor somewhere, then hold your hand still. "
                                                "It clicks by itself when the ring in the corner fills up."))
    out.append(Step("pause", "Pause and resume",
                    ("Hold your hand open with the fingers spread, and keep it still until Curzor pauses. "
                     "Do it again to resume. " if s.pause.gesture_enabled else "")
                    + "Ctrl+Alt+H also pauses and resumes."))
    return out


class Tutorial:
    def __init__(self, steps: list[Step]) -> None:
        self.steps = steps
        self.index = 0
        self._enter_step()

    @property
    def done(self) -> bool:
        return self.index >= len(self.steps)

    @property
    def current(self) -> Step | None:
        return None if self.done else self.steps[self.index]

    def _enter_step(self) -> None:
        self._acc = 0.0          # seconds the step's gesture has been seen
        self._last_t: float | None = None
        self._clicks: int | None = None   # counters when the step started
        self._right: int | None = None
        self._flag = False       # pause: was paused / dwell: the ring was nearly full

    def skip(self) -> None:
        if not self.done:
            self.index += 1
            self._enter_step()

    def _next(self) -> None:
        self.skip()

    def feed(self, st: EngineStatus, t: float) -> None:
        if self.done:
            return
        dt = 0.0 if self._last_t is None else max(0.0, min(0.2, t - self._last_t))
        self._last_t = t
        if self._clicks is None or st.clicks < self._clicks:  # a settings change restarts the counters
            self._clicks = st.clicks
        if self._right is None or st.right_clicks < self._right:
            self._right = st.right_clicks
        key = self.steps[self.index].key
        in_cursor = st.mode == "cursor" and st.hand_present
        if key == "see":
            self._acc = self._acc + dt if st.hand_present else 0.0
            if self._acc >= SEE_S:
                self._next()
        elif key == "move":
            if in_cursor and st.gesture == "Move":
                self._acc += dt
            if self._acc >= MOVE_S:
                self._next()
        elif key == "click":
            if st.clicks > self._clicks:
                self._next()
        elif key == "right_click":
            if st.right_clicks > self._right:
                self._next()
        elif key == "scroll":
            if in_cursor and st.gesture == "Scroll":
                self._acc += dt
            if self._acc >= SCROLL_S:
                self._next()
        elif key == "clutch":
            if in_cursor and st.gesture == "Clutch":
                self._acc += dt
            if self._acc >= CLUTCH_S:
                self._next()
        elif key == "dwell":
            if st.clicks > self._clicks:
                if self._flag:
                    self._next()
                    return
                self._clicks = st.clicks  # a pinch click: keep waiting for a dwell
            self._flag = st.dwell_progress >= DWELL_READY
        elif key == "pause":
            if st.mode == "paused":
                self._flag = True
            elif self._flag:
                self._next()
