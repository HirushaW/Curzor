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


def test_when_all_are_slow_the_fastest_is_kept():
    cap, name, opened = run({"directshow": 15.0, "media_foundation": 12.0})
    assert name == "directshow" and not opened[0].released and opened[1].released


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
