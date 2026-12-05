"""Swipes and a knob, as gesture events (Phase B, motion-gestures).

Swipe: the palm centre travels SWIPE_DISTANCE hand sizes within SWIPE_WINDOW seconds, mostly
along one axis. Knob: a fist turned like a dial; every KNOB_STEP degrees of roll is one step.
Positions come mirror-corrected from HandFeatures, so directions are as the user sees them.
Sends no input; the bindings module maps these events to actions.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

from curzor.gestures.pose import Pose
from curzor.hand import LM, HandFeatures

SWIPE_DISTANCE = 1.5  # hand sizes
SWIPE_WINDOW = 0.3    # seconds
SWIPE_AXIS_RATIO = 2.0
SWIPE_COOLDOWN = 0.5  # seconds
KNOB_STEP = 15.0      # degrees


@dataclass(frozen=True)
class MotionEvent:
    role: str   # "dominant" | "helper"
    kind: str   # "swipe_left" | "swipe_right" | "swipe_up" | "swipe_down" | "knob"
    value: int = 1  # knob: +1 clockwise, -1 counter-clockwise (as the user sees it)


def _roll_degrees(h: HandFeatures) -> float:
    a = h.points[LM.INDEX_MCP, :2]
    b = h.points[LM.PINKY_MCP, :2]
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


class MotionGestures:
    def __init__(self, role: str) -> None:
        self.role = role
        self.reset()

    def reset(self) -> None:
        self._hist: deque[tuple[float, float, float, float]] = deque()  # t, x, y, palm
        self._cooldown_until = -math.inf
        self._knob_ref: float | None = None
        self._knob_last: float | None = None

    def update(self, hand: HandFeatures | None, pose: Pose, t: float) -> list[MotionEvent]:
        if hand is None:
            self.reset_keep_cooldown()
            return []
        out: list[MotionEvent] = []
        if pose == Pose.FIST:
            self._hist.clear()  # a fist is the knob: it never swipes
            out += self._knob(hand)
        else:
            self._knob_ref = self._knob_last = None
            out += self._swipe(hand, t)
        return out

    def reset_keep_cooldown(self) -> None:
        cooldown = self._cooldown_until
        self.reset()
        self._cooldown_until = cooldown

    # ------------------------------------------------------------------- swipe
    def _swipe(self, hand: HandFeatures, t: float) -> list[MotionEvent]:
        cx, cy = (float(v) for v in hand.palm_center)
        self._hist.append((t, cx, cy, hand.palm_size))
        while self._hist and t - self._hist[0][0] > SWIPE_WINDOW:
            self._hist.popleft()
        if t < self._cooldown_until or len(self._hist) < 2:
            return []
        t0, x0, y0, _ = self._hist[0]
        palm = max(sum(h[3] for h in self._hist) / len(self._hist), 1e-6)
        dx, dy = (cx - x0) / palm, (cy - y0) / palm
        ax, ay = abs(dx), abs(dy)
        if max(ax, ay) < SWIPE_DISTANCE:
            return []
        if ax >= SWIPE_AXIS_RATIO * ay:
            kind = "swipe_right" if dx > 0 else "swipe_left"
        elif ay >= SWIPE_AXIS_RATIO * ax:
            kind = "swipe_down" if dy > 0 else "swipe_up"
        else:
            return []  # diagonal
        self._hist.clear()
        self._cooldown_until = t + SWIPE_COOLDOWN
        return [MotionEvent(self.role, kind)]

    # -------------------------------------------------------------------- knob
    def _knob(self, hand: HandFeatures) -> list[MotionEvent]:
        angle = _roll_degrees(hand)
        if self._knob_ref is None or self._knob_last is None:
            self._knob_ref = self._knob_last = angle
            return []
        # unwrap so a turn through ±180° keeps counting
        delta = (angle - self._knob_last + 180.0) % 360.0 - 180.0
        self._knob_last += delta
        out: list[MotionEvent] = []
        while self._knob_last - self._knob_ref >= KNOB_STEP:
            self._knob_ref += KNOB_STEP
            out.append(MotionEvent(self.role, "knob", 1))
        while self._knob_last - self._knob_ref <= -KNOB_STEP:
            self._knob_ref -= KNOB_STEP
            out.append(MotionEvent(self.role, "knob", -1))
        return out
