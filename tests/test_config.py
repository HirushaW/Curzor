import json
from dataclasses import fields

import pytest

from curzor.config import GROUPS, Settings, load_settings, save_settings


def test_defaults_are_within_declared_ranges():
    s = Settings()
    for name, cls in GROUPS.items():
        group = getattr(s, name)
        for f in fields(cls):
            v, m = getattr(group, f.name), f.metadata
            assert m["label"], f"{name}.{f.name} needs a label"
            if m["min"] is not None:
                assert m["min"] <= v <= m["max"], f"{name}.{f.name}"
            if m["choices"]:
                assert str(v) in m["choices"], f"{name}.{f.name}"
    assert s.gestures.pinch_open > s.gestures.pinch_close
    assert s.gestures.extend_ratio > s.gestures.fold_ratio


def test_roundtrip(tmp_path):
    p = tmp_path / "settings.json"
    s = Settings().with_value("cursor", "gain", 2.5).with_value("camera", "mirror", False)
    save_settings(s, p)
    assert load_settings(p) == s
    assert json.loads(p.read_text())["schema_version"] == 1


def test_missing_file_gives_defaults(tmp_path):
    assert load_settings(tmp_path / "nope.json") == Settings()


def test_corrupt_file_gives_defaults_and_backup(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text("{not json")
    assert load_settings(p) == Settings()
    assert (tmp_path / "settings.json.corrupt").exists()


def test_values_are_clamped_and_invalid_ignored():
    s = Settings.from_dict({
        "cursor": {"gain": 999, "region_width": -1, "mapping": "warp", "dead_zone_px": "3"},
        "camera": {"index": 2.6, "mirror": "false", "width": 123},
        "gestures": {"confirm_frames": True, "hold_to_drag_ms": float("nan")},
        "unknown_group": {"x": 1},
        "pause": "garbage",
    })
    assert s.cursor.gain == 6.0
    assert s.cursor.region_width == 0.15
    assert s.cursor.mapping == "absolute"  # invalid choice -> default
    assert s.cursor.dead_zone_px == 3.0
    assert s.camera.index == 3 and s.camera.mirror is False
    assert s.camera.width == 640  # not an allowed choice -> default
    assert s.gestures.confirm_frames == Settings().gestures.confirm_frames
    assert s.gestures.hold_to_drag_ms == 300
    assert s.pause == Settings().pause


def test_non_dict_json_gives_defaults():
    assert Settings.from_dict([1, 2]) == Settings()


def test_invariants_repaired():
    s = Settings.from_dict({"gestures": {"pinch_close": 0.5, "pinch_open": 0.3}})
    assert s.gestures.pinch_open > s.gestures.pinch_close
    s = Settings.from_dict({"gestures": {"pinch_close": 0.6, "pinch_open": 0.1}})
    assert s.gestures.pinch_open > s.gestures.pinch_close
    s = Settings.from_dict({"gestures": {"fold_ratio": 1.3, "extend_ratio": 1.0}})
    assert s.gestures.extend_ratio > s.gestures.fold_ratio


def test_with_value_rejects_bad_type():
    with pytest.raises((TypeError, ValueError)):
        Settings().with_value("cursor", "mapping", "warp")


def test_two_hand_defaults():
    s = Settings()
    assert s.tracking.two_hands is False
    assert s.tracking.dominant_hand == "right"


def test_old_num_hands_and_control_hand_migrate():
    s = Settings.from_dict({"tracking": {"num_hands": 2, "control_hand": "left"}})
    assert s.tracking.two_hands is True and s.tracking.dominant_hand == "left"
    s = Settings.from_dict({"tracking": {"num_hands": 1, "control_hand": "any"}})
    assert s.tracking.two_hands is False and s.tracking.dominant_hand == "right"
    s = Settings.from_dict({"tracking": {"control_hand": "right"}})
    assert s.tracking.dominant_hand == "right"


def test_new_keys_win_over_old_ones():
    s = Settings.from_dict({"tracking": {"num_hands": 2, "two_hands": False, "control_hand": "left",
                                         "dominant_hand": "right"}})
    assert s.tracking.two_hands is False and s.tracking.dominant_hand == "right"
