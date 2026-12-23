"""Day 0 of every call, and the calls the event study has to leave out."""

import re
from math import prod

import pandas as pd

from ecs.ingest.calendar import IST, TradingCalendar, day0

KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]
CALL_LENGTH = pd.Timedelta(minutes=90)
CLEAR = (-5, 20)  # sessions around day 0 without another quarter's news


def add_day0(calls: pd.DataFrame, calendar: TradingCalendar) -> pd.DataFrame:
    """`calls` needs call_date and call_at, the start in Indian time or missing."""
    days = []
    for c in calls.itertuples():
        known = pd.notna(c.call_at)
        end = (c.call_at + CALL_LENGTH).tz_localize(IST) if known else None
        days.append(day0(calendar, c.call_at if known else c.call_date, end))
    return calls.assign(day0=days, call_time_known=calls.call_at.notna())


def overlaps(events: pd.DataFrame, news: pd.DataFrame, calendar: TradingCalendar) -> pd.Series:
    """Events with another quarter's results or call inside the window.

    `news` has symbol, fiscal_year, fiscal_quarter and the day `at` of each result and call.
    """
    position = calendar.days.get_indexer(events.day0)
    last = len(calendar.days) - 1
    around = events[KEYS].assign(
        event=events.index,
        begin=calendar.days[(position + CLEAR[0]).clip(0, last)],
        end=calendar.days[(position + CLEAR[1]).clip(0, last)],
    )
    both = around.merge(news.dropna(subset="at"), on="symbol", suffixes=("", "_other"))
    other = (both.fiscal_year != both.fiscal_year_other) | (
        both.fiscal_quarter != both.fiscal_quarter_other
    )
    inside = both["at"].dt.normalize().between(both.begin, both.end)
    return pd.Series(events.index.isin(both.event[other & inside]), events.index)


def share_factor(subject: str) -> float:
    """How many shares one share became: "Bonus 1:2" gives 1.5, a split from Rs 10 to Rs 2 gives 5.
    Bonus debentures and preference shares leave the count alone."""
    if re.search(r"debenture|ncrps|preference", subject, re.I):
        return 1.0
    bonus = re.search(r"bonus\s+(\d+)\s*:\s*(\d+)", subject, re.I)
    split = re.search(r"from\s+r[se]\.?\s*(\d+).*?to\s+r[se]\.?\s*(\d+)", subject, re.I)
    factor = 1.0
    if bonus:
        factor *= 1 + int(bonus[1]) / int(bonus[2])
    if split:
        factor *= int(split[1]) / int(split[2])
    return factor


def shares_today(results: pd.DataFrame, actions: pd.DataFrame) -> pd.Series:
    """Shares at each quarter's end, counted in today's shares. Yahoo's old prices are already
    divided by later splits and bonuses, so the two multiply to the market value of the time."""
    actions = actions[actions.kind.isin(["bonus", "split"])]
    actions = actions.assign(factor=actions.subject.map(share_factor))
    by_company = dict(list(actions.groupby("symbol")))
    out = []
    for r in results.itertuples():
        year = r.fiscal_year - (r.fiscal_quarter < 4)
        month = {1: 6, 2: 9, 3: 12, 4: 3}[r.fiscal_quarter]
        end = pd.Timestamp(year, month, 1) + pd.offsets.MonthEnd(0)
        own = by_company.get(r.symbol)
        later = own.factor[own.ex_date > end] if own is not None else []
        out.append(r.shares_cr * prod(later))
    return settle(pd.Series(out, results.index, dtype=float), results)


def settle(shares: pd.Series, results: pd.DataFrame) -> pd.Series:
    """Replace counts far from the company's median with the nearest quarter's. Some filings slip
    a factor of ten or two; the largest real change, a merger, is below 1.7 times."""
    ratio = shares / shares.groupby(results.symbol).transform("median")
    good = shares.where(ratio.between(1 / 1.8, 1.8))
    order = results.sort_values(KEYS).index
    by_company = good.loc[order].groupby(results.symbol.loc[order])
    return by_company.ffill().fillna(by_company.bfill()).reindex(results.index)
