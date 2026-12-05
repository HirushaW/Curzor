"""Taught poses — docs/phase-c/taught-poses.md."""

import json

import numpy as np
import pytest

from curzor.actions import KeyChord, RecordingSink
from curzor.bindings import Binding, BindingSet, Dispatcher, trigger_of, valid_trigger
from curzor.config import Settings
from curzor.cursor.mapper import Rect
from curzor.engine import Engine
from curzor.gestures.taught import (
    PoseEvent,
    PoseLibrary,
    TaughtPoseDetector,
    features,
    load_poses,
    sample_of,
    save_poses,
    similarity_warnings,
    valid_pose_name,
)
from curzor.hand import HandFeatures, HandObservation
from tests.handgen import make_hand

FPS = 30


def feat(obs):
    return HandFeatures.from_observation(obs, mirror=False)


def noisy(pose, rng, jitter=0.003, **kw):
    """A synthetic hand at a random place, size and turn, with landmark jitter."""
    obs = make_hand(pose, x=rng.uniform(0.3, 0.7), y=rng.uniform(0.5, 0.7), size=rng.uniform(0.12, 0.18),
                    roll=rng.uniform(-20, 20), **kw)
    lm = obs.landmarks + np.column_stack([rng.normal(0, jitter, (21, 2)), np.zeros(21)])
    return HandFeatures.from_observation(HandObservation(lm, obs.handedness, obs.score, obs.image_width,
                                                         obs.image_height), mirror=False)


def taught(*poses, n=40, seed=1):
    rng = np.random.default_rng(seed)
    return PoseLibrary({p: [sample_of(noisy(p, rng)) for _ in range(n)] for p in poses})


# ---------------------------------------------------------------- features
def test_features_ignore_position_size_and_turn():
    a = features(feat(make_hand("point", x=0.3, y=0.5, size=0.12, roll=0)))
    b = features(feat(make_hand("point", x=0.7, y=0.7, size=0.2, roll=25)))
    assert a.shape == (17,)
    np.testing.assert_allclose(a, b, atol=1e-6)


def test_sample_round_trip_gives_same_features():
    h = feat(make_hand("two", roll=10))
    np.testing.assert_allclose(features(h), PoseLibrary({"x": [sample_of(h)]}).features[0], atol=1e-9)


# ---------------------------------------------------------------- recognition
def test_taught_poses_are_recognised_and_others_are_not():
    lib = taught("point", "two")
    rng = np.random.default_rng(99)
    for pose in ("point", "two"):
        hits = sum(lib.classify(noisy(pose, rng)) == pose for _ in range(200))
        assert hits >= 190, (pose, hits)
    for other in ("relaxed", "open", "fist"):
        none = sum(lib.classify(noisy(other, rng)) is None for _ in range(200))
        assert none >= 190, (other, none)


def test_a_pose_needs_three_of_five_neighbours():
    h = lambda pose: sample_of(feat(make_hand(pose)))  # noqa: E731
    lib = PoseLibrary({"point": [h("point")] * 2, "two": [h("two")] * 2, "fist": [h("fist")]})
    assert lib.classify(feat(make_hand("point"))) is None  # only 2 of the 5 nearest are "point"
    lib = PoseLibrary({"point": [h("point")] * 3, "two": [h("two")] * 2})
    assert lib.classify(feat(make_hand("point"))) == "point"


def test_empty_library_recognises_nothing():
    assert PoseLibrary({}).classify(feat(make_hand("point"))) is None


# ---------------------------------------------------------------- events
def drive_detector(det, pose, seconds, t):
    out = []
    for _ in range(round(seconds * FPS)):
        out += det.update(feat(make_hand(pose)), t)
        t += 1 / FPS
    return out, t


def test_held_pose_fires_once_and_again_after_leaving():
    det = TaughtPoseDetector("helper", taught("point"))
    ev, t = drive_detector(det, "point", 0.3, 0.0)
    assert ev == []  # not yet held 0.4 s
    ev, t = drive_detector(det, "point", 3.0, t)
    assert ev == [PoseEvent("helper", "point")]
    ev, t = drive_detector(det, "relaxed", 0.3, t)
    ev2, t = drive_detector(det, "point", 0.6, t)
    assert ev == [] and ev2 == [PoseEvent("helper", "point")]
    assert det.update(None, t) == []  # hand lost: resets quietly


