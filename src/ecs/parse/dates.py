"""Find the date of a call in the opening of its transcript."""

import re

import pandas as pd

_MONTH = (
    "january|february|march|april|may|june|july|august|september|october|november|december"
    "|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec"
)
_DATE = re.compile(
    rf"\b(?:(?P<m1>{_MONTH})\.?\s+(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?"
    rf"|(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m2>{_MONTH})\.?)\s*,?\s*(?P<y>20\d\d)\b",
    re.I,
)


def call_date(cover: str, filed_at: pd.Timestamp) -> pd.Timestamp | None:
    """The latest date on the cover letter that is before the filing date.

    The letter carries its own date (the filing date), the quarter's end and the call date, so
    quarter ends are skipped.
    """
    found = []
    for m in _DATE.finditer(cover):
        text = f"{m['d1'] or m['d2']} {(m['m1'] or m['m2'])[:3]} {m['y']}"
        date = pd.to_datetime(text, format="%d %b %Y", errors="coerce")
        if pd.isna(date) or (date + pd.Timedelta(days=1)).day == 1 and date.month % 3 == 0:
            continue
        if pd.Timedelta(0) <= filed_at.normalize() - date <= pd.Timedelta(days=45):
            found.append(date)
    before = [d for d in found if d < filed_at.normalize()]
    return max(before or found, default=None)
