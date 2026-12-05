"""Swipes and knob on the helper hand (Phase B module motion-gestures)."""

import pytest

from curzor.gestures.motion import MotionEvent, MotionGestures
from curzor.gestures.pose import Pose, classify_pose
from curzor.hand import HandFeatures
from tests.handgen import make_hand

FPS = 30


def feats(pose="relaxed", **kw):
    return HandFeatures.from_observation(make_hand(pose, **kw), mirror=False)


def pose_of(f):
    return classify_pose(f, 1.15, 1.0, 1.0)


def move(mg, t, pose, x0, y0, x1, y1, seconds, roll0=0.0, roll1=0.0):
    out = []
    n = max(1, round(seconds * FPS))
    for i in range(n + 1):
        a = i / n
        f = feats(pose, x=x0 + (x1 - x0) * a, y=y0 + (y1 - y0) * a, roll=roll0 + (roll1 - roll0) * a)
        p = Pose.FIST if pose == "fist" else pose_of(f)
        out += mg.update(f, p, t)
        t += 1 / FPS
    return out, t


# hand size 0.15 image heights; aspect 4/3 -> 1 hand size in x = 0.15 / (4/3) = 0.1125 of the width
HX = 0.15 / (640 / 480)
HY = 0.15


@pytest.mark.parametrize("kind,dx,dy", [("swipe_left", -2, 0), ("swipe_right", 2, 0),
                                         ("swipe_up", 0, -2), ("swipe_down", 0, 2)])
def test_fast_swipe_fires_once(kind, dx, dy):
    mg = MotionGestures("helper")
    _, t = move(mg, 0.0, "relaxed", 0.5, 0.6, 0.5, 0.6, 0.3)
    ev, t = move(mg, t, "relaxed", 0.5, 0.6, 0.5 + dx * HX, 0.6 + dy * HY, 0.2)
    ev2, t = move(mg, t, "relaxed", 0.5 + dx * HX, 0.6 + dy * HY, 0.5 + dx * HX, 0.6 + dy * HY, 0.5)
    assert [e.kind for e in ev + ev2] == [kind]
    assert ev[0].role == "helper"


def test_slow_move_is_not_a_swipe():
    mg = MotionGestures("helper")
    ev, _ = move(mg, 0.0, "relaxed", 0.3, 0.6, 0.3 + 2 * HX, 0.6, 1.5)
    assert ev == []


def test_diagonal_move_is_not_a_swipe():
    mg = MotionGestures("helper")
    ev, _ = move(mg, 0.0, "relaxed", 0.3, 0.4, 0.3 + 1.6 * HX, 0.4 + 1.6 * HY, 0.2)
    assert ev == []


def test_return_movement_inside_cooldown_does_not_fire_opposite_swipe():
    mg = MotionGestures("helper")
    _, t = move(mg, 0.0, "relaxed", 0.3, 0.6, 0.3, 0.6, 0.2)
    ev, t = move(mg, t, "relaxed", 0.3, 0.6, 0.3 + 2 * HX, 0.6, 0.2)
    ev2, t = move(mg, t, "relaxed", 0.3 + 2 * HX, 0.6, 0.3, 0.6, 0.2)
    assert [e.kind for e in ev + ev2] == ["swipe_right"]


def test_fist_never_swipes_and_open_hand_turning_is_no_knob():
    mg = MotionGestures("helper")
    ev, t = move(mg, 0.0, "fist", 0.3, 0.6, 0.3 + 2 * HX, 0.6, 0.2)
    assert not [e for e in ev if e.kind.startswith("swipe")]
    ev, _ = move(mg, t + 1, "relaxed", 0.5, 0.6, 0.5, 0.6, 0.5, 0, 60)
    assert not [e for e in ev if e.kind == "knob"]


def test_knob_clockwise_and_back():
    mg = MotionGestures("helper")
    _, t = move(mg, 0.0, "fist", 0.5, 0.6, 0.5, 0.6, 0.2)
    ev, t = move(mg, t, "fist", 0.5, 0.6, 0.5, 0.6, 0.5, 0, 50)
    assert ev == [MotionEvent("helper", "knob", 1)] * 3
    ev, t = move(mg, t, "fist", 0.5, 0.6, 0.5, 0.6, 0.5, 50, 0)
    assert [e.value for e in ev] == [-1, -1, -1]


def test_knob_wobble_gives_nothing():
    mg = MotionGestures("helper")
    _, t = move(mg, 0.0, "fist", 0.5, 0.6, 0.5, 0.6, 0.2)
    ev = []
    for a, b in [(0, 10), (10, -10), (-10, 10), (10, 0)]:
        e, t = move(mg, t, "fist", 0.5, 0.6, 0.5, 0.6, 0.2, a, b)
        ev += e
    assert ev == []


