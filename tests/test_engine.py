"""End-to-end gesture tests: synthetic hand sequences in, mouse actions out."""

import random

import pytest

from curzor.actions import Button, ButtonDown, ButtonUp, Click, MoveTo, RecordingSink, Scroll
from curzor.config import Settings
from curzor.cursor.mapper import Rect
from curzor.cursor_mode import CState, CursorMode
from curzor.engine import Engine, select_hand
from curzor.hand import HandFeatures
from curzor.modes import FrameContext
from tests.handgen import make_hand

FPS = 30
SCREEN = Rect(0, 0, 1920, 1080)


def base_settings(**gesture_overrides):
    s = Settings()
    s = s.with_value("camera", "mirror", False)
    for k, v in gesture_overrides.items():
        s = s.with_value("gestures", k, v)
    return s


class Rig:
    def __init__(self, settings=None):
        self.sink = RecordingSink()
        self.t = 0.0
        self.engine = Engine(settings or base_settings(), self.sink, screen=lambda: SCREEN,
                             system_double_click_ms=500)

    def frames(self, pose, seconds, **kw):
        n = max(1, round(seconds * FPS))
        start = len(self.sink.actions)
        for _ in range(n):
            hands = [] if pose is None else [make_hand(pose, **kw)]
            self.status = self.engine.process(hands, self.t)
            self.t += 1 / FPS
        return self.sink.actions[start:]

    def of(self, kind, actions=None):
        return [a for a in (self.sink.actions if actions is None else actions) if isinstance(a, kind)]


def test_moving_hand_moves_cursor_right_and_down():
    r = Rig()
    r.frames("relaxed", 0.3, x=0.4, y=0.6)
    moves = r.of(MoveTo, r.frames("relaxed", 0.5, x=0.5, y=0.7))
    assert moves, "expected cursor movement"
    first, last = r.of(MoveTo)[0], moves[-1]
    assert last.x > first.x and last.y > first.y
    assert not r.of(Click) and not r.of(ButtonDown)


def test_quick_pinch_is_exactly_one_left_click_at_frozen_point():
    r = Rig()
    r.frames("relaxed", 0.5)
    before = r.of(MoveTo)[-1]
    acts = r.frames("pinch_index", 0.15) + r.frames("relaxed", 0.3)
    assert r.of(Click, acts) == [Click(Button.LEFT)]
    assert not r.of(ButtonDown, acts)
    click_idx = acts.index(Click(Button.LEFT))
    assert acts[click_idx - 1] == MoveTo(before.x, before.y)  # lands where the cursor was


def test_long_pinch_drags_and_releases():
    r = Rig()
    r.frames("relaxed", 0.5, x=0.45)
    acts = r.frames("pinch_index", 0.5, x=0.45)
    assert r.of(ButtonDown, acts) == [ButtonDown(Button.LEFT)]
    acts = r.frames("pinch_index", 0.5, x=0.55)  # move while holding
    assert r.of(MoveTo, acts), "cursor follows the hand during drag"
    acts = r.frames("relaxed", 0.3, x=0.55)
    assert r.of(ButtonUp, acts) == [ButtonUp(Button.LEFT)]
    assert not r.of(Click)


def test_right_click_with_middle_pinch():
    r = Rig()
    r.frames("relaxed", 0.5)
    acts = r.frames("pinch_middle", 0.15) + r.frames("relaxed", 0.3)
    assert r.of(Click, acts) == [Click(Button.RIGHT)]


def test_right_click_can_be_disabled():
    r = Rig(base_settings(right_click_enabled=False))
    r.frames("relaxed", 0.5)
    r.frames("pinch_middle", 0.15)
    r.frames("relaxed", 0.3)
    assert not r.of(Click)


def test_long_right_pinch_does_nothing():
    r = Rig()
    r.frames("relaxed", 0.5)
    r.frames("pinch_middle", 1.0)
    r.frames("relaxed", 0.3)
    assert not r.of(Click) and not r.of(ButtonDown)


def test_fist_with_thumb_over_index_never_clicks_and_freezes_cursor():
    r = Rig()
    r.frames("relaxed", 0.5)
    acts = r.frames("fist_thumb_over", 1.0, x=0.6) + r.frames("relaxed", 0.3, x=0.6)
    assert not r.of(Click, acts) and not r.of(ButtonDown, acts)
    r2 = Rig()
    r2.frames("relaxed", 0.5)
    frozen = r2.frames("fist", 1.0, x=0.6)
    # Clutch: after the pose is confirmed (2 frames) the cursor no longer moves.
    assert not r2.of(MoveTo, frozen[2:])


