"""Mode framework.

Only one mode is active at a time (PROJECT_PLAN.md §2). v1.0 ships two modes, Cursor and
Paused; later phases (Command, Draw, Keyboard, Write, Presenter) are new ``Mode``
subclasses registered with the ``ModeManager`` and receive the same ``FrameContext``.

Contract every mode must keep: ``exit()`` returns the actions that release anything the
mode is holding (mouse buttons, modifier keys). The engine additionally releases all held
buttons whenever a mode is left, as a second safety net.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from curzor.actions import Action
from curzor.cursor.mapper import Rect
from curzor.gestures.finger_pinch import FingerEvent
from curzor.gestures.motion import MotionEvent
from curzor.gestures.pose import Pose
from curzor.hand import HandFeatures


@dataclass(frozen=True)
class FrameContext:
    """Everything a mode sees for one processed camera frame."""

    t: float                       # seconds, monotonic
    hand: HandFeatures | None      # the controlling hand, or None if not seen this frame
    pose: Pose                     # confirmed (stabilised) pose of the controlling hand
    lost: bool                     # True once the hand has been missing for hand_lost_ms
    screen: Rect                   # virtual desktop rectangle in pixels
    other_hands: tuple[HandFeatures, ...] = field(default_factory=tuple)  # every non-controlling hand
    helper: HandFeatures | None = None  # two-hand mode: the helper hand, if seen this frame
    helper_pose: Pose = Pose.NONE       # its confirmed (stabilised) pose, for the mode menu and commands
    events: tuple[FingerEvent | MotionEvent, ...] = ()  # finger-pinch and motion events of this frame


class Mode(ABC):
    name: str = "mode"
    title: str = "Mode"

    def enter(self, t: float) -> list[Action]:
        return []

    def exit(self, t: float) -> list[Action]:
        """Release everything held. Must be safe to call at any time, repeatedly."""
        return []

    @abstractmethod
    def update(self, ctx: FrameContext) -> list[Action]: ...

    def status(self) -> str:
        """Short label of what the mode is doing (shown in the HUD)."""
        return ""

    def busy(self) -> bool:
        """True while a gesture is in progress (a pinch or drag) that a rebuild would cut short."""
        return False

    def take_events(self) -> list:
        """Gesture events the mode produced this frame for the bindings (Draw mode's shapes)."""
        return []


class PausedMode(Mode):
    """Does nothing. The pause gesture and hotkey are handled by the engine, in every mode."""

    name = "paused"
    title = "Paused"

    def update(self, ctx: FrameContext) -> list[Action]:
        return []

    def status(self) -> str:
        return "Paused"


class ModeManager:
    def __init__(self, modes: dict[str, Mode], initial: str) -> None:
        if "paused" not in modes:
            modes = {**modes, "paused": PausedMode()}
        if initial not in modes:
            raise KeyError(initial)
        self.modes = modes
        self.current_name = initial
        self.resume_to = initial if initial != "paused" else next(n for n in modes if n != "paused")

    @property
    def current(self) -> Mode:
        return self.modes[self.current_name]

    @property
    def paused(self) -> bool:
        return self.current_name == "paused"

    def switch(self, name: str, t: float) -> list[Action]:
        if name not in self.modes:
            raise KeyError(name)
        if name == self.current_name:
            return []
        actions = list(self.current.exit(t))
        if name == "paused":
            self.resume_to = self.current_name
        self.current_name = name
        actions.extend(self.current.enter(t))
        return actions

    def pause(self, t: float) -> list[Action]:
        return self.switch("paused", t)

    def resume(self, t: float) -> list[Action]:
        return self.switch(self.resume_to, t)

    def toggle_pause(self, t: float) -> list[Action]:
        return self.resume(t) if self.paused else self.pause(t)
