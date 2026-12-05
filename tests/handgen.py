"""Synthetic hands for tests.

Builds 21 MediaPipe-style landmarks for a hand facing the camera with fingers up, in the
poses the gesture logic cares about. Geometry is in "palm units" (wrist to middle knuckle
= 1) and converted to image-normalised coordinates of a 640x480 frame.
"""

from __future__ import annotations

import math

import numpy as np

from curzor.hand import LM, HandObservation

W, H = 640, 480
ASPECT = W / H

_MCP = {"index": (-0.30, -0.95), "middle": (0.0, -1.0), "ring": (0.25, -0.95), "pinky": (0.45, -0.85)}
_SPREAD_DEG = {"index": -20.0, "middle": -5.0, "ring": 10.0, "pinky": 25.0}
_JOINTS = {
    "index": (LM.INDEX_MCP, LM.INDEX_PIP, LM.INDEX_DIP, LM.INDEX_TIP),
    "middle": (LM.MIDDLE_MCP, LM.MIDDLE_PIP, LM.MIDDLE_DIP, LM.MIDDLE_TIP),
    "ring": (LM.RING_MCP, LM.RING_PIP, LM.RING_DIP, LM.RING_TIP),
    "pinky": (LM.PINKY_MCP, LM.PINKY_PIP, LM.PINKY_DIP, LM.PINKY_TIP),
}


def _finger(name: str, extended: bool, spread: bool) -> list[tuple[float, float]]:
    mx, my = _MCP[name]
    if extended:
        ang = math.radians(_SPREAD_DEG[name] if spread else 0.0)
        dx, dy = math.sin(ang), -math.cos(ang)
        return [(mx, my), (mx + 0.45 * dx, my + 0.45 * dy), (mx + 0.75 * dx, my + 0.75 * dy),
                (mx + 1.0 * dx, my + 1.0 * dy)]
    # Curled: middle joint a little above the knuckle, tip tucked back toward the wrist.
    return [(mx, my), (mx, my - 0.35), (mx * 0.8, my * 0.75), (mx * 0.55, my * 0.55)]


def make_hand(
    pose: str = "relaxed",
    *,
    x: float = 0.5,
    y: float = 0.6,
    size: float = 0.15,
    handedness: str = "Right",
    score: float = 0.95,
    pinch_gap: float = 0.05,
    roll: float = 0.0,
) -> HandObservation:
    """pose: relaxed | open | fist | two | point | pinch_index | pinch_middle | pinch_ring |
    pinch_pinky | fist_thumb_over | point_thumb_on_middle.

    x, y: wrist position (image-normalised). size: wrist-to-middle-knuckle length in image heights.
    pinch_gap: thumb-to-fingertip distance for the pinch poses, in palm units.
    roll: rotation of the whole hand about the wrist, in degrees, clockwise as seen in the image.
    """
    ext = {"index": True, "middle": True, "ring": True, "pinky": True}
    spread = False
    if pose == "open":
        spread = True
    elif pose in ("fist", "fist_thumb_over"):
        ext = dict.fromkeys(ext, False)
    elif pose == "two":
        ext = {"index": True, "middle": True, "ring": False, "pinky": False}
    elif pose in ("point", "point_thumb_on_middle"):
        ext = {"index": True, "middle": False, "ring": False, "pinky": False}
    elif pose not in ("relaxed", "pinch_index", "pinch_middle", "pinch_ring", "pinch_pinky"):
        raise ValueError(pose)

    pts: dict[int, tuple[float, float]] = {LM.WRIST: (0.0, 0.0)}
    for name in ext:
        for idx, p in zip(_JOINTS[name], _finger(name, ext[name], spread)):
            pts[idx] = p
    # Thumb, extended out to the side.
    thumb = [(-0.25, -0.2), (-0.5, -0.4), (-0.7, -0.55), (-0.85, -0.7)]
    if pose.startswith("pinch_"):
        target = pts[_JOINTS[pose[len("pinch_"):]][3]]
        thumb[3] = (target[0] - pinch_gap, target[1])
        thumb[2] = ((thumb[1][0] + thumb[3][0]) / 2, (thumb[1][1] + thumb[3][1]) / 2)
    elif pose == "point_thumb_on_middle":
        # Pointing, with the thumb resting on the curled middle finger (seen in real data).
        tip = pts[LM.MIDDLE_TIP]
        thumb[3] = (tip[0] - 0.03, tip[1] - 0.03)
    elif pose == "fist_thumb_over":
        # The thumb lies across the curled index finger: its tip ends up right next to the
        # curled index fingertip. Distance-wise this looks like a pinch; it must not click.
        tip = pts[LM.INDEX_TIP]
        thumb[3] = (tip[0] - 0.03, tip[1] - 0.05)
    for idx, p in zip((LM.THUMB_CMC, LM.THUMB_MCP, LM.THUMB_IP, LM.THUMB_TIP), thumb):
        pts[idx] = p

    if roll:
        c, s_ = math.cos(math.radians(roll)), math.sin(math.radians(roll))
        # image y points down, so this rotation is clockwise on screen
        pts = {k: (px * c - py * s_, px * s_ + py * c) for k, (px, py) in pts.items()}
    arr = np.zeros((21, 3))
    for idx, (px, py) in pts.items():
        # palm units -> image heights -> normalised x (divide by aspect) / y
        arr[idx, 0] = x + px * size / ASPECT
        arr[idx, 1] = y + py * size
    # MediaPipe x is in the un-mirrored image; tests use mirror=False unless stated.
    return HandObservation(arr, handedness, score, W, H)