@pytest.mark.parametrize("reach,expect_click", [(0.5, False), (0.0, True)])
def test_reach_guard_blocks_thumb_resting_on_curled_finger(reach, expect_click):
    """Pointing with the thumb resting on the curled middle finger is not a right click.

    The pose is POINT (not a fist), so only the reach guard can stop it; with the guard
    turned off (reach 0) the same input does click, proving the guard is what blocks it.
    """
    r = Rig(base_settings(pinch_min_reach=reach))
    r.frames("point", 0.5)
    r.frames("point_thumb_on_middle", 0.15)
    r.frames("point", 0.3)
    assert bool(r.of(Click)) is expect_click


def test_pinch_turning_into_fist_is_cancelled():
    r = Rig()
    r.frames("relaxed", 0.5)
    r.frames("pinch_index", 0.1)
    r.frames("fist_thumb_over", 0.5)
    r.frames("relaxed", 0.3)
    assert not r.of(Click) and not r.of(ButtonDown)


def test_two_finger_pose_scrolls_and_does_not_move():
    r = Rig()
    r.frames("relaxed", 0.5, y=0.6)
    r.frames("two", 0.2, y=0.6)  # sets the reference
    acts = r.frames("two", 1.0, y=0.5)  # hand up by 0.1 image heights = 0.67 hand sizes
    scrolls = r.of(Scroll, acts)
    assert scrolls and sum(s.vertical for s in scrolls) > 0
    assert not r.of(MoveTo, acts)
    assert not r.of(Click)


def test_scroll_can_be_disabled():
    s = base_settings().with_value("scroll", "enabled", False)
    r = Rig(s)
    r.frames("two", 0.3, y=0.6)
    r.frames("two", 1.0, y=0.5)
    assert not r.of(Scroll)


def test_hand_lost_during_drag_releases_after_timeout_only():
    r = Rig(base_settings(hand_lost_ms=200))
    r.frames("relaxed", 0.3)
    r.frames("pinch_index", 0.6)
    assert r.of(ButtonDown)
    acts = r.frames(None, 0.1)  # 3 frames = 100 ms: still within the gap tolerance
    assert not r.of(ButtonUp, acts)
    acts = r.frames(None, 0.2)
    assert r.of(ButtonUp, acts) == [ButtonUp(Button.LEFT)]
    assert not r.engine.sink.held
    assert r.status.gesture == "No hand"


def test_brief_dropout_keeps_drag():
    r = Rig()
    r.frames("relaxed", 0.3)
    r.frames("pinch_index", 0.6)
    r.frames(None, 0.1)
    acts = r.frames("pinch_index", 0.3)
    assert not r.of(ButtonUp, acts)
    assert r.status.gesture == "Drag"


def test_pause_gesture_pauses_and_resumes():
    r = Rig()
    r.frames("relaxed", 0.3)
    r.frames("open", 1.7)
    assert r.engine.paused and r.status.mode == "paused"
    acts = r.frames("relaxed", 0.5, x=0.3) + r.frames("pinch_index", 0.2) + r.frames("relaxed", 0.2)
    assert acts == [], "nothing happens while paused"
    r.frames("open", 1.7)
    assert not r.engine.paused
    assert r.of(MoveTo, r.frames("relaxed", 0.5, x=0.6))


def test_holding_palm_does_not_toggle_repeatedly():
    r = Rig()
    r.frames("open", 6.0)
    assert r.engine.paused


def test_hotkey_pause_during_drag_releases_button():
    r = Rig()
    r.frames("relaxed", 0.3)
    r.frames("pinch_index", 0.6)
    r.engine.toggle_pause()
    assert r.sink.actions[-1] == ButtonUp(Button.LEFT)
    assert r.engine.paused
    r.engine.set_paused(False)
    assert not r.engine.paused


def test_start_paused_setting():
    s = base_settings().with_value("pause", "start_paused", True)
    r = Rig(s)
    assert r.engine.paused
    r.engine.toggle_pause()
    assert not r.engine.paused
    assert r.engine.modes.current_name == "cursor"


