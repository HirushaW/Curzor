"""Pinch detection with hysteresis and frame confirmation.

A pinch "closes" only after the thumb-to-finger ratio stays below ``close`` for
``confirm_frames`` frames, and "opens" only after it stays above ``open`` for the same
number of frames. The gap between the two thresholds stops the signal from flickering
around a single threshold, which is what causes accidental double clicks.
"""

from __future__ import annotations

from enum import Enum


class PinchEvent(str, Enum):
    PRESS = "press"
    RELEASE = "release"


class PinchDetector:
    def __init__(self, close: float, open_: float, confirm_frames: int = 2,
                 instant_below: float | None = None) -> None:
        if not open_ > close:
            raise ValueError("open threshold must be greater than close threshold")
        if confirm_frames < 1:
            raise ValueError("confirm_frames must be >= 1")
        self.close = close
        self.open = open_
        self.confirm_frames = confirm_frames
        # A firm touch (ratio below this) presses at once: a quick tap can last a single frame.
        self.instant_below = instant_below
        self.reset()

    def reset(self) -> None:
        self.pressed = False
        self.press_time: float | None = None
        self._count = 0

    def update(self, ratio: float | None, t: float, allow_press: bool = True) -> PinchEvent | None:
        """Feed one frame's ratio. ``None`` (finger not usable) counts as 'open'.

        ``allow_press=False`` blocks a new press (e.g. the finger is curled into the palm)
        but never blocks a release.
        """
        if not self.pressed:
            if ratio is not None and allow_press and ratio < self.close:
                self._count += 1
                firm = self.instant_below is not None and ratio < self.instant_below
                if self._count >= self.confirm_frames or firm:
                    self.pressed, self.press_time, self._count = True, t, 0
                    return PinchEvent.PRESS
            else:
                self._count = 0
            return None
        if ratio is None or ratio > self.open:
            self._count += 1
            if self._count >= self.confirm_frames:
                self.pressed, self.press_time, self._count = False, None, 0
                return PinchEvent.RELEASE
        else:
            self._count = 0
        return None

    def held_for(self, t: float) -> float:
        """Seconds since the confirmed press (0 if not pressed)."""
        if not self.pressed or self.press_time is None:
            return 0.0
        return max(0.0, t - self.press_time)
