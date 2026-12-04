import pytest

from curzor.actions import Scroll
from curzor.config import PauseSettings, ScrollSettings
from curzor.gestures.pause import PauseGesture
from curzor.gestures.pose import Pose
from curzor.gestures.scroll import UNITS_PER_SECOND, ScrollController
from curzor.hand import HandFeatures
from tests.handgen import make_hand


def run_scroll(s, dx, dy, seconds=1.0, fps=30):
    c = ScrollController(s)
    c.start(1.0, 1.0, 0.1, 0.0)
    v = h = 0
    for i in range(1, int(seconds * fps) + 1):
        out = c.update(1.0 + dx, 1.0 + dy, i / fps)
        if out:
            v += out.vertical
            h += out.horizontal
    return v, h


def test_inside_dead_zone_no_scroll():
    assert run_scroll(ScrollSettings(dead_zone=0.15), 0.01, -0.01) == (0, 0)  # 0.1 hand sizes


def test_hand_up_scrolls_up_and_rate_is_proportional():
    s = ScrollSettings(dead_zone=0.0, speed=1.0)
    v, h = run_scroll(s, 0.0, -0.1)  # one hand size up, for 1 s
    assert v == pytest.approx(UNITS_PER_SECOND, abs=1)
    assert h == 0
    v2, _ = run_scroll(s, 0.0, -0.2)
    assert v2 == pytest.approx(2 * UNITS_PER_SECOND, abs=1)


def test_down_right_and_natural_direction():
    s = ScrollSettings(dead_zone=0.0)
    v, h = run_scroll(s, 0.1, 0.1)
    assert v < 0 and h > 0
    vn, hn = run_scroll(ScrollSettings(dead_zone=0.0, natural=True), 0.1, 0.1)
    assert vn == -v and hn == -h


def test_horizontal_can_be_disabled():
    assert run_scroll(ScrollSettings(dead_zone=0.0, horizontal=False), 0.1, 0.0) == (0, 0)


def test_fractional_units_accumulate_not_lost():
    s = ScrollSettings(dead_zone=0.0, speed=0.1)
    v, _ = run_scroll(s, 0.0, -0.01, seconds=2.0)  # 0.1 hand sizes * 60 u/s = 6 u/s
    assert v == pytest.approx(12, abs=1)


def test_stalled_frame_is_capped_and_stop():
    c = ScrollController(ScrollSettings(dead_zone=0.0))
    c.start(0, 0, 0.1, 0.0)
    out = c.update(0, -0.1, 5.0)  # 5 s gap
    assert out == Scroll(vertical=int(UNITS_PER_SECOND * 0.1))
    c.stop()
    assert not c.active and c.update(0, -0.1, 6.0) is None


# ------------------------------------------------------------------ pause gesture
OPEN = HandFeatures.from_observation(make_hand("open"), mirror=False)


def feed(g, seconds, pose=Pose.OPEN, t0=0.0, fps=30, hand=OPEN):
    fired = []
    for i in range(int(seconds * fps)):
        t = t0 + i / fps
        if g.update(hand, pose, t):
            fired.append(t)
    return fired


def test_pause_fires_after_hold_once():
    g = PauseGesture(PauseSettings(hold_ms=1500))
    fired = feed(g, 5.0)
    assert len(fired) == 1
    assert fired[0] == pytest.approx(1.5, abs=0.05)


def test_pause_needs_rearm_by_leaving_pose():
    g = PauseGesture(PauseSettings(hold_ms=1000))
    assert len(feed(g, 2.0)) == 1
    feed(g, 0.2, pose=Pose.OTHER, t0=2.0)
    assert len(feed(g, 2.0, t0=2.2)) == 1


def test_brief_dropout_does_not_rearm():
    g = PauseGesture(PauseSettings(hold_ms=1000))
    assert len(feed(g, 1.5)) == 1
    g.update(None, Pose.OPEN, 1.5)  # one missing frame
    assert feed(g, 3.0, t0=1.6) == []
    g.reset()  # hand really lost
    assert len(feed(g, 1.5, t0=5.0)) == 1


def test_pause_not_while_moving():
    g = PauseGesture(PauseSettings(hold_ms=500, still_max=0.6))
    fired = []
    for i in range(90):
        h = HandFeatures.from_observation(make_hand("open", x=0.2 + i * 0.006), mirror=False)  # ~1.6 hands/s
        if g.update(h, Pose.OPEN, i / 30):
            fired.append(i)
    assert fired == []


def test_pause_disabled_and_progress():
    assert feed(PauseGesture(PauseSettings(gesture_enabled=False)), 3.0) == []
    g = PauseGesture(PauseSettings(hold_ms=1000))
    feed(g, 0.5)
    assert 0.3 < g.progress(0.5) <= 0.6


def test_whole_notches_sends_only_multiples_of_120():
    s = ScrollSettings(dead_zone=0.0, whole_notches=True)
    c = ScrollController(s)
    c.start(1.0, 1.0, 0.1, 0.0)
    events = []
    for i in range(1, 31):
        out = c.update(1.05, 0.9, i / 30)  # up 1 hand size, right 0.5
        if out:
            events.append(out)
    assert events
    for e in events:
        assert e.vertical % 120 == 0 and e.horizontal % 120 == 0
    total_v = sum(e.vertical for e in events)
    assert total_v == 600  # 600 units/s for 1 s = exactly 5 notches, nothing lost
    assert sum(e.horizontal for e in events) == 240  # 300 units -> 2 notches, 60 kept back


def test_whole_notches_negative_direction():
    s = ScrollSettings(dead_zone=0.0, whole_notches=True)
    v, h = run_scroll(s, -0.1, 0.1)
    assert v == -600 and h == -600