def test_trigger_names_for_taught_poses():
    assert trigger_of(PoseEvent("helper", "rock")) == "helper.pose.rock"
    assert valid_trigger("helper.pose.rock") and valid_trigger("dominant.pose.thumbs_up")
    for bad in ("helper.pose.", "helper.pose.a b", "helper.pose." + "x" * 31, "other.pose.rock", "helper.pose.ROCK!"):
        assert not valid_trigger(bad), bad
    assert valid_pose_name("rock") and not valid_pose_name("") and not valid_pose_name("a/b")


def rig(on=True, lib=None):
    s = (Settings().with_value("camera", "mirror", False).with_value("tracking", "two_hands", True)
         .with_value("gestures", "taught_poses", on))
    sink = RecordingSink()
    d = Dispatcher(BindingSet({"Default": (Binding("helper.pose.point", "keys", "ctrl+z"),)}))
    return Engine(s, sink, screen=lambda: Rect(0, 0, 1920, 1080), dispatcher=d,
                  poses=lib if lib is not None else taught("point")), sink


def run(eng, helper, seconds, t):
    for _ in range(round(seconds * FPS)):
        eng.process([make_hand("relaxed", x=0.3, handedness="Right"),
                     make_hand(helper, x=0.75, handedness="Left")], t)
        t += 1 / FPS
    return t


def test_engine_runs_binding_for_taught_pose():
    eng, sink = rig()
    t = run(eng, "relaxed", 0.3, 0.0)
    t = run(eng, "point", 1.0, t)
    assert [a for a in sink.actions if isinstance(a, KeyChord)] == [KeyChord(("ctrl", "z"))]
    eng.set_paused(True)
    seen = []
    for pose in ["relaxed"] * 9 + ["point"] * 30:
        eng.process([make_hand("relaxed", x=0.3, handedness="Right"), make_hand(pose, x=0.75, handedness="Left")], t)
        seen += eng.last_events
        t += 1 / FPS
    assert seen == []  # no pose events at all while paused
    assert len([a for a in sink.actions if isinstance(a, KeyChord)]) == 1  # nothing while paused


def test_engine_ignores_taught_poses_when_setting_off():
    eng, sink = rig(on=False)
    t = run(eng, "relaxed", 0.3, 0.0)
    run(eng, "point", 1.0, t)
    assert not [a for a in sink.actions if isinstance(a, KeyChord)]


def test_engine_set_poses_replaces_library():
    eng, sink = rig(lib=PoseLibrary({}))
    t = run(eng, "point", 1.0, 0.0)
    assert not [a for a in sink.actions if isinstance(a, KeyChord)]
    eng.set_poses(taught("point"))
    t = run(eng, "relaxed", 0.3, t)
    run(eng, "point", 1.0, t)
    assert [a for a in sink.actions if isinstance(a, KeyChord)] == [KeyChord(("ctrl", "z"))]


# ---------------------------------------------------------------- similarity
def test_similarity_warnings():
    rng = np.random.default_rng(5)
    lib = taught("two")
    s = Settings()
    fist = [noisy("fist", rng) for _ in range(40)]
    w = similarity_warnings(lib, fist, s)
    assert len(w) == 1 and "fist" in w[0].lower()
    copy = [noisy("two", rng) for _ in range(40)]
    w = similarity_warnings(PoseLibrary({"peace": lib.samples["two"]}), copy, Settings())
    assert any("peace" in x for x in w)
    distinct = [noisy("pinch_pinky", rng) for _ in range(40)]
    assert similarity_warnings(lib, distinct, s) == []


# ---------------------------------------------------------------- files
def test_poses_file_round_trip_and_hostile_content(tmp_path):
    lib = taught("point", "two", n=10)
    p = tmp_path / "poses.json"
    save_poses(lib.samples, p)
    back = load_poses(p)
    assert set(back) == {"point", "two"}
    for name in back:
        np.testing.assert_allclose(np.array(back[name]), np.array(lib.samples[name]), atol=1e-4)
    good = [[0.0, 0.0, 0.0]] * 21
    p.write_text(json.dumps({"poses": {
        "ok": [lib.samples["point"][0].tolist()],
        "bad name!": [good],
        "short": [[[0, 0, 0]] * 20],
        "nan": [[[float("nan"), 0, 0]] * 21],
        "text": "nope",
        "many": [lib.samples["point"][0].tolist()] * 500,
    }}), encoding="utf-8")
    got = load_poses(p)
    assert set(got) == {"ok", "many"} and len(got["many"]) == 200
    p.write_text("[broken", encoding="utf-8")
    assert load_poses(p) == {} and (tmp_path / "poses.json.corrupt").exists()
    assert load_poses(tmp_path / "missing.json") == {}
