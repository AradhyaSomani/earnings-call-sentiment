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
_FOREIGN = re.compile(
    r"\b(singapore|hong ?kong|london|new york|usa|uk|us|sgt|hkt|gmt|bst|edt)\b", re.I
)
LEAD = pd.Timedelta(days=30)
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
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if match["half"].lower() == "p" else 0)
    else:
        hour, minute = int(match["h24"]), int(match["m24"])
    # Calls for Indian investors; anything else is another city's time or a dial-in detail.
    return time(hour, minute) if 7 <= hour <= 22 else None


def start_time(text: str, day: pd.Timestamp) -> time | None:
    """The first Indian time given after the call's date (or just before it) in the notice."""
    text = re.sub(r"\s+", " ", text)
    for m in DATE.finditer(text):
        date = pd.to_datetime(
            f"{m['d1'] or m['d2']} {(m['m1'] or m['m2'])[:3]} {m['y']}",
            format="%d %b %Y",
            errors="coerce",
        )
        if date != day:
            continue
        for start, end in ((m.end(), m.end() + 250), (max(0, m.start() - 80), m.start())):
            for t in _TIME.finditer(text, start, end):
                foreign = _FOREIGN.search(text[max(start, t.start() - 25) : t.end() + 5])
                if not foreign and (clock := _clock(t)):
                    return clock
    return None


def candidates(call, notes: pd.DataFrame) -> pd.DataFrame:
    """The latest notices filed in the month before the call, up to the day itself."""
    end = call.call_date + pd.Timedelta(days=1)
    near = notes[(notes.filed_at < end) & (notes.filed_at > call.call_date - LEAD)]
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
    calls = calls[(calls.status == "ok") & calls.call_date.notna()]
    folder = path("raw") / "notices"
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for symbol, group in calls.groupby("symbol"):
        url = API.format(symbol.replace("&", "%26"), window["first_filing"], window["last_filing"])
        body = fetcher.get(url, starts_with=b"[")
        notes = notices(parse_announcements(body or b"[]"))
        for call in group.itertuples():
            for note in candidates(call, notes).itertuples():
                clock = start_time(note.text, call.call_date)
                if clock is None:
                    clock = start_time(_read(fetcher, note.url, folder), call.call_date)
                if clock:
                    at = pd.Timestamp.combine(call.call_date.date(), clock)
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
