import math
import random

import pytest

from curzor.cursor.filters import OneEuroFilter, OneEuroFilter2D, smoothing_factor


def test_smoothing_factor_matches_formula():
    dt, fc = 1 / 30, 1.0
    tau = 1 / (2 * math.pi * fc)
    assert smoothing_factor(dt, fc) == pytest.approx(1 / (1 + tau / dt))
    assert 0 < smoothing_factor(dt, fc) < 1


def test_first_sample_passes_through_and_constant_stays_constant():
    f = OneEuroFilter(1.0, 0.01)
    assert f(5.0, 0.0) == 5.0
    for i in range(1, 50):
        assert f(5.0, i / 30) == pytest.approx(5.0)


def test_step_converges_monotonically():
    f = OneEuroFilter(1.0, 0.0)
    f(0.0, 0.0)
    prev = 0.0
    for i in range(1, 200):
        y = f(100.0, i / 30)
        assert prev <= y <= 100.0
        prev = y
    assert prev == pytest.approx(100.0, abs=0.01)


def test_beta_reduces_lag_on_fast_motion():
    def lag(beta):
        f = OneEuroFilter(1.0, beta)
        err = 0.0
        for i in range(60):
            t = i / 30
            x = 1000.0 * t  # 1000 px/s ramp
            err = x - f(x, t)
        return err

    assert lag(0.05) < lag(0.0) * 0.5


def test_reduces_jitter_of_still_signal():
    rng = random.Random(1)
    f = OneEuroFilter(0.5, 0.0)
    raw, out = [], []
    for i in range(300):
        x = 500 + rng.gauss(0, 3)
        raw.append(x)
        out.append(f(x, i / 30))
    def std(v):
        m = sum(v) / len(v)
        return math.sqrt(sum((a - m) ** 2 for a in v) / len(v))
    assert std(out[30:]) < std(raw[30:]) * 0.5


def test_non_increasing_timestamp_keeps_previous_value():
    f = OneEuroFilter(1.0, 0.0)
    f(0.0, 1.0)
    y = f(10.0, 1.1)
    assert f(99.0, 1.1) == y
    assert f(99.0, 1.0) == y


def test_reset_and_invalid_params():
    f = OneEuroFilter(1.0, 0.0)
    f(1.0, 0.0)
    f.reset()
    assert f.value is None
    assert f(7.0, 5.0) == 7.0
    with pytest.raises(ValueError):
        OneEuroFilter(0.0, 0.0)
    with pytest.raises(ValueError):
        OneEuroFilter(1.0, -1.0)


def test_2d_filters_axes_independently():
    f = OneEuroFilter2D(1.0, 0.0)
    assert f(1.0, 2.0, 0.0) == (1.0, 2.0)
    x, y = f(11.0, 2.0, 1 / 30)
    assert 1.0 < x < 11.0 and y == pytest.approx(2.0)
