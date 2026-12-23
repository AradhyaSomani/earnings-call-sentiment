"""Parse every downloaded transcript into the calls, turns and sentences tables."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from ecs.config import path
from ecs.ingest.company_sites import quarter_of
from ecs.ingest.transcripts import pdf_name
from ecs.parse.dates import call_date
from ecs.parse.parts import only_press
from ecs.parse.pdf_to_text import extract_cached
from ecs.parse.reconcile import corrections
from ecs.parse.sections import TaggedTurn, tag_sections
from ecs.parse.sentences import split_sentences
from ecs.parse.speakers import Call, Turn, has_title, name_key, parse_call, settle_spellings

FOLDERS = {"nse": "transcripts", "company_site": "company_sites"}
KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]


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


MAX_LAG_DAYS = 10  # between the results and the call; nearly all are held within a day
MAX_UNREAD = 1500  # words before the first turn; a cover letter and list of names are shorter


def describe(call: Call, n_pages: int, n_ocr: int) -> dict:
    """The status of a parsed call and its turns as rows."""
    tagged = tag_sections(call)
    has_qa = call.qa_start is not None
    result = status(len(tagged), n_pages, n_ocr, has_qa, roles_plausible(tagged))
    if result == "ok" and call.unread > MAX_UNREAD:
        result = "opening_not_read"
    return {
        "status": result,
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


def parse_file(pdf: Path) -> dict:
    try:
        doc = extract_cached(pdf, path("interim") / "pages")
    except Exception as error:  # a damaged PDF must not stop the other 1,500
        return {"file": pdf.name, "status": "unreadable", "error": repr(error)[:200]}
    call = parse_call(doc.text)
    row = describe(call, doc.n_pages, len(doc.ocr_pages))
    if row["status"] == "ok" and only_press(" ".join(t.text for t in call.turns)):
        row["status"] = "press_call"
    return {
        "file": pdf.name,
        **row,
        "n_pages": doc.n_pages,
        "n_ocr_pages": len(doc.ocr_pages),
        "n_turns": len(call.turns),
        "cover": doc.opening + "\n" + doc.text[:4000],
        "call": call,
    }


def correct_roles(calls: pd.DataFrame) -> int:
    """Settle roles that disagree with the speaker's other calls; returns how many changed."""
    readable = calls[calls.status.isin(["ok", "roles_uncertain"])]
    speakers = pd.DataFrame(
        [
            {
                "call_id": c.Index,
                "symbol": c.symbol,
                "name": name,
                "role": t.role,
                "listed": name in c.call.listed,
                "titled": has_title(t.speaker),
            }
            for c in readable.itertuples()
            for t in c.call.turns
            if (name := name_key(t.speaker))
        ]
    ).drop_duplicates(["call_id", "name"], keep="last")
    changed = corrections(speakers)
    for call_id, rows in changed.groupby("call_id"):
        role = dict(zip(rows.name, rows.role, strict=True))
        old = calls.at[call_id, "call"]
        turns = [
            Turn(t.seq_no, t.speaker, role.get(name_key(t.speaker), t.role), t.text)
            for t in old.turns
        ]
        settle_spellings(turns)
        row = describe(
            Call(turns, old.qa_start, old.listed, old.unread),
            calls.at[call_id, "n_pages"],
            calls.at[call_id, "n_ocr_pages"],
        )
        calls.at[call_id, "status"], calls.at[call_id, "turns"] = row["status"], row["turns"]
    return len(changed)


def off_results(filings: pd.DataFrame, released: pd.DataFrame) -> pd.Series:
    """Calls held before the quarter's results or long after them: about a deal, or a yearly
    investor day. A call or release without a known date gets the benefit of the doubt."""
    at = filings[KEYS].merge(released, on=KEYS, how="left").released_at
    late = (filings.call_date.to_numpy() - at.dt.normalize()).dt.days
    return pd.Series((late.notna() & ~late.between(-1, MAX_LAG_DAYS)).to_numpy(), filings.index)


def best_filing(filings: pd.DataFrame) -> pd.DataFrame:
    """One filing per company-quarter: a parsed one over any other, a press call last,
    then the most turns."""
    rank = filings.status.map({"ok": 0, "press_call": 2}).fillna(1)
    ranked = filings.assign(rank=rank).sort_values(
        ["rank", "n_turns", "filed_at"], ascending=[True, False, True]
    )
    return ranked.drop_duplicates(KEYS).drop(columns="rank").sort_values(KEYS, ignore_index=True)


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


def repeats(calls: pd.DataFrame) -> pd.Series:
    """Calls with the same words as an earlier call of the same company: a wrong upload.

    ACC and Ambuja Cements hold joint calls, so two companies may share a transcript.
    """
    words = [
        hash(" ".join(t["text"] for t in turns)) if isinstance(turns, list) and turns else -i - 1
        for i, turns in enumerate(calls.turns)
    ]
    same = calls.assign(words=words).sort_values("filed_at").duplicated(["symbol", "words"])
    return same.reindex(calls.index)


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

    released = path("interim") / "results_released.parquet"
    if released.exists():
        other = off_results(filings, pd.read_parquet(released)) & (filings.status == "ok")
        filings.loc[other, "status"] = "not_results_call"

    calls = best_filing(filings).reset_index(names="call_id")
    print(f"{correct_roles(calls)} roles corrected from the speaker's other calls")
    calls.loc[repeats(calls), "status"] = "repeats_earlier_call"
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
    calls.drop(columns=["turns", "cover", "call"]).to_parquet(out / "calls.parquet", index=False)
    turns.to_parquet(out / "turns.parquet", index=False)
    sentences.to_parquet(out / "sentences.parquet", index=False)
    print(calls.status.value_counts().to_string())
    print(f"{len(turns)} turns, {len(sentences)} sentences")


if __name__ == "__main__":
    main()