def test_double_click_second_click_snaps_to_first():
    r = Rig(base_settings(double_click_snap_px=40))
    r.frames("relaxed", 0.5, x=0.5)
    r.frames("pinch_index", 0.15, x=0.5)
    r.frames("relaxed", 0.1, x=0.503)  # tiny drift between the two clicks
    r.frames("pinch_index", 0.15, x=0.503)
    r.frames("relaxed", 0.1, x=0.503)
    clicks = [i for i, a in enumerate(r.sink.actions) if isinstance(a, Click)]
    assert len(clicks) == 2
    p1, p2 = r.sink.actions[clicks[0] - 1], r.sink.actions[clicks[1] - 1]
    assert isinstance(p1, MoveTo) and p1 == p2


def test_drag_disabled_long_pinch_clicks():
    r = Rig(base_settings(drag_enabled=False))
    r.frames("relaxed", 0.3)
    r.frames("pinch_index", 1.0)
    r.frames("relaxed", 0.3)
    assert r.of(Click) == [Click(Button.LEFT)] and not r.of(ButtonDown)


def test_ui_only_settings_change_keeps_drag():
    r = Rig()
    r.frames("relaxed", 0.3)
    r.frames("pinch_index", 0.6)
    assert r.engine.sink.held == {Button.LEFT}
    mode = r.engine.modes.current
    r.engine.update_settings(base_settings().with_value("ui", "hud_corner", "top_left"))
    assert r.engine.sink.held == {Button.LEFT}
    assert r.engine.modes.current is mode  # gesture state machine untouched
    acts = r.frames("pinch_index", 0.5)
    assert not r.of(ButtonUp, acts) and not r.of(ButtonDown, acts)
    assert r.engine.settings.ui.hud_corner == "top_left"


def test_gesture_settings_change_mid_drag_waits_for_drag_to_end():
    r = Rig()
    r.frames("relaxed", 0.3)
    r.frames("pinch_index", 0.6)
    start = len(r.sink.actions)
    r.engine.update_settings(base_settings(hold_to_drag_ms=400))
    acts = r.frames("pinch_index", 0.5)
    assert not r.of(ButtonUp, acts) and not r.of(ButtonDown, acts)
    assert r.engine.settings.gestures.hold_to_drag_ms != 400  # deferred
    acts = r.frames("relaxed", 0.5)
    assert r.of(ButtonUp, acts) == [ButtonUp(Button.LEFT)]  # the user's own release
    assert r.engine.settings.gestures.hold_to_drag_ms == 400  # applied once idle
    assert r.of(ButtonDown, r.sink.actions[start:]) == []
    assert r.engine.sink.held == set()


def test_gesture_settings_change_while_idle_applies_at_once():
    r = Rig()
    r.frames("relaxed", 0.3)
    r.engine.update_settings(base_settings(hold_to_drag_ms=400))
    assert r.engine.settings.gestures.hold_to_drag_ms == 400


def test_settings_update_keeps_paused_state():
    r = Rig()
    r.engine.toggle_pause()
    r.engine.update_settings(base_settings(confirm_frames=3))
    assert r.engine.paused
    r.engine.toggle_pause()
    assert not r.engine.paused and r.engine.modes.current_name == "cursor"


def test_shutdown_releases_everything():
    r = Rig()
    r.frames("relaxed", 0.3)
    r.frames("pinch_index", 0.6)
    r.engine.shutdown()
    assert r.sink.actions[-1] == ButtonUp(Button.LEFT)
    r.engine.shutdown()  # idempotent


def test_mirror_on_moves_cursor_opposite_to_image_x():
    s = Settings()  # mirror on by default
    r = Rig(s)
    r.frames("relaxed", 0.3, x=0.4)
    a = r.of(MoveTo)[-1]
    r.frames("relaxed", 0.5, x=0.3)  # hand moves left in the camera image = user's right
    b = r.of(MoveTo)[-1]
    assert b.x > a.x


def test_control_hand_selection():
    right = HandFeatures.from_observation(make_hand(handedness="Right", score=0.7), mirror=False)
    left = HandFeatures.from_observation(make_hand(handedness="Left", score=0.9), mirror=False)
    assert select_hand([], "any", None) is None
    assert select_hand([right, left], "any", None) is left
    assert select_hand([right, left], "any", "Right") is right
    assert select_hand([right, left], "right", None) is right
    assert select_hand([left], "right", None) is None


