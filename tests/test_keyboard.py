"""Keyboard mode — docs/phase-d/keyboard-mode.md."""

import pytest

from curzor.actions import ButtonDown, ButtonUp, Click, KeyChord, MoveTo, RecordingSink, Scroll, TypeText, valid_text
from curzor.bindings import Dispatcher, default_bindings
from curzor.commands import build_actions
from curzor.config import Settings
from curzor.cursor.mapper import Rect
from curzor.engine import Engine
from curzor.keyboard_layout import HEIGHT, HYSTERESIS, WIDTH, KeyboardState, hit, keys_for
from curzor.suggestions import Suggester
from tests.handgen import make_hand

FPS = 30
DT = 1 / FPS


# ------------------------------------------------------------------ TypeText
def test_valid_text_rules():
    assert valid_text("a") and valid_text("Hello, world!") and valid_text("é😀")
    assert not valid_text("") and not valid_text("x" * 65) and valid_text("x" * 64)
    assert not valid_text("a\nb") and not valid_text("\t") and not valid_text("\x1b")


# ------------------------------------------------------------------- layout
@pytest.mark.parametrize("layer", ["letters", "symbols"])
def test_keys_fit_and_do_not_overlap(layer):
    keys = keys_for(layer)
    for k in keys:
        assert 0 <= k.x and k.x + k.w <= WIDTH + 1e-9 and 0 <= k.y and k.y + k.h <= HEIGHT + 1e-9, k
    for a in keys:
        for b in keys:
            if a is not b and a.y == b.y:
                assert a.x + a.w <= b.x + 1e-9 or b.x + b.w <= a.x + 1e-9, (a, b)


@pytest.mark.parametrize("layer", ["letters", "symbols"])
def test_every_key_centre_hits_that_key(layer):
    keys = keys_for(layer)
    for k in keys:
        assert hit(keys, k.x + k.w / 2, k.y + k.h / 2, None) == k


def test_letters_and_symbols_are_all_there():
    letters = {k.value for k in keys_for("letters") if k.kind == "char"}
    assert set("abcdefghijklmnopqrstuvwxyz,.") <= letters
    symbols = {k.value for k in keys_for("symbols") if k.kind == "char"}
    assert set("1234567890@#&-+()/'?!\":;_*,.") <= symbols
    for layer in ("letters", "symbols"):
        kinds = {k.kind for k in keys_for(layer)}
        assert {"shift", "backspace", "space", "enter", "layer", "left", "right", "close", "suggest"} <= kinds


def test_hysteresis_keeps_the_key_until_clearly_past_the_border():
    keys = keys_for("letters")
    q = next(k for k in keys if k.value == "q")
    w = next(k for k in keys if k.value == "w")
    y = q.y + q.h / 2
    border = q.x + q.w
    assert hit(keys, border + HYSTERESIS * 0.5, y, q) == q       # just past: still q
    assert hit(keys, border + HYSTERESIS * 1.5, y, q) == w       # clearly past: w
    assert hit(keys, border + HYSTERESIS * 0.5, y, None) == w    # no current key: plain hit
    assert hit(keys, -1, y, None) is None and hit(keys, WIDTH + 1, y, q) is None


def test_empty_suggestion_keys_are_never_hit():
    keys = keys_for("letters")
    s0 = next(k for k in keys if k.kind == "suggest" and k.value == "0")
    assert hit(keys, s0.x + s0.w / 2, s0.y + 0.5, None, suggestions=0) is None
    assert hit(keys, s0.x + s0.w / 2, s0.y + 0.5, None, suggestions=1) == s0


# -------------------------------------------------------------------- state
def key(layer, value=None, kind="char"):
    return next(k for k in keys_for(layer) if k.kind == kind and (value is None or k.value == value))


def typed(actions):
    return "".join(a.text for a in actions if isinstance(a, TypeText))


