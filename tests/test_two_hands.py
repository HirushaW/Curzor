"""Two-hand mode end to end: two synthetic hands in, mouse actions out (Phase B, two-hands)."""

import random

import pytest

from curzor.actions import Button, ButtonDown, ButtonUp, Click, MoveTo, RecordingSink
from curzor.config import Settings, tracked_hands
from curzor.cursor.mapper import Rect
from curzor.engine import Engine
from tests.handgen import make_hand

FPS = 30
SCREEN = Rect(0, 0, 1920, 1080)
RIGHT_X, LEFT_X = 0.35, 0.75  # where each hand sits in the (un-mirrored) test image


def two_hand_settings(**tracking):
    s = Settings().with_value("camera", "mirror", False).with_value("tracking", "two_hands", True)
    for k, v in tracking.items():
        s = s.with_value("tracking", k, v)
    return s


class Rig:
    """Feeds a right-hand pose and a left-hand pose (either may be None) per frame."""

    def __init__(self, settings=None):
        self.sink = RecordingSink()
        self.t = 0.0
        self.engine = Engine(settings or two_hand_settings(), self.sink, screen=lambda: SCREEN,
                             system_double_click_ms=500)

    def frames(self, right, left, seconds, right_kw=None, left_kw=None):
        start = len(self.sink.actions)
        for _ in range(max(1, round(seconds * FPS))):
            hands = []
            if left is not None:  # helper first: the order of the tracker's results must not matter
                hands.append(make_hand(left, **{"x": LEFT_X, "handedness": "Left", **(left_kw or {})}))
            if right is not None:
                hands.append(make_hand(right, **{"x": RIGHT_X, "handedness": "Right", **(right_kw or {})}))
            self.status = self.engine.process(hands, self.t)
            self.t += 1 / FPS
        return self.sink.actions[start:]

    def of(self, kind, actions=None):
        return [a for a in (self.sink.actions if actions is None else actions) if isinstance(a, kind)]


def test_off_by_default_and_v1_status_unchanged():
    assert Settings().tracking.two_hands is False
    sink = RecordingSink()
    e = Engine(Settings().with_value("camera", "mirror", False), sink, screen=lambda: SCREEN)
    assert e.roles is None
    st = e.process([make_hand("relaxed", handedness="Left")], 0.0)  # v1.0: any hand drives the cursor
    assert st.hand_present and not st.two_hands and not st.helper_present
    assert (st.dominant_index, st.helper_index) == (0, -1)


def test_tracked_hands():
    t = Settings().tracking
    assert tracked_hands(t) == 1
    assert tracked_hands(Settings().with_value("tracking", "num_hands", 2).tracking) == 2
    assert tracked_hands(two_hand_settings().tracking) == 2                    # two-hand mode needs both
    assert tracked_hands(two_hand_settings(eco_one_hand=True).tracking) == 1   # eco
    assert tracked_hands(Settings().with_value("tracking", "eco_one_hand", True).tracking) == 1  # no effect in v1.0 mode


def test_dominant_hand_moves_the_cursor_and_helper_alone_does_nothing():
    r = Rig()
    assert r.frames(None, "relaxed", 0.5) == []
    assert r.status.helper_present and not r.status.hand_present and r.status.two_hands
    assert r.status.gesture == "No hand"
    acts = r.frames("relaxed", None, 0.3) + r.frames("relaxed", None, 0.3, right_kw={"x": RIGHT_X + 0.1})
    assert r.of(MoveTo, acts)
    assert r.status.hand_present and not r.status.helper_present and r.status.handedness == "Right"


def test_cursor_follows_the_dominant_hand_not_the_helper():
    r = Rig()
    r.frames("relaxed", "relaxed", 0.4)
    assert (r.status.dominant_index, r.status.helper_index) == (1, 0)
    before = r.of(MoveTo)[-1]
    acts = r.frames("relaxed", "relaxed", 0.5, left_kw={"x": LEFT_X + 0.15, "y": 0.4})  # only the helper moves
    assert all(abs(m.x - before.x) <= 2 and abs(m.y - before.y) <= 2 for m in r.of(MoveTo, acts))
    acts = r.frames("relaxed", "relaxed", 0.5, right_kw={"x": RIGHT_X + 0.1})  # the dominant hand moves
    assert r.of(MoveTo, acts)[-1].x > before.x + 50


def test_helper_pinches_and_poses_never_click():
    r = Rig()
    r.frames("relaxed", "relaxed", 0.4)
    acts = []
    for pose in ("pinch_index", "relaxed", "pinch_middle", "relaxed", "fist", "two", "open"):
        acts += r.frames("relaxed", pose, 0.4)
    assert not r.of(Click, acts) and not r.of(ButtonDown, acts)
    assert not r.engine.paused  # an open helper palm is not the pause gesture


def test_dominant_gestures_work_with_the_helper_in_view():
    r = Rig()
    r.frames("relaxed", "relaxed", 0.4)
    acts = r.frames("pinch_index", "relaxed", 0.15) + r.frames("relaxed", "relaxed", 0.3)
    assert r.of(Click, acts) == [Click(Button.LEFT)]
    acts = r.frames("pinch_middle", "fist", 0.15) + r.frames("relaxed", "fist", 0.3)
    assert r.of(Click, acts) == [Click(Button.RIGHT)]


