"""Gesture bindings: which command each gesture runs, in profiles chosen by the foreground app.

Stored in ``bindings.json`` next to ``settings.json``. Loading never fails: rows with an unknown
trigger or command, a reserved trigger (the cursor hand's click pinches) or a refused argument
are dropped; a damaged file is kept as ``.corrupt`` and the defaults are used.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from curzor.actions import Action
from curzor.commands import COMMANDS, build_actions
from curzor.gestures.finger_pinch import FINGERS, FingerEvent
from curzor.gestures.motion import MotionEvent
from curzor.draw_mode import DrawEvent
from curzor.gestures.taught import PoseEvent, valid_pose_name

log = logging.getLogger(__name__)

ROLES = ("dominant", "helper")
SWIPES = ("swipe_left", "swipe_right", "swipe_up", "swipe_down")
RESERVED = frozenset(f"dominant.pinch.{f}.{k}" for f in ("index", "middle") for k in ("tap", "hold"))
TRIGGERS: tuple[str, ...] = tuple(
    [f"{r}.pinch.{f}.{k}" for r in ROLES for f in FINGERS for k in ("tap", "hold")
     if f"{r}.pinch.{f}.{k}" not in RESERVED]
    + [f"helper.{s}" for s in SWIPES] + ["helper.knob.cw", "helper.knob.ccw"]
)
_TRIGGER_SET = frozenset(TRIGGERS)

CONFIRM_S = 2.0         # a risky command runs when its gesture is repeated within this time
RISKY_COOLDOWN_S = 1.5  # after a risky command ran, its trigger is ignored this long
FOREGROUND_CACHE_S = 0.5
DEFAULT = "Default"


def valid_trigger(trigger: str) -> bool:
    if trigger in _TRIGGER_SET:
        return True
    parts = trigger.split(".") if isinstance(trigger, str) else []
    if len(parts) == 2 and parts[0] == "draw":
        return valid_pose_name(parts[1])  # shape names follow the same rule as pose names
    return len(parts) == 3 and parts[0] in ROLES and parts[1] == "pose" and valid_pose_name(parts[2])


def trigger_of(event: Any) -> str | None:
    if isinstance(event, FingerEvent):
        return f"{event.role}.pinch.{event.finger}.{event.kind}" if event.kind in ("tap", "hold") else None
    if isinstance(event, DrawEvent):
        return f"draw.{event.name}"
    if isinstance(event, PoseEvent):
        return f"{event.role}.pose.{event.name}"
    if isinstance(event, MotionEvent):
        if event.kind == "knob":
            return f"{event.role}.knob.{'cw' if event.value > 0 else 'ccw'}"
        return f"{event.role}.{event.kind}"
    return None


def trigger_label(trigger: str) -> str:
    """'helper.pinch.ring.tap' -> 'Helper hand: ring pinch (tap)'."""
    parts = trigger.split(".")
    if parts[0] == "draw":
        return f"Draw: {parts[1]}"
    who = "Helper hand" if parts[0] == "helper" else "Cursor hand"
    if parts[1] == "pinch":
        return f"{who}: {parts[2]} pinch ({'quick' if parts[3] == 'tap' else 'hold'})"
    if parts[1] == "pose":
        return f"{who}: taught pose '{parts[2]}'"
    if parts[1] == "knob":
        return f"{who}: knob {'clockwise' if parts[2] == 'cw' else 'anticlockwise'}"
    return f"{who}: {parts[1].replace('_', ' ')}"


@dataclass(frozen=True)
class Binding:
    trigger: str
    command: str
    arg: str = ""


@dataclass(frozen=True)
class BindingSet:
    profiles: dict[str, tuple[Binding, ...]]
    apps: dict[str, str] = field(default_factory=dict)  # lower-case exe name -> profile name

    def lookup(self, profile: str, trigger: str) -> Binding | None:
        for b in self.profiles.get(profile, ()):
            if b.trigger == trigger:
                return b
        return None


def default_bindings() -> BindingSet:
    return BindingSet(
        profiles={
            DEFAULT: (
                Binding("helper.pinch.index.tap", "media.play_pause"),
                Binding("helper.pinch.middle.tap", "media.next"),
                Binding("helper.pinch.ring.tap", "media.previous"),
                Binding("helper.pinch.pinky.tap", "volume.mute"),
                Binding("helper.knob.cw", "volume.up"),
                Binding("helper.knob.ccw", "volume.down"),
                Binding("helper.swipe_left", "keys", "alt+left"),
                Binding("helper.swipe_right", "keys", "alt+right"),
                Binding("helper.swipe_up", "window.task_view"),
                Binding("helper.swipe_down", "window.show_desktop"),
                Binding("helper.pinch.pinky.hold", "mode.keyboard"),
                Binding("draw.circle", "keys", "win+shift+s"),
                Binding("draw.check", "keys", "ctrl+s"),
                Binding("draw.zigzag", "keys", "ctrl+z"),
                Binding("draw.square", "window.maximize"),
                Binding("draw.triangle", "window.task_view"),
            ),
            "Presenter": (
                Binding("helper.swipe_left", "keys", "right"),
                Binding("helper.swipe_right", "keys", "left"),
                Binding("helper.pinch.index.tap", "keys", "right"),
                Binding("helper.pinch.middle.tap", "keys", "left"),
                Binding("helper.pinch.ring.tap", "keys", "b"),
                Binding("helper.pinch.pinky.hold", "keys", "escape"),
            ),
        },
        apps={"powerpnt.exe": "Presenter"},
    )


def _valid_binding(b: Binding) -> bool:
    if not valid_trigger(b.trigger) or b.command not in COMMANDS:
        return False
    return bool(build_actions(b.command, b.arg))


def from_dict(data: Any) -> BindingSet:
    if not isinstance(data, dict):
        log.warning("bindings file is not a JSON object; using defaults")
        return default_bindings()
    profiles: dict[str, tuple[Binding, ...]] = {}
    raw_profiles = data.get("profiles")
    if isinstance(raw_profiles, dict):
        for name, rows in raw_profiles.items():
            if not isinstance(name, str) or not name.strip() or not isinstance(rows, list):
                log.warning("Ignoring bad profile %r", name)
                continue
            seen: set[str] = set()
            kept: list[Binding] = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                trig, cmd, arg = row.get("trigger"), row.get("command"), row.get("arg", "")
                if not isinstance(trig, str) or not isinstance(cmd, str) or not isinstance(arg, str):
                    continue
                b = Binding(trig, cmd, arg)
                if trig in seen or not _valid_binding(b):
                    log.warning("Ignoring binding %r in profile %r", row, name)
                    continue
                seen.add(trig)
                kept.append(b)
            profiles[name.strip()] = tuple(kept)
    if DEFAULT not in profiles:
        profiles = {DEFAULT: default_bindings().profiles[DEFAULT], **profiles}
    apps: dict[str, str] = {}
    raw_apps = data.get("apps")
    if isinstance(raw_apps, dict):
        for exe, prof in raw_apps.items():
            if isinstance(exe, str) and exe.strip() and isinstance(prof, str) and prof in profiles:
                apps[exe.strip().lower()] = prof
    return BindingSet(profiles, apps)


def to_dict(b: BindingSet) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "profiles": {name: [{"trigger": x.trigger, "command": x.command, **({"arg": x.arg} if x.arg else {})}
                            for x in rows] for name, rows in b.profiles.items()},
        "apps": dict(b.apps),
    }


def load_bindings(path: Path) -> BindingSet:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return default_bindings()
    except OSError as exc:
        log.warning("Could not read %s: %s", path, exc)
        return default_bindings()
    try:
        data = json.loads(text)
    except ValueError:
        log.warning("%s is damaged; keeping it as .corrupt and using defaults", path)
        try:
            path.replace(path.with_name(path.name + ".corrupt"))
        except OSError:
            pass
        return default_bindings()
    return from_dict(data)


def save_bindings(b: BindingSet, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".bindings-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(to_dict(b), fh, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class Dispatcher:
    """Events in, actions out. Not thread-safe: the engine calls it under its own lock."""

    def __init__(self, bindings: BindingSet, foreground_app: Callable[[], str | None] | None = None,
                 clock: Callable[[], float] = time.perf_counter) -> None:
        self.bindings = bindings
        self._fg = foreground_app
        self.profile_name = DEFAULT
        self._fg_checked: float | None = None
        self.prompt = ""
        self._pending: tuple[str, float] | None = None   # (trigger, time of first gesture)
        self._cooldown: dict[str, float] = {}            # trigger -> blocked until

    def reset(self) -> None:
        """Forget a pending confirmation and the cached foreground app (pause, new table)."""
        self._pending, self.prompt, self._fg_checked = None, "", None

    def _profile(self, t: float) -> str:
        if self._fg is not None and (self._fg_checked is None or t - self._fg_checked >= FOREGROUND_CACHE_S
                                     or t < self._fg_checked):
            self._fg_checked = t
            try:
                exe = self._fg()
            except Exception:  # access denied, process gone, ...
                exe = None
            name = self.bindings.apps.get(exe.lower(), DEFAULT) if isinstance(exe, str) else DEFAULT
            self.profile_name = name if name in self.bindings.profiles else DEFAULT
        return self.profile_name

    def handle(self, events: Iterable[Any], t: float, profile: str | None = None) -> list[Action]:
        """``profile`` forces a profile (Presenter mode); it falls back to Default if it doesn't exist."""
        if profile is not None:
            self.profile_name = profile if profile in self.bindings.profiles else DEFAULT
            self._fg_checked = None  # back in Cursor mode, look at the foreground app again
        if self._pending is not None and t - self._pending[1] > CONFIRM_S:
            self._pending, self.prompt = None, ""
        out: list[Action] = []
        for ev in events:
            trig = trigger_of(ev)
            if trig is None:
                continue
            b = self.bindings.lookup(self.profile_name if profile is not None else self._profile(t), trig)
            if b is None:
                continue
            spec = COMMANDS[b.command]
            if not spec.risky:
                self._pending, self.prompt = None, ""
                out += build_actions(b.command, b.arg)
                continue
            if t < self._cooldown.get(trig, float("-inf")):
                continue
            if self._pending is not None and self._pending[0] == trig and t - self._pending[1] <= CONFIRM_S:
                self._pending, self.prompt = None, ""
                self._cooldown[trig] = t + RISKY_COOLDOWN_S
                out += build_actions(b.command, b.arg)
            else:
                self._pending, self.prompt = (trig, t), spec.confirm_text
        return out
