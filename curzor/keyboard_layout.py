"""The on-screen keyboard's geometry and typing logic (Phase D, keyboard-layout + suggestions).

Pure Python: Keyboard mode hit-tests this geometry and the overlay draws exactly the same keys.
Units: the keyboard is WIDTH (10) units wide and HEIGHT (5) rows of 1 unit; row 0 is suggestions.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from curzor.actions import Action, KeyChord, TypeText
from curzor.suggestions import Suggester

WIDTH = 10.0
HEIGHT = 5.0
HYSTERESIS = 0.15      # units: the hovered key keeps the pointer this far past its border
CAPS_TAP_S = 0.5       # two Shift taps within this turn Caps on
N_SUGGESTIONS = 3


@dataclass(frozen=True)
class Key:
    layer: str
    kind: str     # char | shift | backspace | space | enter | layer | left | right | close | suggest
    value: str    # the character (char), the suggestion slot "0".."2" (suggest), else ""
    label: str
    x: float
    y: float
    w: float
    h: float = 1.0

    def contains(self, px: float, py: float, grow: float = 0.0) -> bool:
        return (self.x - grow <= px < self.x + self.w + grow) and (self.y - grow <= py < self.y + self.h + grow)


_SPECIAL_LABELS = {"shift": "Shift", "backspace": "⌫", "space": "Space", "enter": "Enter",
                   "left": "←", "right": "→", "close": "Close"}


def _row(layer: str, y: float, x0: float, items: list[tuple[str, str, float]]) -> list[Key]:
    out, x = [], x0
    for kind, value, w in items:
        label = value if kind == "char" else _SPECIAL_LABELS.get(kind, value)
        out.append(Key(layer, kind, value, label, x, y, w))
        x += w
    return out


def _chars(text: str) -> list[tuple[str, str, float]]:
    return [("char", c, 1.0) for c in text]


@lru_cache(maxsize=None)
def keys_for(layer: str) -> tuple[Key, ...]:
    if layer not in ("letters", "symbols"):
        raise ValueError(layer)
    sw = WIDTH / N_SUGGESTIONS
    keys = [Key(layer, "suggest", str(i), "", i * sw, 0.0, sw) for i in range(N_SUGGESTIONS)]
    if layer == "letters":
        r1, r2, r3 = "qwertyuiop", "asdfghjkl", "zxcvbnm"
    else:
        r1, r2, r3 = "1234567890", "@#&-+()/'", "?!\":;_*"
    keys += _row(layer, 1.0, 0.0, _chars(r1))
    keys += _row(layer, 2.0, 0.5, _chars(r2))
    keys += _row(layer, 3.0, 0.0, [("shift", "", 1.5)] + _chars(r3) + [("backspace", "", 1.5)])
    bottom = _row(layer, 4.0, 0.0, [("layer", "?123" if layer == "letters" else "ABC", 1.25), ("char", ",", 1.0),
                                    ("space", "", 3.0), ("char", ".", 1.0), ("left", "", 0.75),
                                    ("right", "", 0.75), ("enter", "", 1.25), ("close", "", 1.0)])
    keys += [Key(k.layer, k.kind, k.value, k.value if k.kind == "layer" else k.label, k.x, k.y, k.w) for k in bottom]
    return tuple(keys)


def hit(keys: tuple[Key, ...], x: float, y: float, current: Key | None, suggestions: int = N_SUGGESTIONS) -> Key | None:
    """The key under (x, y). The current key wins while the point is within HYSTERESIS of it."""
    def usable(k: Key) -> bool:
        return k.kind != "suggest" or int(k.value) < suggestions

    if current is not None and current in keys and usable(current) and current.contains(x, y, HYSTERESIS):
        return current
    for k in keys:
        if usable(k) and k.contains(x, y):
            return k
    return None


class KeyboardState:
    """Shift, layer and the word being typed; turns key presses into actions."""

    def __init__(self, suggester: Suggester) -> None:
        self.suggester = suggester
        self.reset()

    def reset(self) -> None:
        self.layer = "letters"
        self.shift = "off"        # off | once | caps
        self._shift_t = float("-inf")
        self.word = ""
        self.close_requested = False
        self._cache: tuple[str, list[str]] = ("", [])

    @property
    def suggestions(self) -> list[str]:
        if self._cache[0] != self.word:
            self._cache = (self.word, self.suggester.suggest(self.word))
        return list(self._cache[1])

    def _end_word(self, learn: bool) -> None:
        if learn:
            self.suggester.learn(self.word)
        self.word = ""

    def press(self, key: Key, t: float) -> list[Action]:
        k = key.kind
        if k == "char":
            c = key.value
            if c.isalpha():
                if self.shift != "off":
                    c = c.upper()
                    if self.shift == "once":
                        self.shift = "off"
                self.word += c
            else:
                self._end_word(learn=True)
            return [TypeText(c)]
        if k == "space":
            self._end_word(learn=True)
            return [TypeText(" ")]
        if k == "enter":
            self._end_word(learn=True)
            return [KeyChord(("enter",))]
        if k == "backspace":
            self.word = self.word[:-1]
            return [KeyChord(("backspace",))]
        if k in ("left", "right"):
            self._end_word(learn=False)
            return [KeyChord((k,))]
        if k == "shift":
            if self.shift == "off":
                self.shift, self._shift_t = "once", t
            elif self.shift == "once" and t - self._shift_t <= CAPS_TAP_S:
                self.shift = "caps"
            else:
                self.shift = "off"
            return []
        if k == "layer":
            self.layer = "symbols" if self.layer == "letters" else "letters"
            return []
        if k == "close":
            self.close_requested = True
            return []
        if k == "suggest":
            options = self.suggestions
            i = int(key.value)
            if i >= len(options):
                return []
            word = options[i]
            rest = word[len(self.word):]
            caps = self.shift == "caps" or (len(self.word) >= 2 and self.word.isupper())
            rest = rest.upper() if caps else rest.lower()
            self.word = ""
            self.suggester.learn(word)
            return [TypeText(rest + " ")]
        return []
