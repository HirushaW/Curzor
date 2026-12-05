"""Finger pinches (Phase B module finger-pinches): 4 fingers x 2 hands as gesture events."""

import pytest

from curzor.config import Settings
from curzor.gestures.finger_pinch import FINGERS, FingerEvent, FingerPinches
from curzor.hand import HandFeatures
from tests.handgen import make_hand

FPS = 30
G = Settings().gestures


def feats(pose, **kw):
    return HandFeatures.from_observation(make_hand(pose, **kw), mirror=False)


def run(fp, pose, seconds, t0, **kw):
    events, t = [], t0
    for _ in range(max(1, round(seconds * FPS))):
        events += fp.update(None if pose is None else feats(pose, **kw), t)
        t += 1 / FPS
    return events, t


@pytest.mark.parametrize("role", ["dominant", "helper"])
@pytest.mark.parametrize("finger", FINGERS)
def test_quick_pinch_is_down_tap_up_for_that_finger_only(role, finger):
    fp = FingerPinches(role, G)
    _, t = run(fp, "relaxed", 0.3, 0.0)
    ev, t = run(fp, f"pinch_{finger}", 0.15, t)
    ev2, t = run(fp, "relaxed", 0.3, t)
    kinds = [(e.finger, e.kind) for e in ev + ev2]
    assert kinds == [(finger, "down"), (finger, "tap"), (finger, "up")]
    assert all(e.role == role for e in ev + ev2)


@pytest.mark.parametrize("finger", FINGERS)
def test_long_pinch_is_down_hold_up_without_tap(finger):
    fp = FingerPinches("helper", G)
    _, t = run(fp, "relaxed", 0.3, 0.0)
    ev, t = run(fp, f"pinch_{finger}", 1.0, t)
    ev2, t = run(fp, "relaxed", 0.3, t)
    assert [e.kind for e in ev + ev2] == ["down", "hold", "up"]
    assert fp.held is None


def test_ring_pinch_with_middle_tip_also_close_gives_only_ring():
    f = feats("pinch_ring")
    assert f.pinch_ratio("middle") < G.pinch_close  # the neighbour is inside the click threshold too
    fp = FingerPinches("dominant", G)
    _, t = run(fp, "relaxed", 0.3, 0.0)
    ev, _ = run(fp, "pinch_ring", 0.6, t)
    assert {e.finger for e in ev} == {"ring"}


def test_ambiguous_pinch_between_two_fingers_gives_nothing():
    # thumb halfway between middle and ring tips: no clear winner
    fp = FingerPinches("dominant", G)
    _, t = run(fp, "relaxed", 0.3, 0.0)
    ev, _ = run(fp, "pinch_ring", 0.6, t, pinch_gap=0.12)
    assert ev == []


@pytest.mark.parametrize("pose", ["fist", "fist_thumb_over", "point_thumb_on_middle", "open", "two", "point"])
def test_non_pinch_poses_give_no_events(pose):
    fp = FingerPinches("dominant", G)
    ev, _ = run(fp, pose, 1.0, 0.0)
    assert ev == []


def test_hand_lost_mid_pinch_cancels_without_tap():
    fp = FingerPinches("helper", G)
    _, t = run(fp, "relaxed", 0.3, 0.0)
    ev, t = run(fp, "pinch_pinky", 0.1, t)
    ev2, t = run(fp, None, 0.1, t)
    assert [e.kind for e in ev + ev2] == ["down", "cancel"]


def test_jump_to_another_hand_cancels():
    fp = FingerPinches("helper", G)
    _, t = run(fp, "relaxed", 0.3, 0.0, x=0.3)
    ev, t = run(fp, "pinch_ring", 0.1, t, x=0.3)
    ev2, t = run(fp, "pinch_ring", 0.1, t, x=0.75)  # a different hand now holds the role
    kinds = [e.kind for e in ev + ev2]
    assert kinds[:2] == ["down", "cancel"]
    assert "tap" not in kinds


def test_cancel_api_and_idempotence():
    fp = FingerPinches("helper", G)
    _, t = run(fp, "relaxed", 0.3, 0.0)
    run(fp, "pinch_index", 0.1, t)
    assert fp.held == "index"
    assert fp.cancel() == [FingerEvent("helper", "index", "cancel")]
    assert fp.cancel() == []
    assert fp.held is None


def test_one_finger_at_a_time():
    fp = FingerPinches("helper", G)
    _, t = run(fp, "relaxed", 0.3, 0.0)
    ev, t = run(fp, "pinch_index", 0.3, t)
    ev2, t = run(fp, "pinch_middle", 0.3, t)  # slides straight from index to middle
    downs = [e.finger for e in ev + ev2 if e.kind == "down"]
    ups = [e for e in ev + ev2 if e.kind in ("up", "cancel")]
    assert downs[0] == "index"
    # middle may only go down after index went up
    if len(downs) > 1:
        assert ups and (ev + ev2).index(ups[0]) < (ev + ev2).index(
            next(e for e in ev + ev2 if e.kind == "down" and e.finger == "middle"))


