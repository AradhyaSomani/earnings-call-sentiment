import numpy as np
import pandas as pd
import pytest

from ecs.backtest.optimiser import MAX_INDUSTRY, MAX_WEIGHT, expected, latest_views, solve

DAYS = pd.bdate_range("2024-01-01", periods=80)


def test_without_views_nothing_is_expected():
    cov = np.eye(3) * 1e-4
    assert (expected(cov, np.full(3, np.nan), 1e-3, 1e-3) == 0).all()


def test_a_view_counts_less_the_less_certain_it_is():
    cov = np.eye(3) * 1e-4
    view = np.array([1.0, -1.0, np.nan])
    sure, unsure = expected(cov, view, 1e-3, 1e-6), expected(cov, view, 1e-3, 1e-2)
    assert sure[0] == pytest.approx(1e-3, rel=0.01)
    assert 0 < unsure[0] < 0.1 * sure[0]
    assert sure[1] == pytest.approx(-sure[0])
    assert sure[2] == 0  # unrelated to the others


def test_weights_respect_the_caps():
    n = 30
    industry = np.repeat(list("ABCD"), [15, 5, 5, 5])
    cov = np.diag(np.linspace(1e-5, 1e-3, n))
    w = solve(np.zeros(n), cov, np.zeros(n), industry, 0.0015)
    assert w.sum() == pytest.approx(1, abs=1e-3)
    assert w.min() >= 0 and w.max() <= MAX_WEIGHT + 1e-4
    assert max(w[industry == i].sum() for i in "ABCD") <= MAX_INDUSTRY + 1e-4


def test_costs_hold_back_small_improvements():
    n = 20
    industry = np.array(list("ABCDE") * 4)
    before = np.full(n, 1 / n)
    cov = np.eye(n) * 1e-4
    cov[0, 0] = 1.02e-4  # barely riskier than the rest
    w = solve(np.zeros(n), cov, before, industry, 0.0015)
    assert w == pytest.approx(before, abs=1e-3)


def test_views_use_only_calls_known_today_and_still_open():
    calls = pd.DataFrame(
        {
            "symbol": [f"C{i:02}" for i in range(30)],
            "day0": DAYS[:30],
            "day0_at": range(30),
            "entry_at": [i + 3 for i in range(30)],
            "signal": np.arange(30.0),
        }
    )
    views = latest_views(calls, DAYS[29], DAYS)
    assert views.index[-1] == "C26"  # C27 and later aren't public yet
    assert views.index[0] == "C10"  # C09's twenty days end today
    assert latest_views(calls, DAYS[10], DAYS).empty  # too few to compare with
