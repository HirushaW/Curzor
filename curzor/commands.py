"""Commands that gestures can be bound to (Phase B, commands).

Each command builds plain ``Action`` values (key chords or system commands); nothing here
calls Windows. ``build_actions`` returns ``[]`` for an argument it refuses, so a bad or hostile
bindings file can never produce something unsafe.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from curzor.actions import Action, KeyChord, SystemCommand

MODIFIERS = ("ctrl", "shift", "alt", "win")
_NAMED = ("left", "right", "up", "down", "home", "end", "pageup", "pagedown", "insert", "delete", "backspace",
          "tab", "enter", "escape", "space", "printscreen", "plus", "minus", "comma", "period",
          "volume_up", "volume_down", "volume_mute", "media_play_pause", "media_next", "media_previous", "media_stop")
KEY_NAMES = frozenset(MODIFIERS + _NAMED + tuple("abcdefghijklmnopqrstuvwxyz0123456789")
                      + tuple(f"f{i}" for i in range(1, 25)))
_ALIASES = {"control": "ctrl", "windows": "win", "esc": "escape", "return": "enter", "del": "delete",
            "pgup": "pageup", "pgdn": "pagedown", "ins": "insert"}
MAX_KEYS = 5


@dataclass(frozen=True)
class CommandSpec:
    label: str
    arg: str = ""         # "" (none) | "keys" | "target"
    risky: bool = False   # needs the gesture twice (confirmation)
    confirm_text: str = ""


COMMANDS: dict[str, CommandSpec] = {
    "volume.up": CommandSpec("Volume up"),
    "volume.down": CommandSpec("Volume down"),
    "volume.mute": CommandSpec("Mute / unmute"),
    "media.play_pause": CommandSpec("Play / pause"),
    "media.next": CommandSpec("Next track"),
    "media.previous": CommandSpec("Previous track"),
    "media.stop": CommandSpec("Stop media"),
    "window.minimize": CommandSpec("Minimise window"),
    "window.maximize": CommandSpec("Maximise window"),
    "window.snap_left": CommandSpec("Snap window left"),
    "window.snap_right": CommandSpec("Snap window right"),
    "window.switch": CommandSpec("Switch window (Alt+Tab)"),
    "window.task_view": CommandSpec("Task view"),
    "window.show_desktop": CommandSpec("Show desktop"),
    "window.close": CommandSpec("Close window", risky=True, confirm_text="Repeat to close window"),
    "system.lock": CommandSpec("Lock the computer", risky=True, confirm_text="Repeat to lock the computer"),
    "brightness.up": CommandSpec("Brightness up"),
    "brightness.down": CommandSpec("Brightness down"),
    "keys": CommandSpec("Keyboard shortcut", arg="keys"),
    "launch": CommandSpec("Open app, file or URL", arg="target"),
    "mode.keyboard": CommandSpec("Show or hide the keyboard"),
}

_FIXED_CHORDS: dict[str, tuple[str, ...]] = {
    "volume.up": ("volume_up",), "volume.down": ("volume_down",), "volume.mute": ("volume_mute",),
    "media.play_pause": ("media_play_pause",), "media.next": ("media_next",),
    "media.previous": ("media_previous",), "media.stop": ("media_stop",),
    "window.minimize": ("win", "down"), "window.maximize": ("win", "up"),
    "window.snap_left": ("win", "left"), "window.snap_right": ("win", "right"),
    "window.switch": ("alt", "tab"), "window.task_view": ("win", "tab"), "window.show_desktop": ("win", "d"),
    "window.close": ("alt", "f4"),
}


def parse_chord(text: str) -> tuple[str, ...] | None:
    """'Ctrl+Shift+T' -> ('ctrl', 'shift', 't'); None if anything is wrong."""
    if not isinstance(text, str) or not text.strip():
        return None
    parts = [p.strip().lower() for p in text.split("+")]
    keys = tuple(_ALIASES.get(p, p) for p in parts)
    if (not all(keys) or len(keys) > MAX_KEYS or len(set(keys)) != len(keys)
            or any(k not in KEY_NAMES for k in keys)):
        return None
    return keys


_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]+):")  # 2+ letters, so "C:\..." is a path


def safe_launch_target(target: str) -> bool:
    """Apps, files and http(s) URLs only: no options, no other URL schemes, no control characters."""
    if not isinstance(target, str):
        return False
    t = target.strip()
    if not t or len(t) > 1024 or t[0] in "-/" or any(ord(c) < 32 for c in t):
        return False
    m = _SCHEME.match(t)
    if m and m.group(1).lower() not in ("http", "https"):
        return False
    return True


def build_actions(command: str, arg: str = "") -> list[Action]:
    if command in _FIXED_CHORDS:
        return [KeyChord(_FIXED_CHORDS[command])]
    if command == "keys":
        chord = parse_chord(arg)
        return [KeyChord(chord)] if chord else []
    if command == "launch":
        return [SystemCommand("launch", arg.strip())] if safe_launch_target(arg) else []
    if command == "mode.keyboard":
        return [SystemCommand("mode", "keyboard")]  # handled by the engine, never sent
    if command == "system.lock":
        return [SystemCommand("lock", "")]
    if command == "brightness.up":
        return [SystemCommand("brightness", "10")]
    if command == "brightness.down":
        return [SystemCommand("brightness", "-10")]
    return []
