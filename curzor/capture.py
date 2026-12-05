"""Webcam capture on its own thread, always keeping only the newest frame.

Tracking the newest frame (and dropping stale ones) keeps latency low: if processing is
briefly slower than the camera, Curzor skips frames instead of falling behind.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections import deque

import numpy as np

log = logging.getLogger(__name__)

CAMERA_HELP = (
    "Curzor could not open the camera. Check that no other app (Teams, Zoom, Camera) is using it, "
    "and that Windows allows desktop apps to use the camera: Settings > Privacy & security > Camera > "
    "'Let desktop apps access your camera' must be On."
)


class CameraError(RuntimeError):
    pass


PROBE_S = 1.0          # how long "auto" measures a backend's real frame rate
GOOD_ENOUGH = 0.75
CLEARLY_FASTER = 1.1  # an earlier backend needs 10 % more new images to be reopened over the open one     # a backend delivering this share of the asked-for fps is kept without trying others
AUTO_ORDER = ("media_foundation", "directshow")  # Windows "auto": tried in this order
_chosen: dict[tuple, str] = {}  # (index, width, height, fps) -> backend that won the probe, this run


def same_image(a: np.ndarray | None, b: np.ndarray | None) -> bool:
    """True when b is a repeat of a. Some drivers hand out every image twice; a sparse sample of
    pixels is enough to tell (a real new image always differs somewhere through sensor noise)."""
    if a is None or b is None or a.shape != b.shape:
        return False
    return np.array_equal(a[::7, ::7], b[::7, ::7]) and np.array_equal(a[3::11, 5::11], b[3::11, 5::11])


def measure_fps(cap, seconds: float = PROBE_S) -> float:
    """New images actually delivered per second (cameras often report 30 but send 15, and some
    drivers send each image twice, so repeats are not counted)."""
    n, start, prev = 0, time.perf_counter(), None
    while time.perf_counter() - start < seconds:
        ok, frame = cap.read()
        if ok and frame is not None:
            if not same_image(prev, frame):
                n += 1
            prev = frame
    elapsed = time.perf_counter() - start
    return n / elapsed if elapsed > 0 else 0.0


def choose_capture(candidates, open_fn, measure_fn, want_fps: float, probe: bool, key=None):
    """Open the first backend that works; when probing, keep the fastest unless the first is good enough.

    Only one backend holds the camera at a time: on some webcams opening a second driver while the
    first is open stops the first for good. Each one is closed before the next is tried, and the
    winner is opened again if it isn't the one still open. An earlier backend wins only when it
    was clearly faster (CLEARLY_FASTER); on a near tie the one still open is kept, so nothing reopens.

    Returns (capture, backend name) or (None, "").
    """
    if probe and key in _chosen and _chosen[key] in candidates:
        candidates = [_chosen[key]] + [c for c in candidates if c != _chosen[key]]
        probe = False  # this camera was measured earlier in this run
    current, current_name = None, ""           # the one capture open right now
    best_name, best_fps = "", -1.0
    tried: list[str] = []
    for name in candidates:
        if current is not None:
            current.release()
            current = None
        cap = open_fn(name)
        if cap is None:
            continue
        if not probe:
            return cap, name
        tried.append(name)
        fps = measure_fn(cap)
        log.info("Camera backend %s delivers %.1f new images a second (asked for %d)", name, fps, want_fps)
        current, current_name = cap, name
        if not best_fps > fps * CLEARLY_FASTER:  # the earlier best is not clearly faster: take this one
            best_name, best_fps = name, fps
        if best_fps >= GOOD_ENOUGH * want_fps:
            break
    if current is not None and current_name != best_name:
        current.release()
        current = None
        cap = open_fn(best_name)
        if cap is not None:
            current, current_name = cap, best_name
        else:  # the winner wouldn't open again: fall back to any other that does
            for name in tried:
                if name != best_name and (cap := open_fn(name)) is not None:
                    current, current_name = cap, name
                    break
    if current is not None and key is not None:
        _chosen[key] = current_name
    return current, current_name


class Camera:
    def __init__(self, index: int, width: int, height: int, fps: int) -> None:
        self.index, self.width, self.height, self.fps = index, width, height, fps
        self._cap = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._cond = threading.Condition()
        self._frame: np.ndarray | None = None
        self._frame_t = 0.0
        self._seq = 0
        self._times: deque[float] = deque(maxlen=61)  # arrival times of the last new images
        self.error: str | None = None
        self.backend = ""

    def _open_with(self, backend: str):
        """Open and configure the camera with one backend; None if it can't deliver a frame."""
        import cv2

        api = {"directshow": cv2.CAP_DSHOW, "media_foundation": cv2.CAP_MSMF}.get(backend, cv2.CAP_ANY)
        cap = cv2.VideoCapture(self.index, api)
        if not cap.isOpened():
            cap.release()
            return None
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        ok, frame = cap.read()
        if not ok or frame is None:
            cap.release()
            return None
        return cap

    def open(self, backend: str = "auto") -> None:
        if sys.platform == "win32":
            candidates = list(AUTO_ORDER) if backend == "auto" else [backend]
        else:
            candidates = ["any"]
        cap, name = choose_capture(candidates, self._open_with, measure_fps, self.fps,
                                   probe=backend == "auto" and sys.platform == "win32",
                                   key=(self.index, self.width, self.height, self.fps))
        if cap is None and sys.platform == "win32" and backend != "auto":
            cap, name = choose_capture(["any"], self._open_with, measure_fps, self.fps, probe=False)
        if cap is None:
            raise CameraError(CAMERA_HELP)
        import cv2

        self._cap = cap
        self.backend = name
        log.info("Camera %d opened at %dx%d with %s", self.index, int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                 int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)), name)
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="curzor-camera", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        failures = 0
        while not self._stop.is_set():
            ok, frame = self._cap.read()
            if not ok or frame is None:
                failures += 1
                if failures >= 50:
                    self.error = "The camera stopped sending images (was it unplugged?)."
                    log.error(self.error)
                    with self._cond:
                        self._cond.notify_all()
                    return
                time.sleep(0.02)
                continue
            failures = 0
            if same_image(self._frame, frame):
                continue  # a repeat of the last image: tracking it again only costs CPU
            with self._cond:
                self._frame = frame
                self._frame_t = time.perf_counter()
                self._times.append(self._frame_t)
                self._seq += 1
                self._cond.notify_all()

    @property
    def camera_fps(self) -> float:
        """New images per second over the last couple of seconds (repeats not counted)."""
        with self._cond:
            ts = list(self._times)
        if len(ts) < 2 or ts[-1] <= ts[0]:
            return 0.0
        return (len(ts) - 1) / (ts[-1] - ts[0])

    def latest(self, after_seq: int, timeout: float = 1.0) -> tuple[int, float, np.ndarray] | None:
        """Wait for a frame newer than ``after_seq``. Returns (seq, capture_time, BGR frame)."""
        with self._cond:
            if not self._cond.wait_for(lambda: self._seq > after_seq or self._stop.is_set() or self.error,
                                       timeout=timeout):
                return None
            if self._seq <= after_seq or self._frame is None:
                return None
            return self._seq, self._frame_t, self._frame

    def close(self) -> None:
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
        if self._cap is not None:
            self._cap.release()
            self._cap = None
