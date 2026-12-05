"""Output actions: what Curzor asks the operating system to do.

Recognisers and modes never call Windows directly. They return these plain values, which
makes the whole gesture pipeline testable on any OS, and lets later phases add keyboard,
media and launch actions without touching the recognisers.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol, Sequence, Union


class Button(str, Enum):
    LEFT = "left"
    RIGHT = "right"
    MIDDLE = "middle"


@dataclass(frozen=True)
class MoveTo:
    """Move the cursor to virtual-desktop pixel coordinates."""

    x: int
    y: int


@dataclass(frozen=True)
class ButtonDown:
    button: Button


@dataclass(frozen=True)
class ButtonUp:
    button: Button


@dataclass(frozen=True)
class Click:
    """Press and release a button at the current cursor position."""

    button: Button


@dataclass(frozen=True)
class Scroll:
    """Wheel movement in Windows wheel units (120 = one notch). +vertical = away from user, +horizontal = right."""

    vertical: int = 0
    horizontal: int = 0


@dataclass(frozen=True)
class KeyChord:
    """Press keys in order, then release them in reverse order, in one SendInput call.

    Key names are those in ``curzor.commands.KEY_NAMES`` (e.g. "ctrl", "shift", "t", "volume_up").
    Because down and up go out together, no key can stay held.
    """

    keys: tuple[str, ...]


@dataclass(frozen=True)
class SystemCommand:
    """Something that is not input: "lock", "launch" (arg = app/file/URL), "brightness" (arg = signed %)."""

    name: str
    arg: str = ""


MAX_TEXT = 64


def valid_text(text: str) -> bool:
    """Text that TypeText may type: 1..MAX_TEXT characters, no control characters (Enter is a KeyChord)."""
    import unicodedata

    return (isinstance(text, str) and 0 < len(text) <= MAX_TEXT
            and not any(unicodedata.category(c) == "Cc" for c in text))


@dataclass(frozen=True)
class TypeText:
    """Type text with KEYEVENTF_UNICODE, independent of the keyboard layout (Keyboard mode).

    The Windows sink sends nothing for text that ``valid_text`` refuses.
    """

    text: str


Action = Union[MoveTo, ButtonDown, ButtonUp, Click, Scroll, KeyChord, TypeText, SystemCommand]


class InputSink(Protocol):
    """Something that performs actions (Windows SendInput, or a recorder in tests)."""

    def send(self, actions: Sequence[Action]) -> None: ...


class RecordingSink:
    """Collects actions instead of performing them. Used by tests and the --dry-run mode."""

    def __init__(self) -> None:
        self.actions: list[Action] = []

    def send(self, actions: Sequence[Action]) -> None:
        self.actions.extend(actions)


class GuardedSink:
    """Wraps a sink and remembers which buttons are held, so they can always be released.

    This is the last line of defence against a "stuck" mouse button: whatever happens in
    the gesture logic, pause, hand loss, errors and shutdown call ``release_all``.
    It also drops a ButtonDown for a button already held and a ButtonUp for one not held.
    """

    def __init__(self, inner: InputSink) -> None:
        self.inner = inner
        self.held: set[Button] = set()

    def send(self, actions: Sequence[Action]) -> None:
        out: list[Action] = []
        for a in actions:
            if isinstance(a, ButtonDown):
                if a.button in self.held:
                    continue
                self.held.add(a.button)
            elif isinstance(a, ButtonUp):
                if a.button not in self.held:
                    continue
                self.held.discard(a.button)
            elif isinstance(a, Click) and a.button in self.held:
                # Clicking a held button would send a second "down"; release it instead.
                self.held.discard(a.button)
                out.append(ButtonUp(a.button))
                continue
            out.append(a)
        if out:
            self.inner.send(out)

    def release_all(self) -> None:
        if self.held:
            ups: list[Action] = [ButtonUp(b) for b in sorted(self.held, key=lambda b: b.value)]
            self.held.clear()
            self.inner.send(ups)
