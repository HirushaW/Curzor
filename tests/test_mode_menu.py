"""Mode menu (helper hand) and Presenter mode — docs/phase-b/mode-menu-and-presenter.md."""

import pytest

from curzor.actions import ButtonDown, Click, KeyChord, RecordingSink, Scroll
from curzor.bindings import Dispatcher, default_bindings
from curzor.config import Settings
from curzor.cursor.mapper import Rect
from curzor.engine import Engine
from curzor.gestures.mode_menu import MENU_TIMEOUT_S
from tests.handgen import make_hand

FPS = 30
DT = 1 / FPS


def rig(menu=True, two_hands=True, pinches=True, motion=False, app="notepad.exe"):
    s = (Settings().with_value("camera", "mirror", False).with_value("tracking", "two_hands", two_hands)
         .with_value("gestures", "finger_pinches", pinches).with_value("gestures", "mode_menu", menu)
         .with_value("gestures", "motion_gestures", motion))
    sink = RecordingSink()
    d = Dispatcher(default_bindings(), foreground_app=lambda: app)
    return Engine(s, sink, screen=lambda: Rect(0, 0, 1920, 1080), dispatcher=d), sink


class Driver:
    """Feeds both hands frame by frame; the helper's position can glide between calls."""

    def __init__(self, eng):
        self.eng, self.t = eng, 0.0
        self.hx, self.hy = 0.75, 0.6
        self.status = None

    def run(self, seconds, helper="relaxed", dominant="relaxed", to=None, roll=0.0, roll_to=None, helper_seen=True):
        n = max(1, round(seconds * FPS))
        x0, y0 = self.hx, self.hy
        x1, y1 = to if to is not None else (x0, y0)
        for i in range(1, n + 1):
            k = i / n
            self.hx, self.hy = x0 + (x1 - x0) * k, y0 + (y1 - y0) * k
            r = roll + ((roll_to - roll) * k if roll_to is not None else 0.0)
            hands = [make_hand(dominant, x=0.3, handedness="Right")]
            if helper_seen:
                hands.append(make_hand(helper, x=self.hx, y=self.hy, handedness="Left", roll=r))
            self.status = self.eng.process(hands, self.t)
            self.t += DT
        return self.status

    def open_menu(self):
        self.run(0.3)
        st = self.run(0.9, helper="open")
        assert st.menu_open
        return st

    def choose(self, dx, dy):
        self.open_menu()
        st = self.run(0.4, helper="open", to=(self.hx + dx, self.hy + dy))
        highlight = st.menu_highlight
        self.run(0.25, helper="fist")
        st = self.run(0.3)
        return highlight, st


def mouse(sink):
    return [a for a in sink.actions if isinstance(a, (Click, ButtonDown, Scroll))]


def keys(sink):
    return [a.keys for a in sink.actions if isinstance(a, KeyChord)]


# ---------------------------------------------------------------- opening
@pytest.mark.parametrize("menu,two", [(False, True), (True, False)])
def test_no_menu_when_setting_off_or_one_hand_mode(menu, two):
    eng, _ = rig(menu=menu, two_hands=two)
    d = Driver(eng)
    st = d.run(2.0, helper="open")
    assert not st.menu_open and st.mode == "cursor"


def test_still_open_helper_opens_menu_after_hold_time_only():
    eng, _ = rig()
    d = Driver(eng)
    d.run(0.3)
    st = d.run(0.4, helper="open")
    assert not st.menu_open and 0 < st.menu_progress < 1
    st = d.run(0.4, helper="open")
    assert st.menu_open and st.menu_highlight == ""


def test_moving_open_helper_does_not_open_menu():
    eng, _ = rig()
    d = Driver(eng)
    d.run(0.3)
    st = d.run(1.5, helper="open", to=(0.45, 0.6))  # gliding across the image
    assert not st.menu_open


def test_menu_never_opens_while_paused():
    eng, _ = rig()
    eng.set_paused(True)
    d = Driver(eng)
    st = d.run(2.0, helper="open")
    assert not st.menu_open and st.mode == "paused"


