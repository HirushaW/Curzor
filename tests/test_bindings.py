"""Bindings: gesture events -> commands, profiles, per-app switching, confirmation."""

import json

import pytest

from curzor.actions import KeyChord, SystemCommand
from curzor.bindings import (Binding, BindingSet, Dispatcher, default_bindings, load_bindings, save_bindings,
                             trigger_of, valid_trigger)
from curzor.commands import COMMANDS, build_actions
from curzor.gestures.finger_pinch import FingerEvent
from curzor.gestures.motion import MotionEvent


# ------------------------------------------------------------------ triggers
def test_trigger_names():
    assert trigger_of(FingerEvent("helper", "ring", "tap")) == "helper.pinch.ring.tap"
    assert trigger_of(FingerEvent("dominant", "pinky", "hold")) == "dominant.pinch.pinky.hold"
    assert trigger_of(FingerEvent("helper", "ring", "down")) is None  # only tap/hold bind
    assert trigger_of(FingerEvent("helper", "ring", "cancel")) is None
    assert trigger_of(MotionEvent("helper", "swipe_left")) == "helper.swipe_left"
    assert trigger_of(MotionEvent("helper", "knob", 1)) == "helper.knob.cw"
    assert trigger_of(MotionEvent("helper", "knob", -1)) == "helper.knob.ccw"


def test_reserved_and_unknown_triggers_are_invalid():
    assert valid_trigger("helper.pinch.index.tap")
    assert valid_trigger("dominant.pinch.ring.hold")
    assert not valid_trigger("dominant.pinch.index.tap")   # the cursor's click
    assert not valid_trigger("dominant.pinch.middle.hold")  # the cursor's right click
    assert not valid_trigger("helper.pinch.thumb.tap")
    assert not valid_trigger("helper.swipe_sideways")
    assert not valid_trigger("")


# ------------------------------------------------------------------ commands
def test_every_command_has_a_label_and_builds():
    for cid, spec in COMMANDS.items():
        assert spec.label
        arg = {"keys": "ctrl+c", "launch": "https://example.org"}.get(cid, "")
        assert build_actions(cid, arg), cid


def test_command_actions():
    assert build_actions("volume.up", "") == [KeyChord(("volume_up",))]
    assert build_actions("window.snap_left", "") == [KeyChord(("win", "left"))]
    assert build_actions("window.close", "") == [KeyChord(("alt", "f4"))]
    assert build_actions("keys", "Ctrl+Shift+T") == [KeyChord(("ctrl", "shift", "t"))]
    assert build_actions("system.lock", "") == [SystemCommand("lock", "")]
    assert build_actions("launch", "notepad.exe") == [SystemCommand("launch", "notepad.exe")]
    assert build_actions("brightness.up", "") == [SystemCommand("brightness", "10")]


@pytest.mark.parametrize("bad", ["", "ctrl+", "ctrl+nosuchkey", "ctrl+ctrl", "+".join(["a"] * 7)])
def test_bad_key_chords_build_nothing(bad):
    assert build_actions("keys", bad) == []


@pytest.mark.parametrize("bad", ["", "-rf", "/c del", "javascript:alert(1)", "file:///c:/x", "ftp://x"])
def test_unsafe_launch_targets_are_refused(bad):
    assert build_actions("launch", bad) == []


@pytest.mark.parametrize("ok", ["notepad.exe", r"C:\Users\me\Documents\notes.txt", "https://example.org/a?b=1",
                                "http://localhost:8080"])
def test_launch_targets_allowed(ok):
    assert build_actions("launch", ok) == [SystemCommand("launch", ok)]


# ------------------------------------------------------------------ profiles + dispatch
def bset(**apps):
    return BindingSet(
        profiles={
            "Default": (Binding("helper.pinch.ring.tap", "media.next"),
                        Binding("helper.knob.cw", "volume.up"),
                        Binding("helper.pinch.pinky.hold", "window.close")),
            "Presenter": (Binding("helper.pinch.ring.tap", "keys", "right"),),
        },
        apps=apps,
    )


def test_dispatch_default_profile():
    d = Dispatcher(bset(), foreground_app=lambda: "notepad.exe")
    out = d.handle([FingerEvent("helper", "ring", "down"), FingerEvent("helper", "ring", "tap")], 0.0)
    assert out == [KeyChord(("media_next",))]
    assert d.handle([MotionEvent("helper", "knob", 1)] * 2, 0.1) == [KeyChord(("volume_up",))] * 2
    assert d.handle([MotionEvent("helper", "swipe_up")], 0.2) == []  # unbound


