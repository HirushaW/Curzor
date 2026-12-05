"""Keyboard mode (Phase D): point at a key on Curzor's on-screen keyboard and pinch to type.

The cursor hand steers a pointer over the keyboard (the mouse never moves); a thumb + index pinch
types the hovered key when the pinch is confirmed, a thumb + middle pinch is Backspace. Only
TypeText and KeyChord actions are produced, so no key or button can stay held.
"""

from __future__ import annotations

from dataclasses import dataclass

from curzor.actions import Action
from curzor.config import Settings
from curzor.cursor.mapper import CursorMapper, Rect
from curzor.cursor_mode import pinch_allowed
from curzor.gestures.pinch import PinchDetector, PinchEvent
from curzor.gestures.pose import Pose
from curzor.keyboard_layout import HEIGHT, WIDTH, Key, KeyboardState, hit, keys_for
from curzor.modes import FrameContext, Mode
from curzor.suggestions import Suggester

SCALE = 100  # mapper pixels per layout unit
PAD_RECT = Rect(0, 0, int(WIDTH * SCALE), int(HEIGHT * SCALE))
REPEAT_DELAY_S = 0.5
REPEAT_EVERY_S = 0.1
MAX_REPEATS = 30
FLASH_S = 0.15


@dataclass(frozen=True)
class KeyboardView:
    """What the overlay draws."""

    layer: str
    shift: str
    hovered: Key | None
    pointer: tuple[float, float] | None
    suggestions: tuple[str, ...]
    flash: Key | None


class KeyboardMode(Mode):
    name = "keyboard"
    title = "Keyboard"

    def __init__(self, settings: Settings, suggester: Suggester) -> None:
        self.s = settings
        g = settings.gestures
        self.left = PinchDetector(g.pinch_close, g.pinch_open, g.confirm_frames)
        self.right = PinchDetector(g.pinch_close, g.pinch_open, g.confirm_frames)
        self.mapper = CursorMapper(settings.cursor, settings.smoothing)
        self.kb = KeyboardState(suggester)
        self._reset_hand()
        self._flash: tuple[Key | None, float] = (None, 0.0)

    def _reset_hand(self) -> None:
        self.left.reset()
        self.right.reset()
        self.mapper.reset()
        self.pointer: tuple[float, float] | None = None
        self.hovered: Key | None = None
        self._key_down: Key | None = None
        self._repeats = 0
        self._next_repeat = 0.0

    def enter(self, t: float) -> list[Action]:
        self._reset_hand()
        self.kb.reset()
        return []

    def exit(self, t: float) -> list[Action]:
        self._reset_hand()
        self.kb.reset()
        return []

    def busy(self) -> bool:
        return self.left.pressed or self.right.pressed

    def status(self) -> str:
        if self.left.pressed or self.right.pressed:
            return "Typing"
        return "Point at a key" if self.pointer is not None else "No hand"

    def view(self, t: float) -> KeyboardView:
        flash = self._flash[0] if t - self._flash[1] <= FLASH_S else None
        return KeyboardView(self.kb.layer, self.kb.shift, self.hovered, self.pointer,
                            tuple(self.kb.suggestions), flash)

    def _type(self, key: Key, t: float) -> list[Action]:
        self._flash = (key, t)
        return self.kb.press(key, t)

    def _backspace(self, t: float) -> list[Action]:
        bs = next(k for k in keys_for(self.kb.layer) if k.kind == "backspace")
        return self._type(bs, t)

    def update(self, ctx: FrameContext) -> list[Action]:
        f, t = ctx.hand, ctx.t
        if f is None:
            if ctx.lost:
                self._reset_hand()
            return []
        r_index, r_middle = f.pinch_ratio("index"), f.pinch_ratio("middle")

        if self.left.pressed:  # typing a key: the pointer is frozen
            self.mapper.hold()
            if ctx.pose == Pose.FIST:
                self.left.reset()
                self._key_down = None
                return []
            if self.left.update(r_index, t) == PinchEvent.RELEASE:
                self._key_down = None
                return []
            k = self._key_down
            if k is not None and k.kind == "backspace" and self._repeats < MAX_REPEATS and t >= self._next_repeat:
                self._repeats += 1
                self._next_repeat += REPEAT_EVERY_S
                return self._type(k, t)
            return []
        if self.right.pressed:
            self.mapper.hold()
            if ctx.pose == Pose.FIST:
                self.right.reset()
            else:
                self.right.update(r_middle, t)
            return []

        allow_left, allow_right = pinch_allowed(f, ctx.pose, self.s, right_enabled=True)
        ev_l = self.left.update(r_index, t, allow_press=allow_left)
        ev_r = self.right.update(r_middle, t, allow_press=allow_right) if ev_l is None else None
        if ev_l == PinchEvent.PRESS:
            self.right.reset()
            self.mapper.hold()
            key = self.hovered
            if key is None:
                return []
            self._key_down, self._repeats, self._next_repeat = key, 0, t + REPEAT_DELAY_S
            return self._type(key, t)
        if ev_r == PinchEvent.PRESS:
            self.left.reset()
            self.mapper.hold()
            return self._backspace(t)

        if ctx.pose == Pose.FIST and self.s.gestures.clutch_enabled:
            self.mapper.hold()
            return []
        if self.pointer is None and self.s.cursor.mapping == "relative":
            self.mapper.set_cursor_position(PAD_RECT.width / 2, PAD_RECT.height / 2)
        nx, ny = f.anchor_norm(self.s.cursor.anchor)
        self.mapper.update(nx, ny, t, PAD_RECT)
        out = self.mapper.last_output
        if out is not None:
            self.pointer = (out[0] / SCALE, out[1] / SCALE)
            self.hovered = hit(keys_for(self.kb.layer), *self.pointer, self.hovered, len(self.kb.suggestions))
        return []