def test_shift_once_then_caps():
    kb = KeyboardState(Suggester(("hello",)))
    out = []
    out += kb.press(key("letters", kind="shift"), 0.0)
    out += kb.press(key("letters", "a"), 1.0)
    out += kb.press(key("letters", "a"), 2.0)
    assert typed(out) == "Aa"
    out = kb.press(key("letters", kind="shift"), 3.0) + kb.press(key("letters", kind="shift"), 3.3)
    assert kb.shift == "caps"
    out += kb.press(key("letters", "b"), 4.0) + kb.press(key("letters", "c"), 5.0)
    assert typed(out) == "BC"
    kb.press(key("letters", kind="shift"), 6.0)
    assert kb.shift == "off"
    assert typed(kb.press(key("letters", "d"), 7.0)) == "d"


def test_slow_second_shift_tap_turns_shift_off_not_caps():
    kb = KeyboardState(Suggester(()))
    kb.press(key("letters", kind="shift"), 0.0)
    kb.press(key("letters", kind="shift"), 0.8)
    assert kb.shift == "off"


def test_shift_does_not_change_symbols_and_layer_switches():
    kb = KeyboardState(Suggester(()))
    kb.press(key("letters", kind="layer"), 0.0)
    assert kb.layer == "symbols"
    kb.press(key("symbols", kind="shift"), 1.0)
    assert typed(kb.press(key("symbols", "1"), 2.0)) == "1"
    kb.press(key("symbols", kind="layer"), 3.0)
    assert kb.layer == "letters"


def test_special_keys_send_the_right_actions():
    kb = KeyboardState(Suggester(()))
    assert kb.press(key("letters", kind="space"), 0) == [TypeText(" ")]
    assert kb.press(key("letters", kind="backspace"), 0) == [KeyChord(("backspace",))]
    assert kb.press(key("letters", kind="enter"), 0) == [KeyChord(("enter",))]
    assert kb.press(key("letters", kind="left"), 0) == [KeyChord(("left",))]
    assert kb.press(key("letters", kind="right"), 0) == [KeyChord(("right",))]
    assert kb.press(key("letters", kind="close"), 0) == [] and kb.close_requested


# -------------------------------------------------------------- suggestions
WORDS = ("the", "there", "their", "then", "they", "these", "this", "hello", "help")


def test_prefix_frequency_order_and_current_word_excluded():
    s = Suggester(WORDS)
    assert s.suggest("th") == ["the", "there", "their"]
    assert s.suggest("the") == ["there", "their", "then"]
    assert s.suggest("") == [] and s.suggest("xyz") == []
    assert s.suggest("TH") == ["the", "there", "their"]


def test_session_words_rank_first_most_recent_first_and_are_not_saved():
    s = Suggester(WORDS)
    s.learn("thermos")
    s.learn("theory")
    s.learn("a")  # too short: not learned
    assert s.suggest("the") == ["theory", "thermos", "there"]
    assert Suggester(WORDS).suggest("the") == ["there", "their", "then"]


def test_typing_builds_the_word_and_suggestion_completes_it_with_case_kept():
    kb = KeyboardState(Suggester(WORDS))
    kb.press(key("letters", kind="shift"), 0)
    for i, c in enumerate("he"):
        kb.press(key("letters", c), 1 + i)
    assert kb.word == "He" and kb.suggestions[0] == "hello"
    out = kb.press(key("letters", "0", kind="suggest"), 5)
    assert typed(out) == "llo " and kb.word == "" and kb.suggestions == []


def test_all_caps_word_completes_in_caps_and_backspace_edits_the_word():
    kb = KeyboardState(Suggester(WORDS))
    kb.press(key("letters", kind="shift"), 0)
    kb.press(key("letters", kind="shift"), 0.2)
    for i, c in enumerate("thx"):
        kb.press(key("letters", c), 1 + i)
    assert kb.suggestions == []
    kb.press(key("letters", kind="backspace"), 5)
    assert kb.word == "TH"
    out = kb.press(key("letters", "0", kind="suggest"), 6)
    assert typed(out) == "E "


