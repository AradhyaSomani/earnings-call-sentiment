import json

import pandas as pd

from ecs.ingest.price_adjustments import adjust_demergers, apply_corrections
from ecs.ingest.prices import drop_non_trading_days, parse_chart


def test_parse_chart_uses_ist_dates_and_drops_empty_days():
    body = {
        "timestamp": [1729136700, 1729223100],  # 09:15 IST on 17 and 18 October 2024
        "indicators": {
            "quote": [{c: [10, None] for c in ("open", "high", "low", "close", "volume")}],
            "adjclose": [{"adjclose": [9.5, None]}],
        },
    }
    out = parse_chart(json.dumps({"chart": {"result": [body]}}).encode())
    assert out.trade_date.tolist() == [pd.Timestamp("2024-10-17")]
    assert out.adj_close.tolist() == [9.5]


def test_stock_rows_on_index_holidays_are_dropped():
    rows = [("^NSEI", "2026-01-14"), ("A.NS", "2026-01-14"), ("A.NS", "2026-01-15")]
    out = drop_non_trading_days(pd.DataFrame(rows, columns=["ticker", "trade_date"]), "^NSEI")
    assert set(out.trade_date) == {"2026-01-14"}


def _stock(ticker, opens, closes):
    days = pd.date_range("2025-10-13", periods=len(opens))
    frame = pd.DataFrame({"ticker": ticker, "trade_date": days, "open": opens, "close": closes})
    return frame.assign(high=frame.open, low=frame.open, adj_close=frame.close)


def test_demerger_is_scaled_only_where_yahoo_left_an_implausible_move():
    prices = pd.concat(
        [
            _stock("A.NS", [100.0, 60.0, 62.0], [100.0, 63.0, 61.0]),
            _stock("B.NS", [100.0, 85.0], [100.0, 97.0]),  # Yahoo's own scaling is plausible
        ],
        ignore_index=True,
    )
    day = pd.Timestamp("2025-10-14")
    actions = pd.DataFrame(
        [("A", day, "Demerger", "demerger"), ("B", day, "Demerger", "demerger")],
        columns=["symbol", "ex_date", "subject", "kind"],
    )
    scales = adjust_demergers(prices, actions)
    assert scales.factor.tolist() == [0.6, 1.0]
    assert prices.adj_close.tolist() == [60.0, 63.0, 61.0, 100.0, 97.0]


def test_corrections_scale_only_the_days_before():
    prices = _stock("A.NS", [90.0, 60.0], [90.0, 60.0])
    row = {"symbol": "A", "first_correct_day": pd.Timestamp("2025-10-14"), "factor": 2 / 3}
    apply_corrections(prices, pd.DataFrame([row]))
    assert prices.close.round(6).tolist() == [60.0, 60.0]
