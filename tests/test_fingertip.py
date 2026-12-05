"""Fingertip steering, freeze on tap, edges and smoothing — docs/phase-e/fingertip-cursor.md."""

import random
import statistics

import numpy as np

from curzor.actions import Button, ButtonDown, ButtonUp, Click, MoveTo
from curzor.config import CursorSettings, Settings, SmoothingSettings
from curzor.cursor.filters import OneEuroFilter
from curzor.cursor.mapper import CursorMapper, Rect
from curzor.gestures.pinch import PinchDetector, PinchEvent
from curzor.hand import LM, HandObservation
from tests.handgen import make_hand
from tests.test_engine import FPS, SCREEN, Rig, base_settings


def tap_hand(frac, x=0.5, y=0.6):
    """A relaxed hand whose index fingertip bends down to meet the thumb tip (frac 0 = open, 1 = touching)."""
    obs = make_hand("relaxed", x=x, y=y)
    lm = obs.landmarks.copy()
    tip, thumb = lm[LM.INDEX_TIP].copy(), lm[LM.THUMB_TIP].copy()
    meet = (tip + thumb) / 2 + np.array([0.0, 0.02, 0.0])
    lm[LM.INDEX_TIP] = tip + (meet - tip) * frac
    lm[LM.INDEX_DIP] = lm[LM.INDEX_DIP] + (meet - tip) * frac * 0.6
    lm[LM.THUMB_TIP] = thumb + (meet - thumb) * frac
    return HandObservation(lm, obs.handedness, obs.score, obs.image_width, obs.image_height)


def feed(r, hands_fn, n):
    start = len(r.sink.actions)
    for k in range(n):
        r.status = r.engine.process([hands_fn(k)], r.t)
        r.t += 1 / FPS
    return r.sink.actions[start:]


def tap(r, approach=4, hold=3, x=0.5, y=0.6):
    """Bend the finger down over `approach` frames, touch for `hold` frames, and open again."""
    acts = feed(r, lambda k: tap_hand((k + 1) / approach, x, y), approach)
    acts += feed(r, lambda k: tap_hand(1.0, x, y), hold)
    acts += feed(r, lambda k: tap_hand(1 - (k + 1) / approach, x, y), approach)
    return acts + feed(r, lambda k: tap_hand(0.0, x, y), 6)


def test_the_cursor_follows_the_index_fingertip_by_default():
    assert Settings().cursor.anchor == "index_tip"
    r = Rig()
    r.frames("relaxed", 0.5)
    rest = r.of(MoveTo)[-1]
    feed(r, lambda k: tap_hand(0.5), 15)  # only the fingertip moves (down): the cursor follows it
    assert r.of(MoveTo)[-1].y > rest.y + 20


def test_a_tap_clicks_where_the_finger_pointed_before_it_bent():
    r = Rig()
    r.frames("relaxed", 0.6)
    aim = r.of(MoveTo)[-1]
    acts = tap(r)
    assert r.of(Click, acts) == [Click(Button.LEFT)]
    i = acts.index(Click(Button.LEFT))
    assert acts[i - 1] == MoveTo(aim.x, aim.y)
    # the cursor is put back on the aim as soon as the tap is seen, and stays there while touching
    press_moves = [a for a in acts[:i] if isinstance(a, MoveTo)]
    assert press_moves[-1] == MoveTo(aim.x, aim.y)


def test_a_slow_bend_still_clicks_on_the_aim():
    r = Rig()
    r.frames("relaxed", 0.6)
    aim = r.of(MoveTo)[-1]
    acts = tap(r, approach=9)  # 0.3 s to bring the finger down
    clicks = r.of(Click, acts)
    assert clicks == [Click(Button.LEFT)]
    i = acts.index(clicks[0])
    assert abs(acts[i - 1].x - aim.x) <= 3 and abs(acts[i - 1].y - aim.y) <= 3


def test_a_very_quick_firm_tap_is_not_missed():
    r = Rig()
    r.frames("relaxed", 0.6)
    acts = tap(r, approach=2, hold=0)  # touching for a single frame
    assert r.of(Click, acts) == [Click(Button.LEFT)]


def test_a_light_touch_needs_two_frames():
    d = PinchDetector(0.25, 0.35, 2, instant_below=0.15)
    assert d.update(0.2, 0.0) is None and d.update(0.4, 0.03) is None  # one light frame: nothing
    assert d.update(0.1, 0.06) == PinchEvent.PRESS                    # one firm frame: pressed


def test_dragging_with_the_fingertip_starts_where_you_aimed_without_a_jump():
    r = Rig()
    r.frames("relaxed", 0.6)
    aim = r.of(MoveTo)[-1]
    acts = feed(r, lambda k: tap_hand(min(1.0, (k + 1) / 4)), 20)  # touch and hold: drag
    assert r.of(ButtonDown, acts)
    i = acts.index(ButtonDown(Button.LEFT))
    assert acts[i - 1] == MoveTo(aim.x, aim.y)
    after = [a for a in acts[i:] if isinstance(a, MoveTo)]
    assert all(abs(m.x - aim.x) <= 3 and abs(m.y - aim.y) <= 3 for m in after)  # held still: no jump
    acts = feed(r, lambda k: tap_hand(1.0, x=0.55), 10)  # move while holding: the drag follows
    assert r.of(MoveTo, acts)[-1].x > aim.x + 50
    acts = feed(r, lambda k: tap_hand(0.0, x=0.55), 6)
    assert r.of(ButtonUp, acts)


