"""Active-region calibration: fit the camera region to where the user's hand is comfortable.

The user holds their hand at the top-left, then the bottom-right, of a comfortable area.
Those two points (mirror-corrected, image-normalised steering-point positions) define the
active region, shrunk slightly so the screen edges are reachable without stretching.
"""

from __future__ import annotations

from dataclasses import fields
from statistics import median
from typing import Sequence

from curzor.config import CursorSettings, Settings

EDGE_MARGIN = 0.9  # use 90 % of the comfortable span, so the screen edges are easy to reach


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
