"""SystemRunner: lock, launch and brightness run off the pipeline thread, safely."""

import threading

from curzor.actions import SystemCommand
from curzor.system_runner import SystemRunner, brightness_script


class Fake:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail
        self.done = threading.Event()

    def __call__(self, *a):
        self.calls.append(a)
        self.done.set()
        if self.fail:
            raise OSError("nope")


def test_lock_launch_brightness_are_dispatched():
    lock, launch, bright = Fake(), Fake(), Fake()
    r = SystemRunner(lock=lock, launch=launch, brightness=bright)
    r.run(SystemCommand("lock"))
    r.run(SystemCommand("launch", "notepad.exe"))
    r.run(SystemCommand("brightness", "-10"))
    assert launch.done.wait(2) and bright.done.wait(2)
    r.join(2)
    assert lock.calls == [()]
    assert launch.calls == [("notepad.exe",)]
    assert bright.calls == [(-10,)]


def test_unsafe_or_bad_commands_never_reach_the_backends():
    lock, launch, bright = Fake(), Fake(), Fake()
    r = SystemRunner(lock=lock, launch=launch, brightness=bright)
    for c in [SystemCommand("launch", "-x"), SystemCommand("launch", "javascript:x"),
              SystemCommand("brightness", "ten"), SystemCommand("brightness", "1e9"),
              SystemCommand("format", "c:")]:
        r.run(c)
    r.join(2)
    assert launch.calls == [] and bright.calls == [] and lock.calls == []


def test_brightness_is_clamped():
    bright = Fake()
    r = SystemRunner(lock=Fake(), launch=Fake(), brightness=bright)
    r.run(SystemCommand("brightness", "500"))
    r.join(2)
    assert bright.calls == [(100,)]


def test_backend_errors_are_logged_not_raised(caplog):
    r = SystemRunner(lock=Fake(fail=True), launch=Fake(fail=True), brightness=Fake(fail=True))
    r.run(SystemCommand("lock"))
    r.run(SystemCommand("launch", "x.exe"))
    r.join(2)
    assert "failed" in caplog.text


def test_brightness_script_has_only_the_number():
    s = brightness_script(-10)
    assert "+(-10)" in s and "WmiSetBrightness" in s
