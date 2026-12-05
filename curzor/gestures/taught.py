"""Poses the user teaches (Phase C, taught-poses): k-nearest neighbours on hand-shape features.

Samples are kept as landmarks (wrist at the origin, divided by the hand size), so the feature set
can change without re-teaching. Features don't depend on the hand's position, size or turn in the
image. Sends no input: the engine turns a held pose into a PoseEvent, and bindings map it.
"""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from curzor.gestures.pose import Pose, classify_pose
from curzor.hand import LM, HandFeatures

log = logging.getLogger(__name__)

K = 5
MIN_VOTES = 3
RADIUS_FACTOR = 3.0
MIN_RADIUS = 0.35       # feature-space units (ratios of the hand size)
HOLD_S = 0.4
MAX_POSES, MAX_SAMPLES = 30, 200
SIMILAR_FRACTION = 0.3
_NAME = re.compile(r"^[a-z0-9_-]{1,30}$")
_FINGERS = ("index", "middle", "ring", "pinky")
_TIPS = (LM.INDEX_TIP, LM.MIDDLE_TIP, LM.RING_TIP, LM.PINKY_TIP)
BUILTIN_USES = {Pose.FIST: "fist (clutch)", Pose.OPEN: "open hand (pause)", Pose.TWO: "two fingers (scroll)",
                Pose.POINT: "pointing finger"}


def valid_pose_name(name: str) -> bool:
    return isinstance(name, str) and bool(_NAME.match(name))


def features(h: HandFeatures) -> np.ndarray:
    p = h.palm_size
    out = [h.extension_ratio(f) for f in _FINGERS]
    out += [h.pinch_ratio(f) for f in _FINGERS]
    out += [h.dist(a, b) / p for a, b in zip(_TIPS, _TIPS[1:])]
    out += [h.finger_reach(f) for f in _FINGERS]
    out += [h.dist(LM.THUMB_TIP, LM.INDEX_MCP) / p, h.dist(LM.THUMB_TIP, LM.PINKY_MCP) / p]
    return np.asarray(out, dtype=float)


def sample_of(h: HandFeatures) -> np.ndarray:
    """(21, 3) landmarks with the wrist at the origin, divided by the hand size."""
    return (h.points - h.points[LM.WRIST]) / h.palm_size


def _hand_from_sample(s: np.ndarray) -> HandFeatures:
    return HandFeatures(points=np.asarray(s, dtype=float), norm_points=np.asarray(s, dtype=float)[:, :2],
                        handedness="", score=1.0, aspect=1.0)


@dataclass(frozen=True)
class PoseEvent:
    role: str  # "dominant" | "helper"
    name: str


class PoseLibrary:
    def __init__(self, samples: dict[str, Sequence[np.ndarray]]) -> None:
        self.samples: dict[str, list[np.ndarray]] = {n: [np.asarray(s, dtype=float) for s in ss]
                                                     for n, ss in samples.items() if ss}
        rows, labels = [], []
        for name, ss in self.samples.items():
            for s in ss:
                rows.append(features(_hand_from_sample(s)))
                labels.append(name)
        self.features = np.asarray(rows, dtype=float).reshape(-1, 17)
        self.labels = np.asarray(labels)
        self.radius: dict[str, float] = {}
        for name in self.samples:
            f = self.features[self.labels == name]
            if len(f) < 2:
                self.radius[name] = MIN_RADIUS
                continue
            d = np.sqrt(((f[:, None, :] - f[None, :, :]) ** 2).sum(axis=2))
            np.fill_diagonal(d, np.inf)
            self.radius[name] = max(MIN_RADIUS, RADIUS_FACTOR * float(np.median(d.min(axis=1))))

    def __bool__(self) -> bool:
        return bool(self.samples)

    def classify(self, h: HandFeatures | None) -> str | None:
        if h is None or not len(self.labels):
            return None
        f = features(h)
        if not np.all(np.isfinite(f)):
            return None
        d = np.sqrt(((self.features - f) ** 2).sum(axis=1))
        k = min(K, len(d))
        idx = np.argsort(d)[:k]
        names, counts = np.unique(self.labels[idx], return_counts=True)
        best = int(np.argmax(counts))
        name = str(names[best])
        if counts[best] < min(MIN_VOTES, k):
            return None
        mean = float(d[idx][self.labels[idx] == name].mean())
        return name if mean <= self.radius[name] else None


