import numpy as np
import pandas as pd
import pytest

from ecs.backtest.portfolio import CAP, entries, metrics, sides, simulate, trim, weights

DAYS = pd.bdate_range("2024-01-01", periods=80)


def calls(n=40):
    """One call a day, each with a higher signal than the last."""
    return pd.DataFrame(
        {"symbol": [f"C{i:02}" for i in range(n)], "day0": DAYS[:n], "signal": np.arange(n) / n}
    )


def test_a_call_is_never_ranked_against_later_ones():
    whole = sides(calls(40), DAYS)
    early = sides(calls(30), DAYS)
    assert whole.side[:30].tolist() == early.side.tolist()
    assert (whole.side[:19] == 0).all()  # too few calls to rank against
    assert (whole.side[19:] == 1).all()  # each is the highest so far


def test_entry_is_the_close_after_day0_and_lasts_twenty_sessions():
    one = pd.DataFrame({"symbol": ["A"], "entry_at": [5], "side": [1]})
    w = weights(one, DAYS)
    held = np.flatnonzero(w.A)
    assert (held[0], held[-1]) == (5, 24)
    returns = pd.DataFrame(0.0, DAYS, ["A"])
    returns.iloc[5] = 0.5  # the entry day's own move is not earned
    returns.iloc[25] = 0.1  # the twentieth session after entry is
    gross = simulate(w, returns, 0).gross
    assert gross.iloc[5] == 0 and gross.iloc[25] == pytest.approx(0.1 * CAP)


def test_legs_are_equal_and_names_capped():
    many = pd.DataFrame(
        {
            "symbol": [f"L{i}" for i in range(12)] + ["S0"],
            "entry_at": 3,
            "side": [1] * 12 + [-1],
        }
    )
    day = weights(many, DAYS).iloc[3]
    assert day.filter(like="L").sum() == pytest.approx(0.5)
    assert day.S0 == -CAP
    assert weights(many, DAYS, "long").iloc[3].min() >= 0


def test_costs_are_charged_on_what_is_traded():
    one = pd.DataFrame({"symbol": ["A"], "entry_at": [5], "side": [1]})
    w = weights(one, DAYS)
    daily = simulate(w, pd.DataFrame(0.0, DAYS, ["A"]), 15)
    assert daily.turnover.sum() == pytest.approx(2 * CAP)
    assert daily.net.sum() == pytest.approx(-2 * CAP * 0.0015)
    assert len(trim(daily, w)) == 20


def test_drawdown_counts_from_the_start():
    out = metrics(pd.Series([-0.1, 0.05, 0.02]))
    assert out["max_drawdown"] == pytest.approx(-0.1)


def test_waiting_for_the_transcript_moves_the_entry_later_and_never_earlier():
    calls = pd.DataFrame(
        {
            "day0": DAYS[[5, 5, 5]],
            "filed_at": [
                DAYS[5] + pd.Timedelta(hours=10),  # before day +1 anyway
                DAYS[8] + pd.Timedelta(hours=15),  # in time for that day's close
                DAYS[8] + pd.Timedelta(hours=16),  # only for the next one
            ],
        }
    )
    assert entries(calls, DAYS).tolist() == [6, 6, 6]
    assert entries(calls, DAYS, wait=True).tolist() == [6, 8, 9]
