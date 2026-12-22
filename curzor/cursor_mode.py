"""Cursor mode: the v1.0 mouse replacement (PROJECT_PLAN.md §8).

State machine (one controlling hand):

    MOVE --thumb+index pinch--> LEFT_PINCH --quick release--> click        --> MOVE
                                           --held hold_to_drag_ms--> DRAG --release--> MOVE
    MOVE --thumb+middle pinch--> RIGHT_PINCH --quick release--> right click --> MOVE
    MOVE --index+middle up--> SCROLL --pose ends--> MOVE
    MOVE --fist--> CLUTCH --hand opens--> MOVE
    any  --hand lost--> IDLE (buttons released)

The cursor freezes during a pinch so the click lands where you aimed, and during clutch
and scroll. A fist during a pinch cancels it (curling the fingers into a fist brings the
thumb near the index finger, which must not click).
"""

from __future__ import annotations

import math
from collections import deque
from enum import Enum
from typing import Callable

from curzor.actions import Action, Button, ButtonDown, ButtonUp, Click, MoveTo
from curzor.config import Settings
from curzor.cursor.mapper import CursorMapper
from curzor.gestures.finger_pinch import CLEAR_WINNER, FINGERS
from curzor.gestures.pinch import PinchDetector, PinchEvent
from curzor.gestures.pose import Pose
from curzor.gestures.scroll import ScrollController
from curzor.hand import HandFeatures
from curzor.modes import FrameContext, Mode


FIRM_TAP = 0.6       # a touch below this share of "pinch closes below" presses in one frame
AIM_LOOKBACK_S = 0.4  # how far back a tap looks for where the finger pointed
AIM_NOISE = 0.02      # gap changes smaller than this (in hand sizes) are tracking noise


class CState(str, Enum):
    IDLE = "idle"
    MOVE = "move"
    LEFT_PINCH = "left_pinch"
    DRAG = "drag"
    RIGHT_PINCH = "right_pinch"
    SCROLL = "scroll"
    CLUTCH = "clutch"


_LABELS = {
    CState.IDLE: "No hand",
    CState.MOVE: "Move",
    CState.LEFT_PINCH: "Click",
    CState.DRAG: "Drag",
    CState.RIGHT_PINCH: "Right click",
    CState.SCROLL: "Scroll",
    CState.CLUTCH: "Clutch",
}


def pinch_allowed(f: HandFeatures, pose: Pose, settings: Settings,
                  right_enabled: bool | None = None) -> tuple[bool, bool]:
    """May a thumb + index (left) or thumb + middle (right) pinch start now? Shared with Keyboard mode."""
    g = settings.gestures
    r_index = f.pinch_ratio("index")
    r_middle = f.pinch_ratio("middle")
    pinch_pose_ok = pose not in (Pose.FIST, Pose.TWO)
    if g.finger_pinches:
        # Ring and little-finger pinches are commands now: a click needs index or middle to be
        # the clear nearest of all four fingertips (the finger-pinches rule), or a ring pinch
        # with the middle fingertip close by would also right-click.
        ratios = {name: f.pinch_ratio(name) for name in FINGERS}
        nearest, second = sorted(FINGERS, key=ratios.__getitem__)[:2]
        pinch_pose_ok = (pinch_pose_ok and nearest in ("index", "middle")
                         and ratios[nearest] <= CLEAR_WINNER * ratios[second])
    allow_left = pinch_pose_ok and r_index <= r_middle and f.finger_reach("index") >= g.pinch_min_reach
    allow_right = (
        (g.right_click_enabled if right_enabled is None else right_enabled)
        and pinch_pose_ok
        and r_middle < r_index
        and f.finger_reach("middle") >= g.pinch_min_reach
    )
    return allow_left, allow_right