def test_space_and_punctuation_end_the_word_and_teach_it():
    kb = KeyboardState(Suggester(WORDS))
    for i, c in enumerate("thermo"):
        kb.press(key("letters", c), i)
    kb.press(key("letters", kind="space"), 10)
    assert kb.word == ""
    for i, c in enumerate("the"):
        kb.press(key("letters", c), 20 + i)
    assert kb.suggestions[0] == "thermo"
    kb.press(key("letters", ","), 30)
    assert kb.word == ""


def test_backspace_with_empty_word_keeps_it_empty_and_arrows_reset_it():
    kb = KeyboardState(Suggester(WORDS))
    kb.press(key("letters", kind="backspace"), 0)
    assert kb.word == ""
    kb.press(key("letters", "t"), 1)
    kb.press(key("letters", kind="left"), 2)
    assert kb.word == "" and kb.suggestions == []


def test_reset_clears_shift_layer_and_word():
    kb = KeyboardState(Suggester(WORDS))
    kb.press(key("letters", kind="shift"), 0)
    kb.press(key("letters", "t"), 1)
    kb.press(key("letters", kind="layer"), 2)
    kb.reset()
    assert (kb.shift, kb.layer, kb.word, kb.close_requested) == ("off", "letters", "", False)


def test_builtin_word_list_is_large_lowercase_and_unique():
    from curzor.words import COMMON_WORDS

    assert len(COMMON_WORDS) >= 900
    assert len(set(COMMON_WORDS)) == len(COMMON_WORDS)
    assert all(w.isalpha() and w.islower() and w.isascii() for w in COMMON_WORDS)
    assert COMMON_WORDS.index("the") < COMMON_WORDS.index("there")


# ------------------------------------------------------------- keyboard mode
def rig(over=None):
    s = Settings().with_value("camera", "mirror", False)
    for (g, k), v in (over or {}).items():
        s = s.with_value(g, k, v)
    sink = RecordingSink()
    eng = Engine(s, sink, screen=lambda: Rect(0, 0, 1920, 1080),
                 dispatcher=Dispatcher(default_bindings(), foreground_app=lambda: "notepad.exe"))
    return eng, sink


class Typist:
    """Aims the hand at a key the way a person does: look at the highlight and correct."""

    def __init__(self, eng):
        self.eng, self.t, self.x, self.y = eng, 0.0, 0.5, 0.5

    def frame(self, pose="relaxed"):
        st = self.eng.process([make_hand(pose, x=self.x, y=self.y)], self.t)
        self.t += DT
        return st

    def aim(self, value, kind="char"):
        mode = self.eng.modes.current
        layer = mode.kb.layer
        target = next(k for k in keys_for(layer) if k.kind == kind and (value is None or k.value == value))
        for _ in range(120):
            self.frame()
            px, py = mode.pointer if mode.pointer is not None else (WIDTH / 2, HEIGHT / 2)
            if mode.hovered == target and abs(px - (target.x + target.w / 2)) < 0.3 \
                    and abs(py - (target.y + target.h / 2)) < 0.3:
                return target
            self.x += 0.25 * ((target.x + target.w / 2) - px) / WIDTH * 0.55
            self.y += 0.25 * ((target.y + target.h / 2) - py) / HEIGHT * 0.55
        raise AssertionError(f"could not aim at {value!r}")

    def tap(self, pose="pinch_index", frames=6):
        for _ in range(frames):
            self.frame(pose)
        for _ in range(6):
            self.frame()

    def type(self, value, kind="char"):
        self.aim(value, kind)
        self.tap()


def mouse(sink):
    return [a for a in sink.actions if isinstance(a, (MoveTo, ButtonDown, ButtonUp, Click, Scroll))]


def test_point_and_pinch_types_letters_and_never_touches_the_mouse():
    eng, sink = rig()
    eng.set_mode("keyboard")
    ty = Typist(eng)
    for c in "hi":
        ty.type(c)
    ty.type(None, "space")
    assert typed(sink.actions) == "hi "
    assert mouse(sink) == []
    assert eng.status.mode == "keyboard" and eng.status.mode_title == "Keyboard"