# ---------------------------------------------------------------- choosing
def test_right_then_fist_switches_to_presenter_and_up_back_to_cursor():
    eng, sink = rig()
    d = Driver(eng)
    highlight, st = d.choose(+0.25, 0)
    assert highlight == "presenter" and st.mode == "presenter" and st.mode_title == "Presenter"
    assert not st.menu_open
    highlight, st = d.choose(0, -0.25)
    assert highlight == "cursor" and st.mode == "cursor"
    assert mouse(sink) == []  # opening and choosing never clicked


def test_down_pauses_and_pause_resumes_to_previous_mode():
    eng, _ = rig()
    d = Driver(eng)
    d.choose(+0.25, 0)
    highlight, st = d.choose(0, +0.25)
    assert highlight == "pause" and st.mode == "paused"
    eng.toggle_pause()
    st = d.run(0.1)
    assert st.mode == "presenter"


@pytest.mark.parametrize("dx,dy", [(-0.25, 0), (0, 0), (0.05, 0.03)])
def test_cancel_or_centre_fist_changes_nothing(dx, dy):
    eng, _ = rig()
    d = Driver(eng)
    highlight, st = d.choose(dx, dy)
    assert highlight in ("cancel", "") and st.mode == "cursor" and not st.menu_open


def test_menu_closes_on_timeout_and_on_helper_loss():
    eng, _ = rig()
    d = Driver(eng)
    d.open_menu()
    st = d.run(MENU_TIMEOUT_S + 0.2, helper="relaxed")
    assert not st.menu_open and st.mode == "cursor"
    d.open_menu()
    st = d.run(0.1, helper_seen=False)
    assert not st.menu_open
    d.run(0.3)
    d.run(0.25, helper="fist")
    assert d.run(0.2).mode == "cursor"  # a later fist does nothing


def test_pause_closes_menu():
    eng, _ = rig()
    d = Driver(eng)
    d.open_menu()
    eng.toggle_pause()
    st = d.run(0.1, helper="open")
    assert not st.menu_open


def test_tray_can_set_mode_directly():
    eng, _ = rig()
    changes = []
    eng._on_mode_change = changes.append
    eng.set_mode("presenter")
    assert eng.paused is False and eng.modes.current_name == "presenter"
    eng.set_paused(True)
    eng.set_mode("cursor")  # choosing a mode from the tray also resumes
    assert eng.modes.current_name == "cursor"
    assert changes == ["presenter", "paused", "cursor"]
    with pytest.raises(KeyError):
        eng.set_mode("nope")


# ---------------------------------------------------------------- isolation
def test_bindings_and_helper_events_are_dropped_while_menu_open():
    eng, sink = rig()
    d = Driver(eng)
    d.open_menu()
    d.run(0.15, helper="pinch_ring")  # Default profile: ring tap = media.previous
    st = d.run(0.3, helper="pinch_ring")
    assert st.menu_open and keys(sink) == []


def test_choosing_fist_never_turns_into_knob_steps():
    eng, sink = rig(motion=True)
    d = Driver(eng)
    d.open_menu()
    st = d.run(0.4, helper="open", to=(d.hx, d.hy - 0.25))  # up: Cursor (Default profile: knob = volume)
    assert st.menu_highlight == "cursor"
    d.run(0.25, helper="fist")
    st = d.run(1.0, helper="fist", roll=0.0, roll_to=60.0)  # keep the fist and turn it
    assert st.mode == "cursor"
    assert keys(sink) == []
    d.run(0.3)  # open the hand: the knob works again
    d.run(0.2, helper="fist")
    d.run(1.0, helper="fist", roll=0.0, roll_to=50.0)
    assert ("volume_up",) in keys(sink) or ("volume_down",) in keys(sink)