def test_screen_edges_and_corners_are_reached_quickly():
    s = CursorSettings(dead_zone_px=0)
    m = CursorMapper(s, SmoothingSettings())
    x0 = s.region_center_x + s.region_width / 2  # right edge of the active region
    y0 = s.region_center_y + s.region_height / 2
    out = None
    for k in range(9):  # 0.3 s
        out = m.update(x0, y0, k / 30, SCREEN) or out
    assert out == (SCREEN.right, SCREEN.bottom)
    m.reset()
    for k in range(9):
        out = m.update(0.0, 0.0, k / 30, SCREEN) or out
    assert out == (0, 0)


def test_settings_from_v1_move_to_the_fingertip_unless_changed():
    old = {"schema_version": 1,
           "cursor": {"anchor": "index_knuckle", "region_center_y": 0.45, "region_width": 0.55,
                      "region_height": 0.55, "dead_zone_px": 1.0, "gain": 2.0},
           "smoothing": {"min_cutoff": 1.0, "beta": 0.01}}
    s = Settings.from_dict(old)
    assert s.cursor.anchor == "index_tip" and s.cursor.region_width == 0.5 and s.cursor.gain == 2.0
    assert s.smoothing.min_cutoff == Settings().smoothing.min_cutoff
    mine = {"schema_version": 1, "cursor": {"anchor": "palm_center", "region_width": 0.7}}
    s = Settings.from_dict(mine)
    assert s.cursor.anchor == "palm_center" and s.cursor.region_width == 0.7
    s = Settings.from_dict({"schema_version": 2, "cursor": {"anchor": "index_knuckle"}})
    assert s.cursor.anchor == "index_knuckle"  # chosen in v3: kept


def _jitter_and_lag(filt_args, sig=0.004, scale=3840):
    rng = random.Random(7)
    f = OneEuroFilter(*filt_args)
    out = [f(scale * (0.5 + rng.gauss(0, sig)), k / 30) for k in range(300)]
    jitter = statistics.pstdev(out[60:])
    f = OneEuroFilter(*filt_args)
    lag = []
    for k in range(90):
        true = scale * 0.15 * k / 30  # a slow aiming move
        y = f(true + scale * rng.gauss(0, sig), k / 30)
        if k > 45:
            lag.append((true - y) / (scale * 0.15) * 1000)
    return jitter, statistics.mean(lag)


def test_new_smoothing_shakes_less_when_still_without_more_lag():
    d = Settings().smoothing
    old_j, old_lag = _jitter_and_lag((1.0, 0.01, 1.0, 0.0))
    new_j, new_lag = _jitter_and_lag((d.min_cutoff, d.beta, d.d_cutoff, d.jitter_speed))
    assert new_j < 0.8 * old_j
    assert new_lag <= old_lag + 5


def test_jitter_speed_zero_is_the_published_filter():
    a, b = OneEuroFilter(1.0, 0.02, 1.0), OneEuroFilter(1.0, 0.02, 1.0, jitter_speed=0.0)
    rng = random.Random(3)
    for k in range(50):
        v = rng.uniform(0, 100)
        assert a(v, k / 30) == b(v, k / 30)


def test_engine_still_clicks_with_the_knuckle():
    r = Rig(base_settings().with_value("cursor", "anchor", "index_knuckle"))
    r.frames("relaxed", 0.5)
    r.frames("pinch_index", 0.15)
    r.frames("relaxed", 0.3)
    assert r.of(Click) == [Click(Button.LEFT)]
    _ = Rect


def test_a_tap_with_tracking_noise_still_lands_near_the_aim():
    rng = random.Random(11)
    misses = []
    for trial in range(10):
        r = Rig()

        def noisy(frac):
            obs = tap_hand(frac)
            lm = obs.landmarks + np.array([[rng.gauss(0, 0.0015), rng.gauss(0, 0.0015), 0.0] for _ in range(21)])
            return HandObservation(lm, obs.handedness, obs.score, obs.image_width, obs.image_height)

        feed(r, lambda k: noisy(0.0), 20)
        aim = r.of(MoveTo)[-1]
        acts = feed(r, lambda k: noisy((k + 1) / 5), 5) + feed(r, lambda k: noisy(1.0), 3)
        acts += feed(r, lambda k: noisy(0.0), 8)
        clicks = r.of(Click, acts)
        assert clicks == [Click(Button.LEFT)], trial
        at = acts[acts.index(clicks[0]) - 1]
        misses.append(max(abs(at.x - aim.x), abs(at.y - aim.y)))
    assert max(misses) <= 25  # without the look-back the bend alone moves the cursor ~250 px
