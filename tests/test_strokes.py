"""Air-drawn shape recognition — docs/phase-c/strokes.md."""

import json
import math
import random

import pytest

from curzor.gestures.strokes import (
    BUILTIN_SHAPES,
    N_POINTS,
    Recognizer,
    builtin_templates,
    load_shapes,
    normalize,
    resample,
    save_shapes,
)


def distort(points, rng, jitter=0.02, max_rot=15.0):
    """Rotate, scale, move, maybe reverse, and add jitter relative to the shape's size."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    size = max(max(xs) - min(xs), max(ys) - min(ys))
    a = math.radians(rng.uniform(-max_rot, max_rot))
    s = rng.uniform(0.3, 3.0)
    ox, oy = rng.uniform(-5, 5), rng.uniform(-5, 5)
    out = []
    for x, y in points:
        x, y = x + rng.gauss(0, jitter * size), y + rng.gauss(0, jitter * size)
        out.append((s * (x * math.cos(a) - y * math.sin(a)) + ox, s * (x * math.sin(a) + y * math.cos(a)) + oy))
    if rng.random() < 0.5:
        out.reverse()
    return out


def dense(points, n=120):
    """Fingertip samples are dense along the path: resample the template outline to n points."""
    return resample(points, n)


@pytest.mark.parametrize("shape", BUILTIN_SHAPES)
def test_builtin_shapes_are_recognised_when_redrawn(shape):
    rng = random.Random(hash(shape) % 1000)
    rec = Recognizer(builtin_templates())
    base = builtin_templates()[shape][0]
    ok = sum(rec.recognize(distort(dense(base), rng)).name == shape for _ in range(200))
    assert ok >= 190, f"{shape}: {ok}/200"


def test_random_scribbles_and_lines_are_rejected():
    rng = random.Random(7)
    rec = Recognizer(builtin_templates())
    rejected = 0
    for _ in range(200):
        pts, x, y = [], 0.0, 0.0
        for _ in range(60):
            x += rng.gauss(0, 1)
            y += rng.gauss(0, 1)
            pts.append((x, y))
        rejected += rec.recognize(pts).name is None
    assert rejected >= 180, rejected
    assert rec.recognize([(i, 0.02 * (i % 2)) for i in range(50)]).name is None  # a straight line


def test_resample_is_even_and_exact():
    line = resample([(0, 0), (3, 0), (4, 0), (10, 0)], N_POINTS)  # uneven input spacing, straight path
    steps = [math.dist(a, b) for a, b in zip(line, line[1:])]
    assert len(line) == N_POINTS and max(steps) - min(steps) < 1e-9
    pts = resample([(0, 0), (10, 0), (10, 10)], N_POINTS)  # around a corner
    assert len(pts) == N_POINTS
    assert pts[0] == pytest.approx((0, 0)) and pts[-1] == pytest.approx((10, 10))
    assert sum(1 for x, y in pts if y == 0) == 16  # half the path, half the points


@pytest.mark.parametrize("bad", [[], [(1, 1)], [(1, 1)] * 40, [(0, 0), (float("nan"), 1), (2, 2)] * 10])
def test_degenerate_strokes_are_rejected(bad):
    assert normalize(bad) is None
    assert Recognizer(builtin_templates()).recognize(bad).name is None


def test_user_template_and_round_trip(tmp_path):
    rng = random.Random(3)
    # a user-recorded "L": down then right
    ell = [(0, i / 10) for i in range(11)] + [(i / 10, 1) for i in range(1, 8)]
    shapes = dict(builtin_templates())
    shapes["ell"] = [distort(dense(ell, 60), rng, jitter=0.01, max_rot=5) for _ in range(3)]
    path = tmp_path / "shapes.json"
    save_shapes(shapes, path)
    loaded = load_shapes(path)
    assert set(loaded) == set(shapes)
    rec = Recognizer(loaded)
    hits = sum(rec.recognize(distort(dense(ell), rng, max_rot=10)).name == "ell" for _ in range(50))
    assert hits >= 45


def test_damaged_and_hostile_shape_files_load_safely(tmp_path):
    p = tmp_path / "shapes.json"
    p.write_text("{not json", encoding="utf-8")
    assert load_shapes(p) == builtin_templates()
    assert (tmp_path / "shapes.json.corrupt").exists()
    p.write_text(json.dumps({
        "shapes": {
            "ok": [[[0, 0], [1, 1], [2, 0], [3, 1], [4, 0]] * 3],
            "": [[[0, 0], [1, 1]]],                       # no name
            "My C": [[[0, 0], [1, 1], [2, 0], [3, 1], [4, 0]] * 3],  # not a bindable name
            "circle": [[[0, 0], [1, 1], [2, 0], [3, 1], [4, 0]] * 3],  # a built-in name
            "bad": [[[0, "x"]], "nope", [[1, 2, 3]]],    # no usable sample
            "huge": [[[i, i] for i in range(5000)]],     # too many points
        }
    }), encoding="utf-8")
    got = load_shapes(p)
    assert "ok" in got and "" not in got and "bad" not in got and "huge" not in got and "My C" not in got
    assert got["circle"] == builtin_templates()["circle"]
    assert set(BUILTIN_SHAPES) <= set(got)  # built-ins are always there
    assert load_shapes(tmp_path / "missing.json") == builtin_templates()
