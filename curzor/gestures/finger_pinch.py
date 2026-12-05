"""Thumb pinches to each of the four fingers, as gesture events (Phase B, finger-pinches).

One recogniser per hand role. It sends no input: the bindings module maps its events to
actions. Neighbouring fingertips often both come near the thumb, so only a clear winner
may start a pinch, and only one finger per hand can be pinched at a time.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from curzor.config import GestureSettings
from curzor.gestures.pinch import PinchDetector, PinchEvent
from curzor.hand import HandFeatures

FINGERS = ("index", "middle", "ring", "pinky")
CLEAR_WINNER = 0.6  # the pinching finger's ratio must be at most this times the next-nearest one's
MAX_JUMP = 1.0      # hand sizes the palm may move in one frame before we assume another hand


@dataclass(frozen=True)
class FingerEvent:
    role: str    # "dominant" | "helper"
    finger: str  # one of FINGERS
    kind: str    # "down" | "up" | "tap" | "hold" | "cancel"


class FingerPinches:
    def __init__(self, role: str, settings: GestureSettings) -> None:
        self.role = role
        self.g = settings
        self._det = {f: PinchDetector(settings.pinch_close, settings.pinch_open, settings.confirm_frames)
                     for f in FINGERS}
        self._hold_sent = False
        self._last_center: np.ndarray | None = None

    @property
    def held(self) -> str | None:
        return next((f for f, d in self._det.items() if d.pressed), None)

    def _ev(self, finger: str, kind: str) -> FingerEvent:
        return FingerEvent(self.role, finger, kind)

    def cancel(self) -> list[FingerEvent]:
        """End any pinch without a tap (hand lost, role changed, pause). Safe to call repeatedly."""
        held = self.held
        for d in self._det.values():
            d.reset()
        self._hold_sent = False
        return [self._ev(held, "cancel")] if held else []

    def update(self, hand: HandFeatures | None, t: float) -> list[FingerEvent]:
        if hand is None:
            self._last_center = None
            return self.cancel()
        out: list[FingerEvent] = []
        center = hand.palm_center
        if self._last_center is not None:
            if float(np.linalg.norm(center - self._last_center)) / hand.palm_size > MAX_JUMP:
                out += self.cancel()
        self._last_center = center.copy()

        ratios = {f: hand.pinch_ratio(f) for f in FINGERS}
        order = sorted(FINGERS, key=ratios.__getitem__)
        nearest, second = order[0], order[1]
        clear = ratios[nearest] <= CLEAR_WINNER * ratios[second]
        held = self.held
        for f in FINGERS:
            det = self._det[f]
            allow = (held is None and f == nearest and clear
                     and hand.finger_reach(f) >= self.g.pinch_min_reach)
            ev = det.update(ratios[f], t, allow_press=allow)
            if ev is PinchEvent.PRESS:
                self._hold_sent = False
                out.append(self._ev(f, "down"))
                held = f
            elif ev is PinchEvent.RELEASE:
                quick = not self._hold_sent
                self._hold_sent = False
                if quick:
                    out.append(self._ev(f, "tap"))
                out.append(self._ev(f, "up"))
                held = None
        if held is not None and not self._hold_sent:
            if self._det[held].held_for(t) * 1000.0 >= self.g.hold_to_drag_ms:
                self._hold_sent = True
                out.append(self._ev(held, "hold"))
        return out
