"""Parse every downloaded transcript into the calls, turns and sentences tables."""

import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from ecs.config import path
from ecs.ingest.company_sites import quarter_of
from ecs.ingest.transcripts import pdf_name
from ecs.parse.pdf_to_text import extract_cached
from ecs.parse.sections import TaggedTurn, tag_sections
from ecs.parse.sentences import split_sentences
from ecs.parse.speakers import parse_call

FOLDERS = {"nse": "transcripts", "company_site": "company_sites"}
KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]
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


def roles_plausible(tagged: list[TaggedTurn]) -> bool:
    """Management does most of the talking and answers several questions on any real call."""
    words = {"management": 0, "analyst": 0, "moderator": 0, "unknown": 0}
    for t in tagged:
        words[t.turn.role] += len(t.turn.text.split())
    answers = sum(t.kind == "answer" for t in tagged)
    share = words["management"] / max(1, sum(words.values()))
    return share >= 0.4 and words["analyst"] > 0 and answers >= 5


def status(n_turns: int, n_pages: int, n_ocr: int, has_qa: bool, plausible: bool) -> str:
    if n_ocr > n_pages / 2:
        return "needs_ocr"
    if n_turns == 0:
        return "cover_letter_only" if n_pages <= 4 else "layout_not_recognised"
    if not has_qa:
        return "no_qa_found"
    return "ok" if plausible else "roles_uncertain"


def parse_file(pdf: Path) -> dict:
    try:
        doc = extract_cached(pdf, path("interim") / "pages")
    except Exception as error:  # a damaged PDF must not stop the other 1,500
        return {"file": pdf.name, "status": "unreadable", "error": repr(error)[:200]}
    call = parse_call(doc.text)
    tagged = tag_sections(call)
    return {
        "file": pdf.name,
        "status": status(
            len(tagged),
            doc.n_pages,
            len(doc.ocr_pages),
            call.qa_start is not None,
            roles_plausible(tagged),
        ),
        "n_pages": doc.n_pages,
        "n_ocr_pages": len(doc.ocr_pages),
        "n_turns": len(tagged),
        "cover": doc.opening + "\n" + doc.text[:4000],
        "turns": [
            {
                "seq_no": t.turn.seq_no,
                "speaker": t.turn.speaker,
                "role": t.turn.role,
                "section": t.section,
                "kind": t.kind,
                "answers_turn": t.answers_turn,
                "text": t.turn.text,
            }
            for t in tagged
        ],
    }


def best_filing(filings: pd.DataFrame) -> pd.DataFrame:
    """One filing per company-quarter: a parsed one over any other, then the most turns."""
    ranked = filings.assign(ok=filings.status == "ok").sort_values(
        ["ok", "n_turns", "filed_at"], ascending=[False, False, True]
    )
    return ranked.drop_duplicates(KEYS).drop(columns="ok").sort_values(KEYS, ignore_index=True)


def site_filings(filings: pd.DataFrame, site: pd.DataFrame) -> pd.DataFrame:
    """Rows for company-site PDFs, dated by the exchange letter that pointed to them."""
    letters = filings.drop(columns=["url", "file", "source"]).drop_duplicates([*KEYS, "filed_at"])
    return letters.merge(site, on=[*KEYS, "filed_at"]).assign(source="company_site")


def fits_quarter(filings: pd.DataFrame) -> pd.Series:
    """A company-site link can lead to another quarter's PDF: its date, title or name must fit."""
    named = [
        (f.fiscal_year, f.fiscal_quarter)
        in (quarter_of(f.cover or ""), quarter_of(f.url.rsplit("/", 1)[-1]))
        for f in filings.fillna({"cover": ""}).itertuples()
    ]
    return filings.call_date.notna() | pd.Series(named, index=filings.index)


def main() -> None:
    filings = pd.read_parquet(path("interim") / "transcript_filings.parquet")
    filings["file"] = [str(Path(pdf_name(u)).with_suffix(".pdf")) for u in filings.url]
    filings["source"] = "nse"
    site_list = path("interim") / "company_site_transcripts.parquet"
    if site_list.exists():
        filings = pd.concat([filings, site_filings(filings, pd.read_parquet(site_list))])
    pdfs = [
        path("raw") / FOLDERS[s] / f for f, s in set(zip(filings.file, filings.source, strict=True))
    ]
    pdfs = sorted(p for p in pdfs if p.exists())
    with ProcessPoolExecutor() as pool:
        parsed = pd.DataFrame(pool.map(parse_file, pdfs, chunksize=4))
    filings = filings.merge(parsed, on="file", how="left")
    filings["status"] = filings.status.fillna("not_downloaded")
    filings["n_turns"] = filings.n_turns.fillna(0).astype(int)
    filings["call_date"] = pd.to_datetime(
        [
            call_date(c or "", f)
            for c, f in zip(filings.cover.fillna(""), filings.filed_at, strict=True)
        ]
    )

    wrong = (filings.source == "company_site") & (filings.n_turns > 0) & ~fits_quarter(filings)
    filings.loc[wrong, "status"] = "date_mismatch"

    calls = best_filing(filings).reset_index(names="call_id")
    good = calls[calls.status == "ok"]
    turns = pd.DataFrame([{"call_id": c.call_id, **t} for c in good.itertuples() for t in c.turns])
    sentences = pd.DataFrame(
        [
            {"call_id": t.call_id, "turn_seq": t.seq_no, "seq_no": i, "text": s}
            for t in turns.itertuples()
            if t.role != "moderator"
            for i, s in enumerate(split_sentences(t.text), 1)
        ]
    )
    out = path("processed")
    out.mkdir(parents=True, exist_ok=True)
    calls.drop(columns=["turns", "cover"]).to_parquet(out / "calls.parquet", index=False)
    turns.to_parquet(out / "turns.parquet", index=False)
    sentences.to_parquet(out / "sentences.parquet", index=False)
    print(calls.status.value_counts().to_string())
    print(f"{len(turns)} turns, {len(sentences)} sentences")


if __name__ == "__main__":
    main()