def test_dispatch_per_app_profile_case_insensitive():
    app = ["POWERPNT.EXE"]
    d = Dispatcher(bset(**{"powerpnt.exe": "Presenter"}), foreground_app=lambda: app[0])
    assert d.handle([FingerEvent("helper", "ring", "tap")], 0.0) == [KeyChord(("right",))]
    assert d.profile_name == "Presenter"
    app[0] = "chrome.exe"
    assert d.handle([FingerEvent("helper", "ring", "tap")], 1.0) == [KeyChord(("media_next",))]
    assert d.profile_name == "Default"


def test_foreground_lookup_is_cached_and_failure_falls_back():
    calls = []

    def fg():
        calls.append(1)
        raise OSError("access denied")

    d = Dispatcher(bset(), foreground_app=fg)
    d.handle([FingerEvent("helper", "ring", "tap")], 0.0)
    d.handle([FingerEvent("helper", "ring", "tap")], 0.2)
    assert len(calls) == 1 and d.profile_name == "Default"
    d.handle([FingerEvent("helper", "ring", "tap")], 0.8)
    assert len(calls) == 2


def test_risky_command_needs_repeat_within_2s_then_cools_down():
    d = Dispatcher(bset(), foreground_app=lambda: None)
    hold = [FingerEvent("helper", "pinky", "hold")]
    assert d.handle(hold, 0.0) == []
    assert d.prompt == "Repeat to close window"
    assert d.handle(hold, 1.5) == [KeyChord(("alt", "f4"))]
    assert d.prompt == ""
    assert d.handle(hold, 2.0) == []   # cooldown: not even a new prompt
    assert d.prompt == ""
    assert d.handle(hold, 4.0) == []   # new first gesture
    assert d.handle(hold, 6.5) == []   # too late: this is a fresh first gesture again
    assert d.handle(hold, 7.0) == [KeyChord(("alt", "f4"))]


def test_other_gesture_clears_pending_confirmation():
    d = Dispatcher(bset(), foreground_app=lambda: None)
    d.handle([FingerEvent("helper", "pinky", "hold")], 0.0)
    d.handle([FingerEvent("helper", "ring", "tap")], 0.5)
    assert d.prompt == ""
    assert d.handle([FingerEvent("helper", "pinky", "hold")], 1.0) == []  # counts as first again


def test_prompt_expires():
    d = Dispatcher(bset(), foreground_app=lambda: None)
    d.handle([FingerEvent("helper", "pinky", "hold")], 0.0)
    d.handle([], 2.5)
    assert d.prompt == ""


# ------------------------------------------------------------------ files
def test_defaults_are_valid():
    b = default_bindings()
    assert "Default" in b.profiles and "Presenter" in b.profiles
    for prof in b.profiles.values():
        for x in prof:
            assert valid_trigger(x.trigger) and x.command in COMMANDS
            assert build_actions(x.command, x.arg)
    assert b.apps.get("powerpnt.exe") == "Presenter"


def test_roundtrip(tmp_path):
    p = tmp_path / "bindings.json"
    b = bset(**{"vlc.exe": "Default"})
    save_bindings(b, p)
    assert load_bindings(p) == b


def test_missing_file_gives_defaults(tmp_path):
    assert load_bindings(tmp_path / "nope.json") == default_bindings()


def test_corrupt_file_gives_defaults_and_backup(tmp_path):
    p = tmp_path / "bindings.json"
    p.write_text("{not json", encoding="utf-8")
    assert load_bindings(p) == default_bindings()
    assert (tmp_path / "bindings.json.corrupt").exists()


def test_bad_rows_are_dropped(tmp_path):
    p = tmp_path / "bindings.json"
    p.write_text(json.dumps({
        "profiles": {
            "Default": [
                {"trigger": "helper.pinch.ring.tap", "command": "media.next"},
                {"trigger": "dominant.pinch.index.tap", "command": "media.next"},   # reserved
                {"trigger": "helper.swipe_left", "command": "rm.rf"},              # unknown command
                {"trigger": "helper.swipe_up", "command": "keys", "arg": "ctrl+nosuchkey"},  # bad arg
                {"trigger": "helper.swipe_down", "command": "launch", "arg": "-x"},  # unsafe launch
                "garbage", {"trigger": 5}, {},
            ],
            "Weird": "not a list",
        },
        "apps": {"x.exe": "NoSuchProfile", "y.exe": "Default", "": "Default", "z.exe": 3},
    }), encoding="utf-8")
    b = load_bindings(p)
    assert b.profiles["Default"] == (Binding("helper.pinch.ring.tap", "media.next"),)
    assert "Weird" not in b.profiles
    assert b.apps == {"y.exe": "Default"}


