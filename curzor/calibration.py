"""Calibration: the active region, and which hand is which.

Active region: fit the camera region to where the user's hand is comfortable.

The user holds their hand at the top-left, then the bottom-right, of a comfortable area.
Those two points (mirror-corrected, image-normalised steering-point positions) define the
active region, shrunk slightly so the screen edges are reachable without stretching.

Left/right: MediaPipe's documentation disagrees with itself about whether "Right" means the
user's right hand or the hand on the right of a mirrored image (PROJECT_PLAN.md §3), and some
webcams mirror the picture themselves. So Curzor asks: the user raises their right hand, and
if the model calls it "Left", the labels are swapped for this camera.
"""

from __future__ import annotations

from dataclasses import fields
from statistics import median
from typing import Sequence

from curzor.config import CursorSettings, Settings

EDGE_MARGIN = 0.9  # use 90 % of the comfortable span, so the screen edges are easy to reach
MIN_LABEL_SAMPLES = 10   # frames with exactly one hand needed to decide left/right
LABEL_MAJORITY = 0.8     # share of those frames that must agree


def robust_point(samples: Sequence[tuple[float, float]]) -> tuple[float, float]:
    if not samples:
        raise ValueError("no samples")
    return median(p[0] for p in samples), median(p[1] for p in samples)


def region_from_corners(top_left: tuple[float, float], bottom_right: tuple[float, float]) -> dict[str, float]:
    """Return cursor settings values (centre, width, height), clamped to their allowed ranges."""
    (x1, y1), (x2, y2) = top_left, bottom_right
    meta = {f.name: f.metadata for f in fields(CursorSettings)}

    def clamp(name: str, v: float) -> float:
        return round(min(max(v, meta[name]["min"]), meta[name]["max"]), 3)

    return {
        "region_center_x": clamp("region_center_x", (x1 + x2) / 2.0),
        "region_center_y": clamp("region_center_y", (y1 + y2) / 2.0),
        "region_width": clamp("region_width", abs(x2 - x1) * EDGE_MARGIN),
        "region_height": clamp("region_height", abs(y2 - y1) * EDGE_MARGIN),
    }


def apply_region(settings: Settings, region: dict[str, float]) -> Settings:
    for key, value in region.items():
        settings = settings.with_value("cursor", key, value)
    return settings


def swap_from_labels(labels: Sequence[str], raised: str = "Right") -> bool | None:
    """Decide the 'swap left/right labels' setting from what the model called the raised hand.

    ``labels`` holds the model's own label ("Left"/"Right", before any swap) for each frame in
    which exactly one hand was visible while the user raised their ``raised`` hand.
    Returns True (swap), False (don't swap), or None when the frames are too few or too mixed
    to decide.
    """
    if raised not in ("Left", "Right"):
        raise ValueError(f"raised must be 'Left' or 'Right', got {raised!r}")
    known = [label for label in labels if label in ("Left", "Right")]
    if len(known) < MIN_LABEL_SAMPLES:
        return None
    same = sum(1 for label in known if label == raised) / len(known)
    if same >= LABEL_MAJORITY:
        return False
    if 1.0 - same >= LABEL_MAJORITY:
        return True
    return None


def apply_swap(settings: Settings, swap: bool) -> Settings:
    return settings.with_value("tracking", "swap_handedness", bool(swap))
