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

from curzor.actions import Action, GuardedSink, InputSink
from curzor.config import Settings
from curzor.cursor.mapper import Rect
from curzor.cursor_mode import CursorMode
from curzor.gestures.pause import PauseGesture
from curzor.gestures.pose import Pose, PoseStabilizer, classify_pose
from curzor.hand import HandFeatures, HandObservation
from curzor.modes import FrameContext, ModeManager
from curzor.roles import RoleTracker

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class EngineStatus:
    mode: str
    mode_title: str
    gesture: str
    hand_present: bool
    pose: str
    pause_progress: float
    handedness: str
    helper_present: bool = False
    helper_pose: str = Pose.NONE.value
    cursor_wrist: tuple[float, float] | None = None  # mirror-corrected image coords, for the preview
    helper_wrist: tuple[float, float] | None = None


def _wrist(h: HandFeatures | None) -> tuple[float, float] | None:
    if h is None:
        return None
    x, y = h.norm_points[0]
    return float(x), float(y)


class Engine:
    def __init__(
        self,
        settings: Settings,
        sink: InputSink,
        screen: Callable[[], Rect],
        cursor_pos: Callable[[], tuple[int, int] | None] | None = None,
        system_double_click_ms: Callable[[], int] | int = 500,
        on_mode_change: Callable[[str], None] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self.sink = GuardedSink(sink)
        self._screen = screen
        self._cursor_pos = cursor_pos
        self._dbl = system_double_click_ms
        self._on_mode_change = on_mode_change
        self._last_seen: float | None = None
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
        self.roles = RoleTracker(settings.tracking.dominant_hand, g.confirm_frames)
        self.pause_gesture = PauseGesture(settings.pause)
        cursor = CursorMode(settings, self._double_click_ms(), self._cursor_pos)
        self.modes = ModeManager({"cursor": cursor}, initial=initial)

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
        self._build(settings, initial=name)
        self.modes.resume_to = resume_to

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
                if self._pending is not None:
                    self._rebuild(self._pending)  # nothing is held now, so apply it

    def _toggle(self, t: float) -> None:
        actions = self.modes.toggle_pause(t)
        self._send(actions)
        self.sink.release_all()
        self.stabilizer.reset()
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
        roles = self.roles.update(feats)
        hand, helper = roles.dominant, roles.helper
        if hand is not None:
            self._last_seen = t
        lost = hand is None and (self._last_seen is None or (t - self._last_seen) * 1000.0 >= s.gestures.hand_lost_ms)

        g = s.gestures
        if hand is not None:
            pose = self.stabilizer.update(classify_pose(hand, g.extend_ratio, g.fold_ratio, s.pause.spread_min))
        elif lost:
            self.stabilizer.reset()
            pose = Pose.NONE
        else:
            pose = self.stabilizer.stable  # brief gap: keep the last confirmed pose

        if helper is not None:
            helper_pose = self.helper_stabilizer.update(
                classify_pose(helper, g.extend_ratio, g.fold_ratio, s.pause.spread_min))
        else:
            self.helper_stabilizer.reset()
            helper_pose = Pose.NONE

        if lost:
            self.pause_gesture.reset()
            self.roles.reset()
        elif self.pause_gesture.update(hand, pose, t):
            self._toggle(t)

        ctx = FrameContext(t=t, hand=hand, pose=pose, lost=lost, screen=self._screen(),
                           helper=helper, helper_pose=helper_pose)
        self._send(self.modes.current.update(ctx))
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
            helper_present=helper is not None,
            helper_pose=helper_pose.value,
            cursor_wrist=_wrist(hand),
            helper_wrist=_wrist(helper),
        )
        return self._status

    @property
    def status(self) -> EngineStatus:
        with self._lock:
            return self._status
