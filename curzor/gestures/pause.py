"""The pause/resume gesture: an open, spread, still hand held for a while.

Moving the cursor with a relaxed open hand is normal, so three things must all be true
before the timer runs: all four fingers straight, fingers spread wide (Pose.OPEN), and the
palm nearly still. After the gesture fires, the hand must leave the OPEN pose before it can
fire again, so holding the palm up does not toggle pause on and off repeatedly.
"""

from __future__ import annotations

import math

from curzor.config import PauseSettings
from curzor.gestures.pose import Pose
from curzor.hand import HandFeatures


class PauseGesture:
    SPEED_SMOOTHING = 0.5  # EMA weight of the newest speed sample

    def __init__(self, settings: PauseSettings) -> None:
        self.s = settings
        self.reset()

    def reset(self) -> None:
        self._start: float | None = None
        self._armed = True
        self._prev: tuple[float, float, float] | None = None  # x, y, t
        self._speed = 0.0

    def progress(self, t: float) -> float:
        """0..1 progress of the current hold, for the HUD."""
        if self._start is None:
            return 0.0
        return min(1.0, (t - self._start) * 1000.0 / self.s.hold_ms)

    def update(self, f: HandFeatures | None, pose: Pose, t: float) -> bool:
        """Returns True on the frame the gesture completes."""
        if not self.s.gesture_enabled or f is None:
            # A single missing frame must not re-arm the gesture (that would let a held palm
            # toggle twice); the engine calls reset() once the hand is really lost.
            self._start = None
            self._prev = None
            return False

        cx, cy = (float(v) for v in f.palm_center)
        if self._prev is not None and t > self._prev[2]:
            dt = t - self._prev[2]
            inst = math.hypot(cx - self._prev[0], cy - self._prev[1]) / f.palm_size / dt
            self._speed = self.SPEED_SMOOTHING * inst + (1 - self.SPEED_SMOOTHING) * self._speed
        elif self._prev is None:
            self._speed = 0.0
        self._prev = (cx, cy, t)

        if pose != Pose.OPEN:
            self._armed = True
            self._start = None
            return False
        if not self._armed or self._speed > self.s.still_max:
            self._start = None
            return False
        if self._start is None:
            self._start = t
            return False
        if (t - self._start) * 1000.0 >= self.s.hold_ms:
            self._start = None
            self._armed = False
            return True
        return False
