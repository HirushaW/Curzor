import json
from pathlib import Path

import numpy as np
import pytest

from curzor.gestures.pinch import PinchDetector, PinchEvent
from curzor.gestures.pose import Pose, PoseStabilizer, classify_pose
from curzor.hand import HandFeatures, HandObservation
from tests.handgen import make_hand

FIXTURES = Path(__file__).parent / "fixtures" / "real_hands.json"


def feats(pose, **kw):
    return HandFeatures.from_observation(make_hand(pose, **kw), mirror=False)


# ------------------------------------------------------------------ pinch
def test_pinch_needs_confirm_frames():
    p = PinchDetector(0.25, 0.35, confirm_frames=3)
    assert p.update(0.1, 0.0) is None
    assert p.update(0.1, 0.1) is None
    assert p.update(0.1, 0.2) == PinchEvent.PRESS
    assert p.pressed and p.press_time == 0.2


def test_pinch_hysteresis_no_flicker_between_thresholds():
    p = PinchDetector(0.25, 0.35, confirm_frames=1)
    assert p.update(0.2, 0.0) == PinchEvent.PRESS
    for i, r in enumerate([0.3, 0.26, 0.34, 0.24, 0.33]):  # between close and open
        assert p.update(r, 0.1 * (i + 1)) is None
    assert p.pressed
    assert p.update(0.4, 1.0) == PinchEvent.RELEASE
    assert not p.pressed
    assert p.update(0.3, 1.1) is None  # between thresholds again: no new press


def test_pinch_interrupted_count_restarts():
    p = PinchDetector(0.25, 0.35, confirm_frames=2)
    p.update(0.1, 0.0)
    p.update(0.5, 0.1)
    assert p.update(0.1, 0.2) is None
    assert p.update(0.1, 0.3) == PinchEvent.PRESS


def test_pinch_allow_press_blocks_only_press():
    p = PinchDetector(0.25, 0.35, confirm_frames=1)
    assert p.update(0.1, 0.0, allow_press=False) is None
    assert p.update(0.1, 0.1) == PinchEvent.PRESS
    assert p.update(0.5, 0.2, allow_press=False) == PinchEvent.RELEASE


def test_pinch_none_counts_as_open_and_held_for():
    p = PinchDetector(0.25, 0.35, confirm_frames=1)
    p.update(0.1, 1.0)
    assert p.held_for(1.5) == pytest.approx(0.5)
    assert p.update(None, 1.6) == PinchEvent.RELEASE
    assert p.held_for(2.0) == 0.0


def test_pinch_invalid_config():
    with pytest.raises(ValueError):
        PinchDetector(0.3, 0.3)
    with pytest.raises(ValueError):
        PinchDetector(0.2, 0.3, confirm_frames=0)


# ------------------------------------------------------------------- pose
@pytest.mark.parametrize("pose,expected", [
    ("relaxed", Pose.OTHER),
    ("open", Pose.OPEN),
    ("fist", Pose.FIST),
    ("fist_thumb_over", Pose.FIST),
    ("two", Pose.TWO),
    ("point", Pose.POINT),
    ("pinch_index", Pose.OTHER),
])
def test_classify_synthetic(pose, expected):
    assert classify_pose(feats(pose), 1.15, 1.0, 1.0) == expected


def test_classify_none():
    assert classify_pose(None, 1.15, 1.0, 1.0) == Pose.NONE


def test_features_invariant_to_hand_size_and_position():
    a, b = feats("pinch_index", size=0.1, x=0.3), feats("pinch_index", size=0.25, x=0.6, y=0.7)
    assert a.pinch_ratio("index") == pytest.approx(b.pinch_ratio("index"), rel=1e-6)
    assert a.spread() == pytest.approx(b.spread(), rel=1e-6)


def test_mirror_flips_x_only():
    obs = make_hand("relaxed", x=0.3)
    plain = HandFeatures.from_observation(obs, mirror=False)
    mir = HandFeatures.from_observation(obs, mirror=True)
    assert mir.anchor_norm("index_knuckle")[0] == pytest.approx(1 - plain.anchor_norm("index_knuckle")[0])
    assert mir.anchor_norm("index_knuckle")[1] == pytest.approx(plain.anchor_norm("index_knuckle")[1])
    assert mir.pinch_ratio("index") == pytest.approx(plain.pinch_ratio("index"))
    assert mir.handedness == plain.handedness  # labels come from the un-mirrored frame


def test_swap_handedness():
    f = HandFeatures.from_observation(make_hand(handedness="Left"), mirror=False, swap_handedness=True)
    assert f.handedness == "Right"


def test_observation_validation():
    with pytest.raises(ValueError):
        HandObservation(np.zeros((20, 3)), "Right", 1.0, 640, 480)
    with pytest.raises(ValueError):
        HandObservation(np.zeros((21, 3)), "Right", 1.0, 0, 480)


def test_real_model_output_fixtures():
    """Landmarks produced by the real Hand Landmarker (mediapipe 1.3.0) on sample photos."""
    records = json.loads(FIXTURES.read_text())
    got = {}
    for r in records:
        obs = HandObservation(np.array(r["landmarks"]), r["handedness"], r["score"], r["width"], r["height"])
        got.setdefault(r["label"], []).append(classify_pose(HandFeatures.from_observation(obs, False), 1.15, 1.0, 1.0))
    assert got["victory"] == [Pose.TWO]
    assert got["pointing_up"] == [Pose.POINT]
    assert got["thumbs_down"] == [Pose.FIST]  # fingers curled, thumb out: counts as a fist (clutch)
    assert all(p != Pose.FIST for p in got["open"])  # side view of open hands: never a fist


def test_real_curled_fingers_blocked_by_reach_guard():
    """The thumb resting on a curled finger must not count as a pinch (reach guard)."""
    records = json.loads(FIXTURES.read_text())
    for r in records:
        if r["label"] not in ("pointing_up", "thumbs_down"):
            continue
        f = HandFeatures.from_observation(
            HandObservation(np.array(r["landmarks"]), r["handedness"], r["score"], r["width"], r["height"]), False)
        assert f.finger_reach("middle") < 0.5


def test_stabilizer():
    s = PoseStabilizer(confirm_frames=2)
    assert s.update(Pose.FIST) == Pose.NONE
    assert s.update(Pose.FIST) == Pose.FIST
    assert s.update(Pose.OTHER) == Pose.FIST  # one odd frame is ignored
    assert s.update(Pose.FIST) == Pose.FIST
    assert s.update(Pose.TWO) == Pose.FIST
    assert s.update(Pose.TWO) == Pose.TWO
    s.reset()
    assert s.stable == Pose.NONE
