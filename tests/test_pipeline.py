"""The threaded loop with a fake camera and the real tracker."""

import threading
import time

import numpy as np
import pytest

from curzor import paths
from curzor.actions import RecordingSink
from curzor.config import Settings
from curzor.cursor.mapper import Rect
from curzor.engine import Engine


class FakeCamera:
    def __init__(self, *a, **k):
        self.error = None
        self.seq = 0
        self.closed = False

    def open(self):
        pass

    def latest(self, after_seq, timeout=1.0):
        time.sleep(1 / 60)
        self.seq += 1
        return self.seq, time.monotonic(), np.zeros((480, 640, 3), dtype=np.uint8)

    def close(self):
        self.closed = True


def test_pipeline_runs_reports_and_stops(monkeypatch):
    pytest.importorskip("mediapipe")
    import curzor.pipeline as pl

    try:
        from curzor.tracker import HandTracker

        HandTracker(paths.model_path()).close()
    except OSError as exc:
        pytest.skip(f"mediapipe native library unavailable: {exc}")
    monkeypatch.setattr(pl, "Camera", FakeCamera)
    engine = Engine(Settings(), RecordingSink(), screen=lambda: Rect(0, 0, 800, 600))
    reports, errors = [], []
    got = threading.Event()

    def on_report(r):
        reports.append(r)
        if len(reports) >= 5:
            got.set()

    p = pl.Pipeline(Settings(), engine, paths.model_path(), on_report, errors.append)
    p.start()
    assert got.wait(20), errors
    p.apply_settings(Settings().with_value("tracking", "num_hands", 2))  # forces a loop restart
    n = len(reports)
    deadline = time.time() + 20
    while len(reports) < n + 5 and time.time() < deadline:
        time.sleep(0.05)
    p.stop()
    assert not p.running and not errors
    assert len(reports) >= n + 5
    assert all(not r.status.hand_present for r in reports)
    assert reports[-1].fps > 0


def test_pipeline_reports_camera_error(monkeypatch):
    import curzor.pipeline as pl
    from curzor.capture import CameraError

    class Broken(FakeCamera):
        def open(self):
            raise CameraError("no camera")

    monkeypatch.setattr(pl, "Camera", Broken)
    errors = []
    engine = Engine(Settings(), RecordingSink(), screen=lambda: Rect(0, 0, 800, 600))
    p = pl.Pipeline(Settings(), engine, paths.model_path(), lambda r: None, errors.append)
    p.start()
    p._thread.join(10)
    assert errors == ["no camera"]
