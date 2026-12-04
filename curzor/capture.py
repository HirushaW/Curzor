"""Webcam capture on its own thread, always keeping only the newest frame.

Tracking the newest frame (and dropping stale ones) keeps latency low: if processing is
briefly slower than the camera, Curzor skips frames instead of falling behind.
"""

from __future__ import annotations

import logging
import sys
import threading
import time

import numpy as np

log = logging.getLogger(__name__)

CAMERA_HELP = (
    "Curzor could not open the camera. Check that no other app (Teams, Zoom, Camera) is using it, "
    "and that Windows allows desktop apps to use the camera: Settings > Privacy & security > Camera > "
    "'Let desktop apps access your camera' must be On."
)


class CameraError(RuntimeError):
    pass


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
        self.error: str | None = None

    def open(self) -> None:
        import cv2

        # DirectShow opens much faster than the default Media Foundation backend on most webcams.
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        cap = cv2.VideoCapture(self.index, backend)
        if not cap.isOpened() and backend != cv2.CAP_ANY:
            cap.release()
            cap = cv2.VideoCapture(self.index, cv2.CAP_ANY)
        if not cap.isOpened():
            cap.release()
            raise CameraError(CAMERA_HELP)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        ok, frame = cap.read()
        if not ok or frame is None:
            cap.release()
            raise CameraError(CAMERA_HELP)
        self._cap = cap
        log.info("Camera %d opened at %dx%d", self.index, frame.shape[1], frame.shape[0])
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
            with self._cond:
                self._frame = frame
                self._frame_t = time.monotonic()
                self._seq += 1
                self._cond.notify_all()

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
