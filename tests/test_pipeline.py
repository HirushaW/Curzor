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

    def open(self, backend="auto"):
        pass

    def latest(self, after_seq, timeout=1.0):
        time.sleep(1 / 60)
        self.seq += 1
        return self.seq, time.perf_counter(), np.zeros((480, 640, 3), dtype=np.uint8)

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
        def open(self, backend="auto"):
            raise CameraError("no camera")

    monkeypatch.setattr(pl, "Camera", Broken)
    errors = []
    engine = Engine(Settings(), RecordingSink(), screen=lambda: Rect(0, 0, 800, 600))
    p = pl.Pipeline(Settings(), engine, paths.model_path(), lambda r: None, errors.append)
    p.start()
    p._thread.join(10)
    assert errors == ["no camera"]


def test_start_after_timed_out_stop_does_not_revive_old_thread(monkeypatch):
    pytest.importorskip("mediapipe")
    import curzor.pipeline as pl

    release = threading.Event()
    opened = []

    class SlowCamera(FakeCamera):
        def open(self, backend="auto"):
            opened.append(self)
            if len(opened) == 1:
                release.wait(10)  # a very slow first camera open

    monkeypatch.setattr(pl, "Camera", SlowCamera)
    monkeypatch.setattr(pl.Pipeline, "STOP_TIMEOUT_S", 0.2)
    engine = Engine(Settings(), RecordingSink(), screen=lambda: Rect(0, 0, 800, 600))
    errors = []
    p = pl.Pipeline(Settings(), engine, paths.model_path(), lambda r: None, errors.append)
    p.start()
    deadline = time.time() + 5
    while not opened and time.time() < deadline:
        time.sleep(0.01)
    old = p._thread
    p.stop()  # times out: the old thread is still inside open()
    assert old.is_alive()
    p.start()  # must not clear the old run's stop flag
    assert not p.running and errors  # refused with a message while the old run closes
    release.set()
    old.join(5)
    assert not old.is_alive()  # the old run ended instead of carrying on
    assert len(opened) == 1
    errors.clear()
    p.start()  # once it has closed, starting works again
    assert p.running
    p.stop()
    assert not errors


def test_two_hand_mode_asks_the_tracker_for_two_hands_and_eco_for_one(monkeypatch):
    import curzor.pipeline as pl
    import curzor.tracker as tracker_module

    asked = []
    seen = threading.Event()

    class FakeTracker:
        def __init__(self, model_path, num_hands=1, **kwargs):
            asked.append(num_hands)
            seen.set()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

        def detect(self, rgb, timestamp_ms):
            return []

    monkeypatch.setattr(pl, "Camera", FakeCamera)
    monkeypatch.setattr(tracker_module, "HandTracker", FakeTracker)
    errors = []
    engine = Engine(Settings(), RecordingSink(), screen=lambda: Rect(0, 0, 800, 600))
    p = pl.Pipeline(Settings(), engine, paths.model_path(), lambda r: None, errors.append)
    p.start()
    try:
        for settings in (
            Settings().with_value("tracking", "two_hands", True),
            Settings().with_value("tracking", "two_hands", True).with_value("tracking", "eco_one_hand", True),
        ):
            assert seen.wait(10)
            seen.clear()
            p.apply_settings(settings)  # a tracking change restarts the loop with a new tracker
        assert seen.wait(10)
    finally:
        p.stop()
    assert asked == [1, 2, 1] and not errors
    assert engine.roles is not None
