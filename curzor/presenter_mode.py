"""Presenter mode (Phase B): the cursor hand points, and its pinches change slides.

It reuses Cursor mode for pointing, clutch and pinch detection, with dragging and scrolling turned
off, and turns its clicks into keys: a left click (thumb + index pinch) becomes Right arrow (next
slide) and a right click (thumb + middle) becomes Left arrow. No mouse button is ever sent.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Callable

from curzor.actions import Action, Button, ButtonDown, ButtonUp, Click, KeyChord, Scroll
from curzor.config import Settings
from curzor.cursor_mode import CursorMode
from curzor.modes import FrameContext, Mode

NEXT_SLIDE = KeyChord(("right",))
PREVIOUS_SLIDE = KeyChord(("left",))


class PresenterMode(Mode):
    name = "presenter"
    title = "Presenter"

    def __init__(self, settings: Settings, system_double_click_ms: int = 500,
                 cursor_pos: Callable[[], tuple[int, int] | None] | None = None) -> None:
        inner = replace(settings, gestures=replace(settings.gestures, drag_enabled=False, right_click_enabled=True,
                                                    dwell_click=False),
                        scroll=replace(settings.scroll, enabled=False))
        self.pointer = CursorMode(inner, system_double_click_ms, cursor_pos)

    def update(self, ctx: FrameContext) -> list[Action]:
        out: list[Action] = []
        for a in self.pointer.update(ctx):
            if isinstance(a, Click):
                out.append(NEXT_SLIDE if a.button == Button.LEFT else PREVIOUS_SLIDE)
            elif not isinstance(a, (ButtonDown, ButtonUp, Scroll)):  # (none expected: belt and braces)
                out.append(a)
        return out

    def exit(self, t: float) -> list[Action]:
        self.pointer.exit(t)  # it holds no button (dragging is off), so nothing to release
        return []

    def status(self) -> str:
        s = self.pointer.status()
        return {"Click": "Next slide", "Right click": "Previous slide"}.get(s, s)

    def busy(self) -> bool:
        return self.pointer.busy()
