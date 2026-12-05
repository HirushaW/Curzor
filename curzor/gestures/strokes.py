"""Air-drawn shapes: $P/$Q point-cloud recognition (Phase C, strokes).

Vatavu, Anthony and Wobbrock: "$P" (ICMI 2012) and "$Q" (MobileHCI 2018). A stroke becomes a cloud
of N_POINTS points (resampled, scaled by its larger side, centred), so drawing direction and start
point don't matter. The greedy cloud match is tried from several start points in both directions
and the smallest weighted distance wins. Pure Python + numpy; sends no input.
"""

from __future__ import annotations

import json
import logging
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np

log = logging.getLogger(__name__)

Point = tuple[float, float]
N_POINTS = 32
EPSILON = 0.5            # $P: start points every floor(n ** (1 - EPSILON)) points
MIN_POINTS = 8           # fewer raw points than this is not a stroke
MIN_ASPECT = 0.12        # minor / major side below this is a line, not a shape
MAX_DISTANCE = 1.25      # best match farther: unknown. Redrawn shapes score <= 1.0, scribbles >= 1.35 (tests)
MIN_MARGIN = 1.15        # second-best distance must be at least this × the best, or it's a tie: unknown
MAX_SHAPES, MAX_SAMPLES, MAX_FILE_POINTS = 50, 20, 256  # per user shape (built-ins have 5 samples)
BUILTIN_SHAPES = ("circle", "check", "triangle", "square", "zigzag")


# ------------------------------------------------------------------ geometry
def _path_length(pts: Sequence[Point]) -> float:
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def resample(points: Iterable[Point], n: int = N_POINTS) -> list[Point]:
    """n points evenly spaced along the path (first and last kept)."""
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) < 2:
        return pts * n if pts else []
    total = _path_length(pts)
    if total <= 0:
        return [pts[0]] * n
    step = total / (n - 1)
    out = [pts[0]]
    acc = 0.0
    prev = pts[0]
    i = 1
    while i < len(pts) and len(out) < n - 1:
        cur = pts[i]
        d = math.dist(prev, cur)
        if d > 0 and acc + d >= step:
            k = (step - acc) / d
            q = (prev[0] + k * (cur[0] - prev[0]), prev[1] + k * (cur[1] - prev[1]))
            out.append(q)
            prev, acc = q, 0.0  # continue from the new point along the same segment
        else:
            acc += d
            prev = cur
            i += 1
    while len(out) < n - 1:  # rounding: pad with the end point
        out.append(pts[-1])
    out.append(pts[-1])
    return out


def normalize(points: Iterable[Point]) -> np.ndarray | None:
    """N_POINTS x 2 cloud scaled by its larger side and centred, or None if it isn't a usable stroke."""
    try:
        raw = [(float(x), float(y)) for x, y in points]
    except (TypeError, ValueError):
        return None
    if len(raw) < MIN_POINTS or not all(math.isfinite(v) for p in raw for v in p):
        return None
    a = np.asarray(resample(raw, N_POINTS), dtype=float)
    span = a.max(axis=0) - a.min(axis=0)
    major = float(span.max())
    if major <= 1e-9 or float(span.min()) / major < MIN_ASPECT:
        return None
    a = (a - a.min(axis=0)) / major
    return a - a.mean(axis=0)


# ------------------------------------------------------------------ matching
def _cloud_distance(d: np.ndarray, start: int) -> float:
    """d[i, j] = distance from point i of one cloud to point j of the other."""
    n = d.shape[0]
    free = np.ones(n, dtype=bool)
    total = 0.0
    for k in range(n):
        i = (start + k) % n
        row = np.where(free, d[i], np.inf)
        j = int(np.argmin(row))
        free[j] = False
        total += (1.0 - k / n) * float(row[j])
    return total


def cloud_match(a: np.ndarray, b: np.ndarray) -> float:
    d = np.sqrt(((a[:, None, :] - b[None, :, :]) ** 2).sum(axis=2))
    n = a.shape[0]
    step = max(1, int(math.floor(n ** (1.0 - EPSILON))))
    best = math.inf
    for s in range(0, n, step):
        best = min(best, _cloud_distance(d, s), _cloud_distance(d.T, s))
    return best


@dataclass(frozen=True)
class Match:
    name: str | None   # None: not a known shape
    distance: float
    best_guess: str = ""


