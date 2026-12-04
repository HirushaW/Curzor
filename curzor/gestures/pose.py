"""Static hand poses from finger states.

Each finger (index, middle, ring, little) is "extended", "folded" or uncertain, judged by
fingertip-to-wrist over middle-joint-to-wrist distance. Thresholds were sanity-checked on
real Hand Landmarker output (tests/fixtures/real_hands.json): straight fingers measured
1.23-1.44 and curled fingers 0.55-0.86, so the defaults 1.15 / 1.0 sit in the gap.
"""

from __future__ import annotations

from enum import Enum

from curzor.hand import FINGERS, HandFeatures


class Pose(str, Enum):
    NONE = "none"          # no hand
    OPEN = "open"          # four fingers straight and spread wide (pause gesture)
    FIST = "fist"          # four fingers folded (clutch)
    TWO = "two"            # index + middle straight, ring + little folded (scroll)
    POINT = "point"        # only index straight
    OTHER = "other"        # anything else, including a relaxed hand (moves the cursor)


def finger_states(f: HandFeatures, extend_ratio: float, fold_ratio: float) -> dict[str, str]:
    out = {}
    for name in FINGERS:
        r = f.extension_ratio(name)
        out[name] = "extended" if r >= extend_ratio else "folded" if r <= fold_ratio else "unsure"
    return out


def classify_pose(f: HandFeatures | None, extend_ratio: float, fold_ratio: float, spread_min: float) -> Pose:
    if f is None:
        return Pose.NONE
    s = finger_states(f, extend_ratio, fold_ratio)
    ext = {k for k, v in s.items() if v == "extended"}
    fold = {k for k, v in s.items() if v == "folded"}
    if fold == set(FINGERS):
        return Pose.FIST
    if ext == set(FINGERS):
        return Pose.OPEN if f.spread() >= spread_min else Pose.OTHER
    if ext == {"index", "middle"} and fold == {"ring", "pinky"}:
        return Pose.TWO
    if ext == {"index"} and fold == {"middle", "ring", "pinky"}:
        return Pose.POINT
    return Pose.OTHER


class PoseStabilizer:
    """Reports a pose only after it has been seen for ``confirm_frames`` consecutive frames."""

    def __init__(self, confirm_frames: int = 2) -> None:
        self.confirm_frames = max(1, int(confirm_frames))
        self.reset()

    def reset(self) -> None:
        self.stable = Pose.NONE
        self._candidate = Pose.NONE
        self._count = 0

    def update(self, pose: Pose) -> Pose:
        if pose == self.stable:
            self._candidate, self._count = pose, 0
            return self.stable
        if pose == self._candidate:
            self._count += 1
        else:
            self._candidate, self._count = pose, 1
        if self._count >= self.confirm_frames:
            self.stable, self._count = pose, 0
        return self.stable
