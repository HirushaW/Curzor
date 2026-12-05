import pytest

from curzor.calibration import apply_region, region_from_corners, robust_point
from curzor.config import Settings


def test_robust_point_ignores_outlier():
    pts = [(0.3, 0.3)] * 9 + [(0.9, 0.9)]
    assert robust_point(pts) == (0.3, 0.3)
    with pytest.raises(ValueError):
        robust_point([])


def test_region_from_corners():
    r = region_from_corners((0.3, 0.2), (0.7, 0.6))
    assert r["region_center_x"] == pytest.approx(0.5)
    assert r["region_center_y"] == pytest.approx(0.4)
    assert r["region_width"] == pytest.approx(0.36)
    assert r["region_height"] == pytest.approx(0.36)


def test_region_corners_swapped_and_clamped():
    r = region_from_corners((0.52, 0.5), (0.5, 0.52))  # user barely moved
    assert r["region_width"] == 0.15 and r["region_height"] == 0.15
    r = region_from_corners((-0.5, -0.5), (1.5, 1.5))
    assert r["region_width"] == 1.0 and r["region_center_x"] == 0.5


def test_apply_region():
    s = apply_region(Settings(), {"region_center_x": 0.4, "region_width": 0.3})
    assert s.cursor.region_center_x == 0.4 and s.cursor.region_width == 0.3


def test_swap_from_labels():
    from curzor.calibration import apply_swap, swap_from_labels

    assert swap_from_labels(["Right"] * 30) is False          # the model agrees: no swap
    assert swap_from_labels(["Left"] * 30) is True            # raised right hand seen as "Left": swap
    assert swap_from_labels(["Left"] * 27 + ["Right"] * 3) is True   # a few flickers are fine
    assert swap_from_labels(["Left"] * 15 + ["Right"] * 15) is None  # too mixed to decide
    assert swap_from_labels(["Left"] * 5) is None             # too few frames
    assert swap_from_labels(["Unknown"] * 30 + ["Left"] * 5) is None
    assert swap_from_labels(["Right"] * 30, raised="Left") is True
    with pytest.raises(ValueError):
        swap_from_labels(["Right"] * 30, raised="Both")
    assert apply_swap(Settings(), True).tracking.swap_handedness is True
    assert apply_swap(apply_swap(Settings(), True), False) == Settings()
