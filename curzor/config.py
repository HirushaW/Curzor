"""Settings: one source of truth for defaults, valid ranges, labels and persistence.

Every tunable value is declared once here with its range and help text. The settings
dialog builds its sliders from this metadata, and loading a file clamps every value
into its range, so a hand-edited or corrupted settings file can never push the app
into an invalid state.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import MISSING, dataclass, field, fields, replace
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

SCHEMA_VERSION = 2


def setting(
    default: Any,
    *,
    label: str,
    help: str = "",
    min: float | None = None,
    max: float | None = None,
    step: float | None = None,
    choices: tuple[str, ...] | None = None,
    unit: str = "",
) -> Any:
    """Declare one tunable setting with UI metadata."""
    return field(
        default=default,
        metadata={
            "label": label,
            "help": help,
            "min": min,
            "max": max,
            "step": step,
            "choices": choices,
            "unit": unit,
        },
    )


@dataclass(frozen=True)
class CameraSettings:
    index: int = setting(0, label="Camera number", min=0, max=9, step=1,
                         help="0 is usually the built-in webcam; try 1 or 2 for a USB camera.")
    width: int = setting(640, label="Capture width", choices=("640", "960", "1280"), unit="px",
                         help="640 x 480 is enough for tracking and keeps CPU use low.")
    height: int = setting(480, label="Capture height", choices=("480", "540", "720"), unit="px")
    fps: int = setting(30, label="Camera frame rate", min=15, max=60, step=1, unit="fps")
    backend: str = setting("auto", label="Camera driver", choices=("auto", "directshow", "media_foundation"),
                           help="Auto measures the real frame rate and uses the faster driver. Some webcams "
                                "send only half their frames through DirectShow.")
    mirror: bool = setting(True, label="Mirror (selfie view)",
                           help="On: moving your hand to your right moves the cursor right.")


@dataclass(frozen=True)
class TrackingSettings:
    num_hands: int = setting(1, label="Hands to track", min=1, max=2, step=1,
                             help="Used when two-hand mode is off: the cursor follows one hand. "
                                  "Tracking two costs more CPU.")
    min_detection_confidence: float = setting(0.5, label="Detection confidence", min=0.1, max=0.95, step=0.05)
    min_presence_confidence: float = setting(0.5, label="Presence confidence", min=0.1, max=0.95, step=0.05)
    min_tracking_confidence: float = setting(0.5, label="Tracking confidence", min=0.1, max=0.95, step=0.05)
    control_hand: str = setting("any", label="Controlling hand", choices=("any", "right", "left"),
                                help="Which hand drives the cursor when two are visible. "
                                     "Used when two-hand mode is off.")
    swap_handedness: bool = setting(False, label="Swap left/right labels",
                                    help="Turn on if Curzor mixes up your left and right hand. "
                                         "'Calibrate left/right hands' sets this for you.")
    two_hands: bool = setting(False, label="Two-hand mode (dominant + helper hand)",
                              help="Off: Curzor works exactly as in v1.0. On: the dominant hand drives the "
                                   "cursor and the other hand is the helper hand. Two hands are tracked.")
    dominant_hand: str = setting("right", label="Dominant hand (two-hand mode)", choices=("right", "left"),
                                 help="The hand that drives the cursor in two-hand mode. The other is the helper.")
    eco_idle: bool = setting(True, label="Eco: slow down when no hand is seen",
                             help="After 3 s without a hand, look for one only a few times a second. "
                                  "Saves CPU and battery; a hand is picked up within a fraction of a second.")
    eco_idle_fps: int = setting(10, label="Eco: frames per second while idle", min=2, max=30, step=1, unit="fps")
    eco_one_hand: bool = setting(False, label="Eco: track one hand only (two-hand mode)",
                                 help="Saves CPU by tracking a single hand. Only the dominant hand works; "
                                      "keep the helper hand out of view.")


def tracked_hands(t: TrackingSettings) -> int:
    """How many hands the tracker is asked for (the CPU cost grows with each one)."""
    if t.two_hands:
        return 1 if t.eco_one_hand else 2
    return t.num_hands


@dataclass(frozen=True)
class CursorSettings:
    mapping: str = setting("absolute", label="Cursor mapping", choices=("absolute", "relative"),
                           help="Absolute: the active region maps onto the whole screen. "
                                "Relative: works like a trackpad; make a fist to reposition.")
    anchor: str = setting("index_tip", label="Steering point",
                          choices=("index_tip", "index_knuckle", "palm_center"),
                          help="Index fingertip: the cursor follows the tip of your index finger, and it "
                               "stops while you tap so the click lands where you pointed. The knuckle "
                               "moves less when you pinch.")
    region_center_x: float = setting(0.5, label="Active region centre (x)", min=0.1, max=0.9, step=0.01)
    region_center_y: float = setting(0.4, label="Active region centre (y)", min=0.1, max=0.9, step=0.01,
                                     help="Set higher than the middle: the fingertip is above the hand, and "
                                          "the whole hand must stay in view to reach the bottom of the screen.")
    region_width: float = setting(0.5, label="Active region width", min=0.15, max=1.0, step=0.01,
                                  help="Fraction of the camera image mapped to the whole screen. "
                                       "Smaller = less arm movement.")
    region_height: float = setting(0.45, label="Active region height", min=0.15, max=1.0, step=0.01)
    gain: float = setting(1.5, label="Speed (relative mapping)", min=0.2, max=6.0, step=0.1)
    acceleration: float = setting(0.5, label="Acceleration (relative mapping)", min=0.0, max=3.0, step=0.1,
                                  help="0 = linear. Higher = fast hand movements travel further.")
    dead_zone_px: float = setting(2.0, label="Dead zone", min=0.0, max=10.0, step=0.5, unit="px",
                                  help="Ignore cursor changes smaller than this.")


@dataclass(frozen=True)
class SmoothingSettings:
    min_cutoff: float = setting(0.8, label="Steadiness (min cutoff)", min=0.05, max=5.0, step=0.05, unit="Hz",
                                help="Lower = steadier but laggier when moving slowly.")
    beta: float = setting(0.02, label="Responsiveness (beta)", min=0.0, max=0.1, step=0.001,
                          help="Higher = less lag on fast movements (more jitter).")
    d_cutoff: float = setting(1.0, label="Speed estimate cutoff", min=0.1, max=5.0, step=0.1, unit="Hz")
    jitter_speed: float = setting(200.0, label="Ignore tremor below", min=0.0, max=1000.0, step=10.0, unit="px/s",
                                  help="Hand speeds below this count as tracking noise, so a still hand gets "
                                       "full smoothing. 0 = the plain 1€ filter.")


@dataclass(frozen=True)
class GestureSettings:
    pinch_close: float = setting(0.25, label="Pinch closes below", min=0.05, max=0.6, step=0.01,
                                 help="Thumb-to-finger distance divided by hand size.")
    pinch_open: float = setting(0.35, label="Pinch opens above", min=0.1, max=0.8, step=0.01,
                                help="Must be larger than 'closes below' (hysteresis).")
    confirm_frames: int = setting(2, label="Confirmation frames", min=1, max=10, step=1,
                                  help="Frames a pinch or pose must hold before it counts.")
    hold_to_drag_ms: int = setting(300, label="Hold to drag", min=120, max=1500, step=10, unit="ms",
                                   help="A pinch shorter than this clicks; longer starts a drag.")
    double_click_ms: int = setting(0, label="Double-click window", min=0, max=1500, step=10, unit="ms",
                                   help="0 = use the Windows double-click setting.")
    double_click_snap_px: int = setting(10, label="Double-click snap", min=0, max=40, step=1, unit="px",
                                        help="A second click this close to the first lands on the same spot.")
    right_click_enabled: bool = setting(True, label="Right click (thumb + middle pinch)")
    drag_enabled: bool = setting(True, label="Drag (hold thumb + index pinch)")
    clutch_enabled: bool = setting(True, label="Clutch (fist freezes the cursor)")
    extend_ratio: float = setting(1.15, label="Finger counts as straight above", min=1.0, max=1.6, step=0.01,
                                  help="Fingertip-to-wrist divided by middle-joint-to-wrist distance.")
    fold_ratio: float = setting(1.0, label="Finger counts as folded below", min=0.6, max=1.3, step=0.01)
    motion_gestures: bool = setting(False, label="Swipes and knob (helper hand)",
                                    help="Two-hand mode: swipe the helper hand, or turn it as a fist like a dial, "
                                         "so these can be bound to commands.")
    mode_menu: bool = setting(False, label="Mode menu (helper hand)",
                              help="Two-hand mode: hold the helper hand open and still to open the mode menu, "
                                   "move it toward a mode and make a fist to choose.")
    mode_menu_hold_ms: int = setting(600, label="Mode menu hold time", min=300, max=2000, step=50, unit="ms")
    taught_poses: bool = setting(False, label="Taught poses for commands",
                                 help="Recognise the poses you taught Curzor, so they can be bound to commands.")
    finger_pinches: bool = setting(False, label="Finger pinches for commands",
                                   help="Recognise thumb pinches to each finger, on both hands, so they can be "
                                        "bound to commands. Index and middle on the cursor hand stay click and right click.")
    pinch_min_reach: float = setting(0.5, label="Pinch needs fingertip away from palm", min=0.0, max=1.2, step=0.05,
                                     help="Blocks false clicks when the thumb rests on a curled finger "
                                          "(fingertip-to-palm-centre divided by hand size).")
    dwell_click: bool = setting(False, label="Dwell click (hold still to click)",
                                help="For anyone who finds pinching hard: move the cursor onto something and hold "
                                     "still to left-click it. Pinches keep working.")
    dwell_ms: int = setting(800, label="Dwell time", min=300, max=3000, step=50, unit="ms")
    dwell_radius_px: int = setting(25, label="Dwell: counts as still within", min=5, max=100, step=1, unit="px",
                                   help="Move farther than this to start a new dwell.")
    hand_lost_ms: int = setting(200, label="Hand lost after", min=50, max=2000, step=10, unit="ms",
                                help="After this long without a hand, buttons are released and the cursor stops.")


@dataclass(frozen=True)
class ScrollSettings:
    enabled: bool = setting(True, label="Scroll (index + middle up, move hand)")
    speed: float = setting(1.0, label="Scroll speed", min=0.1, max=5.0, step=0.1)
    dead_zone: float = setting(0.15, label="Scroll dead zone", min=0.0, max=1.0, step=0.01,
                               help="How far (in hand sizes) to move before scrolling starts.")
    natural: bool = setting(False, label="Reverse scroll direction")
    horizontal: bool = setting(True, label="Horizontal scrolling")
    whole_notches: bool = setting(False, label="Scroll in whole wheel notches",
                                  help="Turn on if an older app or game does not scroll: it then gets "
                                       "full notches (120 units) only, like a normal mouse wheel.")


@dataclass(frozen=True)
class PauseSettings:
    gesture_enabled: bool = setting(True, label="Pause/resume with an open palm",
                                    help="Hold an open, spread, still hand to pause or resume.")
    hold_ms: int = setting(1500, label="Palm hold time", min=500, max=5000, step=100, unit="ms")
    spread_min: float = setting(1.0, label="Finger spread needed", min=0.3, max=2.0, step=0.05,
                                help="Index-tip to little-tip distance divided by hand size.")
    still_max: float = setting(0.6, label="Max hand speed while holding", min=0.1, max=3.0, step=0.05,
                               help="Hand sizes per second. Moving faster than this restarts the timer.")
    start_paused: bool = setting(False, label="Start paused")


@dataclass(frozen=True)
class UISettings:
    show_hud: bool = setting(True, label="Show on-screen status (HUD)")
    show_preview: bool = setting(True, label="Show the camera preview at start-up",
                                 help="A live view of the camera with your hand, the steering point and the "
                                      "gesture Curzor sees. Clicking the tray icon opens it too.")
    show_tutorial: bool = setting(True, label="Show the getting-started guide at start-up",
                                  help="Turned off once you finish or close the guide. "
                                       "The tray menu always has it.")
    hud_corner: str = setting("bottom_right", label="HUD position",
                              choices=("top_left", "top_right", "bottom_left", "bottom_right"))


GROUPS: dict[str, type] = {
    "camera": CameraSettings,
    "tracking": TrackingSettings,
    "cursor": CursorSettings,
    "smoothing": SmoothingSettings,
    "gestures": GestureSettings,
    "scroll": ScrollSettings,
    "pause": PauseSettings,
    "ui": UISettings,
}

GROUP_TITLES: dict[str, str] = {
    "camera": "Camera",
    "tracking": "Tracking",
    "cursor": "Cursor",
    "smoothing": "Smoothing",
    "gestures": "Gestures",
    "scroll": "Scroll",
    "pause": "Pause",
    "ui": "Display",
}


@dataclass(frozen=True)
class Settings:
    camera: CameraSettings = field(default_factory=CameraSettings)
    tracking: TrackingSettings = field(default_factory=TrackingSettings)
    cursor: CursorSettings = field(default_factory=CursorSettings)
    smoothing: SmoothingSettings = field(default_factory=SmoothingSettings)
    gestures: GestureSettings = field(default_factory=GestureSettings)
    scroll: ScrollSettings = field(default_factory=ScrollSettings)
    pause: PauseSettings = field(default_factory=PauseSettings)
    ui: UISettings = field(default_factory=UISettings)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"schema_version": SCHEMA_VERSION}
        for name in GROUPS:
            group = getattr(self, name)
            out[name] = {f.name: getattr(group, f.name) for f in fields(group)}
        return out

    def with_value(self, group: str, key: str, value: Any) -> "Settings":
        """Return a copy with one value changed (coerced and clamped)."""
        cls = GROUPS[group]
        f = {f.name: f for f in fields(cls)}[key]
        new_group = replace(getattr(self, group), **{key: coerce_value(f, value)})
        return _fix_invariants(replace(self, **{group: new_group}))

    @classmethod
    def from_dict(cls, data: Any) -> "Settings":
        """Build settings from parsed JSON. Unknown keys are ignored, bad values fall back to defaults."""
        if not isinstance(data, dict):
            log.warning("Settings file is not a JSON object; using defaults")
            return cls()
        data = _migrate(data)
        groups: dict[str, Any] = {}
        for name, group_cls in GROUPS.items():
            raw = data.get(name, {})
            if not isinstance(raw, dict):
                raw = {}
            kwargs = {}
            for f in fields(group_cls):
                if f.name in raw:
                    try:
                        kwargs[f.name] = coerce_value(f, raw[f.name])
                    except (TypeError, ValueError):
                        log.warning("Ignoring invalid setting %s.%s=%r", name, f.name, raw[f.name])
            groups[name] = group_cls(**kwargs)
        return _fix_invariants(cls(**groups))


# Schema 1 -> 2 (v3.0): the cursor follows the index fingertip, with a region and smoothing to
# match. A value still at its old default is moved to the new one; a value the user changed is kept.
_V1_DEFAULTS = {
    "cursor": {"anchor": "index_knuckle", "region_center_y": 0.45, "region_width": 0.55,
               "region_height": 0.55, "dead_zone_px": 1.0},
    "smoothing": {"min_cutoff": 1.0, "beta": 0.01},
}


def _migrate(data: dict[str, Any]) -> dict[str, Any]:
    version = data.get("schema_version", 1)
    if not isinstance(version, int) or version >= 2:
        return data
    data = {k: (dict(v) if isinstance(v, dict) else v) for k, v in data.items()}
    for group, old in _V1_DEFAULTS.items():
        raw = data.get(group)
        if not isinstance(raw, dict):
            continue
        for key, old_value in old.items():
            if key in raw and raw[key] == old_value:
                del raw[key]  # -> the new default
    return data


def _field_default(f: Any) -> Any:
    if f.default is not MISSING:
        return f.default
    return f.default_factory()  # pragma: no cover - not used by setting()


def coerce_value(f: Any, value: Any) -> Any:
    """Convert a raw value to the field's type and clamp it into its allowed range.

    Raises TypeError/ValueError if the value cannot be interpreted at all.
    """
    default = _field_default(f)
    meta = f.metadata
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and value in (0, 1):
            return bool(value)
        if isinstance(value, str) and value.strip().lower() in ("true", "false", "1", "0", "yes", "no", "on", "off"):
            return value.strip().lower() in ("true", "1", "yes", "on")
        raise ValueError(f"not a boolean: {value!r}")
    if isinstance(default, str):
        if not isinstance(value, str):
            raise TypeError(f"not a string: {value!r}")
        choices = meta.get("choices")
        if choices and value not in choices:
            raise ValueError(f"{value!r} not in {choices}")
        return value
    if isinstance(default, int):
        if isinstance(value, bool):
            raise TypeError("bool is not an int setting")
        num = float(value)
        if num != num or num in (float("inf"), float("-inf")):
            raise ValueError("not finite")
        result: Any = int(round(num))
        choices = meta.get("choices")
        if choices and str(result) not in choices:
            raise ValueError(f"{result!r} not in {choices}")
    elif isinstance(default, float):
        if isinstance(value, bool):
            raise TypeError("bool is not a float setting")
        result = float(value)
        if result != result or result in (float("inf"), float("-inf")):
            raise ValueError("not finite")
    else:  # pragma: no cover - every setting is bool/str/int/float
        raise TypeError(f"unsupported setting type {type(default)}")
    lo, hi = meta.get("min"), meta.get("max")
    if lo is not None and result < lo:
        result = type(default)(lo)
    if hi is not None and result > hi:
        result = type(default)(hi)
    return result


def _fix_invariants(s: Settings) -> Settings:
    """Repair combinations of values that are individually valid but contradict each other."""
    g = s.gestures
    if g.pinch_open <= g.pinch_close:
        g = replace(g, pinch_open=min(0.8, round(g.pinch_close + 0.05, 4)))
        if g.pinch_open <= g.pinch_close:  # pinch_close at its max
            g = replace(g, pinch_close=round(g.pinch_open - 0.05, 4))
    if g.fold_ratio >= g.extend_ratio:
        g = replace(g, fold_ratio=round(g.extend_ratio - 0.05, 4))
    return replace(s, gestures=g)


# ---------------------------------------------------------------- persistence

def default_config_dir() -> Path:
    base = os.environ.get("APPDATA")
    if base:
        return Path(base) / "Curzor"
    return Path.home() / ".config" / "curzor"


def load_settings(path: Path) -> Settings:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Settings()
    except OSError as exc:
        log.warning("Could not read %s (%s); using defaults", path, exc)
        return Settings()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        log.warning("Settings file %s is not valid JSON (%s); using defaults", path, exc)
        _backup_corrupt(path)
        return Settings()
    return Settings.from_dict(data)


def _backup_corrupt(path: Path) -> None:
    try:
        path.replace(path.with_suffix(path.suffix + ".corrupt"))
    except OSError:
        pass


def save_settings(settings: Settings, path: Path) -> None:
    """Write atomically: a crash mid-write never leaves a half-written settings file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(settings.to_dict(), indent=2, sort_keys=False)
    fd, tmp = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