class CursorMode(Mode):
    name = "cursor"
    title = "Cursor"

    def __init__(
        self,
        settings: Settings,
        system_double_click_ms: int = 500,
        cursor_pos: Callable[[], tuple[int, int] | None] | None = None,
    ) -> None:
        self.s = settings
        g = settings.gestures
        self.left = PinchDetector(g.pinch_close, g.pinch_open, g.confirm_frames, FIRM_TAP * g.pinch_close)
        self.right = PinchDetector(g.pinch_close, g.pinch_open, g.confirm_frames, FIRM_TAP * g.pinch_close)
        # (t, cursor position, index ratio, middle ratio) of recent frames: bending a finger down to
        # tap moves the fingertip, so a click goes where the finger pointed before it bent.
        self._aim_history: deque[tuple[float, tuple[int, int], float, float]] = deque(maxlen=32)
        self.mapper = CursorMapper(settings.cursor, settings.smoothing)
        self.scroller = ScrollController(settings.scroll)
        self.double_click_s = (g.double_click_ms or system_double_click_ms) / 1000.0
        self._cursor_pos = cursor_pos
        self.state = CState.IDLE
        self._freeze_pos: tuple[int, int] | None = None
        self._last_click: tuple[float, tuple[int, int]] | None = None
        self._dwell_reset()
        self.clicks = 0  # counters, handy for the HUD and tests
        self.right_clicks = 0

    # ----------------------------------------------------------------- lifecycle
    def _reset(self) -> None:
        self.left.reset()
        self.right.reset()
        self.mapper.reset()
        self.scroller.stop()
        self._freeze_pos = None
        self._aim_history.clear()
        self._dwell_reset()
        self.state = CState.IDLE

    def exit(self, t: float) -> list[Action]:
        actions: list[Action] = [ButtonUp(Button.LEFT)] if self.state == CState.DRAG else []
        self._reset()
        return actions

    def status(self) -> str:
        return _LABELS[self.state]

    def busy(self) -> bool:
        return self.state in (CState.LEFT_PINCH, CState.DRAG, CState.RIGHT_PINCH)

    # -------------------------------------------------------------------- update
    def update(self, ctx: FrameContext) -> list[Action]:
        f = ctx.hand
        if f is None:
            if ctx.lost and self.state != CState.IDLE:
                return self.exit(ctx.t)
            return []  # brief tracking gap: hold the current state

        actions: list[Action] = []
        if self.state == CState.IDLE:
            self.mapper.reset()
            if self.s.cursor.mapping == "relative" and self._cursor_pos is not None:
                pos = self._cursor_pos()
                if pos is not None:
                    self.mapper.set_cursor_position(*pos)
            self.state = CState.MOVE

        r_index = f.pinch_ratio("index")
        r_middle = f.pinch_ratio("middle")
        allow_left, allow_right = pinch_allowed(f, ctx.pose, self.s)

        st = self.state
        if st == CState.LEFT_PINCH:
            actions += self._left_pinch(ctx, r_index)
        elif st == CState.DRAG:
            ev = self.left.update(r_index, ctx.t)
            actions += self._move(ctx)
            if ev == PinchEvent.RELEASE:
                actions.append(ButtonUp(Button.LEFT))
                self.state = CState.MOVE
                self.mapper.offset = (0.0, 0.0)
                self.mapper.hold()
                self._aim_history.clear()
        elif st == CState.RIGHT_PINCH:
            actions += self._right_pinch(ctx, r_middle)
        else:  # MOVE, SCROLL, CLUTCH: free states
            actions += self._free(ctx, r_index, r_middle, allow_left, allow_right)
        return actions

    # -------------------------------------------------------------------- states
    def _free(self, ctx: FrameContext, r_index: float, r_middle: float,
              allow_left: bool, allow_right: bool) -> list[Action]:
        f = ctx.hand
        assert f is not None
        ev_l = self.left.update(r_index, ctx.t, allow_press=allow_left)
        ev_r = self.right.update(r_middle, ctx.t, allow_press=allow_right) if ev_l is None else None
        if ev_l == PinchEvent.PRESS or ev_r == PinchEvent.PRESS or ctx.pose in (Pose.FIST, Pose.TWO):
            self._dwell_reset()  # not still-and-pointing: a dwell must start over after moving
        if ev_l == PinchEvent.PRESS:
            self.right.reset()
            self._leave_free_state()
            self.state = CState.LEFT_PINCH
            return self._freeze(ctx.t, 2)
        if ev_r == PinchEvent.PRESS:
            self.left.reset()
            self._leave_free_state()
            self.state = CState.RIGHT_PINCH
            return self._freeze(ctx.t, 3)

        if ctx.pose == Pose.FIST and self.s.gestures.clutch_enabled:
            self._leave_free_state()
            self.state = CState.CLUTCH
            self.mapper.hold()
            return []
        if ctx.pose == Pose.TWO and self.s.scroll.enabled:
            ax, ay = f.anchor_aspect(self.s.cursor.anchor)
            if self.state != CState.SCROLL:
                self.state = CState.SCROLL
                self.scroller.start(ax, ay, f.palm_size, ctx.t)
                self.mapper.hold()
                return []
            self.mapper.hold()
            scroll = self.scroller.update(ax, ay, ctx.t)
            return [scroll] if scroll is not None else []

        self._leave_free_state()
        self.state = CState.MOVE
        actions = self._move(ctx)
        if self.mapper.last_output is not None:
            self._aim_history.append((ctx.t, self.mapper.last_output, r_index, r_middle))
        return actions + self._dwell(ctx.t)

    # --------------------------------------------------------------- dwell click
    def _dwell_reset(self) -> None:
        self._dwell_anchor: tuple[int, int] | None = None
        self._dwell_start = 0.0
        self._dwell_armed = False  # set by moving farther than the radius

    def dwell_progress(self, t: float) -> float:
        if not self.s.gestures.dwell_click or not self._dwell_armed or self._dwell_anchor is None:
            return 0.0
        return min(1.0, (t - self._dwell_start) * 1000.0 / self.s.gestures.dwell_ms)

    def _dwell(self, t: float) -> list[Action]:
        g = self.s.gestures
        pos = self.mapper.last_output
        if not g.dwell_click or pos is None:
            return []
        if self._dwell_anchor is None:
            self._dwell_anchor, self._dwell_start = pos, t  # not armed: the cursor hasn't moved yet
            return []
        if math.dist(pos, self._dwell_anchor) > g.dwell_radius_px:
            self._dwell_anchor, self._dwell_start, self._dwell_armed = pos, t, True
            return []
        if self._dwell_armed and (t - self._dwell_start) * 1000.0 >= g.dwell_ms:
            self._dwell_armed = False  # one click per stop
            self._freeze_pos = pos
            return self._click(t)
        return []

    def _leave_free_state(self) -> None:
        if self.state == CState.SCROLL:
            self.scroller.stop()
        if self.state in (CState.SCROLL, CState.CLUTCH):
            self.mapper.hold()

    def _left_pinch(self, ctx: FrameContext, r_index: float) -> list[Action]:
        if ctx.pose == Pose.FIST:  # curling into a fist is not a click
            self.left.reset()
            self.state = CState.CLUTCH if self.s.gestures.clutch_enabled else CState.MOVE
            self.mapper.hold()
            return []
        held = self.left.held_for(ctx.t)
        ev = self.left.update(r_index, ctx.t)
        self.mapper.hold()
        if ev == PinchEvent.RELEASE:
            self.state = CState.MOVE
            if held * 1000.0 < self.s.gestures.hold_to_drag_ms or not self.s.gestures.drag_enabled:
                return self._click(ctx.t)
            return []
        if self.s.gestures.drag_enabled and self.left.held_for(ctx.t) * 1000.0 >= self.s.gestures.hold_to_drag_ms:
            self.state = CState.DRAG
            actions: list[Action] = []
            if self._freeze_pos is not None:
                actions.append(MoveTo(*self._freeze_pos))
                if self.s.cursor.mapping == "absolute":
                    # The bent fingertip points elsewhere: carry the drag on from the aim, no jump.
                    tx, ty = self.mapper.target(*ctx.hand.anchor_norm(self.s.cursor.anchor), ctx.screen)
                    self.mapper.offset = (self._freeze_pos[0] - tx, self._freeze_pos[1] - ty)
            actions.append(ButtonDown(Button.LEFT))
            return actions
        return []

    def _right_pinch(self, ctx: FrameContext, r_middle: float) -> list[Action]:
        if ctx.pose == Pose.FIST:
            self.right.reset()
            self.state = CState.CLUTCH if self.s.gestures.clutch_enabled else CState.MOVE
            self.mapper.hold()
            return []
        held = self.right.held_for(ctx.t)
        ev = self.right.update(r_middle, ctx.t)
        self.mapper.hold()
        if ev == PinchEvent.RELEASE:
            self.state = CState.MOVE
            if held * 1000.0 < self.s.gestures.hold_to_drag_ms:
                self.right_clicks += 1
                actions: list[Action] = []
                if self._freeze_pos is not None:
                    actions.append(MoveTo(*self._freeze_pos))
                actions.append(Click(Button.RIGHT))
                return actions
        return []

    # ------------------------------------------------------------------- helpers
    def _freeze(self, t: float, ratio_slot: int) -> list[Action]:
        """Stop the cursor on the point the finger aimed at before it bent down to tap."""
        self._freeze_pos = self._aim(t, ratio_slot)
        self.mapper.hold()
        if self._freeze_pos is None:
            return []
        self.mapper.set_cursor_position(*self._freeze_pos)
        return [MoveTo(*self._freeze_pos)]

    def _aim(self, t: float, ratio_slot: int) -> tuple[int, int] | None:
        """Where the finger pointed before it started bending down to tap.

        Walks back through recent frames while the thumb-to-finger gap keeps getting wider:
        the frame where the gap stops growing is the moment the bend began.
        """
        recent = [h for h in self._aim_history if t - h[0] <= AIM_LOOKBACK_S]
        if not recent:
            return self.mapper.last_output
        i = len(recent) - 1
        while i > 0 and recent[i - 1][ratio_slot] > recent[i][ratio_slot] + AIM_NOISE:
            i -= 1
        return recent[i][1]

    def _move(self, ctx: FrameContext) -> list[Action]:
        f = ctx.hand
        assert f is not None
        nx, ny = f.anchor_norm(self.s.cursor.anchor)
        pos = self.mapper.update(nx, ny, ctx.t, ctx.screen)
        return [MoveTo(*pos)] if pos is not None else []

    def _click(self, t: float) -> list[Action]:
        pos = self._freeze_pos
        actions: list[Action] = []
        if pos is not None:
            snap = self.s.gestures.double_click_snap_px
            if self._last_click is not None:
                lt, lpos = self._last_click
                if t - lt <= self.double_click_s and math.dist(lpos, pos) <= snap:
                    pos = lpos
            actions.append(MoveTo(*pos))
            self.mapper.set_cursor_position(*pos)
            self._last_click = (t, pos)
        actions.append(Click(Button.LEFT))
        self.clicks += 1
        return actions
