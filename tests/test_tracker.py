"""Real MediaPipe Hand Landmarker (skipped when mediapipe or its native libraries are unavailable)."""

import numpy as np
import pytest

from curzor import paths


@pytest.fixture(scope="module")
def tracker():
    pytest.importorskip("mediapipe")
    from curzor.tracker import HandTracker

    try:
        tr = HandTracker(paths.model_path(), num_hands=2)
    except OSError as exc:  # e.g. missing system GL libraries on a headless Linux box
        pytest.skip(f"mediapipe native library unavailable: {exc}")
    yield tr
    tr.close()


def test_bundled_model_is_the_pinned_file():
    assert paths.verify_model(paths.model_path()) is None


def test_blank_image_has_no_hands_and_repeated_timestamps_are_safe(tracker):
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    assert tracker.detect(img, 1000) == []
    assert tracker.detect(img, 1000) == []  # mediapipe itself would raise on a repeated timestamp
    assert tracker.detect(img, 5) == []     # and on one that goes backwards


def test_rejects_wrong_image_format(tracker):
    with pytest.raises(ValueError):
        tracker.detect(np.zeros((480, 640), dtype=np.uint8), 2000)
    with pytest.raises(ValueError):
        tracker.detect(np.zeros((480, 640, 3), dtype=np.float32), 2001)


def test_missing_model_file(tmp_path):
    pytest.importorskip("mediapipe")
    from curzor.tracker import HandTracker

    with pytest.raises(FileNotFoundError):
        HandTracker(tmp_path / "missing.task")
