"""The 1€ (One Euro) filter.

Casiez, G., Roussel, N., Vogel, D. "1€ Filter: A Simple Speed-based Low-pass Filter for
Noisy Input in Interactive Systems." CHI '12, pp. 2527-2530. doi:10.1145/2207676.2208639

An exponential low-pass filter whose cut-off frequency rises with the signal's speed:
steady when the hand is still, responsive when it moves fast. Timestamps (seconds) drive
the sampling period, so a variable camera frame rate is handled correctly.
"""

from __future__ import annotations

import math


def smoothing_factor(dt: float, cutoff: float) -> float:
    """alpha = 1 / (1 + tau/dt), with tau = 1 / (2*pi*cutoff)."""
    tau = 1.0 / (2.0 * math.pi * cutoff)
    return 1.0 / (1.0 + tau / dt)


class OneEuroFilter:
    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.0, d_cutoff: float = 1.0,
                 jitter_speed: float = 0.0) -> None:
        if jitter_speed < 0:
            raise ValueError("jitter_speed must be >= 0")
        self.jitter_speed = float(jitter_speed)
        if min_cutoff <= 0 or d_cutoff <= 0:
            raise ValueError("cutoff frequencies must be positive")
        if beta < 0:
            raise ValueError("beta must be >= 0")
        self.min_cutoff = float(min_cutoff)
        self.beta = float(beta)
        self.d_cutoff = float(d_cutoff)
        self.reset()

    def reset(self) -> None:
        self._x: float | None = None
        self._dx = 0.0
        self._t: float | None = None

    @property
    def value(self) -> float | None:
        return self._x

    def __call__(self, x: float, t: float) -> float:
        x = float(x)
        if self._x is None or self._t is None:
            self._x, self._dx, self._t = x, 0.0, t
            return x
        dt = t - self._t
        if dt <= 0:
            # Duplicate or out-of-order timestamp: keep the previous estimate.
            return self._x
        a_d = smoothing_factor(dt, self.d_cutoff)
        dx = (x - self._x) / dt
        dx_hat = a_d * dx + (1.0 - a_d) * self._dx
        # Speeds below jitter_speed are treated as tracking noise, not movement, so a still hand
        # gets the full min_cutoff smoothing (an extension of the paper's formula; 0 = as published).
        cutoff = self.min_cutoff + self.beta * max(0.0, abs(dx_hat) - self.jitter_speed)
        a = smoothing_factor(dt, cutoff)
        x_hat = a * x + (1.0 - a) * self._x
        self._x, self._dx, self._t = x_hat, dx_hat, t
        return x_hat


class OneEuroFilter2D:
    """Independent 1€ filters on x and y with shared parameters."""

    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.0, d_cutoff: float = 1.0,
                 jitter_speed: float = 0.0) -> None:
        self.fx = OneEuroFilter(min_cutoff, beta, d_cutoff, jitter_speed)
        self.fy = OneEuroFilter(min_cutoff, beta, d_cutoff, jitter_speed)

    def reset(self) -> None:
        self.fx.reset()
        self.fy.reset()

    def __call__(self, x: float, y: float, t: float) -> tuple[float, float]:
        return self.fx(x, t), self.fy(y, t)
