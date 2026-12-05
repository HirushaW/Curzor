"""Air-written letters (Phase D, write-spike): multi-stroke $P matching of lower-case letters.

A letter is one or more strokes (pen down = thumb + index pinched). Unlike Draw mode's shapes,
each stroke is resampled on its own, so the jump between strokes adds no points; the strokes'
points then form one cloud, which $P matches whatever the stroke order and direction.
The built-in templates are simple letter skeletons written for Curzor.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

from curzor.gestures.strokes import cloud_match, resample

Point = tuple[float, float]
Strokes = Sequence[Sequence[Point]]

N_LETTER_POINTS = 48
MIN_STROKE_SHARE = 6        # points every stroke gets, so the dot of an i or j counts
MAX_LETTER_DISTANCE = 2.4   # written letters score <= 2.3 (tests/test_letters.py); scribbles overlap, see the spec
MIN_LETTER_MARGIN = 1.03
SHORTLIST = 8              # templates that get the full $P match
LINE_ASPECT = 0.2           # a single stroke thinner than this is a line (space, backspace or "l")
LETTERS = "abcdefghijklmnopqrstuvwxyz"


def normalize_strokes(strokes: Strokes, n: int = N_LETTER_POINTS) -> np.ndarray | None:
    """n points shared between the strokes by length, scaled by the larger side and centred."""
    parts = [[(float(x), float(y)) for x, y in s] for s in strokes if len(s) > 0]
    if not parts or not all(math.isfinite(v) for s in parts for p in s for v in p):
        return None
    lengths = [sum(math.dist(a, b) for a, b in zip(s, s[1:])) for s in parts]
    total = sum(lengths)
    pts: list[Point] = []
    if total <= 0:
        return None
    counts = [max(MIN_STROKE_SHARE, round(n * ln / total)) for ln in lengths]
    while sum(counts) > n:  # keep exactly n points: trim the longest strokes
        counts[counts.index(max(counts))] -= 1
    while sum(counts) < n:
        counts[lengths.index(max(lengths))] += 1
    for s, c in zip(parts, counts):
        pts += resample(s, c) if len(s) > 1 else [s[0]] * c
    a = np.asarray(pts, dtype=float)
    span = a.max(axis=0) - a.min(axis=0)
    major = float(span.max())
    if major <= 1e-9:
        return None
    a = (a - a.min(axis=0)) / major
    return a - a.mean(axis=0)


# --------------------------------------------------------------- templates
def _arc(cx: float, cy: float, rx: float, ry: float, a0: float, a1: float, n: int = 24) -> list[Point]:
    """Degrees, counter-clockwise as seen on screen (y grows downwards)."""
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
             cy - ry * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


def _line(*pts: Point) -> list[Point]:
    out: list[Point] = []
    for a, b in zip(pts, pts[1:]):
        for k in range(12):
            f = k / 12
            out.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
    out.append(pts[-1])
    return out


def _dot(x: float, y: float) -> list[Point]:
    return [(x, y), (x + 0.02, y + 0.02), (x, y + 0.04)]


def letter_skeletons() -> dict[str, list[list[Point]]]:
    """Each letter as strokes; x-height 0.4..1.0, ascenders from 0, descenders to 1.4."""
    bowl = _arc(0.45, 0.7, 0.3, 0.3, 0, 360)
    return {
        "a": [_arc(0.45, 0.7, 0.3, 0.3, 20, 360), _line((0.75, 0.4), (0.75, 1.0))],
        "b": [_line((0.15, 0.0), (0.15, 1.0)), bowl],
        "c": [_arc(0.5, 0.7, 0.3, 0.3, 45, 315)],
        "d": [bowl, _line((0.75, 0.0), (0.75, 1.0))],
        "e": [_line((0.2, 0.7), (0.8, 0.7)) + _arc(0.5, 0.7, 0.3, 0.3, 0, 320)[1:]],
        "f": [_arc(0.6, 0.25, 0.2, 0.2, 30, 180) + _line((0.4, 0.25), (0.4, 1.0))[1:], _line((0.2, 0.45), (0.65, 0.45))],
        "g": [_arc(0.45, 0.65, 0.25, 0.25, 0, 360), _line((0.7, 0.4), (0.7, 1.15)) + _arc(0.45, 1.15, 0.25, 0.25, 0, -170)[1:]],
        "h": [_line((0.2, 0.0), (0.2, 1.0)), _arc(0.5, 0.7, 0.3, 0.25, 180, 0) + _line((0.8, 0.7), (0.8, 1.0))[1:]],
        "i": [_line((0.5, 0.45), (0.5, 1.0)), _dot(0.5, 0.2)],
        "j": [_line((0.6, 0.45), (0.6, 1.2)) + _arc(0.4, 1.2, 0.2, 0.2, 0, -180)[1:], _dot(0.6, 0.2)],
        "k": [_line((0.2, 0.0), (0.2, 1.0)), _line((0.75, 0.4), (0.2, 0.75), (0.8, 1.0))],
        "l": [_line((0.5, 0.0), (0.5, 1.0))],
        "m": [_line((0.1, 0.4), (0.1, 1.0)),
              _arc(0.3, 0.6, 0.2, 0.2, 180, 0) + _line((0.5, 0.6), (0.5, 1.0))[1:],
              _arc(0.7, 0.6, 0.2, 0.2, 180, 0) + _line((0.9, 0.6), (0.9, 1.0))[1:]],
        "n": [_line((0.2, 0.4), (0.2, 1.0)), _arc(0.5, 0.65, 0.3, 0.25, 180, 0) + _line((0.8, 0.65), (0.8, 1.0))[1:]],
        "o": [_arc(0.5, 0.7, 0.3, 0.3, 0, 360)],
        "p": [_line((0.2, 0.4), (0.2, 1.4)), _arc(0.45, 0.7, 0.25, 0.3, 0, 360)],
        "q": [_arc(0.5, 0.7, 0.25, 0.3, 0, 360), _line((0.75, 0.4), (0.75, 1.4))],
        "r": [_line((0.25, 0.4), (0.25, 1.0)), _arc(0.5, 0.65, 0.25, 0.2, 180, 60)],
        "s": [_arc(0.5, 0.55, 0.25, 0.15, 20, 270) + _arc(0.5, 0.85, 0.25, 0.15, 90, -160)[1:]],
        "t": [_line((0.45, 0.1), (0.45, 1.0)), _line((0.2, 0.4), (0.75, 0.4))],
        "u": [_line((0.2, 0.4), (0.2, 0.75)) + _arc(0.5, 0.75, 0.3, 0.25, 180, 360)[1:], _line((0.8, 0.4), (0.8, 1.0))],
        "v": [_line((0.15, 0.4), (0.5, 1.0), (0.85, 0.4))],
        "w": [_line((0.05, 0.4), (0.25, 1.0), (0.5, 0.55), (0.75, 1.0), (0.95, 0.4))],
        "x": [_line((0.2, 0.4), (0.8, 1.0)), _line((0.8, 0.4), (0.2, 1.0))],
        "y": [_line((0.2, 0.4), (0.5, 0.9)), _line((0.8, 0.4), (0.3, 1.4))],
        "z": [_line((0.2, 0.4), (0.8, 0.4), (0.2, 1.0), (0.8, 1.0))],
    }


LETTER_ANGLES = (0.0, -10.0, 10.0)


def _turn(strokes: list[list[Point]], degrees: float) -> list[list[Point]]:
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return [[(0.5 + c * (x - 0.5) - s * (y - 0.7), 0.7 + s * (x - 0.5) + c * (y - 0.7)) for x, y in st]
            for st in strokes]


@dataclass(frozen=True)
class LetterMatch:
    letter: str | None
    distance: float
    best_guess: str = ""


class LetterRecognizer:
    def __init__(self, letters: dict[str, list[list[list[Point]]]] | None = None) -> None:
        """letters: name -> list of samples, each a list of strokes. Default: the built-in skeletons."""
        if letters is None:
            letters = {k: [_turn(v, a) for a in LETTER_ANGLES] for k, v in letter_skeletons().items()}
        self.templates: list[tuple[str, np.ndarray]] = []
        for name, samples in letters.items():
            for sample in samples:
                cloud = normalize_strokes(sample)
                if cloud is not None:
                    self.templates.append((name, cloud))

    def recognize(self, strokes: Strokes) -> LetterMatch:
        cloud = normalize_strokes(strokes)
        if cloud is None or not self.templates:
            return LetterMatch(None, math.inf)
        # Fast pre-filter (vectorised nearest-neighbour distance), then full $P on the closest few,
        # so one letter takes milliseconds and never stalls tracking.
        quick = []
        for i, (_name, tmpl) in enumerate(self.templates):
            d = np.sqrt(((cloud[:, None, :] - tmpl[None, :, :]) ** 2).sum(axis=2))
            quick.append((float(d.min(axis=1).mean() + d.min(axis=0).mean()), i))
        quick.sort()
        best: dict[str, float] = {}
        for _q, i in quick[:SHORTLIST]:
            name, tmpl = self.templates[i]
            d = cloud_match(cloud, tmpl)
            if d < best.get(name, math.inf):
                best[name] = d
        ranked = sorted(best.items(), key=lambda kv: kv[1])
        name, dist = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else math.inf
        if dist > MAX_LETTER_DISTANCE or second < MIN_LETTER_MARGIN * dist:
            return LetterMatch(None, dist, name)
        return LetterMatch(name, dist, name)


def line_gesture(strokes: Strokes) -> str | None:
    """A single straight horizontal stroke: "space" (left to right) or "backspace" (right to left)."""
    if len(strokes) != 1 or len(strokes[0]) < 2:
        return None
    a = np.asarray(strokes[0], dtype=float)
    span = a.max(axis=0) - a.min(axis=0)
    if span[0] <= 0 or span[1] / span[0] >= LINE_ASPECT:
        return None
    dx = float(a[-1, 0] - a[0, 0])
    if abs(dx) < 0.8 * span[0]:
        return None
    return "space" if dx > 0 else "backspace"
