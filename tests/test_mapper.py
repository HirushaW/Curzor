import pytest

from curzor.config import CursorSettings, SmoothingSettings
from curzor.cursor.mapper import CursorMapper, Rect, region_to_unit

SCREEN = Rect(0, 0, 1920, 1080)
FAST = SmoothingSettings(min_cutoff=5.0, beta=0.1)  # light smoothing so positions settle quickly


def settle(m, nx, ny, screen=SCREEN, t0=0.0, n=60):
    out = None
    for i in range(n):
        r = m.update(nx, ny, t0 + i / 30, screen)
        out = r or out
    return out


def test_region_to_unit():
    s = CursorSettings(region_center_x=0.5, region_center_y=0.5, region_width=0.5, region_height=0.5)
    assert region_to_unit(0.5, 0.5, s) == (0.5, 0.5)
    assert region_to_unit(0.25, 0.25, s) == (0.0, 0.0)
    assert region_to_unit(0.75, 0.75, s) == (1.0, 1.0)
    assert region_to_unit(0.0, 1.0, s) == (0.0, 1.0)  # clamped


def test_rect_validation_and_clamp():
    with pytest.raises(ValueError):
        Rect(0, 0, 0, 10)
    r = Rect(-1920, 0, 3840, 1080)
    assert r.right == 1919 and r.bottom == 1079
    assert r.clamp(-5000, 5000) == (-1920, 1079)


def test_absolute_center_and_corners():
    s = CursorSettings(region_center_x=0.5, region_center_y=0.5, region_width=0.5, region_height=0.5, dead_zone_px=0)
    m = CursorMapper(s, FAST)
    assert settle(m, 0.5, 0.5) == (960, 540)  # (1919 * 0.5, 1079 * 0.5) rounded
    m.reset()
    assert settle(m, 0.0, 0.0) == (0, 0)
    m.reset()
    assert settle(m, 1.0, 1.0) == (1919, 1079)


def test_absolute_multi_monitor_negative_origin():
    screen = Rect(-1920, -200, 3840, 1280)
    s = CursorSettings(region_center_x=0.5, region_center_y=0.5, region_width=0.5, region_height=0.5, dead_zone_px=0)
    m = CursorMapper(s, FAST)
    assert settle(m, 0.25, 0.25, screen) == (-1920, -200)
    m.reset()
    assert settle(m, 0.75, 0.75, screen) == (1919, 1079)


def test_dead_zone_suppresses_tiny_moves_and_unchanged_returns_none():
    s = CursorSettings(dead_zone_px=5.0)
    m = CursorMapper(s, SmoothingSettings(min_cutoff=5.0, beta=0.0))
    first = m.update(0.5, 0.5, 0.0, SCREEN)
    assert first is not None
    # 1 px worth of hand motion: below the dead zone
    tiny = 1.0 / (1919 / s.region_width)
    assert m.update(0.5 + tiny, 0.5, 1 / 30, SCREEN) is None
    assert m.update(0.5 + tiny, 0.5, 2 / 30, SCREEN) is None
    assert m.update(0.6, 0.5, 3 / 30, SCREEN) is not None


def test_relative_moves_by_delta_and_hold_discards_motion():
    s = CursorSettings(mapping="relative", gain=1.0, acceleration=0.0, region_width=0.5, region_height=0.5, dead_zone_px=0)
    m = CursorMapper(s, SmoothingSettings(min_cutoff=5.0, beta=0.0))
    m.set_cursor_position(100, 100)
    assert m.update(0.5, 0.5, 0.0, SCREEN) is None  # first sample only sets the reference
    t = 0.0
    for _ in range(90):  # hold still at a new spot long enough for the filter to settle
        t += 1 / 30
        m.update(0.55, 0.5, t, SCREEN)
    # 0.05 of the image = 0.1 of the region = 192 px at gain 1
    assert m.last_output[0] == pytest.approx(100 + 192, abs=2)
    assert m.last_output[1] == 100
    before = m.last_output
    m.hold()  # clutch: the hand moves back, the cursor must not
    t += 1 / 30
    assert m.update(0.45, 0.5, t, SCREEN) is None
    for _ in range(30):
        t += 1 / 30
        m.update(0.45, 0.5, t, SCREEN)
    assert m.last_output == before


def test_relative_clamps_to_screen():
    s = CursorSettings(mapping="relative", gain=6.0, acceleration=0.0, dead_zone_px=0)
    m = CursorMapper(s, SmoothingSettings(min_cutoff=5.0, beta=0.0))
    m.set_cursor_position(1900, 500)
    t = 0.0
    m.update(0.5, 0.5, t, SCREEN)
    for i in range(60):
        t += 1 / 30
        m.update(0.5 + i * 0.01, 0.5, t, SCREEN)
    assert m.last_output[0] == 1919
