"""Per-hand data and the geometric features every recogniser uses.

MediaPipe returns 21 landmarks per hand with x and y normalised to the image width and
height, and z on "roughly the same scale as x". Because x and y are normalised to
different lengths, distances are measured in *aspect-corrected* units here: x and z are
multiplied by width/height so that one unit equals the image height in every direction.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

import numpy as np


class LM(IntEnum):
    """MediaPipe hand landmark indices."""

    WRIST = 0
    THUMB_CMC = 1
    THUMB_MCP = 2
    THUMB_IP = 3
    THUMB_TIP = 4
    INDEX_MCP = 5
    INDEX_PIP = 6
    INDEX_DIP = 7
    INDEX_TIP = 8
    MIDDLE_MCP = 9
    MIDDLE_PIP = 10
    MIDDLE_DIP = 11
    MIDDLE_TIP = 12
    RING_MCP = 13
    RING_PIP = 14
    RING_DIP = 15
    RING_TIP = 16
    PINKY_MCP = 17
    PINKY_PIP = 18
    PINKY_DIP = 19
    PINKY_TIP = 20


FINGERS = ("index", "middle", "ring", "pinky")
_FINGER_JOINTS = {
    "index": (LM.INDEX_MCP, LM.INDEX_PIP, LM.INDEX_TIP),
    "middle": (LM.MIDDLE_MCP, LM.MIDDLE_PIP, LM.MIDDLE_TIP),
    "ring": (LM.RING_MCP, LM.RING_PIP, LM.RING_TIP),
    "pinky": (LM.PINKY_MCP, LM.PINKY_PIP, LM.PINKY_TIP),
}
_FINGER_TIPS = {"index": LM.INDEX_TIP, "middle": LM.MIDDLE_TIP, "ring": LM.RING_TIP, "pinky": LM.PINKY_TIP}

_MIN_PALM = 1e-6


@dataclass(frozen=True)
class HandObservation:
    """One tracked hand in one camera frame, as produced by the tracker.

    ``landmarks`` is a (21, 3) float array in MediaPipe's normalised image coordinates of the
    *un-mirrored* camera frame. ``handedness`` is "Left"/"Right" exactly as the model reported it.
    """

    landmarks: np.ndarray
    handedness: str
    score: float
    image_width: int
    image_height: int

    def __post_init__(self) -> None:
        arr = np.asarray(self.landmarks, dtype=np.float64)
        if arr.shape != (21, 3):
            raise ValueError(f"expected (21, 3) landmarks, got {arr.shape}")
        if self.image_width <= 0 or self.image_height <= 0:
            raise ValueError("image size must be positive")
        object.__setattr__(self, "landmarks", arr)


@dataclass(frozen=True)
class HandFeatures:
    """Geometric features of one hand, in a mirror-corrected, aspect-corrected frame.

    ``points`` are (21, 3) with x and z scaled by width/height (y unchanged), and x flipped
    when the view is mirrored, so "right" on screen is "+x" here.
    ``norm_points`` are (21, 2) image-normalised [0, 1] positions (mirror-corrected) used
    for cursor mapping.
    """

    points: np.ndarray
    norm_points: np.ndarray
    handedness: str
    score: float
    aspect: float

    @classmethod
    def from_observation(cls, obs: HandObservation, mirror: bool, swap_handedness: bool = False) -> "HandFeatures":
        aspect = obs.image_width / obs.image_height
        lm = obs.landmarks.copy()
        if mirror:
            lm[:, 0] = 1.0 - lm[:, 0]
        norm = lm[:, :2].copy()
        pts = lm.copy()
        pts[:, 0] *= aspect
        pts[:, 2] *= aspect
        label = obs.handedness
        if swap_handedness:
            label = {"Left": "Right", "Right": "Left"}.get(label, label)
        return cls(points=pts, norm_points=norm, handedness=label, score=obs.score, aspect=aspect)

    # ------------------------------------------------------------- basic geometry
    def dist(self, a: int, b: int) -> float:
        return float(np.linalg.norm(self.points[a] - self.points[b]))

    @property
    def palm_size(self) -> float:
        """Wrist to middle-finger knuckle: a stable hand-size reference."""
        return max(self.dist(LM.WRIST, LM.MIDDLE_MCP), _MIN_PALM)

    def pinch_ratio(self, finger: str) -> float:
        """Thumb tip to fingertip distance, divided by hand size (scale-invariant)."""
        return self.dist(LM.THUMB_TIP, _FINGER_TIPS[finger]) / self.palm_size

    def extension_ratio(self, finger: str) -> float:
        """Fingertip-to-wrist over middle-joint-to-wrist. >1 when straight, <1 when curled."""
        _mcp, pip, tip = _FINGER_JOINTS[finger]
        d_pip = max(self.dist(LM.WRIST, pip), _MIN_PALM)
        return self.dist(LM.WRIST, tip) / d_pip

    def finger_reach(self, finger: str) -> float:
        """Fingertip to palm centre (x, y), divided by hand size. Small when the finger is curled into the palm."""
        tip = self.points[_FINGER_TIPS[finger], :2]
        return float(np.linalg.norm(tip - self.palm_center)) / self.palm_size

    def spread(self) -> float:
        """Index tip to little-finger tip distance, divided by hand size."""
        return self.dist(LM.INDEX_TIP, LM.PINKY_TIP) / self.palm_size

    @property
    def palm_center(self) -> np.ndarray:
        """Aspect-corrected (x, y) centre of the palm."""
        idx = [LM.WRIST, LM.INDEX_MCP, LM.MIDDLE_MCP, LM.RING_MCP, LM.PINKY_MCP]
        return self.points[idx, :2].mean(axis=0)

    def anchor_norm(self, anchor: str) -> tuple[float, float]:
        """Image-normalised [0, 1] steering point for the cursor."""
        if anchor == "index_knuckle":
            p = self.norm_points[LM.INDEX_MCP]
        elif anchor == "index_tip":
            p = self.norm_points[LM.INDEX_TIP]
        elif anchor == "palm_center":
            idx = [LM.WRIST, LM.INDEX_MCP, LM.MIDDLE_MCP, LM.RING_MCP, LM.PINKY_MCP]
            p = self.norm_points[idx].mean(axis=0)
        else:
            raise ValueError(f"unknown anchor {anchor!r}")
        return float(p[0]), float(p[1])

    def anchor_aspect(self, anchor: str) -> tuple[float, float]:
        """Steering point in aspect-corrected units (same units as palm_size)."""
        x, y = self.anchor_norm(anchor)
        return x * self.aspect, y