# ---------------------------------------------------------------- presenter
def test_presenter_pinches_are_slide_keys_and_never_mouse_buttons():
    eng, sink = rig(pinches=False)
    eng.set_mode("presenter")
    d = Driver(eng)
    d.run(0.3)
    d.run(0.15, dominant="pinch_index")
    d.run(0.3)
    d.run(0.15, dominant="pinch_middle")
    d.run(0.3)
    assert keys(sink) == [("right",), ("left",)]
    d.run(1.5, dominant="pinch_index")  # a long hold: never a drag
    d.run(0.3)
    d.run(1.0, dominant="two")  # the scroll pose: never scrolls
    assert mouse(sink) == []
    assert keys(sink)[-1] == ("right",) and len(keys(sink)) == 3


def test_presenter_bindings_use_presenter_profile_in_any_app():
    eng, sink = rig()
    d = Driver(eng)
    d.run(0.3)
    d.run(0.15, helper="pinch_ring")
    d.run(0.3)
    assert keys(sink) == [("media_previous",)]  # Default profile in notepad
    eng.set_mode("presenter")
    d.run(0.3)
    d.run(0.15, helper="pinch_ring")
    st = d.run(0.3)
    assert keys(sink)[-1] == ("b",) and st.profile == "Presenter"


def test_presenter_falls_back_to_default_without_presenter_profile():
    from curzor.bindings import BindingSet

    eng, sink = rig()
    eng.set_bindings(BindingSet({"Default": default_bindings().profiles["Default"]}))
    eng.set_mode("presenter")
    d = Driver(eng)
    d.run(0.3)
    d.run(0.15, helper="pinch_ring")
    st = d.run(0.3)
    assert keys(sink) == [("media_previous",)] and st.profile == "Default"


def test_settings_change_keeps_presenter_mode():
    eng, _ = rig()
    eng.set_mode("presenter")
    eng.update_settings(eng.settings.with_value("cursor", "gain", 2.0))
    assert eng.modes.current_name == "presenter"


def test_choosing_fist_gives_no_knob_steps_after_a_real_mode_change():
    eng, sink = rig(motion=True)
    eng.set_mode("presenter")
    d = Driver(eng)
    d.open_menu()
    d.run(0.4, helper="open", to=(d.hx, d.hy - 0.25))  # up: Cursor
    d.run(0.25, helper="fist")
    st = d.run(1.0, helper="fist", roll=0.0, roll_to=60.0)
    assert st.mode == "cursor" and keys(sink) == []


def test_choosing_the_current_mode_changes_nothing():
    eng, _ = rig()
    changes = []
    eng._on_mode_change = changes.append
    highlight, st = Driver(eng).choose(0, -0.25)
    assert highlight == "cursor" and st.mode == "cursor" and changes == []


@pytest.mark.parametrize("seed", range(20))
def test_fuzz_menu_and_presenter_never_leave_a_button_down(seed):
    """Random poses on both hands (open and fist included, so the menu opens and chooses), random
    tray mode changes and pauses: presses stay balanced and Presenter mode never presses a button."""
    import random

    from curzor.actions import ButtonUp

    rng = random.Random(900 + seed)
    eng, sink = rig(motion=True)
    poses = ["relaxed", "open", "fist", "two", "pinch_index", "pinch_middle", "pinch_ring"]
    held, t, seen = False, 0.0, 0
    for _ in range(200):
        if rng.random() < 0.05:
            eng.set_mode(rng.choice(["cursor", "presenter"]))
        if rng.random() < 0.03:
            eng.toggle_pause()
        dom, hel = rng.choice(poses), rng.choice(poses + [None])
        hx, hy = rng.uniform(0.6, 0.85), rng.uniform(0.4, 0.8)
        for _ in range(rng.randint(1, 15)):
            mode = eng.modes.current_name
            hands = [make_hand(dom, x=0.3, handedness="Right")]
            if hel is not None:
                hands.append(make_hand(hel, x=hx, y=hy, handedness="Left"))
            eng.process(hands, t)
            t += DT
            for a in sink.actions[seen:]:
                if isinstance(a, ButtonDown):
                    assert not held and mode != "presenter"
                    held = True
                elif isinstance(a, ButtonUp):
                    assert held
                    held = False
                elif isinstance(a, Click):
                    assert not held and mode != "presenter"
            seen = len(sink.actions)
    eng.shutdown()
    assert not eng.sink.held
