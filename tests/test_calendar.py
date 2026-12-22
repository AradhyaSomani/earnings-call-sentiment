from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from ecs.ingest.calendar import TradingCalendar, day0

IST = ZoneInfo("Asia/Kolkata")
# Thu 17, Fri 18, Mon 21, Tue 22 October 2024
CAL = TradingCalendar(["2024-10-17", "2024-10-18", "2024-10-21", "2024-10-22"])


@pytest.mark.parametrize(
    "call_end, expected",
    [
        (datetime(2024, 10, 17, 11, 0, tzinfo=IST), "2024-10-17"),
        (datetime(2024, 10, 17, 15, 30, tzinfo=IST), "2024-10-18"),
        (datetime(2024, 10, 18, 18, 0, tzinfo=IST), "2024-10-21"),
        (datetime(2024, 10, 19, 11, 0, tzinfo=IST), "2024-10-21"),
        (datetime(2024, 10, 17, 12, 30, tzinfo=ZoneInfo("UTC")), "2024-10-18"),
    ],
)
def test_day0(call_end, expected):
    assert day0(CAL, call_end.date(), call_end) == pd.Timestamp(expected)


def test_day0_unknown_time_uses_next_trading_day():
    assert day0(CAL, "2024-10-18", None) == pd.Timestamp("2024-10-21")


def test_calendar_refuses_dates_past_its_end():
    with pytest.raises(ValueError):
        CAL.after("2024-10-22")
    with pytest.raises(ValueError):
        CAL.shift("2024-10-17", -1)