def test_hand_loss_resets():
    mg = MotionGestures("helper")
    _, t = move(mg, 0.0, "relaxed", 0.3, 0.6, 0.3 + HX, 0.6, 0.1)
    assert mg.update(None, Pose.NONE, t) == []
    ev, _ = move(mg, t + 0.05, "relaxed", 0.3 + 2 * HX, 0.6, 0.3 + 2.3 * HX, 0.6, 0.1)
    assert ev == []  # the jump across the gap must not count as a swipe


def test_movement_made_as_a_fist_does_not_swipe_when_the_hand_opens():
    mg = MotionGestures("helper")
    _, t = move(mg, 0.0, "relaxed", 0.3, 0.6, 0.3, 0.6, 0.1)
    e1, t = move(mg, t, "fist", 0.3, 0.6, 0.3 + 2 * HX, 0.6, 0.1)
    e2, t = move(mg, t, "relaxed", 0.3 + 2 * HX, 0.6, 0.3 + 2 * HX, 0.6, 0.1)
    assert not [e for e in e1 + e2 if e.kind.startswith("swipe")]


# ------------------------------------------------------------------ engine integration
from curzor.actions import RecordingSink  # noqa: E402
from curzor.config import Settings  # noqa: E402
from curzor.cursor.mapper import Rect  # noqa: E402
from curzor.engine import Engine  # noqa: E402


def rig(on=True, two=True):
    s = Settings().with_value("camera", "mirror", False).with_value("tracking", "two_hands", two)
    s = s.with_value("gestures", "motion_gestures", on)
    sink = RecordingSink()
    return Engine(s, sink, screen=lambda: Rect(0, 0, 1920, 1080)), sink


def drive(eng, frames, t):
    """frames: list of (dominant_kwargs or None, helper_kwargs or None). Returns events, t, status."""
    seen, status = [], None
    for dom, helper in frames:
        hands = []
        if dom is not None:
            hands.append(make_hand(dom.get("pose", "relaxed"), x=dom.get("x", 0.25), handedness="Right"))
        if helper is not None:
            hands.append(make_hand(helper.get("pose", "relaxed"), x=helper.get("x", 0.75),
                                   y=helper.get("y", 0.6), roll=helper.get("roll", 0.0), handedness="Left"))
        status = eng.process(hands, t)
        seen += [e for e in eng.last_events if isinstance(e, MotionEvent)]
        t += 1 / FPS
    return seen, t, status


def helper_swipe_left_frames():
    still = [({}, {"x": 0.8})] * 9
    fast = [({}, {"x": 0.8 - 2.2 * HX * i / 6}) for i in range(7)]
    return still + fast


def test_engine_helper_swipe_and_hud_text():
    eng, sink = rig()
    ev, t, status = drive(eng, helper_swipe_left_frames(), 0.0)
    assert [e.kind for e in ev] == ["swipe_left"]
    assert status.last_motion == "swipe left"
    _, t, status = drive(eng, [({}, {"x": 0.8 - 2.2 * HX})] * 40, t)  # > 1 s later
    assert status.last_motion == ""
    assert sink.actions == [a for a in sink.actions if type(a).__name__ == "MoveTo"]  # no clicks/scrolls


@pytest.mark.parametrize("on,two", [(False, True), (True, False)])
def test_no_motion_events_unless_enabled_with_two_hands(on, two):
    eng, _ = rig(on, two)
    ev, _, _ = drive(eng, helper_swipe_left_frames(), 0.0)
    assert ev == []


def test_cursor_hand_fast_move_never_swipes():
    eng, _ = rig()
    frames = [({"x": 0.2}, {"x": 0.8})] * 9 + [({"x": 0.2 + 2.5 * HX * i / 6}, {"x": 0.8}) for i in range(7)]
    ev, _, _ = drive(eng, frames, 0.0)
    assert ev == []


def test_engine_knob_on_helper_fist():
    eng, _ = rig()
    frames = [({}, {"pose": "fist"})] * 6 + [({}, {"pose": "fist", "roll": 50 * i / 15}) for i in range(16)]
    ev, _, _ = drive(eng, frames, 0.0)
    assert [(e.kind, e.value) for e in ev] == [("knob", 1)] * 3


def test_pause_resets_motion():
    eng, _ = rig()
    frames = helper_swipe_left_frames()
    _, t, _ = drive(eng, frames[:12], 0.0)
    eng.toggle_pause(t)
    eng.toggle_pause(t)
    ev, _, _ = drive(eng, frames[12:], t)
    assert ev == []  # the half-swipe before the pause does not complete after it