def test_duplicate_trigger_keeps_first(tmp_path):
    p = tmp_path / "bindings.json"
    p.write_text(json.dumps({"profiles": {"Default": [
        {"trigger": "helper.swipe_left", "command": "media.next"},
        {"trigger": "helper.swipe_left", "command": "media.previous"}]}}), encoding="utf-8")
    assert load_bindings(p).profiles["Default"] == (Binding("helper.swipe_left", "media.next"),)


def test_default_profile_always_exists(tmp_path):
    p = tmp_path / "bindings.json"
    p.write_text(json.dumps({"profiles": {"Mine": []}}), encoding="utf-8")
    b = load_bindings(p)
    assert "Default" in b.profiles and "Mine" in b.profiles


# ------------------------------------------------------------------ engine integration
from curzor.actions import RecordingSink  # noqa: E402
from curzor.config import Settings  # noqa: E402
from curzor.cursor.mapper import Rect  # noqa: E402
from curzor.engine import Engine  # noqa: E402
from tests.handgen import make_hand  # noqa: E402

FPS = 30


def rig(pinches=True, app="notepad.exe"):
    s = (Settings().with_value("camera", "mirror", False).with_value("tracking", "two_hands", True)
         .with_value("gestures", "finger_pinches", pinches))
    sink = RecordingSink()
    d = Dispatcher(bset(**{"powerpnt.exe": "Presenter"}), foreground_app=lambda: app)
    return Engine(s, sink, screen=lambda: Rect(0, 0, 1920, 1080), dispatcher=d), sink


def drive(eng, helper, seconds, t):
    status = None
    for _ in range(max(1, round(seconds * FPS))):
        status = eng.process([make_hand("relaxed", x=0.3, handedness="Right"),
                              make_hand(helper, x=0.75, handedness="Left")], t)
        t += 1 / FPS
    return t, status


def keys(sink):
    return [a for a in sink.actions if isinstance(a, KeyChord)]


def test_engine_runs_bound_command():
    eng, sink = rig()
    t, _ = drive(eng, "relaxed", 0.3, 0.0)
    t, _ = drive(eng, "pinch_ring", 0.15, t)
    t, status = drive(eng, "relaxed", 0.3, t)
    assert keys(sink) == [KeyChord(("media_next",))]
    assert status.profile == "Default"


def test_engine_uses_app_profile():
    eng, sink = rig(app="POWERPNT.EXE")
    t, _ = drive(eng, "relaxed", 0.3, 0.0)
    t, _ = drive(eng, "pinch_ring", 0.15, t)
    t, status = drive(eng, "relaxed", 0.3, t)
    assert keys(sink) == [KeyChord(("right",))] and status.profile == "Presenter"


def test_engine_shows_confirmation_prompt_and_runs_on_repeat():
    eng, sink = rig()
    t, _ = drive(eng, "relaxed", 0.3, 0.0)
    t, status = drive(eng, "pinch_pinky", 0.7, t)  # hold -> risky window.close, first time
    assert status.command_prompt == "Repeat to close window" and keys(sink) == []
    t, _ = drive(eng, "relaxed", 0.3, t)
    t, _ = drive(eng, "pinch_pinky", 0.7, t)
    assert keys(sink) == [KeyChord(("alt", "f4"))]


def test_nothing_runs_while_paused():
    eng, sink = rig()
    t, _ = drive(eng, "relaxed", 0.3, 0.0)
    eng.toggle_pause(t)
    t, _ = drive(eng, "pinch_ring", 0.15, t)
    drive(eng, "relaxed", 0.3, t)
    assert keys(sink) == []


def test_nothing_runs_with_gesture_features_off():
    eng, sink = rig(pinches=False)
    t, _ = drive(eng, "relaxed", 0.3, 0.0)
    t, _ = drive(eng, "pinch_ring", 0.15, t)
    drive(eng, "relaxed", 0.3, t)
    assert keys(sink) == []


def test_set_bindings_replaces_table():
    eng, sink = rig()
    eng.set_bindings(BindingSet({"Default": (Binding("helper.pinch.ring.tap", "volume.mute"),)}))
    t, _ = drive(eng, "relaxed", 0.3, 0.0)
    t, _ = drive(eng, "pinch_ring", 0.15, t)
    drive(eng, "relaxed", 0.3, t)
    assert keys(sink) == [KeyChord(("volume_mute",))]


def test_punctuation_keys_for_zoom_shortcuts():
    from curzor.commands import parse_chord

    assert parse_chord("ctrl+plus") == ("ctrl", "plus")
    assert parse_chord("Ctrl+Minus") == ("ctrl", "minus")
    assert parse_chord("ctrl+comma") == ("ctrl", "comma") and parse_chord("ctrl+period") == ("ctrl", "period")