def test_a_long_pinch_is_one_key_but_backspace_repeats_and_is_capped():
    eng, sink = rig()
    eng.set_mode("keyboard")
    ty = Typist(eng)
    ty.aim("a")
    ty.tap(frames=60)  # 2 s
    assert typed(sink.actions) == "a"
    ty.aim(None, "backspace")
    sink.actions.clear()
    ty.tap(frames=30)  # 1 s: 1 + about 5 repeats
    n = sum(1 for a in sink.actions if a == KeyChord(("backspace",)))
    assert 4 <= n <= 8
    sink.actions.clear()
    ty.tap(frames=round(10 * FPS))
    assert sum(1 for a in sink.actions if a == KeyChord(("backspace",))) == 31  # 1 + 30 repeats


def test_middle_pinch_is_one_backspace_anywhere():
    eng, sink = rig()
    eng.set_mode("keyboard")
    ty = Typist(eng)
    ty.aim("g")
    ty.tap("pinch_middle", frames=30)
    assert [a for a in sink.actions if isinstance(a, (KeyChord, TypeText))] == [KeyChord(("backspace",))]


def test_hand_lost_mid_pinch_types_nothing_more_and_hides_the_pointer():
    eng, sink = rig()
    eng.set_mode("keyboard")
    ty = Typist(eng)
    ty.aim(None, "backspace")
    for _ in range(6):
        ty.frame("pinch_index")
    before = len(sink.actions)
    for _ in range(40):
        eng.process([], ty.t)
        ty.t += DT
    assert len(sink.actions) == before
    mode = eng.modes.current
    assert mode.pointer is None and mode.hovered is None
    assert eng.status.keyboard is not None and eng.status.keyboard.pointer is None


def test_fist_never_types():
    eng, sink = rig()
    eng.set_mode("keyboard")
    ty = Typist(eng)
    ty.aim("f")
    for _ in range(30):
        ty.frame("fist")
    for _ in range(10):
        ty.frame()
    assert typed(sink.actions) == ""


def test_close_key_returns_to_the_previous_mode():
    eng, sink = rig()
    eng.set_mode("draw")
    eng.set_mode("keyboard")
    ty = Typist(eng)
    ty.type(None, "close")
    assert eng.status.mode == "draw"
    assert eng.modes.modes["keyboard"].kb.close_requested is False


def test_mode_keyboard_command_toggles_and_pause_from_keyboard_resumes_it():
    assert build_actions("mode.keyboard") != []
    eng, sink = rig({("tracking", "two_hands"): True, ("gestures", "finger_pinches"): True})
    eng._dispatch(build_actions("mode.keyboard"), 0.0)
    assert eng.modes.current_name == "keyboard"
    eng.toggle_pause()
    eng.toggle_pause()
    assert eng.modes.current_name == "keyboard"
    eng._dispatch(build_actions("mode.keyboard"), 1.0)
    assert eng.modes.current_name == "cursor"
    eng.set_paused(True)
    eng._run_mode_command("keyboard", 2.0)
    assert eng.modes.current_name == "keyboard"
    eng._run_mode_command("keyboard", 3.0)
    assert eng.modes.current_name == "cursor"  # paused before: back to Cursor
    from curzor.actions import SystemCommand

    assert not any(isinstance(a, SystemCommand) for a in sink.actions)  # handled inside, never sent


def test_default_profile_binds_helper_pinky_hold_to_the_keyboard():
    b = default_bindings().lookup("Default", "helper.pinch.pinky.hold")
    assert b is not None and b.command == "mode.keyboard"


def test_suggestion_row_completes_a_word_by_hand():
    eng, sink = rig()
    eng.set_mode("keyboard")
    ty = Typist(eng)
    for c in "abo":
        ty.type(c)
    assert eng.status.keyboard.suggestions[0] == "about"
    ty.type("0", "suggest")
    assert typed(sink.actions) == "about "


def test_leaving_the_mode_resets_the_keyboard():
    eng, sink = rig()
    eng.set_mode("keyboard")
    ty = Typist(eng)
    ty.type(None, "shift")
    ty.type(None, "layer")
    eng.set_mode("cursor")
    kb = eng.modes.modes["keyboard"].kb
    assert (kb.shift, kb.layer) == ("off", "letters")
