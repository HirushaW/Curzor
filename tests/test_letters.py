"""Write-mode spike — docs/phase-d/write-spike.md."""

import random

import pytest

from curzor.actions import ButtonDown, Click, KeyChord, MoveTo, RecordingSink, Scroll, TypeText
from curzor.config import Settings
from curzor.cursor.mapper import Rect
from curzor.engine import Engine
from curzor.gestures.letters import (LETTERS, MAX_LETTER_DISTANCE, LetterRecognizer, letter_skeletons, line_gesture,
                                     normalize_strokes)
from curzor.write_bench import benchmark, scrawl
from tests.handgen import make_hand

FPS = 30
DT = 1 / FPS
ASPECT = 640 / 480


def test_every_letter_has_a_skeleton():
    assert sorted(letter_skeletons()) == list(LETTERS)


def test_strokes_are_resampled_separately_so_the_jump_adds_no_points():
    # "x": two strokes; the pen-up jump from the end of one to the start of the other is not drawn
    cloud = normalize_strokes([[(0, 0), (1, 1)], [(1, 0), (0, 1)]])
    assert cloud is not None and cloud.shape == (48, 2)
    pts = cloud + 0.5  # back into the unit box
    on_a_diagonal = [min(abs(x - y), abs(x + y - 1)) < 1e-6 for x, y in pts]
    assert all(on_a_diagonal)


def test_dot_gets_enough_points_and_bad_input_is_refused():
    cloud = normalize_strokes([[(0.5, 0.45), (0.5, 1.0)], [(0.5, 0.2), (0.51, 0.21)]])
    assert cloud is not None
    top = (cloud[:, 1] < cloud[:, 1].min() + 0.05).sum()
    assert top >= 6
    assert normalize_strokes([]) is None and normalize_strokes([[(0, 0)]]) is None
    assert normalize_strokes([[(0, 0), (float("nan"), 1)]]) is None


def test_synthetic_writing_is_recognised_at_least_95_percent_and_each_letter_80():
    right, confusions = benchmark(per_letter=20, seed=3)
    total = sum(right.values()) / (20 * len(LETTERS))
    assert total >= 0.95, (total, confusions)
    assert min(right.values()) >= 16, right


def test_correct_letters_score_under_the_threshold():
    rng = random.Random(9)
    rec = LetterRecognizer()
    sk = letter_skeletons()
    dists = [rec.recognize(scrawl(sk[c], rng)).distance for c in LETTERS for _ in range(4)]
    assert sorted(dists)[int(0.98 * len(dists))] <= MAX_LETTER_DISTANCE


def test_line_gestures():
    assert line_gesture([[(0, 0.5), (0.5, 0.52), (1, 0.5)]]) == "space"
    assert line_gesture([[(1, 0.5), (0.5, 0.49), (0, 0.5)]]) == "backspace"
    assert line_gesture([[(0, 0), (1, 1)]]) is None                      # diagonal
    assert line_gesture([[(0, 0.5), (1, 0.5)], [(0.5, 0), (0.5, 1)]]) is None  # two strokes
    assert line_gesture([[(0, 0.5), (1, 0.5), (0.1, 0.5)]]) is None      # there and back


# ------------------------------------------------------------------ the mode
def rig():
    s = Settings().with_value("camera", "mirror", False)
    sink = RecordingSink()
    eng = Engine(s, sink, screen=lambda: Rect(0, 0, 1920, 1080))
    eng.set_mode("write")
    return eng, sink


class Writer:
    def __init__(self, eng):
        self.eng, self.t = eng, 0.0

    def frame(self, pose, x, y):
        st = self.eng.process([make_hand(pose, x=x, y=y)], self.t)
        self.t += DT
        return st

    def letter(self, strokes, cx=0.5, cy=0.5, size=0.25, pause=0.8):
        def at(p):
            return cx + size * (p[0] - 0.5) / ASPECT, cy + size * (p[1] - 0.7)

        st = None
        for s in strokes:
            pts = [at(p) for p in s]
            for _ in range(5):
                self.frame("relaxed", *pts[0])
            for _ in range(4):
                self.frame("pinch_index", *pts[0])
            for i in range(0, len(pts), 2):  # about half the template's points, like a real hand
                self.frame("pinch_index", *pts[i])
            self.frame("pinch_index", *pts[-1])
            for _ in range(3):
                st = self.frame("relaxed", *pts[-1])
        x, y = at(strokes[-1][-1])
        for _ in range(round(pause * FPS)):
            st = self.frame("relaxed", x, y)
        return st


def typed(sink):
    return "".join(a.text for a in sink.actions if isinstance(a, TypeText))


@pytest.mark.parametrize("word", ["hi", "cat"])
def test_writing_letters_types_them(word):
    eng, sink = rig()
    w = Writer(eng)
    sk = letter_skeletons()
    for c in word:
        st = w.letter(sk[c])
    assert typed(sink) == word and st.last_shape == f"Wrote: {word[-1]}"
    assert not any(isinstance(a, (MoveTo, ButtonDown, Click, Scroll)) for a in sink.actions)


def test_a_multi_stroke_letter_waits_for_the_pause():
    eng, sink = rig()
    w = Writer(eng)
    sk = letter_skeletons()
    w.letter(sk["t"][:1], pause=0.3)  # the stem, then a short pause: not finished yet
    assert typed(sink) == ""
    w.letter(sk["t"][1:])             # the cross bar: now it's a t
    assert typed(sink) == "t"


def test_line_strokes_are_space_and_backspace():
    eng, sink = rig()
    w = Writer(eng)
    w.letter([[(0.0, 0.7), (0.5, 0.7), (1.0, 0.7)]])
    w.letter([[(1.0, 0.7), (0.5, 0.7), (0.0, 0.7)]])
    assert [a for a in sink.actions if isinstance(a, (TypeText, KeyChord))] == [TypeText(" "), KeyChord(("backspace",))]


def test_tiny_letters_and_hand_loss_type_nothing():
    eng, sink = rig()
    w = Writer(eng)
    sk = letter_skeletons()
    w.letter(sk["o"], size=0.02)
    assert typed(sink) == ""
    w.letter(sk["t"][:1], pause=0.2)
    for _ in range(20):
        eng.process([], w.t)
        w.t += DT
    for _ in range(30):
        w.frame("relaxed", 0.5, 0.5)
    assert typed(sink) == ""


def test_too_long_a_letter_is_dropped():
    from curzor.write_mode import MAX_LETTER_S

    eng, sink = rig()
    w = Writer(eng)
    for _ in range(4):
        w.frame("pinch_index", 0.5, 0.5)
    for k in range(round((MAX_LETTER_S + 1) * FPS)):
        w.frame("pinch_index", 0.45 + 0.1 * (k % 20) / 20, 0.5 + 0.1 * ((k // 20) % 2))
    for _ in range(40):
        w.frame("relaxed", 0.5, 0.5)
    assert typed(sink) == ""
