"""NSE trading calendar, built from the dates on which the index has a close."""

from datetime import datetime, time

import pandas as pd

IST = "Asia/Kolkata"
CLOSE = time(15, 30)


class TradingCalendar:
    def __init__(self, dates):
        self.days = pd.DatetimeIndex(sorted(set(pd.to_datetime(list(dates)).normalize())))

    def on_or_after(self, date) -> pd.Timestamp:
        return self._at(self.days.searchsorted(pd.Timestamp(date).normalize(), side="left"))

    def after(self, date) -> pd.Timestamp:
        return self._at(self.days.searchsorted(pd.Timestamp(date).normalize(), side="right"))

    def shift(self, day, n: int) -> pd.Timestamp:
        """The trading day n sessions from `day`, which must itself be a trading day."""
        return self._at(self.days.get_loc(pd.Timestamp(day)) + n)

    def _at(self, i: int) -> pd.Timestamp:
        if not 0 <= i < len(self.days):
            raise ValueError("date falls outside the trading calendar")
        return self.days[i]


def day0(calendar: TradingCalendar, call_date, call_end: datetime | None) -> pd.Timestamp:
    """First session in which the call's content could be traded.

    `call_end` is the timezone-aware end of the call. None means the time is unknown, and
    the next trading day is used so that day 0 can never precede the call.
    """
    if call_end is None:
        return calendar.after(call_date)
    if call_end.tzinfo is None:
        raise ValueError("call_end must be timezone-aware")
    local = pd.Timestamp(call_end).tz_convert(IST)
    date = local.tz_localize(None).normalize()
    return calendar.on_or_after(date) if local.time() < CLOSE else calendar.after(date)
