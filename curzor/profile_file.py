"""Gesture profile files (Phase C, profile-files): bindings + taught poses + user shapes in one file.

The file is untrusted: each part goes through the same checks as its own file, so an imported
file can never add an unsafe launch target, a reserved trigger or a broken sample.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from curzor.bindings import DEFAULT, BindingSet, default_bindings, from_dict, to_dict
from curzor.gestures.strokes import shapes_from_data
from curzor.gestures.taught import poses_from_data

FORMAT = "curzor-profile"
VERSION = 1
MAX_BYTES = 5 * 1024 * 1024
SUFFIX = ".curzor.json"


class ProfileError(Exception):
    """The file can't be imported; the message says why, in words for the user."""


@dataclass(frozen=True)
class GestureSet:
    bindings: BindingSet
    poses: dict[str, list[np.ndarray]] = field(default_factory=dict)
    shapes: dict[str, list[list[tuple[float, float]]]] = field(default_factory=dict)  # the user's, no built-ins


def write_profile(g: GestureSet, path: Path) -> None:
    data = {
        "format": FORMAT,
        "version": VERSION,
        "bindings": to_dict(g.bindings),
        "poses": {n: [[[round(float(v), 5) for v in row] for row in np.asarray(s)] for s in ss]
                  for n, ss in g.poses.items()},
        "shapes": {n: [[[round(float(x), 5), round(float(y), 5)] for x, y in s] for s in ss]
                   for n, ss in g.shapes.items()},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".profile-", suffix=".tmp")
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


def read_profile(path: Path) -> GestureSet:
    try:
        size = path.stat().st_size
        if size > MAX_BYTES:
            raise ProfileError(f"The file is too big ({size // 1024} KB; the limit is {MAX_BYTES // 1024} KB).")
        data = json.loads(path.read_text(encoding="utf-8"))
    except ProfileError:
        raise
    except FileNotFoundError:
        raise ProfileError("The file doesn't exist.") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise ProfileError(f"The file can't be read: {exc}") from None
    except ValueError:
        raise ProfileError("This isn't a Curzor gestures file (it isn't valid JSON).") from None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ProfileError("This isn't a Curzor gestures file.")
    raw_b = data.get("bindings")
    if isinstance(raw_b, dict):
        b = from_dict(raw_b)
        raw_profiles = raw_b.get("profiles")
        if not (isinstance(raw_profiles, dict) and DEFAULT in raw_profiles):
            # from_dict fills in a default Default profile; it must not overwrite the user's on merge
            b = BindingSet({n: r for n, r in b.profiles.items() if n != DEFAULT}, dict(b.apps))
    else:
        b = BindingSet({}, {})
    return GestureSet(b, poses_from_data(data.get("poses")), shapes_from_data(data.get("shapes")))


def merge(local: GestureSet, imported: GestureSet, replace: bool) -> GestureSet:
    """Merge: imported items win on a name clash, the rest is kept. Replace: imported only (+ Default)."""
    if replace:
        profiles = dict(imported.bindings.profiles)
        profiles.setdefault(DEFAULT, default_bindings().profiles[DEFAULT])
        apps = {e: p for e, p in imported.bindings.apps.items() if p in profiles}
        return GestureSet(BindingSet({DEFAULT: profiles.pop(DEFAULT), **profiles}, apps),
                          dict(imported.poses), dict(imported.shapes))
    profiles = {**local.bindings.profiles, **imported.bindings.profiles}
    apps = {e: p for e, p in {**local.bindings.apps, **imported.bindings.apps}.items() if p in profiles}
    return GestureSet(BindingSet(profiles, apps), {**local.poses, **imported.poses}, {**local.shapes, **imported.shapes})


def summary(g: GestureSet) -> str:
    return (f"{len(g.bindings.profiles)} binding profile(s), {len(g.poses)} taught pose(s), "
            f"{len(g.shapes)} shape(s)")

