import json

import pandas as pd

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
