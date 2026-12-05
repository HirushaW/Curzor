"""Dwell click and eco idle mode — docs/phase-e/dwell-and-eco.md."""

import random

from curzor.actions import ButtonDown, Click, KeyChord, MoveTo
from curzor.pipeline import IdleThrottle
from tests.test_engine import Rig, base_settings


def dwell_rig(**over):
    return Rig(base_settings(dwell_click=True, **over))


def slide(r, x0, x1, y=0.5, seconds=0.4):
    """Move the hand steadily, as a person moves the cursor onto a target."""
    n = round(seconds * 30)
    for k in range(n + 1):
        r.frames("relaxed", 1 / 30, x=x0 + (x1 - x0) * k / n, y=y)


def test_dwell_off_never_clicks_when_still():
    r = Rig()
    r.frames("relaxed", 0.4, x=0.4, y=0.5)
    r.frames("relaxed", 0.4, x=0.5, y=0.5)
    assert not r.of(Click, r.frames("relaxed", 3.0, x=0.5, y=0.5))


def test_holding_still_after_moving_clicks_once_where_the_cursor_rests():
    r = dwell_rig(dwell_ms=800)
    r.frames("relaxed", 0.4, x=0.4, y=0.5)
    slide(r, 0.4, 0.5)  # move...
    acts = r.frames("relaxed", 0.6, x=0.5, y=0.5)
    assert not r.of(Click, acts)  # ...not yet: 0.8 s
    acts = r.frames("relaxed", 2.5, x=0.5, y=0.5)
    clicks = r.of(Click, acts)
    assert len(clicks) == 1  # once, however long the hand stays
    i = r.sink.actions.index(clicks[0])
    moves_before = [a for a in r.sink.actions[:i - 1] if isinstance(a, MoveTo)]
    assert r.sink.actions[i - 1] == moves_before[-1]  # clicks where the cursor rests: no jump
    assert not r.of(ButtonDown)


def test_no_dwell_click_when_the_hand_first_appears_or_after_clutch():
    r = dwell_rig()
    assert not r.of(Click, r.frames("relaxed", 2.0, x=0.5, y=0.5))  # appeared and stayed: never moved
    r.frames("relaxed", 0.3, x=0.6, y=0.5)
    r.frames("fist", 0.5, x=0.4, y=0.5)                              # clutch...
    before = len(r.of(Click))
    r.frames("relaxed", 2.0, x=0.4, y=0.5)                           # ...then still: no click
    assert len(r.of(Click)) == before


def test_small_tremor_inside_the_radius_still_clicks_and_a_real_move_rearms():
    rng = random.Random(4)
    r = dwell_rig(dwell_ms=800, dwell_radius_px=30)
    r.frames("relaxed", 0.3, x=0.4, y=0.5)
    r.frames("relaxed", 0.3, x=0.5, y=0.5)
    for _ in range(45):
        r.frames("relaxed", 1 / 30, x=0.5 + rng.gauss(0, 0.0005), y=0.5 + rng.gauss(0, 0.0005))
    assert len(r.of(Click)) == 1
    r.frames("relaxed", 0.3, x=0.6, y=0.55)
    r.frames("relaxed", 1.5, x=0.6, y=0.55)
    assert len(r.of(Click)) == 2


def test_dwell_progress_is_reported_and_pinches_still_click():
    r = dwell_rig(dwell_ms=1000)
    r.frames("relaxed", 0.3, x=0.4, y=0.5)
    slide(r, 0.4, 0.5)
    r.frames("relaxed", 0.5, x=0.5, y=0.5)
    assert 0.3 < r.status.dwell_progress < 0.7
    r.frames("pinch_index", 0.15, x=0.5, y=0.5)
    r.frames("relaxed", 0.2, x=0.5, y=0.5)
    assert len(r.of(Click)) == 1 and r.status.dwell_progress == 0.0


def test_presenter_mode_never_dwell_clicks():
    r = dwell_rig(dwell_ms=500)
    r.engine.set_mode("presenter")
    r.frames("relaxed", 0.3, x=0.4, y=0.5)
    r.frames("relaxed", 0.3, x=0.5, y=0.5)
    acts = r.frames("relaxed", 2.0, x=0.5, y=0.5)
    assert not r.of(KeyChord, acts) and not r.of(Click, acts)


def test_hand_lost_resets_dwell():
    r = dwell_rig(dwell_ms=800)
    r.frames("relaxed", 0.3, x=0.4, y=0.5)
    r.frames("relaxed", 0.3, x=0.5, y=0.5)
    r.frames("relaxed", 0.5, x=0.5, y=0.5)
    r.frames(None, 0.5)
    assert not r.of(Click, r.frames("relaxed", 2.0, x=0.5, y=0.5))


# ---------------------------------------------------------------- eco idle
def test_idle_throttle_slows_down_only_after_the_hand_has_been_gone_a_while():
    th = IdleThrottle(enabled=True, idle_fps=10, after_s=3.0)
    t, done = 0.0, 0
    for _ in range(60):  # 2 s at 30 fps, no hand: still full rate
        if th.should_process(t):
            done += 1
            th.update(False, t)
        t += 1 / 30
    assert done == 60
    done = 0
    for _ in range(90):  # 3 s more: from 3 s on, 10 fps
        if th.should_process(t):
            done += 1
            th.update(False, t)
        t += 1 / 30
    assert 35 <= done <= 52
    th.update(True, t)  # a hand: full rate at once
    assert all(th.should_process(t + k / 30) for k in range(5))


def test_idle_throttle_off_processes_everything():
    th = IdleThrottle(enabled=False, idle_fps=10, after_s=0.1)
    th.update(False, 0.0)
    assert all(th.should_process(k / 30) for k in range(100))


def test_engine_cost_per_frame_stays_small_with_every_feature_on():
    import time

    from curzor.actions import RecordingSink
    from curzor.bindings import Dispatcher, default_bindings
    from curzor.config import Settings
    from curzor.cursor.mapper import Rect
    from curzor.engine import Engine
    from tests.handgen import make_hand

    s = Settings().with_value("camera", "mirror", False)
    for g, k in [("tracking", "two_hands"), ("gestures", "finger_pinches"), ("gestures", "motion_gestures"),
                 ("gestures", "mode_menu"), ("gestures", "dwell_click")]:
        s = s.with_value(g, k, True)
    e = Engine(s, RecordingSink(), screen=lambda: Rect(0, 0, 1920, 1080),
               dispatcher=Dispatcher(default_bindings(), foreground_app=lambda: "x"))
    hands = [make_hand("relaxed", x=0.6, y=0.5), make_hand("open", x=0.3, y=0.5)]
    for mode in ("cursor", "keyboard", "draw", "write"):
        e.set_mode(mode)
        t, start = 0.0, time.perf_counter()
        for _ in range(150):
            e.process(hands, t)
            t += 1 / 30
        assert (time.perf_counter() - start) / 150 < 0.005, mode  # the tracker itself takes ~10-30 ms