def test_drag_survives_the_helper_coming_and_going():
    r = Rig()
    r.frames("relaxed", None, 0.4)
    assert r.of(ButtonDown, r.frames("pinch_index", None, 0.5)) == [ButtonDown(Button.LEFT)]
    acts = r.frames("pinch_index", "open", 0.4) + r.frames("pinch_index", None, 0.3) + \
        r.frames("pinch_index", "fist", 0.3, right_kw={"x": RIGHT_X + 0.05})
    assert not r.of(ButtonUp, acts) and not r.of(ButtonDown, acts)
    assert r.of(ButtonUp, r.frames("relaxed", "fist", 0.3)) == [ButtonUp(Button.LEFT)]


def test_drag_survives_label_flicker():
    r = Rig()
    r.frames("relaxed", "relaxed", 0.4)
    r.frames("pinch_index", "relaxed", 0.5)
    acts = r.frames("pinch_index", "relaxed", 0.1, right_kw={"handedness": "Left"})  # 3 flickering frames
    acts += r.frames("pinch_index", "relaxed", 0.3)
    assert not r.of(ButtonUp, acts)
    assert r.status.gesture == "Drag"


def test_dominant_hand_lost_mid_drag_releases_even_if_helper_stays():
    r = Rig()
    r.frames("relaxed", "relaxed", 0.4)
    r.frames("pinch_index", "relaxed", 0.5)
    acts = r.frames(None, "relaxed", 0.5)
    assert r.of(ButtonUp, acts) == [ButtonUp(Button.LEFT)]
    assert not r.engine.sink.held
    assert not r.of(MoveTo, r.frames(None, "relaxed", 0.3, left_kw={"x": LEFT_X - 0.1}))  # helper never takes over


def test_left_handed_setting_swaps_the_roles():
    r = Rig(two_hand_settings(dominant_hand="left"))
    assert r.frames("relaxed", None, 0.4) == []                    # right hand is now the helper
    r.frames(None, "relaxed", 0.3)
    assert r.of(MoveTo, r.frames(None, "relaxed", 0.3, left_kw={"x": LEFT_X - 0.1}))
    assert r.status.handedness == "Left"


def test_label_swap_setting_is_applied_before_roles():
    r = Rig(two_hand_settings(swap_handedness=True))
    r.frames(None, "relaxed", 0.3)  # the model says "Left"; after the swap that is the user's right hand
    assert r.status.hand_present and r.status.handedness == "Right"


def test_pause_gesture_belongs_to_the_dominant_hand():
    r = Rig()
    r.frames("relaxed", "relaxed", 0.3)
    r.frames("open", "relaxed", 1.8)
    assert r.engine.paused
    r.frames("relaxed", "relaxed", 0.3)
    r.frames("relaxed", "open", 2.5)   # the helper's palm does not resume...
    assert r.engine.paused
    r.frames("open", "relaxed", 1.8)   # ...the dominant hand's does
    assert not r.engine.paused


def test_modes_receive_the_helper_hand():
    r = Rig()
    seen = []
    mode = r.engine.modes.current
    original = mode.update
    mode.update = lambda ctx: (seen.append(ctx), original(ctx))[1]
    r.frames("relaxed", "fist", 0.2)
    ctx = seen[-1]
    assert ctx.hand.handedness == "Right" and ctx.helper.handedness == "Left"
    assert ctx.other_hands == (ctx.helper,)
    r.frames("relaxed", None, 0.2)
    assert seen[-1].helper is None


def test_turning_two_hand_mode_on_and_off_live():
    r = Rig(Settings().with_value("camera", "mirror", False))
    assert r.of(MoveTo, r.frames(None, "relaxed", 0.3) + r.frames(None, "relaxed", 0.3, left_kw={"x": 0.6}))
    r.engine.update_settings(two_hand_settings())
    assert r.frames(None, "relaxed", 0.4, left_kw={"x": 0.5}) == []  # the left hand is the helper now
    r.engine.update_settings(Settings().with_value("camera", "mirror", False))
    r.frames(None, "relaxed", 0.2, left_kw={"x": 0.5})
    assert r.of(MoveTo, r.frames(None, "relaxed", 0.3, left_kw={"x": 0.6}))


@pytest.mark.parametrize("seed", range(25))
def test_fuzz_two_hands_never_leave_a_button_down(seed):
    """Random poses, drop-outs and wrong labels on both hands: presses and releases stay balanced,
    nothing is held once the dominant hand is gone, and the helper never produces an action."""
    rng = random.Random(seed)
    r = Rig()
    poses = ["relaxed", "open", "fist", "two", "point", "pinch_index", "pinch_middle", None]
    labels = ["Right"] * 8 + ["Left", "Unknown"]
    held = False

    def check(actions):
        nonlocal held
        for a in actions:
            if isinstance(a, ButtonDown):
                assert not held, "double press"
                held = True
            elif isinstance(a, ButtonUp):
                assert held, "release without press"
                held = False
            elif isinstance(a, Click):
                assert not held, "click while a button is held"

    for _ in range(150):
        right, left = rng.choice(poses), rng.choice(poses)
        rk = {"x": rng.uniform(0.2, 0.42), "y": rng.uniform(0.4, 0.8), "handedness": rng.choice(labels)}
        lk = {"x": rng.uniform(0.58, 0.8), "y": rng.uniform(0.4, 0.8)}
        check(r.frames(right, left, rng.randint(1, 10) / FPS, right_kw=rk, left_kw=lk))
        if right is None and left is not None:
            # Dominant hand gone: after the hand-lost time nothing is held and the helper,
            # wherever it is, does not move the cursor or click.
            check(r.frames(None, left, 0.3, left_kw=lk))
            assert not held and not r.engine.sink.held
            assert r.frames(None, left, 0.3, left_kw={**lk, "x": lk["x"] - 0.05}) == []
    r.engine.shutdown()
    assert not r.engine.sink.held
