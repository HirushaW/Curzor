"""Getting-started tutorial and cheat sheet — docs/phase-e/tutorial-and-cheat-sheet.md."""

from dataclasses import replace

from curzor.bindings import default_bindings
from curzor.cheatsheet import cheat_sheet
from curzor.config import Settings
from curzor.engine import EngineStatus
from curzor.tutorial import Tutorial, steps_for

BASE = EngineStatus("cursor", "Cursor", "Move", True, "other", 0.0, "Right")


def st(**kw):
    return replace(BASE, **kw)


def feed(tut, status, seconds, t0):
    t = t0
    for _ in range(round(seconds * 30)):
        tut.feed(status, t)
        t += 1 / 30
    return t


def test_default_steps_and_steps_follow_the_settings():
    keys = [s.key for s in steps_for(Settings())]
    assert keys == ["see", "move", "click", "right_click", "scroll", "clutch", "pause"]
    s = (Settings().with_value("gestures", "right_click_enabled", False).with_value("scroll", "enabled", False)
         .with_value("gestures", "clutch_enabled", False))
    assert [x.key for x in steps_for(s)] == ["see", "move", "click", "pause"]
    assert "dwell" in [x.key for x in steps_for(Settings().with_value("gestures", "dwell_click", True))]


def test_walking_through_every_step():
    tut = Tutorial(steps_for(Settings()))
    t = feed(tut, st(hand_present=False, gesture="No hand"), 1.0, 0.0)
    assert tut.current.key == "see"
    t = feed(tut, st(), 1.2, t)
    assert tut.current.key == "move"
    t = feed(tut, st(gesture="Clutch"), 2.0, t)   # not moving: doesn't count
    assert tut.current.key == "move"
    t = feed(tut, st(), 1.6, t)
    assert tut.current.key == "click"
    t = feed(tut, st(gesture="Click"), 0.1, t)
    assert tut.current.key == "click"            # the pinch is still held: no click yet
    t = feed(tut, st(clicks=1), 0.1, t)
    assert tut.current.key == "right_click"
    t = feed(tut, st(clicks=1, right_clicks=1), 0.1, t)
    assert tut.current.key == "scroll"
    t = feed(tut, st(gesture="Scroll", clicks=1, right_clicks=1), 0.6, t)
    assert tut.current.key == "clutch"
    t = feed(tut, st(gesture="Clutch", clicks=1, right_clicks=1), 0.3, t)
    assert tut.current.key == "pause"
    t = feed(tut, st(mode="paused", mode_title="Paused", gesture="Paused"), 0.5, t)
    assert tut.current.key == "pause"            # paused: now resume
    t = feed(tut, st(clicks=1, right_clicks=1), 0.1, t)
    assert tut.done and tut.index == len(tut.steps)


def test_a_click_seen_before_its_step_does_not_count_and_skip_works():
    tut = Tutorial(steps_for(Settings()))
    t = feed(tut, st(), 1.2, 0.0)
    t = feed(tut, st(clicks=1), 0.1, t)  # a click during "move"
    t = feed(tut, st(clicks=1), 1.6, t)
    assert tut.current.key == "click"
    t = feed(tut, st(clicks=0), 0.1, t)  # counters restart (settings rebuilt): not a click either
    assert tut.current.key == "click"
    t = feed(tut, st(clicks=1), 0.1, t)
    assert tut.current.key == "right_click"
    tut = Tutorial(steps_for(Settings()))
    t = feed(tut, st(), 2.8, 0.0)
    tut.skip()
    assert tut.current.key == "right_click"


def test_hand_lost_resets_the_see_timer():
    tut = Tutorial(steps_for(Settings()))
    t = feed(tut, st(), 0.6, 0.0)
    t = feed(tut, st(hand_present=False), 0.1, t)
    t = feed(tut, st(), 0.6, t)
    assert tut.current.key == "see"


def test_dwell_step_needs_a_click_while_dwelling():
    s = Settings().with_value("gestures", "dwell_click", True)
    tut = Tutorial([x for x in steps_for(s) if x.key == "dwell"])
    t = feed(tut, st(dwell_progress=0.5), 0.3, 0.0)
    assert not tut.done
    t = feed(tut, st(dwell_progress=0.95), 0.1, t)
    t = feed(tut, st(clicks=1, dwell_progress=0.0), 0.05, t)
    assert tut.done
    tut = Tutorial([x for x in steps_for(s) if x.key == "dwell"])
    t = feed(tut, st(dwell_progress=0.3), 0.3, 0.0)
    t = feed(tut, st(clicks=1), 0.05, t)  # a pinch click, not a dwell
    assert not tut.done


# --------------------------------------------------------------- cheat sheet
def test_cheat_sheet_lists_what_is_on_and_the_bindings():
    sheet = dict(cheat_sheet(Settings(), default_bindings(), "Default"))
    cursor = dict(sheet["Cursor mode"])
    assert cursor["Tap index fingertip on thumb"] == "Click (hold to drag)"
    assert cursor["Point and move your hand"] == "Move the cursor (it follows your index fingertip)"
    assert "Tray menu > Keyboard" in cursor and "Tray menu > Add your own gesture" in cursor
    assert "Fist" in cursor and "Index + middle up, move" in cursor
    assert "Mode menu (helper hand)" not in sheet       # off by default
    assert "Keyboard mode" in sheet and "Draw mode" in sheet
    yours = dict(sheet["Your gestures (Default profile)"])
    assert yours["Helper hand: index pinch (quick)"] == "Play / pause"
    assert yours["Helper hand: swipe left"] == "Keyboard shortcut: alt+left"


def test_cheat_sheet_follows_settings():
    s = (Settings().with_value("gestures", "drag_enabled", False).with_value("gestures", "dwell_click", True)
         .with_value("tracking", "two_hands", True).with_value("gestures", "mode_menu", True))
    sheet = dict(cheat_sheet(s, default_bindings(), "Default"))
    cursor = dict(sheet["Cursor mode"])
    assert cursor["Tap index fingertip on thumb"] == "Click"
    assert "Hold the cursor still" in cursor
    assert "Mode menu (helper hand)" in sheet


def test_engine_reports_click_counters():
    from tests.test_engine import Rig

    r = Rig()
    r.frames("relaxed", 0.4)
    r.frames("pinch_index", 0.15)
    r.frames("relaxed", 0.3)
    assert r.status.clicks == 1 and r.status.right_clicks == 0
