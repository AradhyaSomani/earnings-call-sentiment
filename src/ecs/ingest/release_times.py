"""When each quarter's results first reached the exchange.

The figures file that `fundamentals` reads can follow the results by a day, so the time comes
from the announcement that carried them, usually the outcome of the board meeting.
"""

import re

import pandas as pd

from ecs.config import path, settings
from ecs.ingest.http import Fetcher
from ecs.ingest.transcripts import API, HOME, company_quarters, parse_announcements

KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]
_RESULTS = re.compile(r"financial (?:results?|statements?)", re.I)
_CATEGORY = re.compile(r"outcome of board|financial result|integrated filing- financial", re.I)
_NOT_YET = re.compile(r"clarification|will be held|scheduled to be held|newspaper", re.I)
_PERIOD = re.compile(
    r"(?:period|quarter|year|months) end(?:ed|ing)(?: on)? (\w+ \d{1,2}, ?\d{4})", re.I
)
DEADLINE = pd.Timedelta(days=75)  # SEBI allows 45 days, 60 for the fourth quarter


def quarter_end(fiscal_year: int, fiscal_quarter: int) -> pd.Timestamp:
    year = int(fiscal_year) - (fiscal_quarter < 4)
    return pd.Timestamp(
        year, {1: 6, 2: 9, 3: 12, 4: 3}[int(fiscal_quarter)], 1
    ) + pd.offsets.MonthEnd(0)


def releases(announcements: pd.DataFrame) -> pd.DataFrame:
    """Announcements that carry financial results, with the period they name, if any."""
    blob = announcements.category + " " + announcements.text
    keep = (
        announcements.category.str.contains(_CATEGORY)
        & blob.str.contains(_RESULTS)
        & ~blob.str.contains(_NOT_YET)
    )
    out = announcements[keep].copy()
    named = out.text.str.extract(_PERIOD, expand=False)
    out["period"] = pd.to_datetime(named, format="mixed", errors="coerce")
    return out


def released_at(found: pd.DataFrame, end: pd.Timestamp) -> pd.Timestamp | None:
    """The first release for the quarter ending on `end`."""
    due = found[(found.filed_at > end) & (found.filed_at < end + DEADLINE)]
    due = due[due.period.isna() | (due.period == end)]
    return due.filed_at.min() if len(due) else None


def main() -> None:
    cfg = settings()
    http, window = cfg["http"], cfg["transcripts"]
    fetcher = Fetcher(
        path("raw"), http["user_agent"], http["min_interval_seconds"], http["timeout_seconds"]
    )
    fetcher.visit(HOME)
    fetcher.session.headers["Referer"] = HOME
    rows = []
    for symbol, group in company_quarters().groupby("symbol"):
        url = API.format(symbol.replace("&", "%26"), window["first_filing"], window["last_filing"])
        found = releases(parse_announcements(fetcher.get(url, starts_with=b"[") or b"[]"))
        for q in group.itertuples():
            at = released_at(found, quarter_end(q.fiscal_year, q.fiscal_quarter))
            rows.append([symbol, q.fiscal_year, q.fiscal_quarter, at])
    table = pd.DataFrame(rows, columns=[*KEYS, "released_at"])
    table.to_parquet(path("interim") / "results_released.parquet", index=False)
    print(f"release time found for {table.released_at.notna().sum()} of {len(table)} quarters")


if __name__ == "__main__":
    main()
