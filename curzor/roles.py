"""Two-hand roles: the dominant hand drives the cursor, the other one is the helper.

The model's Left/Right label is right most of the time but can swap for a frame or two,
especially when the hands are close or partly hidden. Roles therefore follow the physical
hand (nearest wrist to last frame's dominant hand) and only switch to what the label says
once the label has disagreed for `confirm_frames` frames in a row. When both wrists are about
equally near (hands crossing), the label decides.

A lone hand right after two were seen is matched to the nearer of the two previous wrists,
so the helper never takes over the cursor because the dominant hand was missed for a frame.
The engine calls reset() once the dominant hand is really lost; after that a lone hand,
whatever its label, becomes dominant again.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from curzor.hand import LM, HandFeatures


@dataclass(frozen=True)
class Roles:
    dominant: HandFeatures | None
    helper: HandFeatures | None


def _wrist(h: HandFeatures) -> tuple[float, float]:
    x, y = h.norm_points[LM.WRIST]
    return float(x), float(y)


AMBIGUOUS = 0.03  # wrist-distance difference (image heights) below which position can't decide


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


class RoleTracker:
    def __init__(self, dominant_hand: str, confirm_frames: int) -> None:
        self.label = "Left" if dominant_hand == "left" else "Right"
        self.confirm_frames = max(1, int(confirm_frames))
        self._prev: tuple[float, float] | None = None  # last dominant wrist position
        self._prev_helper: tuple[float, float] | None = None
        self._disagree = 0

    def reset(self) -> None:
        self._prev = None
        self._prev_helper = None
        self._disagree = 0

    def update(self, hands: Sequence[HandFeatures]) -> Roles:
        if not hands:
            self._disagree = 0
            return Roles(None, None)
        if len(hands) == 1:
            self._disagree = 0
            h = hands[0]
            w = _wrist(h)
            if (self._prev is not None and self._prev_helper is not None
                    and _dist(w, self._prev_helper) < _dist(w, self._prev)):
                self._prev_helper = w
                return Roles(None, h)
            self._prev = w
            self._prev_helper = None
            return Roles(h, None)

        a, b = sorted(hands, key=lambda h: h.score, reverse=True)[:2]
        by_label = None
        if (a.handedness == self.label) != (b.handedness == self.label):
            by_label = a if a.handedness == self.label else b

        if self._prev is None:
            dom = by_label if by_label is not None else a  # no history: label, else confidence
            self._disagree = 0
        else:
            da, db = _dist(_wrist(a), self._prev), _dist(_wrist(b), self._prev)
            near = a if da <= db else b
            if by_label is not None and abs(da - db) < AMBIGUOUS:
                dom = by_label
                self._disagree = 0
            elif by_label is None or by_label is near:
                dom = near
                self._disagree = 0
            else:
                self._disagree += 1
                if self._disagree >= self.confirm_frames:
                    dom = by_label
                    self._disagree = 0
                else:
                    dom = near
        helper = b if dom is a else a
        self._prev = _wrist(dom)
        self._prev_helper = _wrist(helper)
        return Roles(dom, helper)


SWAP_PERCENT_X10 = 8  # 80 %
MIN_FRAMES = 5


def handedness_verdict(labels: Sequence[str], wanted: str) -> str:
    """Result of the "raise your right hand" check, from the labels seen while sampling.

    'retry': too few frames with a hand. 'swap': at least 80 % carried the other label, so the
    labels are the wrong way round. 'ok': mostly right. 'unsure': mixed, change nothing.
    """
    if len(labels) < MIN_FRAMES:
        return "retry"
    n = len(labels)
    wrong = sum(1 for lb in labels if lb != wanted)
    # integer comparisons: wrong / n >= 0.8, and right / n >= 0.8
    if wrong * 10 >= SWAP_PERCENT_X10 * n:
        return "swap"
    if (n - wrong) * 10 >= SWAP_PERCENT_X10 * n:
        return "ok"
    return "unsure"