class TaughtPoseDetector:
    """One PoseEvent when a taught pose has been held HOLD_S; again only after leaving it."""

    def __init__(self, role: str, library: PoseLibrary) -> None:
        self.role, self.library = role, library
        self.reset()

    def reset(self) -> None:
        self._candidate: str | None = None
        self._since = 0.0
        self._fired = False

    def update(self, hand: HandFeatures | None, t: float) -> list[PoseEvent]:
        name = self.library.classify(hand)
        if name != self._candidate:
            self._candidate, self._since, self._fired = name, t, False
            return []
        if name is not None and not self._fired and t - self._since >= HOLD_S:
            self._fired = True
            return [PoseEvent(self.role, name)]
        return []


def similarity_warnings(library: PoseLibrary, new: Sequence[HandFeatures], settings: Any) -> list[str]:
    """Why a pose being taught (its sample hands) may be confused with one Curzor already knows."""
    if not new:
        return []
    out: list[str] = []
    g, pz = settings.gestures, settings.pause
    built = [classify_pose(h, g.extend_ratio, g.fold_ratio, pz.spread_min) for h in new]
    for pose, label in BUILTIN_USES.items():
        if built.count(pose) > len(new) / 2:
            out.append(f"This looks like Curzor's built-in {label}. Try a different pose.")
    hits: dict[str, int] = {}
    for h in new:
        name = library.classify(h)
        if name is not None:
            hits[name] = hits.get(name, 0) + 1
    for name, n in sorted(hits.items(), key=lambda kv: -kv[1]):
        if n >= SIMILAR_FRACTION * len(new):
            out.append(f"This is close to your pose '{name}'. Make them more different, or replace '{name}'.")
    return out


# ------------------------------------------------------------------ files
def _clean_sample(s: Any) -> np.ndarray | None:
    if not isinstance(s, list) or len(s) != 21:
        return None
    try:
        a = np.asarray(s, dtype=float)
    except (TypeError, ValueError):
        return None
    if a.shape != (21, 3) or not np.all(np.isfinite(a)) or float(np.abs(a).max()) > 50:
        return None
    if np.linalg.norm(a[LM.MIDDLE_MCP] - a[LM.WRIST]) < 1e-3:
        return None
    return a


def load_poses(path: Path) -> dict[str, list[np.ndarray]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except OSError as exc:
        log.warning("Could not read %s: %s", path, exc)
        return {}
    except ValueError:
        log.warning("%s is damaged; keeping it as .corrupt", path)
        try:
            path.replace(path.with_name(path.name + ".corrupt"))
        except OSError:
            pass
        return {}
    return poses_from_data(data.get("poses") if isinstance(data, dict) else None)


def poses_from_data(raw: Any) -> dict[str, list[np.ndarray]]:
    """Taught poses from untrusted data ({name: [sample, ...]}): bad names and samples dropped."""
    out: dict[str, list[np.ndarray]] = {}
    if not isinstance(raw, dict):
        return out
    for name, samples in raw.items():
        if len(out) >= MAX_POSES:
            break
        if not valid_pose_name(name) or not isinstance(samples, list):
            log.warning("Ignoring taught pose %r", name)
            continue
        kept = [a for a in (_clean_sample(s) for s in samples[:MAX_SAMPLES]) if a is not None]
        if kept:
            out[name] = kept
    return out


def save_poses(samples: dict[str, Sequence[np.ndarray]], path: Path) -> None:
    data = {"schema_version": 1,
            "poses": {n: [[[round(float(v), 5) for v in row] for row in np.asarray(s)] for s in ss[:MAX_SAMPLES]]
                      for n, ss in samples.items() if valid_pose_name(n)}}
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".poses-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

