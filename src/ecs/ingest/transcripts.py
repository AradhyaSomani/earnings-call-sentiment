"""Find and download transcript filings from NSE corporate announcements."""

import io
import json
import re
import zipfile
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

import pandas as pd

from ecs.config import path, settings
from ecs.ingest.http import Fetcher
from ecs.ingest.universe import in_sample, load_membership

SITE = "https://www.nseindia.in"
_ARCHIVE = "nsearchives.nseindia.com"
HOME = f"{SITE}/companies-listing/corporate-filings-announcements"
API = SITE + (
    "/api/corporate-announcements?index=equities&symbol={}&from_date={:%d-%m-%Y}&to_date={:%d-%m-%Y}"
)
_TRANSCRIPT = re.compile(r"trans?cri?pt", re.I)
_OTHER_MEETING = re.compile(
    r"\bAGM|\bEGM|annual general|general meeting|postal ballot|court convened"
    r"|shareholders.? meeting",
    re.I,
)
# Results come at least a week after the quarter ends and at most 60 days after (for Q4).
_MIN_LAG = timedelta(days=7)


def fiscal_quarter(filed: date) -> tuple[int, int]:
    """Fiscal year and quarter a call filed on this date reports on (the last one completed)."""
    day = filed - _MIN_LAG
    calendar_quarter = (day.month - 1) // 3  # 0 = January to March, when Q3 is reported
    quarter = {0: 3, 1: 4, 2: 1, 3: 2}[calendar_quarter]
    return (day.year + 1 if quarter in (1, 2) else day.year), quarter


def parse_announcements(body: bytes) -> pd.DataFrame:
    rows = [
        {
            "symbol": a["symbol"],
            "filed_at": a["an_dt"],
            "category": a["desc"],
            "text": a["attchmntText"] or "",
            # NSE links to the .in archive; the .com archive serves the same files.
            "url": (a["attchmntFile"] or "").replace("nsearchives.nseindia.in", _ARCHIVE),
        }
        for a in json.loads(body)
    ]
    frame = pd.DataFrame(rows, columns=["symbol", "filed_at", "category", "text", "url"])
    frame["filed_at"] = pd.to_datetime(frame.filed_at, format="%d-%b-%Y %H:%M:%S")
    return frame


def select_transcripts(announcements: pd.DataFrame) -> pd.DataFrame:
    """Keep earnings-call transcript filings and date them to the quarter they report on."""
    file_name = announcements.url.str.rsplit("/", n=1).str[-1]
    blob = announcements.text + " " + file_name
    keep = (
        blob.str.contains(_TRANSCRIPT)
        & ~blob.str.contains(_OTHER_MEETING)
        & announcements.url.str.lower().str.endswith((".pdf", ".zip"))
    )
    out = announcements[keep].copy()
    quarters = [fiscal_quarter(d.date()) for d in out.filed_at]
    out["fiscal_year"] = [y for y, _ in quarters]
    out["fiscal_quarter"] = [q for _, q in quarters]
    return out


def company_quarters() -> pd.DataFrame:
    """Every (company, quarter) the universe rule puts in the sample."""
    cfg = settings()
    spells = load_membership(path("index_membership"))
    years = cfg["dates"]["dev_fiscal_years"] + cfg["dates"]["holdout_fiscal_years"]
    rows = [
        (symbol, year, quarter)
        for year in years
        for quarter in (1, 2, 3, 4)
        for symbol in sorted(in_sample(spells, cfg["universe"]["index_name"], year, quarter))
    ]
    return pd.DataFrame(rows, columns=["symbol", "fiscal_year", "fiscal_quarter"])


def find(fetcher: Fetcher, wanted: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Transcript filings for the wanted company-quarters."""
    fetcher.visit(HOME)
    fetcher.session.headers["Referer"] = HOME
    frames, pending = [], sorted(wanted.symbol.unique())
    for _ in range(3):  # NSE now and then answers one request with an HTML notice
        failed = []
        for symbol in pending:
            body = fetcher.get(API.format(quote(symbol), start, end), starts_with=b"[")
            if body is None:
                failed.append(symbol)
            else:
                frames.append(select_transcripts(parse_announcements(body)))
        pending = failed
    if pending:
        raise RuntimeError(f"no announcements for {', '.join(pending)}; run again later")
    found = pd.concat(frames, ignore_index=True)
    return found.merge(wanted, on=["symbol", "fiscal_year", "fiscal_quarter"])


def pdf_name(url: str) -> str:
    """File name without NSE's literal '&' and other characters that trip up shells."""
    return re.sub(r"[^\w.-]", "_", url.rsplit("/", 1)[1])


def download(fetcher: Fetcher, filings: pd.DataFrame, folder: Path) -> None:
    """Save every filing, unzipped if need be. Failures are logged; run again to retry them."""
    folder.mkdir(parents=True, exist_ok=True)
    missing = 0
    for url in filings.url.unique():
        target = folder / Path(pdf_name(url)).with_suffix(".pdf")
        if target.exists():
            continue
        is_zip = url.lower().endswith(".zip")
        body = fetcher.get(quote(url, safe=":/&"), starts_with=b"PK" if is_zip else b"%PDF")
        if body is not None and is_zip:
            with zipfile.ZipFile(io.BytesIO(body)) as archive:
                pdfs = [n for n in archive.namelist() if n.lower().endswith(".pdf")]
                body = archive.read(max(pdfs, key=lambda n: archive.getinfo(n).file_size))
        if body is None:
            missing += 1
        else:
            target.write_bytes(body)
    print(f"{filings.url.nunique() - missing} of {filings.url.nunique()} filings on disk")


def main() -> None:
    cfg = settings()
    http, window = cfg["http"], cfg["transcripts"]
    fetcher = Fetcher(
        path("raw"), http["user_agent"], http["min_interval_seconds"], http["timeout_seconds"]
    )
    wanted = company_quarters()
    filings = find(fetcher, wanted, window["first_filing"], window["last_filing"])
    out = path("interim")
    out.mkdir(parents=True, exist_ok=True)
    filings.to_parquet(out / "transcript_filings.parquet", index=False)

    keys = ["symbol", "fiscal_year", "fiscal_quarter"]
    gaps = wanted.merge(filings[keys].drop_duplicates(), how="left", indicator=True)
    gaps = gaps[gaps._merge == "left_only"][keys]
    gaps.to_csv(out / "transcript_gaps.csv", index=False)
    covered = 1 - len(gaps) / len(wanted)
    print(f"{len(filings)} filings; {covered:.1%} of {len(wanted)} company-quarters have one")
    download(fetcher, filings, path("raw") / "transcripts")


if __name__ == "__main__":
    main()
