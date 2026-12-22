"""Camera driver choice — docs/phase-e/camera-driver.md."""

import os

import pytest

import curzor.capture as cap_mod
from curzor.capture import choose_capture


class FakeCap:
    def __init__(self, name):
        self.name, self.released = name, False

    def release(self):
        self.released = True


def run(rates, opens=None, probe=True, key=None, want=30):
    opened = []

    def open_fn(name):
        if opens is not None and name not in opens:
            return None
        c = FakeCap(name)
        opened.append(c)
        return c

    cap, name = choose_capture(list(rates), open_fn, lambda c: rates[c.name], want, probe=probe, key=key)
    return cap, name, opened


def test_a_fast_first_backend_is_kept_without_trying_others():
    cap, name, opened = run({"directshow": 29.5, "media_foundation": 30.0})
    assert name == "directshow" and [c.name for c in opened] == ["directshow"]


def test_a_slow_first_backend_loses_to_a_faster_one_and_is_closed():
    cap, name, opened = run({"directshow": 15.0, "media_foundation": 30.0})
    assert name == "media_foundation" and cap is opened[1]
    assert opened[0].released and not opened[1].released


def test_when_all_are_slow_the_clearly_fastest_is_opened_again():
    cap, name, opened = run({"directshow": 15.0, "media_foundation": 12.0})
    assert name == "directshow" and [c.name for c in opened] == ["directshow", "media_foundation", "directshow"]
    assert cap is opened[2] and opened[0].released and opened[1].released and not cap.released


def test_never_two_backends_open_at_once_and_a_tie_keeps_the_open_one():
    open_now = []
    log = []

    class Cap:
        def __init__(self, name):
            self.name = name

        def release(self):
            open_now.remove(self)

    def open_fn(name):
        assert not open_now, "a second backend was opened while another held the camera"
        c = Cap(name)
        open_now.append(c)
        log.append(name)
        return c

    rates = {"media_foundation": 15.8, "directshow": 14.9}  # the laptop webcam in evening light
    cap, name = choose_capture(list(rates), open_fn, lambda c: rates[c.name], 30, probe=True)
    assert name == "directshow" and log == ["media_foundation", "directshow"] and open_now == [cap]


def test_if_the_winner_will_not_reopen_another_is_used():
    calls = []

    def open_fn(name):
        calls.append(name)
        if name == "directshow" and calls.count("directshow") > 1:
            return None
        return FakeCap(name)

    rates = {"directshow": 20.0, "media_foundation": 10.0}
    cap, name = choose_capture(list(rates), open_fn, lambda c: rates[c.name], 30, probe=True)
    assert name == "media_foundation" and cap is not None


def test_a_backend_that_fails_to_open_is_skipped_and_none_left_means_none():
    cap, name, _ = run({"directshow": 15.0, "media_foundation": 30.0}, opens={"media_foundation"})
    assert name == "media_foundation"
    cap, name, _ = run({"directshow": 15.0}, opens=set())
    assert cap is None and name == ""


def test_no_probe_takes_the_first_that_opens():
    cap, name, opened = run({"directshow": 1.0, "media_foundation": 30.0}, probe=False)
    assert name == "directshow" and len(opened) == 1


def test_the_winner_is_remembered_for_restarts():
    cap_mod._chosen.clear()
    key = (0, 640, 480, 30)
    run({"directshow": 15.0, "media_foundation": 30.0}, key=key)
    cap, name, opened = run({"directshow": 15.0, "media_foundation": 30.0}, key=key)
    assert name == "media_foundation" and [c.name for c in opened] == ["media_foundation"]
    cap_mod._chosen.clear()


def test_media_foundation_is_tried_first_and_opens_fast():
    import subprocess
    import sys

    assert cap_mod.AUTO_ORDER == ("media_foundation", "directshow")
    import curzor  # noqa: F401  (sets the variable before anything imports cv2)
    code = "import os, curzor; print(os.environ['OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS'])"
    env = {k: v for k, v in os.environ.items() if k != "OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS"}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "0"
    env["OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS"] = "1"  # a value the user set is kept
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "1"


def test_windows_file_version_matches_the_app_version():
    from pathlib import Path

    import curzor

    text = (Path(__file__).parent.parent / "packaging" / "version_info.txt").read_text(encoding="utf-8")
    v = curzor.__version__
    tup = "(" + ", ".join(v.split(".") + ["0"]) + ")"
    assert f"filevers={tup}" in text and f"prodvers={tup}" in text
    assert f"'FileVersion', '{v}'" in text and f"'ProductVersion', '{v}'" in text


def test_repeated_images_are_not_counted_or_tracked(monkeypatch):
    import numpy as np

    from curzor.capture import Camera, measure_fps, same_image

    rng = np.random.default_rng(0)
    imgs = [rng.integers(0, 255, (480, 640, 3), dtype=np.uint8) for _ in range(4)]
    assert same_image(imgs[0], imgs[0].copy()) and not same_image(imgs[0], imgs[1])
    assert not same_image(None, imgs[0]) and not same_image(imgs[0], imgs[0][:240])

    class Doubler:  # a driver that hands out each image twice, like Media Foundation on the laptop webcam
        def __init__(self, stop_after=None, cam=None):
            self.k, self.stop_after, self.cam = 0, stop_after, cam

        def read(self):
            self.k += 1
            if self.stop_after is not None and self.k >= self.stop_after:
                self.cam._stop.set()
            return True, imgs[(self.k // 2) % 4].copy()

    clock = [0.0]

    def fake():
        clock[0] += 0.01
        return clock[0]

    monkeypatch.setattr(cap_mod.time, "perf_counter", fake)
    assert measure_fps(Doubler(), 1.0) == pytest.approx(50, rel=0.05)  # ~100 reads, ~50 new images
    cam = Camera(0, 640, 480, 30)
    cam._cap = Doubler(stop_after=21, cam=cam)
    cam._run()  # the real capture loop, until the fake driver stops it
    assert cam._seq == 11  # 21 reads of doubled images: 11 new ones reach the tracker
    assert cam.camera_fps > 0


def test_low_light_hint_only_when_the_camera_is_slow():
    from curzor.pipeline import low_light_hint

    assert "15 images a second" in low_light_hint(15.2)
    assert low_light_hint(29.0) == "" and low_light_hint(0.0) == ""


def test_one_clock_everywhere():
    import pathlib

    root = pathlib.Path(cap_mod.__file__).parent
    offenders = [str(p) for p in root.rglob("*.py") if "time.monotonic" in p.read_text(encoding="utf-8")]
    assert offenders == []  # perf_counter only: monotonic() ticks in 15.6 ms steps on Windows


def test_self_test_fails_when_the_camera_opens_but_sends_nothing(tmp_path, monkeypatch):
    import json

    import numpy as np

    from curzor.selftest import run_self_test

    class DeadCamera:  # one frame, then silence: what a camera stopped by another driver does
        def __init__(self, *a):
            self.backend, self.error = "media_foundation", None

        def open(self, backend="auto"):
            pass

        def latest(self, after_seq, timeout=1.0):
            if after_seq == 0:
                return 1, 0.0, np.zeros((480, 640, 3), dtype=np.uint8)
            self.error = "The camera stopped sending images (was it unplugged?)."
            return None

        def close(self):
            pass

    monkeypatch.setattr(cap_mod, "Camera", DeadCamera)
    out = tmp_path / "self-test.json"
    assert run_self_test(out, require_camera=True) == 1
    cam = json.loads(out.read_text())["checks"]["camera"]
    assert cam["ok"] is False and "stopped sending" in cam["error"]
