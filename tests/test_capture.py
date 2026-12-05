"""Camera driver choice — docs/phase-e/camera-driver.md."""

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
