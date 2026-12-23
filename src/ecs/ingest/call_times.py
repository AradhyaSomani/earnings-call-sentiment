"""Find when each call started, from the notice the company files before it.

Transcripts don't state the time. Without one, day 0 falls on the next trading day, which is safe
but a day late for calls that ended before the market closed.
"""

import re
from datetime import time

import pandas as pd

from ecs.config import path, settings
from ecs.ingest.http import Fetcher
from ecs.ingest.transcripts import API, HOME, parse_announcements, pdf_name
from ecs.parse.dates import DATE
from ecs.parse.pdf_to_text import extract_cached

KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]
_SCHEDULE = re.compile(r"schedul|intimation|will (?:be )?(?:hold|held|host)|to be held", re.I)
_MEETING = re.compile(r"con\.? ?call|conference call|earnings call|analyst|investor", re.I)
_AFTERWARDS = re.compile(r"trans?cri?pt|recording|audio|newspaper|outcome", re.I)
_TIME = re.compile(
    r"\b(?P<h>\d{1,2})(?:\s?[:.]\s?(?P<m>[0-5]\d))?\s*(?P<half>[ap])\.?\s?m\b"
    r"|\b(?P<h24>\d{1,2})\s?[:.]\s?(?P<m24>[0-5]\d)\s*(?:hrs|hours|\(?IST)",
    re.I,
)
_CITY = re.compile(r"\b(singapore|hong ?kong|london|new york|tokyo|usa|uk|us)\b", re.I)
_ZONE = re.compile(r"\W*\(?(sgt|hkt|gmt|bst|edt|est|et|jst)\b", re.I)  # written after the time
LEAD = pd.Timedelta(days=30)
EARLY = pd.Timedelta(minutes=90)  # a release can reach the exchange late, but not later than this
MOST_NOTICES = 4  # per call, latest first: an update replaces the time given earlier


def notices(announcements: pd.DataFrame) -> pd.DataFrame:
    """Announcements that give the schedule of a coming call."""
    blob = announcements.category + " " + announcements.text
    names = announcements.url.str.rsplit("/", n=1).str[-1]
    keep = (
        blob.str.contains(_SCHEDULE)
        & blob.str.contains(_MEETING)
        & ~(blob + " " + names).str.contains(_AFTERWARDS)
        & announcements.url.str.lower().str.endswith(".pdf")
    )
    return announcements[keep]


def _clock(match: re.Match) -> time | None:
    if match["half"]:
        hour, minute = int(match["h"]), int(match["m"] or 0)
        if hour <= 12:  # some write "19:30 PM"
            hour = hour % 12 + (12 if match["half"].lower() == "p" else 0)
    else:
        hour, minute = int(match["h24"]), int(match["m24"])
    # Calls for Indian investors; anything else is another city's time or a dial-in detail.
    return time(hour, minute) if 7 <= hour <= 22 else None


def _dates(text: str) -> list[tuple[int, int, pd.Timestamp]]:
    """Position and value of each date, without quarter ends, which name the results period."""
    found = []
    for m in DATE.finditer(text):
        day = pd.to_datetime(
            f"{m['d1'] or m['d2']} {(m['m1'] or m['m2'])[:3]} {m['y']}",
            format="%d %b %Y",
            errors="coerce",
        )
        if pd.notna(day) and not day.is_quarter_end:
            found.append((m.start(), m.end(), day))
    return found


def start_time(text: str, day: pd.Timestamp, released: pd.Timestamp | None = None) -> time | None:
    """The first Indian time after the call's date in the notice, before any other date; failing
    that, one just before the date. A time well before the results came out is some other event."""
    text = re.sub(r"\s+", " ", text)
    dates = _dates(text)
    for begin, end, _ in (d for d in dates if d[2] == day):
        until = min([d[0] for d in dates if d[0] > end and d[2] != day] + [end + 250])
        for start, stop in ((end, until), (max(0, begin - 80), begin)):
            for t in _TIME.finditer(text, start, stop):
                near = text[max(start, t.start() - 25) : t.end() + 5]
                foreign = _CITY.search(near) or _ZONE.match(text, t.end())
                if foreign or not (clock := _clock(t)):
                    continue
                at = pd.Timestamp.combine(day.date(), clock)
                if pd.isna(released) or at > released - EARLY:
                    return clock
    return None


def announced_start(
    text: str, first: pd.Timestamp, last: pd.Timestamp, released: pd.Timestamp | None = None
) -> pd.Timestamp | None:
    """The start of a call between two days, for transcripts that don't state their date."""
    for day in pd.date_range(first.normalize(), last.normalize()):
        if clock := start_time(text, day, released):
            return pd.Timestamp.combine(day.date(), clock)
    return None


def candidates(last_day: pd.Timestamp, notes: pd.DataFrame) -> pd.DataFrame:
    """The latest notices filed in the month up to this day."""
    end = last_day + pd.Timedelta(days=1)
    near = notes[(notes.filed_at < end) & (notes.filed_at > end - LEAD)]
    return near.sort_values("filed_at", ascending=False).head(MOST_NOTICES)


def main() -> None:
    cfg = settings()
    http, window = cfg["http"], cfg["transcripts"]
    fetcher = Fetcher(
        path("raw"), http["user_agent"], http["min_interval_seconds"], http["timeout_seconds"]
    )
    fetcher.visit(HOME)
    fetcher.session.headers["Referer"] = HOME
    calls = pd.read_parquet(path("processed") / "calls.parquet")
    released = pd.read_parquet(path("interim") / "results_released.parquet")
    calls = calls[calls.status == "ok"].merge(released, on=KEYS, how="left")
    folder = path("raw") / "notices"
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for symbol, group in calls.groupby("symbol"):
        url = API.format(symbol.replace("&", "%26"), window["first_filing"], window["last_filing"])
        body = fetcher.get(url, starts_with=b"[")
        notes = notices(parse_announcements(body or b"[]"))
        for call in group.itertuples():
            # The date is known for nearly all; otherwise the call was between results and filing.
            dated = pd.notna(call.call_date)
            first = call.call_date if dated else call.released_at
            last = call.call_date if dated else call.filed_at.normalize()
            if pd.isna(first):
                continue
            for note in candidates(last, notes).itertuples():
                at = announced_start(note.text, first, last, call.released_at)
                at = at or announced_start(
                    _read(fetcher, note.url, folder), first, last, call.released_at
                )
                if at:
                    rows.append([*(getattr(call, k) for k in KEYS), at, note.url])
                    break
    times = pd.DataFrame(rows, columns=[*KEYS, "call_at", "notice_url"])
    times.to_parquet(path("interim") / "call_times.parquet", index=False)
    print(f"start time found for {len(times)} of {len(calls)} calls")


def _read(fetcher: Fetcher, url: str, folder) -> str:
    target = folder / pdf_name(url)
    if not target.exists():
        body = fetcher.get(url, starts_with=b"%PDF")
        if body is None:
            return ""
        target.write_bytes(body)
    try:
        return extract_cached(target, path("interim") / "notice_pages").text
    except Exception:  # a damaged PDF: the call's time stays unknown
        return ""


if __name__ == "__main__":
    main()
