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
