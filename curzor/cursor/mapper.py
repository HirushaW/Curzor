"""Hand position -> screen position.

Absolute mapping: an "active region" of the camera image (a rectangle, by default the
central 55 %) is stretched over the whole virtual desktop, so a small hand movement covers
the screen and you never need to reach the image edges.

Relative mapping: works like a trackpad. Hand motion moves the cursor by
``gain * (1 + acceleration * speed)``; freezing (clutch, pinch) discards hand motion, so
making a fist and moving the hand repositions it without moving the cursor.

Both mappings filter in screen-pixel units with the 1€ filter, then apply a dead zone.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from curzor.config import CursorSettings, SmoothingSettings
from curzor.cursor.filters import OneEuroFilter2D


EDGE_OVERSHOOT = 0.04  # share of the screen the active region reaches past each edge


@dataclass(frozen=True)
class Rect:
    """A rectangle in virtual-desktop pixels (left/top may be negative on multi-monitor setups)."""

    left: int
    top: int
    width: int
    height: int

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Rect needs a positive size")

    @property
    def right(self) -> int:
        """Last pixel column inside the rectangle."""
        return self.left + self.width - 1

    @property
    def bottom(self) -> int:
        """Last pixel row inside the rectangle."""
        return self.top + self.height - 1

    def clamp(self, x: float, y: float) -> tuple[float, float]:
        return min(max(x, self.left), self.right), min(max(y, self.top), self.bottom)


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def region_to_unit(nx: float, ny: float, s: CursorSettings) -> tuple[float, float]:
    """Map an image-normalised point into [0, 1]^2 of the active region (clamped)."""
    x0 = s.region_center_x - s.region_width / 2.0
    y0 = s.region_center_y - s.region_height / 2.0
    return _clamp01((nx - x0) / s.region_width), _clamp01((ny - y0) / s.region_height)


class CursorMapper:
    def __init__(self, cursor: CursorSettings, smoothing: SmoothingSettings) -> None:
        self.cursor = cursor
        self.filter = OneEuroFilter2D(smoothing.min_cutoff, smoothing.beta, smoothing.d_cutoff, smoothing.jitter_speed)
        self.offset = (0.0, 0.0)  # absolute mode: added to the target (keeps a drag from jumping)
        self._last_out: tuple[int, int] | None = None
        self._prev_filtered: tuple[float, float] | None = None
        self._prev_t: float | None = None
        self._rel_pos: tuple[float, float] | None = None

    def reset(self) -> None:
        """Forget all history (hand lost / re-acquired / settings changed)."""
        self.filter.reset()
        self._last_out = None
        self._prev_filtered = None
        self._prev_t = None
        self._rel_pos = None
        self.offset = (0.0, 0.0)

    def hold(self) -> None:
        """Discard hand motion while the cursor is frozen (relative mode: clutch semantics).

        Absolute mode needs nothing: the next position is simply where the hand is.
        """
        self._prev_filtered = None
        self._prev_t = None
        self.filter.reset()

    def set_cursor_position(self, x: float, y: float) -> None:
        """Tell the relative mapper where the cursor currently is."""
        self._rel_pos = (float(x), float(y))
        self._last_out = (int(round(x)), int(round(y)))

    @property
    def last_output(self) -> tuple[int, int] | None:
        return self._last_out

    def update(self, nx: float, ny: float, t: float, screen: Rect) -> tuple[int, int] | None:
        """Feed one hand position (image-normalised, mirror-corrected).

        Returns new integer cursor coordinates, or None if the cursor should not move
        (inside the dead zone).
        """
        if self.cursor.mapping == "relative":
            target = self._relative(nx, ny, t, screen)
        else:
            target = self._absolute(nx, ny, t, screen)
        if target is None:
            return None
        x, y = screen.clamp(*target)
        out = (int(round(x)), int(round(y)))
        if self._last_out is not None:
            dx, dy = out[0] - self._last_out[0], out[1] - self._last_out[1]
            if out == self._last_out or math.hypot(dx, dy) < self.cursor.dead_zone_px:
                return None
        self._last_out = out
        return out

    # ------------------------------------------------------------------ mappings
    def target(self, nx: float, ny: float, screen: Rect) -> tuple[float, float]:
        """Absolute mode: the unfiltered screen point for a hand position (before the offset).

        The region is stretched a little past the screen (EDGE_OVERSHOOT on each side) and the
        result is clamped after filtering, so the edges and corners are reached at once instead
        of the smoothing creeping toward them.
        """
        u, v = region_to_unit(nx, ny, self.cursor)
        u = u * (1 + 2 * EDGE_OVERSHOOT) - EDGE_OVERSHOOT
        v = v * (1 + 2 * EDGE_OVERSHOOT) - EDGE_OVERSHOOT
        return screen.left + u * (screen.width - 1), screen.top + v * (screen.height - 1)

    def _absolute(self, nx: float, ny: float, t: float, screen: Rect) -> tuple[float, float]:
        px, py = self.target(nx, ny, screen)
        return self.filter(px + self.offset[0], py + self.offset[1], t)

    def _relative(self, nx: float, ny: float, t: float, screen: Rect) -> tuple[float, float] | None:
        # Scale so that moving across the active region once equals one screen width/height
        # at gain 1; the 1€ filter then works in the same pixel units as absolute mode.
        px = nx / self.cursor.region_width * screen.width
        py = ny / self.cursor.region_height * screen.height
        fx, fy = self.filter(px, py, t)
        prev, prev_t = self._prev_filtered, self._prev_t
        self._prev_filtered, self._prev_t = (fx, fy), t
        if self._rel_pos is None:
            self._rel_pos = (screen.left + screen.width / 2.0, screen.top + screen.height / 2.0)
        if prev is None or prev_t is None or t <= prev_t:
            return None
        dx, dy = fx - prev[0], fy - prev[1]
        # Speed in screen-widths per second drives the acceleration curve.
        speed = math.hypot(dx / screen.width, dy / screen.height) / (t - prev_t)
        g = self.cursor.gain * (1.0 + self.cursor.acceleration * speed)
        x, y = screen.clamp(self._rel_pos[0] + dx * g, self._rel_pos[1] + dy * g)
        self._rel_pos = (x, y)
        return x, y