def test_only_chosen_hand_controls():
    s = base_settings().with_value("tracking", "control_hand", "right")
    r = Rig(s)
    acts = r.frames("relaxed", 0.5, handedness="Left")
    assert acts == []


def test_engine_releases_on_internal_error():
    r = Rig()
    r.frames("relaxed", 0.3)
    r.frames("pinch_index", 0.6)

    def boom(ctx):
        raise RuntimeError("bug")

    r.engine.modes.current.update = boom
    with pytest.raises(RuntimeError):
        r.engine.process([make_hand("pinch_index")], r.t)
    assert r.sink.actions[-1] == ButtonUp(Button.LEFT)


@pytest.mark.parametrize("seed", range(25))
def test_fuzz_buttons_always_balanced(seed):
    """Random gesture sequences: the cursor mode itself never double-presses, and every
    press is released by exit()."""
    rng = random.Random(seed)
    s = base_settings()
    mode = CursorMode(s)
    held = False
    t = 0.0
    from curzor.gestures.pose import PoseStabilizer, classify_pose
    stab = PoseStabilizer(s.gestures.confirm_frames)
    poses = ["relaxed", "open", "fist", "fist_thumb_over", "two", "point", "pinch_index", "pinch_middle", None]
    for _ in range(400):
        p = rng.choice(poses)
        for _ in range(rng.randint(1, 12)):
            t += 1 / FPS
            hand = None if p is None else HandFeatures.from_observation(
                make_hand(p, x=rng.uniform(0.3, 0.7), y=rng.uniform(0.4, 0.8)), mirror=False)
            pose = stab.update(classify_pose(hand, 1.15, 1.0, 1.0)) if hand else stab.stable
            ctx = FrameContext(t=t, hand=hand, pose=pose, lost=hand is None and rng.random() < 0.3, screen=SCREEN)
            for a in mode.update(ctx):
                if isinstance(a, ButtonDown):
                    assert not held, "double press"
                    held = True
                elif isinstance(a, ButtonUp):
                    assert held, "release without press"
                    held = False
                elif isinstance(a, Click):
                    assert not held, "click while a button is held"
                elif isinstance(a, MoveTo):
                    assert 0 <= a.x <= 1919 and 0 <= a.y <= 1079
            assert held == (mode.state == CState.DRAG)
    for a in mode.exit(t):
        assert isinstance(a, ButtonUp)
        held = False
    assert not held
    assert mode.state == CState.IDLE


def test_deferred_settings_apply_on_shutdown():
    r = Rig()
    r.frames("relaxed", 0.3)
    r.frames("pinch_index", 0.6)
    r.engine.update_settings(base_settings(hold_to_drag_ms=400))
    r.engine.shutdown()
    assert r.engine.sink.held == set()
    assert r.engine.settings.gestures.hold_to_drag_ms == 400


# ---- two-hand engine tests carried over from the branch's first two-hands version ----


def two_hand_settings(**kw):
    return base_settings(**kw).with_value("tracking", "two_hands", True)


def run_two(r, dom_pose, helper_pose, seconds, dom_x=0.3, helper_x=0.75, helper_every=1):
    """Dominant right hand + left helper; the helper is shown on every `helper_every`-th frame."""
    start = len(r.sink.actions)
    for i in range(max(1, round(seconds * FPS))):
        hands = [make_hand(dom_pose, x=dom_x, handedness="Right")]
        if helper_pose is not None and i % helper_every == 0:
            hands.append(make_hand(helper_pose, x=helper_x, handedness="Left"))
        r.status = r.engine.process(hands, r.t)
        r.t += 1 / FPS
    return r.sink.actions[start:]


def test_helper_hand_pinches_never_click():
    r = Rig(two_hand_settings())
    run_two(r, "relaxed", "relaxed", 0.4)
    acts = []
    for _ in range(5):
        acts += run_two(r, "relaxed", "pinch_index", 0.15) + run_two(r, "relaxed", "relaxed", 0.3)
    acts += run_two(r, "relaxed", "pinch_index", 1.0)  # long helper pinch: no drag either
    assert not r.of(Click, acts) and not r.of(ButtonDown, acts)
    assert r.status.helper_present
    run_two(r, "relaxed", "fist", 0.3)
    assert r.status.helper_pose == "fist"


