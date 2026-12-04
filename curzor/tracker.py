"""MediaPipe Hand Landmarker wrapper (Tasks API, mediapipe 1.3.0).

Everything that touches the mediapipe API lives in this file so that an API change in a
future mediapipe release is a one-file fix. Verified against mediapipe 1.3.0 on 4 Dec 2026:

* ``vision.HandLandmarkerOptions(base_options, running_mode, num_hands,
  min_hand_detection_confidence, min_hand_presence_confidence, min_tracking_confidence)``
* ``HandLandmarker.detect_for_video(mp.Image, timestamp_ms)`` in VIDEO mode raises
  ``ValueError("Input timestamp must be monotonically increasing.")`` if a timestamp repeats,
  so timestamps are forced to strictly increase here.
* Handedness flips when the image is mirrored, so the tracker is always fed the
  un-mirrored camera frame; mirroring is applied later, to coordinates only.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np

from curzor.hand import HandObservation

log = logging.getLogger(__name__)


class HandTracker:
    def __init__(
        self,
        model_path: Path,
        num_hands: int = 1,
        min_detection_confidence: float = 0.5,
        min_presence_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
    ) -> None:
        # Imported lazily so the pure logic (and its tests) never needs mediapipe.
        import mediapipe as mp
        from mediapipe.tasks.python import vision
        from mediapipe.tasks.python.core.base_options import BaseOptions

        model_path = Path(model_path)
        if not model_path.is_file():
            raise FileNotFoundError(f"Hand model not found: {model_path}")
        self._mp = mp
        # Load the model from bytes we read ourselves: no path-encoding surprises
        # with non-ASCII Windows user folders, and never any download.
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=model_path.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=int(num_hands),
            min_hand_detection_confidence=float(min_detection_confidence),
            min_hand_presence_confidence=float(min_presence_confidence),
            min_tracking_confidence=float(min_tracking_confidence),
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._last_ts = -1

    def detect(self, rgb: np.ndarray, timestamp_ms: int) -> list[HandObservation]:
        """Detect hands in an RGB uint8 image (H, W, 3) of the un-mirrored camera frame."""
        if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8:
            raise ValueError("expected an RGB uint8 image of shape (H, W, 3)")
        ts = max(int(timestamp_ms), self._last_ts + 1)
        self._last_ts = ts
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        result = self._landmarker.detect_for_video(image, ts)
        return observations_from_result(result, width=rgb.shape[1], height=rgb.shape[0])

    def close(self) -> None:
        if self._landmarker is not None:
            self._landmarker.close()
            self._landmarker = None

    def __enter__(self) -> "HandTracker":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


def observations_from_result(result: Any, width: int, height: int) -> list[HandObservation]:
    """Convert a HandLandmarkerResult into HandObservations."""
    hands: list[HandObservation] = []
    for i, landmarks in enumerate(result.hand_landmarks):
        arr = np.array([[p.x, p.y, p.z] for p in landmarks], dtype=np.float64)
        label, score = "Unknown", 0.0
        if i < len(result.handedness) and result.handedness[i]:
            cat = result.handedness[i][0]
            label = cat.category_name or "Unknown"
            score = float(cat.score or 0.0)
        if arr.shape != (21, 3) or not np.all(np.isfinite(arr)):
            log.debug("Skipping malformed hand result")
            continue
        hands.append(HandObservation(arr, label, score, width, height))
    return hands
