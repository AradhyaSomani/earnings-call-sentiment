import numpy as np
import pandas as pd
import pytest

from ecs.events.dates import add_day0, overlaps, share_factor, shares_today
from ecs.events.panel import results_traded
from ecs.events.returns import return_table, study, without
from ecs.ingest.calendar import TradingCalendar

WEEKDAYS = TradingCalendar(pd.bdate_range("2024-01-01", "2024-12-31"))


def calls(*rows):
    out = pd.DataFrame(rows, columns=["symbol", "fiscal_year", "fiscal_quarter", "call_at"])
    out["call_at"] = pd.to_datetime(out.call_at)
    return out.assign(call_date=pd.Timestamp("2024-04-25"))


def test_day0_uses_the_same_day_only_when_the_call_ended_before_the_close():
    events = add_day0(
        calls(
            ("A", 2024, 4, "2024-04-25 10:00"),
            ("B", 2024, 4, "2024-04-25 14:00"),  # assumed to end at 15:30
            ("C", 2024, 4, "2024-04-26 18:00"),  # a Friday evening
            ("D", 2024, 4, None),
        ),
        WEEKDAYS,
    )
    assert events.day0.dt.day.tolist() == [25, 26, 29, 26]
    assert events.call_time_known.tolist() == [True, True, True, False]


def test_only_another_quarters_news_counts_as_an_overlap():
    events = add_day0(
        calls(("A", 2024, 4, "2024-04-25 10:00"), ("B", 2024, 4, "2024-04-25 10:00")), WEEKDAYS
    )
    news = pd.DataFrame(
        [("A", 2024, 4, "2024-04-24"), ("B", 2025, 1, "2024-05-20"), ("A", 2025, 1, "2024-07-24")],
        columns=["symbol", "fiscal_year", "fiscal_quarter", "at"],
    )
    news["at"] = pd.to_datetime(news["at"])
    assert overlaps(events, news, WEEKDAYS).tolist() == [False, True]


@pytest.mark.parametrize(
    ("subject", "factor"),
    [
        ("Bonus 1:2", 1.5),
        ("Face Value Split (Sub-Division) - From Rs 10/- Per Share To Re 1/- Per Share", 10),
        ("Face Value Split (Sub-Division) - From Rs10/- Per Share To Rs 2/- Per Share", 5),
        ("Scheme Of Arangement- Bonus - 1 Debenture For 1 Equity Share Held", 1),
        ("Scheme Of Arrangement - Bonus Ncrps 4:1", 1),
    ],
)
def test_share_factor(subject, factor):
    assert share_factor(subject) == factor


def test_shares_count_only_later_splits():
    results = pd.DataFrame(
        {
            "symbol": "A",
            "fiscal_year": [2024, 2025],
            "fiscal_quarter": [4, 1],
            "shares_cr": [10, 20],
        }
    )
    actions = pd.DataFrame({"symbol": ["A"], "ex_date": [pd.Timestamp("2024-05-10")]}).assign(
        subject="Bonus 1:1", kind="bonus"
    )
    assert shares_today(results, actions).tolist() == [20, 20]


def test_abnormal_return_is_what_the_market_does_not_explain():
    rng = np.random.default_rng(0)
    market = rng.normal(0, 0.01, 400)
    stock = 0.001 + 1.5 * market
    stock[300] += 0.05
    stock[305] -= 0.02
    out = study(stock, market, 300)
    assert (out["alpha"], out["beta"]) == pytest.approx((0.001, 1.5))
    assert out["car_0_1"] == pytest.approx(0.05)
    assert out["car_2_20"] == pytest.approx(-0.02)
    assert out["path"].set_index("rel_day").ar[0] == pytest.approx(0.05)
    assert out["reason"] is None


def test_events_without_enough_data_are_named():
    flat = np.full(400, 0.001)
    assert study(flat, flat, 100)["reason"] == "too_little_history"
    gap = np.random.default_rng(1).normal(0, 0.01, 400)
    broken = gap.copy()
    broken[310] = np.nan
    assert study(broken, gap, 300)["reason"] == "price_missing_in_window"


def test_demerger_day_has_no_return():
    days = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"])
    prices = pd.DataFrame(
        {
            "trade_date": [*days, *days],
            "ticker": ["A"] * 3 + ["I"] * 3,
            "adj_close": [10.0, 5, 6, 100, 101, 102],
        }
    )
    returns = return_table(prices, "I")
    returns = without(returns, pd.DataFrame({"ticker": ["A"], "ex_date": [days[1]]}))
    assert np.isnan(returns.A.iloc[1]) and returns.A.iloc[2] == pytest.approx(0.2)


def test_a_slipped_share_count_takes_the_quarter_before():
    results = pd.DataFrame(
        {
            "symbol": "A",
            "fiscal_year": 2024,
            "fiscal_quarter": [1, 2, 3, 4],
            "shares_cr": [10, 100, 11, 11],
        }
    )
    none = pd.DataFrame(columns=["symbol", "ex_date", "subject", "kind"])
    assert shares_today(results, none).tolist() == [10, 10, 11, 11]


def test_results_out_after_the_last_close_have_not_traded():
    keys = {"symbol": list("ABC"), "fiscal_year": 2024, "fiscal_quarter": 4}
    events = pd.DataFrame({**keys, "day0": pd.Timestamp("2024-04-26")})
    out = pd.to_datetime(["2024-04-25 13:00", "2024-04-25 17:00", None])
    traded = results_traded(events, pd.DataFrame({**keys, "announced_at": out}), WEEKDAYS.days)
    assert traded[:2].tolist() == [True, False] and pd.isna(traded[2])