def test_cursor_follows_dominant_hand_not_helper():
    r = Rig(two_hand_settings())
    run_two(r, "relaxed", "relaxed", 0.4)
    before = r.of(MoveTo)[-1]
    acts = run_two(r, "relaxed", "relaxed", 0.5, helper_x=0.95)  # only the helper moves
    moves = r.of(MoveTo, acts)
    assert all(abs(m.x - before.x) <= 2 and abs(m.y - before.y) <= 2 for m in moves)


def test_drag_survives_helper_flicker():
    r = Rig(two_hand_settings())
    run_two(r, "relaxed", None, 0.3)
    run_two(r, "pinch_index", None, 0.6)
    assert r.engine.sink.held == {Button.LEFT}
    acts = run_two(r, "pinch_index", "open", 1.0, helper_every=3)  # helper comes and goes
    acts += run_two(r, "pinch_index", None, 0.3)
    assert not r.of(ButtonUp, acts) and not r.of(ButtonDown, acts)
    acts = run_two(r, "relaxed", "open", 0.4)
    assert r.of(ButtonUp, acts) == [ButtonUp(Button.LEFT)]


def test_helper_is_passed_to_modes():
    r = Rig(two_hand_settings())
    seen = []
    mode = r.engine.modes.current
    orig = mode.update

    def spy(ctx):
        seen.append((ctx.hand.handedness if ctx.hand else None,
                     ctx.helper.handedness if ctx.helper else None, ctx.helper_pose))
        return orig(ctx)

    mode.update = spy
    run_two(r, "relaxed", "open", 0.3)
    assert seen[-1][0] == "Right" and seen[-1][1] == "Left"
    assert seen[-1][2].value == "open"
    run_two(r, "relaxed", None, 0.3)
    assert seen[-1][1] is None


@pytest.mark.parametrize("seed", range(25))
def test_fuzz_two_hands_no_stuck_buttons(seed):
    """Random dominant + helper sequences through the whole engine (role tracking, label
    flicker, hands appearing and vanishing): presses and releases always balance."""
    rng = random.Random(1000 + seed)
    r = Rig(two_hand_settings())
    poses = ["relaxed", "open", "fist", "two", "point", "pinch_index", "pinch_middle", None]
    for _ in range(150):
        dom, helper = rng.choice(poses), rng.choice(poses)
        for _ in range(rng.randint(1, 10)):
            hands = []
            if dom is not None:
                hands.append(make_hand(dom, x=rng.uniform(0.2, 0.45), y=rng.uniform(0.4, 0.8),
                                       handedness=rng.choice(["Right"] * 9 + ["Left"])))
            if helper is not None:
                hands.append(make_hand(helper, x=rng.uniform(0.6, 0.85), y=rng.uniform(0.4, 0.8),
                                       handedness=rng.choice(["Left"] * 9 + ["Right"])))
            rng.shuffle(hands)
            r.engine.process(hands, r.t)
            r.t += 1 / FPS
    r.engine.shutdown()
    held = 0
    for a in r.sink.actions:
        if isinstance(a, ButtonDown):
            held += 1
            assert held == 1, "double press"
        elif isinstance(a, ButtonUp):
            held -= 1
            assert held == 0, "release without press"
        elif isinstance(a, Click):
            assert held == 0
    assert held == 0 and r.engine.sink.held == set()


def test_dominant_dropout_with_helper_visible_keeps_drag_and_cursor():
    r = Rig(two_hand_settings())
    run_two(r, "relaxed", "open", 0.3)
    run_two(r, "pinch_index", "open", 0.6)
    assert r.engine.sink.held == {Button.LEFT}
    last = r.of(MoveTo)[-1]
    start = len(r.sink.actions)
    for _ in range(2):  # dominant hand missed for two frames, helper still visible
        r.engine.process([make_hand("open", x=0.75, handedness="Left")], r.t)
        r.t += 1 / FPS
    acts = r.sink.actions[start:] + run_two(r, "pinch_index", "open", 0.3)
    assert not r.of(ButtonUp, acts)
    assert all(abs(m.x - last.x) < 100 for m in r.of(MoveTo, acts))
