"""The processing loop: camera -> hand tracker -> engine -> mouse, on a background thread."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from curzor.capture import Camera, CameraError
from curzor.config import Settings, tracked_hands
from curzor.engine import Engine, EngineStatus
from curzor.hand import HandObservation

log = logging.getLogger(__name__)


@dataclass
class FrameReport:
    """What the UI shows: status, fps, the hands, and (only when a preview is open) the frame."""

    status: EngineStatus
    fps: float
    latency_ms: float
    frame: np.ndarray | None = None
    hands: list[HandObservation] = field(default_factory=list)
    camera_fps: float = 0.0  # new images the camera really delivers per second


LOW_LIGHT_FPS = 20.0  # below this the webcam is usually stretching its exposure in dim light
LOW_LIGHT_HINT = ("The camera sends only {fps:.0f} images a second, usually because the room is dim and it "
                  "exposes longer. More light on your hand gives 30 and a smoother cursor.")


def low_light_hint(camera_fps: float) -> str:
    return LOW_LIGHT_HINT.format(fps=camera_fps) if 0 < camera_fps < LOW_LIGHT_FPS else ""


ECO_AFTER_S = 3.0


class IdleThrottle:
    """Eco mode: after ``after_s`` without a hand, process at most ``idle_fps`` frames a second."""

    def __init__(self, enabled: bool, idle_fps: int, after_s: float = ECO_AFTER_S) -> None:
        self.enabled = enabled
        self.interval = 1.0 / max(1, idle_fps)
        self.after_s = after_s
        self._last_hand: float | None = None
        self._last_done: float | None = None

    def should_process(self, t: float) -> bool:
        if not self.enabled or self._last_done is None:
            return True
        if self._last_hand is None:
            self._last_hand = self._last_done  # idle time counts from the first frame
        if t - self._last_hand < self.after_s:
            return True
        return t - self._last_done >= self.interval - 1e-6

    def update(self, hand_present: bool, t: float) -> None:
        self._last_done = t
        if hand_present or self._last_hand is None:
            self._last_hand = t


class Pipeline:
    STOP_TIMEOUT_S = 5.0

    def __init__(
        self,
        settings: Settings,
        engine: Engine,
        model_path: Path,
        on_report: Callable[[FrameReport], None],
        on_error: Callable[[str], None],
    ) -> None:
        self.settings = settings
        self.engine = engine
        self.model_path = model_path
        self.on_report = on_report
        self.on_error = on_error
        self.want_frames = False  # set by the preview window
        self._thread: threading.Thread | None = None
        self._closing: threading.Thread | None = None  # a run whose stop() timed out
        # Each run gets its own stop flag, so starting a new run can never un-stop an old one.
        self._stop = threading.Event()
        self._restart = threading.Event()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        if self._closing is not None:
            self._closing.join(timeout=self.STOP_TIMEOUT_S)
            if self._closing.is_alive():
                self.on_error("The camera is still shutting down. Please try again in a moment.")
                return
            self._closing = None
        self._stop = stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(stop,), name="curzor-pipeline", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.STOP_TIMEOUT_S)
            if self._thread.is_alive():
                log.warning("Processing loop did not stop within %.0f s", self.STOP_TIMEOUT_S)
                self._closing = self._thread
            self._thread = None
        self.engine.shutdown()

    def apply_settings(self, settings: Settings) -> None:
        """Camera/tracker settings need a restart of the loop; the rest apply instantly."""
        old = self.settings
        self.settings = settings
        self.engine.update_settings(settings)
        if (old.camera, old.tracking) != (settings.camera, settings.tracking) and self.running:
            self._restart.set()

    def _run(self, stop: threading.Event) -> None:
        from curzor.tracker import HandTracker  # heavy import, keep it off the UI start-up path

        while not stop.is_set():
            self._restart.clear()
            s = self.settings
            camera = Camera(s.camera.index, s.camera.width, s.camera.height, s.camera.fps)
            try:
                camera.open(s.camera.backend)
            except CameraError as exc:
                if not stop.is_set():
                    self.on_error(str(exc))
                return
            if stop.is_set():  # stopped while the camera was opening
                camera.close()
                return
            try:
                with HandTracker(
                    self.model_path,
                    num_hands=tracked_hands(s.tracking),
                    min_detection_confidence=s.tracking.min_detection_confidence,
                    min_presence_confidence=s.tracking.min_presence_confidence,
                    min_tracking_confidence=s.tracking.min_tracking_confidence,
                ) as tracker:
                    self._loop(camera, tracker, stop)
            except Exception as exc:  # keep the app alive and tell the user
                log.exception("Processing loop failed")
                self.engine.shutdown()
                self.on_error(f"Tracking stopped because of an error: {exc}")
                return
            finally:
                camera.close()
                self.engine.shutdown()

    def _loop(self, camera: Camera, tracker, stop: threading.Event) -> None:
        import cv2

        seq = 0
        fps = 0.0
        tr = self.settings.tracking
        throttle = IdleThrottle(tr.eco_idle, tr.eco_idle_fps)
        last = time.perf_counter()
        t0 = last
        while not stop.is_set() and not self._restart.is_set():
            if camera.error:
                raise RuntimeError(camera.error)
            got = camera.latest(seq, timeout=1.0)
            if got is None:
                continue
            seq, cap_t, bgr = got
            if not throttle.should_process(cap_t):
                continue
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            hands = tracker.detect(rgb, int((cap_t - t0) * 1000))
            # The engine uses capture time so gesture timing matches what the camera saw.
            status = self.engine.process(hands, cap_t)
            throttle.update(status.hand_present or status.helper_present, cap_t)
            done = time.perf_counter()
            dt = done - last
            last = done
            if dt > 0:
                fps = 0.9 * fps + 0.1 * (1.0 / dt) if fps else 1.0 / dt
            report = FrameReport(status=status, fps=fps, latency_ms=(done - cap_t) * 1000.0, hands=hands,
                                 camera_fps=getattr(camera, "camera_fps", 0.0))
            if self.want_frames:
                report.frame = bgr
            self.on_report(report)