class Recognizer:
    def __init__(self, shapes: dict[str, list[Sequence[Point]]]) -> None:
        self.templates: list[tuple[str, np.ndarray]] = []
        for name, samples in shapes.items():
            for sample in samples:
                cloud = normalize(sample)
                if cloud is not None:
                    self.templates.append((name, cloud))

    def recognize(self, points: Iterable[Point]) -> Match:
        cloud = normalize(points)
        if cloud is None or not self.templates:
            return Match(None, math.inf)
        best: dict[str, float] = {}
        for name, tmpl in self.templates:
            dist = cloud_match(cloud, tmpl)
            if dist < best.get(name, math.inf):
                best[name] = dist
        ranked = sorted(best.items(), key=lambda kv: kv[1])
        name, dist = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else math.inf
        if dist > MAX_DISTANCE or second < MIN_MARGIN * dist:
            return Match(None, dist, name)
        return Match(name, dist, name)


# ------------------------------------------------------------------ templates
def _outline(corners: Sequence[Point], n: int = 64) -> list[Point]:
    return resample(corners, n)


def builtin_templates() -> dict[str, list[list[Point]]]:
    circle = [(0.5 + 0.5 * math.cos(2 * math.pi * k / 64), 0.5 + 0.5 * math.sin(2 * math.pi * k / 64))
              for k in range(65)]
    upright = {  # image coordinates: y grows downwards
        "circle": circle,
        "check": _outline([(0.0, 0.55), (0.35, 1.0), (1.0, 0.0)]),
        "triangle": _outline([(0.5, 0.0), (1.0, 0.87), (0.0, 0.87), (0.5, 0.0)]),
        "square": _outline([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0), (0.0, 0.0)]),
        "zigzag": _outline([(0.0, 0.0), (0.25, 0.8), (0.5, 0.0), (0.75, 0.8), (1.0, 0.0)]),
    }
    # Point clouds aren't rotation-invariant: hand-drawn shapes lean, so each comes slightly turned too
    # (a circle looks the same at any angle, so it needs no copies).
    return {name: [pts] if name == "circle" else [_rotate(pts, a) for a in BUILTIN_ANGLES]
            for name, pts in upright.items()}


BUILTIN_ANGLES = (0.0, -10.0, 10.0, -20.0, 20.0)


def _rotate(pts: Sequence[Point], degrees: float) -> list[Point]:
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return [(round(0.5 + c * (x - 0.5) - s * (y - 0.5), 9), round(0.5 + s * (x - 0.5) + c * (y - 0.5), 9))
            for x, y in pts]


def _clean_sample(sample: Any) -> list[Point] | None:
    if not isinstance(sample, list) or not (MIN_POINTS <= len(sample) <= MAX_FILE_POINTS):
        return None
    out: list[Point] = []
    for p in sample:
        if (not isinstance(p, (list, tuple)) or len(p) != 2
                or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in p)):
            return None
        if not all(math.isfinite(v) for v in p):
            return None
        out.append((float(p[0]), float(p[1])))
    return out if normalize(out) is not None else None


def load_shapes(path: Path) -> dict[str, list[list[Point]]]:
    """Built-in templates plus the user's samples from ``path``. Never raises."""
    shapes = builtin_templates()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return shapes
    except OSError as exc:
        log.warning("Could not read %s: %s", path, exc)
        return shapes
    except ValueError:
        log.warning("%s is damaged; keeping it as .corrupt and using the built-in shapes", path)
        try:
            path.replace(path.with_name(path.name + ".corrupt"))
        except OSError:
            pass
        return shapes
    raw = data.get("shapes") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return shapes
    added = 0
    for name, samples in raw.items():
        if not isinstance(name, str) or not name.strip() or len(name) > 40 or not isinstance(samples, list):
            continue
        name = name.strip()
        if name not in shapes:
            if added >= MAX_SHAPES:
                continue
            kept = [s for s in (_clean_sample(x) for x in samples[:MAX_SAMPLES]) if s is not None]
            if kept:
                shapes[name] = kept
                added += 1
        else:  # extra samples for a built-in shape
            builtin = shapes[name]
            extra = [s for s in (_clean_sample(x) for x in samples[:MAX_SAMPLES]) if s is not None]
            shapes[name] = builtin + [s for s in extra if s not in builtin][: MAX_SAMPLES - len(builtin)]
    return shapes


def save_shapes(shapes: dict[str, list[Sequence[Point]]], path: Path) -> None:
    """Saves the user's samples (built-in samples are generated, so they are left out)."""
    builtin = builtin_templates()
    out: dict[str, list[list[list[float]]]] = {}
    for name, samples in shapes.items():
        rows = [[[round(float(x), 5), round(float(y), 5)] for x, y in resample(s, min(len(s), MAX_FILE_POINTS))]
                for s in samples if [tuple(p) for p in s] not in builtin.get(name, [])]
        if rows:
            out[name] = rows[:MAX_SAMPLES]
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".shapes-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"schema_version": 1, "shapes": out}, fh)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