# ------------------------------------------------------------------ engine integration
from curzor.actions import ButtonDown, Click, RecordingSink  # noqa: E402
from curzor.cursor.mapper import Rect  # noqa: E402
from curzor.engine import Engine  # noqa: E402


def engine_rig(on=True, two=True):
    s = Settings().with_value("camera", "mirror", False).with_value("tracking", "two_hands", two)
    s = s.with_value("gestures", "finger_pinches", on)
    sink = RecordingSink()
    eng = Engine(s, sink, screen=lambda: Rect(0, 0, 1920, 1080))
    seen = []
    eng.seen = seen
    return eng, sink, seen


def drive(eng, dom, helper, seconds, t):
    """Runs frames and collects every event the engine passed to the active mode."""
    for _ in range(max(1, round(seconds * FPS))):
        hands = []
        if dom:
            hands.append(make_hand(dom, x=0.3, handedness="Right"))
        if helper:
            hands.append(make_hand(helper, x=0.75, handedness="Left"))
        status = eng.process(hands, t)
        eng.seen.extend(eng.last_events)
        t += 1 / FPS
    return t, status


def test_setting_off_gives_no_events():
    eng, sink, seen = engine_rig(on=False)
    t, _ = drive(eng, "relaxed", "relaxed", 0.3, 0.0)
    drive(eng, "pinch_ring", "pinch_pinky", 0.5, t)
    assert seen == []


def test_engine_emits_events_for_both_roles_and_they_never_click():
    eng, sink, seen = engine_rig()
    t, _ = drive(eng, "relaxed", "relaxed", 0.3, 0.0)
    t, status = drive(eng, "pinch_ring", "pinch_pinky", 0.2, t)
    assert status.dominant_pinch == "ring" and status.helper_pinch == "pinky"
    t, _ = drive(eng, "relaxed", "relaxed", 0.3, t)
    got = {(e.role, e.finger, e.kind) for e in seen}
    assert ("dominant", "ring", "tap") in got and ("helper", "pinky", "tap") in got
    assert not [a for a in sink.actions if isinstance(a, (Click, ButtonDown))]


def test_dominant_index_pinch_still_clicks_and_also_emits_event():
    eng, sink, seen = engine_rig()
    t, _ = drive(eng, "relaxed", None, 0.3, 0.0)
    t, _ = drive(eng, "pinch_index", None, 0.15, t)
    drive(eng, "relaxed", None, 0.3, t)
    assert [a for a in sink.actions if isinstance(a, Click)]
    assert ("dominant", "index", "tap") in {(e.role, e.finger, e.kind) for e in seen}


def test_pause_cancels_held_pinches():
    eng, sink, seen = engine_rig()
    t, _ = drive(eng, "relaxed", "relaxed", 0.3, 0.0)
    t, _ = drive(eng, "relaxed", "pinch_ring", 0.2, t)
    eng.toggle_pause(t)
    t, _ = drive(eng, "relaxed", "pinch_ring", 0.1, t)
    kinds = [e.kind for e in seen if e.role == "helper"]
    assert kinds[:2] == ["down", "cancel"]


def test_helper_leaving_cancels_its_pinch():
    eng, sink, seen = engine_rig()
    t, _ = drive(eng, "relaxed", "relaxed", 0.3, 0.0)
    t, _ = drive(eng, "relaxed", "pinch_ring", 0.2, t)
    drive(eng, "relaxed", None, 0.5, t)
    kinds = [e.kind for e in seen if e.role == "helper"]
    assert kinds == ["down", "cancel"]


@pytest.mark.parametrize("seed", range(25))
def test_fuzz_every_down_has_exactly_one_end(seed):
    import random

    rng = random.Random(500 + seed)
    eng, sink, seen = engine_rig()
    poses = ["relaxed", "open", "fist", "fist_thumb_over", "pinch_index", "pinch_middle", "pinch_ring",
             "pinch_pinky", None]
    t = 0.0
    for _ in range(120):
        dom, helper = rng.choice(poses), rng.choice(poses)
        t, _ = drive(eng, dom, helper, rng.randint(1, 12) / FPS, t)
        if rng.random() < 0.05:
            eng.toggle_pause(t)
    eng.shutdown()
    seen.extend(eng.last_events)
    open_ = {}
    for e in seen:
        key = e.role
        if e.kind == "down":
            assert key not in open_, f"second down without an end: {e}"
            open_[key] = e.finger
        elif e.kind in ("up", "cancel"):
            assert open_.pop(key) == e.finger
        elif e.kind in ("tap", "hold"):
            assert open_.get(key) == e.finger
    assert not open_


def test_hud_shows_held_pinch():
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    from curzor.engine import EngineStatus
    from curzor.pipeline import FrameReport
    from curzor.ui.hud import Hud

    _app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    st = EngineStatus("cursor", "Cursor", "Move", True, "other", 0.0, "Right", two_hands=True,
                      helper_present=True, helper_pinch="ring")
    hud = Hud("top_left")
    hud.show_report(FrameReport(status=st, fps=30.0, latency_ms=40.0))
    assert "Helper: ring pinch" in hud.detail
