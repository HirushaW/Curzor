"""The engine: hands in, actions out.

Called once per processed camera frame from the processing thread. Pause/resume and
settings changes may arrive from other threads (hotkey, UI), so every public method
takes the same lock.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, replace
from typing import Callable, Sequence

from curzor.actions import Action, GuardedSink, InputSink, SystemCommand
from curzor.bindings import BindingSet, Dispatcher
from curzor.config import Settings
from curzor.cursor.mapper import Rect
from curzor.cursor_mode import CursorMode
from curzor.draw_mode import DrawEvent, DrawMode
from curzor.gestures.strokes import Recognizer, builtin_templates
from curzor.keyboard_mode import KeyboardMode, KeyboardView
from curzor.presenter_mode import PresenterMode
from curzor.suggestions import Suggester
from curzor.words import COMMON_WORDS
from curzor.gestures.letters import LetterRecognizer
from curzor.write_mode import WriteMode
from curzor.gestures.finger_pinch import FingerEvent, FingerPinches
from curzor.gestures.motion import MotionEvent, MotionGestures
from curzor.gestures.mode_menu import ModeMenu
from curzor.gestures.taught import PoseEvent, PoseLibrary, TaughtPoseDetector
from curzor.gestures.pause import PauseGesture
from curzor.gestures.pose import Pose, PoseStabilizer, classify_pose
from curzor.hand import HandFeatures, HandObservation
from curzor.modes import FrameContext, ModeManager
from curzor.roles import RoleTracker

log = logging.getLogger(__name__)
PRESENTER_PROFILE = "Presenter"  # bindings profile used in Presenter mode, whatever app is in front


@dataclass(frozen=True)
class EngineStatus:
    mode: str
    mode_title: str
    gesture: str
    hand_present: bool
    pose: str
    pause_progress: float
    handedness: str
    two_hands: bool = False      # two-hand mode is on
    helper_present: bool = False
    helper_pose: str = Pose.NONE.value
    dominant_pinch: str = ""  # finger-pinches: the finger each hand is pinching, "" if none
    helper_pinch: str = ""
    last_motion: str = ""        # motion-gestures: last swipe/knob for 1 s, e.g. "swipe left"
    command_prompt: str = ""     # bindings: e.g. "Repeat to close window"
    profile: str = ""            # bindings: active profile name
    menu_open: bool = False      # mode menu: open, the highlighted item, and the opening hold 0..1
    menu_highlight: str = ""
    menu_progress: float = 0.0
    last_shape: str = ""         # Draw mode: "Drew: circle" / "Not recognised", for 1.5 s
    stroke: tuple[tuple[float, float], ...] = ()  # Draw mode: the stroke being drawn, for the pad
    captured_id: int = 0         # shape recording: number of strokes captured so far, and the last one
    captured_stroke: tuple[tuple[float, float], ...] = ()
    clicks: int = 0              # Cursor mode's click and right-click counters (the tutorial checks them)
    right_clicks: int = 0
    dwell_progress: float = 0.0  # dwell click: 0..1 while the cursor rests, before it clicks
    keyboard: KeyboardView | None = None  # Keyboard mode: what the on-screen keyboard shows
    dominant_index: int = -1     # position of each role's hand in this frame's observations
    helper_index: int = -1


def select_hand(hands: Sequence[HandFeatures], control_hand: str, previous: str | None) -> HandFeatures | None:
    """Pick the hand that drives the cursor.

    'right'/'left': only that hand (after any label swap). 'any': keep following the hand
    with the same label as last frame if it's still there, else the most confident one.
    """
    if not hands:
        return None
    if control_hand in ("right", "left"):
        want = control_hand.capitalize()
        matching = [h for h in hands if h.handedness == want]
        return max(matching, key=lambda h: h.score) if matching else None
    if previous is not None:
        same = [h for h in hands if h.handedness == previous]
        if same:
            return max(same, key=lambda h: h.score)
    return max(hands, key=lambda h: h.score)


def _index_of(hands: Sequence[HandFeatures], hand: HandFeatures | None) -> int:
    return next((i for i, h in enumerate(hands) if h is hand), -1)


class Engine:
    def __init__(
        self,
        settings: Settings,
        sink: InputSink,
        screen: Callable[[], Rect],
        cursor_pos: Callable[[], tuple[int, int] | None] | None = None,
        system_double_click_ms: Callable[[], int] | int = 500,
        on_mode_change: Callable[[str], None] | None = None,
        dispatcher: Dispatcher | None = None,
        poses: PoseLibrary | None = None,
        shapes: Recognizer | None = None,
    ) -> None:
        self._shapes = shapes if shapes is not None else Recognizer(builtin_templates())
        self._suggester = Suggester(COMMON_WORDS)  # outlives rebuilds; session words live in memory only
        self._keyboard_return = "cursor"           # the mode Keyboard mode returns to
        self._letters = LetterRecognizer()           # Write mode's built-in letters
        self._lock = threading.RLock()
        self.dispatcher = dispatcher
        self._poses = poses if poses is not None else PoseLibrary({})
        self.sink = GuardedSink(sink)
        self._screen = screen
        self._cursor_pos = cursor_pos
        self._dbl = system_double_click_ms
        self._on_mode_change = on_mode_change
        self._last_seen: float | None = None
        self._last_label: str | None = None
        self._last_t = 0.0
        self._pending: Settings | None = None
        self._status = EngineStatus("cursor", "Cursor", "No hand", False, Pose.NONE.value, 0.0, "")
        self._build(settings, initial="paused" if settings.pause.start_paused else "cursor")

    def _double_click_ms(self) -> int:
        try:
            return int(self._dbl() if callable(self._dbl) else self._dbl)
        except Exception:  # pragma: no cover - defensive: platform query failed
            return 500

    def _build(self, settings: Settings, initial: str) -> None:
        self.settings = settings
        g = settings.gestures
        self.stabilizer = PoseStabilizer(g.confirm_frames)
        self.helper_stabilizer = PoseStabilizer(g.confirm_frames)
        self.pinches = ({"dominant": FingerPinches("dominant", g), "helper": FingerPinches("helper", g)}
                        if g.finger_pinches else {})
        self.motion = (MotionGestures("helper")
                       if g.motion_gestures and settings.tracking.two_hands else None)
        self._last_motion: tuple[str, float] | None = None  # (text, time) for the HUD
        self._queued_events: list[FingerEvent | MotionEvent | PoseEvent | DrawEvent] = []
        self.last_events: tuple[FingerEvent | MotionEvent | PoseEvent | DrawEvent, ...] = ()
        self.pause_gesture = PauseGesture(settings.pause)
        tr = settings.tracking
        self.roles = RoleTracker(tr.dominant_hand.capitalize(), g.hand_lost_ms / 1000.0) if tr.two_hands else None
        self.taught = ({"dominant": TaughtPoseDetector("dominant", self._poses),
                        "helper": TaughtPoseDetector("helper", self._poses)}
                       if g.taught_poses and self._poses else {})
        self.menu = (ModeMenu(g.mode_menu_hold_ms, settings.pause.still_max)
                     if g.mode_menu and tr.two_hands else None)
        dbl = self._double_click_ms()
        self.modes = ModeManager({"cursor": CursorMode(settings, dbl, self._cursor_pos),
                                  "presenter": PresenterMode(settings, dbl, self._cursor_pos),
                                  "draw": DrawMode(settings, self._shapes),
                                  "keyboard": KeyboardMode(settings, self._suggester),
                                  "write": WriteMode(settings, self._letters)}, initial=initial)

    # ------------------------------------------------------------------ control
    def update_settings(self, settings: Settings) -> None:
        """Apply new settings without cutting short a gesture the user is making.

        UI-only changes are just stored. Changes the gesture engine uses rebuild it, but
        never in the middle of a pinch or drag: dragging a settings slider with Curzor
        itself must not release the drag. Those wait until the gesture ends.
        """
        with self._lock:
            if replace(settings, ui=self.settings.ui) == self.settings:
                self.settings = settings
                if self._pending is not None:
                    self._pending = settings
                return
            if self.modes.current.busy():
                self._pending = settings
                log.info("Settings change deferred until the current gesture ends")
                return
            self._rebuild(settings)

    def _rebuild(self, settings: Settings) -> None:
        self._pending = None
        name = self.modes.current_name
        resume_to = self.modes.resume_to
        self._send(self.modes.current.exit(self._last_t))
        self.sink.release_all()
        cancelled = self._cancel_pinches()
        self._build(settings, initial=name)
        self._queued_events = cancelled  # delivered with the next frame
        self.modes.resume_to = resume_to

    def _cancel_pinches(self) -> list[FingerEvent]:
        out: list[FingerEvent] = []
        for fp in getattr(self, "pinches", {}).values():
            out += fp.cancel()
        return out

    def set_bindings(self, bindings: BindingSet) -> None:
        with self._lock:
            if self.dispatcher is not None:
                self.dispatcher.bindings = bindings
                self.dispatcher.reset()

    def set_poses(self, poses: PoseLibrary) -> None:
        """New taught poses (after teaching): takes effect at once, without a gesture rebuild."""
        with self._lock:
            self._poses = poses
            g = self.settings.gestures
            self.taught = ({"dominant": TaughtPoseDetector("dominant", poses),
                            "helper": TaughtPoseDetector("helper", poses)} if g.taught_poses and poses else {})

    def set_shapes(self, shapes: Recognizer) -> None:
        """New shape templates (after recording one): used from the next stroke on."""
        with self._lock:
            self._shapes = shapes
            draw = self.modes.modes.get("draw")
            if isinstance(draw, DrawMode):
                draw.recognizer = shapes

    def capture_strokes(self, on: bool) -> None:
        """Shape recording: Draw mode keeps finished strokes (status.captured_*) and runs nothing."""
        with self._lock:
            draw = self.modes.modes.get("draw")
            if isinstance(draw, DrawMode):
                draw.capture_only = on

    def set_mode(self, name: str, t: float | None = None) -> None:
        """Switch to a mode by name (tray menu). Choosing a mode while paused also resumes."""
        with self._lock:
            if name not in self.modes.modes:
                raise KeyError(name)
            if name != self.modes.current_name:
                self._change_mode(name, self._last_t if t is None else t)

    def set_paused(self, paused: bool, t: float | None = None) -> None:
        with self._lock:
            if paused != self.modes.paused:
                self._toggle(self._last_t if t is None else t)

    def toggle_pause(self, t: float | None = None) -> None:
        with self._lock:
            self._toggle(self._last_t if t is None else t)

    @property
    def paused(self) -> bool:
        with self._lock:
            return self.modes.paused

    def shutdown(self) -> None:
        """Release everything. Safe to call more than once."""
        with self._lock:
            try:
                self._send(self.modes.current.exit(self._last_t))
            finally:
                self.sink.release_all()
                ended = self._queued_events + self._cancel_pinches()
                self._queued_events = []
                if ended:  # nothing more will be processed: report them now
                    self.last_events = tuple(ended)
                if self._pending is not None:
                    self._rebuild(self._pending)  # nothing is held now, so apply it

    def _toggle(self, t: float) -> None:
        self._after_switch(self.modes.toggle_pause(t))

    def _change_mode(self, name: str, t: float) -> None:
        cur = self.modes.current_name
        if name == "keyboard" and cur != "keyboard":
            self._keyboard_return = cur if cur != "paused" else "cursor"
        self._after_switch(self.modes.switch(name, t))

    def _run_mode_command(self, name: str, t: float) -> None:
        """A bound ``mode.<name>`` command. ``keyboard`` toggles the keyboard."""
        if name != "keyboard":
            return
        if self.modes.current_name == "keyboard":
            self._change_mode(self._keyboard_return, t)
        else:
            self._change_mode("keyboard", t)

    def _dispatch(self, actions: list[Action], t: float) -> None:
        """Send what the bindings produced; mode commands are handled here and never sent."""
        mode_cmds = [a for a in actions if isinstance(a, SystemCommand) and a.name == "mode"]
        self._send([a for a in actions if not (isinstance(a, SystemCommand) and a.name == "mode")])
        for a in mode_cmds:
            self._run_mode_command(a.arg, t)

    def _after_switch(self, actions: list[Action]) -> None:
        self._send(actions)
        self.sink.release_all()
        if self.menu is not None:
            self.menu.close()  # not reset(): the fist that chose a mode must not become knob steps
        self.stabilizer.reset()
        self.helper_stabilizer.reset()
        if self.dispatcher is not None:
            self.dispatcher.reset()
        self._queued_events += self._cancel_pinches()  # a pinch held across a pause never completes as a tap
        if self.motion is not None:
            self.motion.reset()
        for det in self.taught.values():
            det.reset()
        log.info("Mode -> %s", self.modes.current_name)
        if self._on_mode_change is not None:
            try:
                self._on_mode_change(self.modes.current_name)
            except Exception:  # never let a UI callback break the engine
                log.exception("mode-change callback failed")

    def _send(self, actions: Sequence[Action]) -> None:
        if actions:
            self.sink.send(actions)

    # --------------------------------------------------------------- per frame
    def process(self, observations: Sequence[HandObservation], t: float) -> EngineStatus:
        with self._lock:
            try:
                return self._process(observations, t)
            except Exception:
                # Never leave a button held because of a bug; then let the caller log it.
                self.sink.release_all()
                raise

    def _process(self, observations: Sequence[HandObservation], t: float) -> EngineStatus:
        s = self.settings
        self._last_t = t
        feats = [HandFeatures.from_observation(o, s.camera.mirror, s.tracking.swap_handedness) for o in observations]
        helper: HandFeatures | None = None
        if self.roles is not None:
            roles = self.roles.update(feats, t)
            hand, helper = roles.dominant, roles.helper
        else:
            hand = select_hand(feats, s.tracking.control_hand, self._last_label)
        if hand is not None:
            self._last_seen = t
            self._last_label = hand.handedness
        lost = hand is None and (self._last_seen is None or (t - self._last_seen) * 1000.0 >= s.gestures.hand_lost_ms)

        g = s.gestures
        if hand is not None:
            pose = self.stabilizer.update(classify_pose(hand, g.extend_ratio, g.fold_ratio, s.pause.spread_min))
        elif lost:
            self.stabilizer.reset()
            pose = Pose.NONE
        else:
            pose = self.stabilizer.stable  # brief gap: keep the last confirmed pose

        if helper is not None:  # a helper that vanishes resets at once: a stale pose must not linger
            helper_pose = self.helper_stabilizer.update(
                classify_pose(helper, g.extend_ratio, g.fold_ratio, s.pause.spread_min))
        else:
            self.helper_stabilizer.reset()
            helper_pose = Pose.NONE

        choice = None
        if self.menu is not None:
            if self.modes.paused:
                self.menu.reset()
            else:
                choice = self.menu.update(helper, helper_pose, t)

        events = self._queued_events
        self._queued_events = []
        if self.pinches and not self.modes.paused:  # (motion gestures follow below)
            events += self.pinches["dominant"].update(hand, t)
            events += self.pinches["helper"].update(helper, t)
        if self.taught and not self.modes.paused:
            events += self.taught["dominant"].update(hand, t)
            if self.roles is not None:
                events += self.taught["helper"].update(helper, t)
        if self.motion is not None and not self.modes.paused:
            moved = self.motion.update(helper, helper_pose, t)
            if moved:
                self._last_motion = (moved[-1].kind.replace("_", " "), t)
            events += moved
        if self.menu is not None and self.menu.blocking:  # the helper is driving the menu
            events = [e for e in events if e.role != "helper" or getattr(e, "kind", "") == "cancel"]
        self.last_events = tuple(events)

        if lost:
            self.pause_gesture.reset()
            self._last_label = None
        elif self.pause_gesture.update(hand, pose, t):
            self._toggle(t)

        others = tuple(h for h in feats if h is not hand)
        ctx = FrameContext(t=t, hand=hand, pose=pose, lost=lost, screen=self._screen(), other_hands=others,
                           helper=helper, helper_pose=helper_pose, events=self.last_events)
        self._send(self.modes.current.update(ctx))
        kbd = self.modes.current
        if isinstance(kbd, KeyboardMode) and kbd.kb.close_requested:
            kbd.kb.close_requested = False
            self._change_mode(self._keyboard_return, t)
        drawn = self.modes.current.take_events()
        if drawn:
            self.last_events = self.last_events + tuple(drawn)
        menu_open = self.menu is not None and self.menu.open
        if self.dispatcher is not None and not menu_open:
            if self.modes.current_name in ("cursor", "draw", "keyboard", "write"):
                self._dispatch(self.dispatcher.handle(self.last_events, t), t)
            elif self.modes.current_name == "presenter":
                self._dispatch(self.dispatcher.handle(self.last_events, t, profile=PRESENTER_PROFILE), t)
        if choice == "pause":
            self._toggle(t)
        elif choice is not None and choice != self.modes.current_name:
            self._change_mode(choice, t)
        if lost:
            self.sink.release_all()

        if self._pending is not None and not self.modes.current.busy():
            self._rebuild(self._pending)

        mode = self.modes.current
        self._status = EngineStatus(
            mode=mode.name,
            mode_title=mode.title,
            gesture=mode.status(),
            hand_present=hand is not None,
            pose=pose.value,
            pause_progress=self.pause_gesture.progress(t),
            handedness=hand.handedness if hand is not None else "",
            two_hands=self.roles is not None,
            helper_present=helper is not None,
            helper_pose=helper_pose.value,
            dominant_pinch=self.pinches["dominant"].held or "" if self.pinches else "",
            helper_pinch=self.pinches["helper"].held or "" if self.pinches else "",
            command_prompt=self.dispatcher.prompt if self.dispatcher is not None else "",
            profile=self.dispatcher.profile_name if self.dispatcher is not None else "",
            last_shape=mode.shown_result(t) if isinstance(mode, (DrawMode, WriteMode)) else "",
            stroke=tuple(mode.stroke[::2]) if isinstance(mode, (DrawMode, WriteMode)) else (),
            captured_id=self.modes.modes["draw"].captured[0],
            captured_stroke=self.modes.modes["draw"].captured[1],
            menu_open=menu_open and self.menu is not None and self.menu.open,
            menu_highlight=self.menu.highlight if self.menu is not None else "",
            menu_progress=self.menu.progress(t) if self.menu is not None and not self.modes.paused else 0.0,
            last_motion=self._last_motion[0] if self._last_motion and t - self._last_motion[1] <= 1.0 else "",
            keyboard=mode.view(t) if isinstance(mode, KeyboardMode) else None,
            dwell_progress=mode.dwell_progress(t) if isinstance(mode, CursorMode) else 0.0,
            clicks=self.modes.modes["cursor"].clicks,
            right_clicks=self.modes.modes["cursor"].right_clicks,
            dominant_index=_index_of(feats, hand),
            helper_index=_index_of(feats, helper),
        )
        return self._status

    @property
    def status(self) -> EngineStatus:
        with self._lock:
            return self._status
