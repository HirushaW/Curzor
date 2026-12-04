"""Joystick-style scrolling.

When the scroll pose starts, the hand position becomes the reference. Moving the hand
away from it (beyond a dead zone, measured in hand sizes) scrolls at a speed proportional
to the distance; returning to the reference stops. Holding the hand slightly up keeps
scrolling, which is far less tiring than repeatedly swiping.

Windows wheel units: 120 = one notch. By default smaller, smoother deltas are sent; the
whole_notches setting sends multiples of 120 only, for apps that ignore partial notches. Positive vertical scrolls up (content moves down,
like rolling the wheel away from you); positive horizontal scrolls right.
"""

from __future__ import annotations

from curzor.actions import Scroll
from curzor.config import ScrollSettings

WHEEL_DELTA = 120  # one notch
UNITS_PER_SECOND = 600.0  # at speed 1.0 and one hand-size past the dead zone (= 5 notches/s)


class ScrollController:
    def __init__(self, settings: ScrollSettings) -> None:
        self.s = settings
        self.stop()

    @property
    def active(self) -> bool:
        return self._ref is not None

    def start(self, x: float, y: float, palm_size: float, t: float) -> None:
        self._ref = (x, y)
        self._palm = max(palm_size, 1e-6)
        self._t = t
        self._acc_v = 0.0
        self._acc_h = 0.0

    def stop(self) -> None:
        self._ref: tuple[float, float] | None = None
        self._palm = 1.0
        self._t: float | None = None
        self._acc_v = 0.0
        self._acc_h = 0.0

    def _rate(self, displacement: float) -> float:
        mag = abs(displacement) - self.s.dead_zone
        if mag <= 0:
            return 0.0
        rate = UNITS_PER_SECOND * self.s.speed * mag
        return rate if displacement > 0 else -rate

    def update(self, x: float, y: float, t: float) -> Scroll | None:
        """x, y in the same units as palm_size (aspect-corrected, mirror-corrected)."""
        if self._ref is None or self._t is None:
            return None
        dt = t - self._t
        self._t = t
        if dt <= 0:
            return None
        dt = min(dt, 0.1)  # a stalled frame must not cause a huge scroll jump
        sign = -1.0 if self.s.natural else 1.0
        dv = (self._ref[1] - y) / self._palm  # hand up -> positive
        dh = (x - self._ref[0]) / self._palm  # hand right -> positive
        self._acc_v += sign * self._rate(dv) * dt
        if self.s.horizontal:
            self._acc_h += sign * self._rate(dh) * dt
        # Truncate toward zero and keep the remainder. Some older apps ignore deltas below one
        # notch (they compute delta / 120 per message), so whole_notches sends full notches only.
        step = WHEEL_DELTA if self.s.whole_notches else 1
        v = int(round(self._acc_v, 6) / step) * step
        h = int(round(self._acc_h, 6) / step) * step
        self._acc_v -= v
        self._acc_h -= h
        if v == 0 and h == 0:
            return None
        return Scroll(vertical=v, horizontal=h)
