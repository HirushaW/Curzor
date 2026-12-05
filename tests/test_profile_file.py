"""Gesture profile files — docs/phase-c/profile-files.md."""

import json

import numpy as np
import pytest

from curzor.bindings import Binding, BindingSet, default_bindings
from curzor.gestures.taught import sample_of
from curzor.hand import HandFeatures
from curzor.profile_file import MAX_BYTES, GestureSet, ProfileError, merge, read_profile, write_profile
from tests.handgen import make_hand

ELL = [(0.0, i / 10) for i in range(11)] + [(i / 10, 1.0) for i in range(1, 8)]


def pose(p):
    return sample_of(HandFeatures.from_observation(make_hand(p), mirror=False))


def sample_set():
    b = BindingSet({"Default": (Binding("helper.pose.rock", "keys", "ctrl+z"), Binding("draw.ell", "media.next")),
                    "Games": (Binding("helper.swipe_up", "keys", "space"),)}, {"game.exe": "Games"})
    return GestureSet(b, {"rock": [pose("pinch_pinky")] * 3}, {"ell": [ELL] * 2})


def test_round_trip(tmp_path):
    p = tmp_path / "mine.curzor.json"
    write_profile(sample_set(), p)
    got = read_profile(p)
    assert got.bindings == sample_set().bindings
    assert set(got.poses) == {"rock"} and len(got.poses["rock"]) == 3
    np.testing.assert_allclose(got.poses["rock"][0], sample_set().poses["rock"][0], atol=1e-4)
    assert set(got.shapes) == {"ell"} and len(got.shapes["ell"]) == 2


def test_merge_and_replace():
    local = GestureSet(default_bindings(), {"rock": [pose("two")], "peace": [pose("two")]}, {"zed": [ELL]})
    imported = sample_set()
    m = merge(local, imported, replace=False)
    assert m.bindings.profiles["Default"] == imported.bindings.profiles["Default"]  # imported wins
    assert "Presenter" in m.bindings.profiles and "Games" in m.bindings.profiles   # local kept
    assert m.bindings.apps == {"powerpnt.exe": "Presenter", "game.exe": "Games"}
    assert set(m.poses) == {"rock", "peace"} and m.poses["rock"] is imported.poses["rock"]
    assert set(m.shapes) == {"zed", "ell"}
    r = merge(local, imported, replace=True)
    assert set(r.bindings.profiles) == {"Default", "Games"} and set(r.poses) == {"rock"} and set(r.shapes) == {"ell"}


def test_replace_keeps_a_default_profile():
    imported = GestureSet(BindingSet({"Games": ()}), {}, {})
    r = merge(sample_set(), imported, replace=True)
    assert r.bindings.profiles["Default"] == default_bindings().profiles["Default"]


@pytest.mark.parametrize("content", [
    "not json",
    json.dumps([1, 2]),
    json.dumps({"format": "something-else"}),
    json.dumps({"bindings": {}}),  # no format marker
])
def test_wrong_files_are_refused(tmp_path, content):
    p = tmp_path / "x.curzor.json"
    p.write_text(content, encoding="utf-8")
    with pytest.raises(ProfileError):
        read_profile(p)


def test_too_big_or_missing_file_is_refused(tmp_path):
    p = tmp_path / "big.curzor.json"
    p.write_bytes(b" " * (MAX_BYTES + 1))
    with pytest.raises(ProfileError):
        read_profile(p)
    with pytest.raises(ProfileError):
        read_profile(tmp_path / "missing.curzor.json")


def test_hostile_content_is_cleaned(tmp_path):
    p = tmp_path / "evil.curzor.json"
    p.write_text(json.dumps({
        "format": "curzor-profile", "version": 1,
        "bindings": {"profiles": {"Default": [
            {"trigger": "helper.swipe_up", "command": "launch", "arg": "-c del"},
            {"trigger": "dominant.pinch.index.tap", "command": "media.next"},
            {"trigger": "helper.swipe_down", "command": "launch", "arg": "https://example.org"},
        ]}},
        "poses": {"ok": [pose("two").tolist()], "x y": [pose("two").tolist()], "nan": [[[float("nan")] * 3] * 21]},
        "shapes": {"ell": [ELL], "circle": [ELL], "bad": [[["a", 1]]]},
    }), encoding="utf-8")
    got = read_profile(p)
    rows = got.bindings.profiles["Default"]
    assert rows == (Binding("helper.swipe_down", "launch", "https://example.org"),)
    assert set(got.poses) == {"ok"} and set(got.shapes) == {"ell"}


def test_file_without_default_never_overwrites_local_default(tmp_path):
    p = tmp_path / "games.curzor.json"
    p.write_text(json.dumps({"format": "curzor-profile", "bindings": {"profiles": {
        "Games": [{"trigger": "helper.swipe_up", "command": "keys", "arg": "space"}]}}}), encoding="utf-8")
    got = read_profile(p)
    assert set(got.bindings.profiles) == {"Games"}
    mine = BindingSet({"Default": (Binding("helper.swipe_left", "media.next"),)})
    m = merge(GestureSet(mine), got, replace=False)
    assert m.bindings.profiles["Default"] == mine.profiles["Default"] and "Games" in m.bindings.profiles
