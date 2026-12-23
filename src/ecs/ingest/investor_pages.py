"""Fetch transcripts from the investor pages listed in config/investor_pages.csv.

For companies whose exchange letters link to no PDF, or to one that has since moved.
"""

import html
import re
from collections import Counter
from collections.abc import Iterator
from io import BytesIO
from urllib.parse import urljoin

import pandas as pd
import pdfplumber
from bs4 import BeautifulSoup

from ecs.config import ROOT, path, settings
from ecs.ingest.company_sites import SiteReader, quarter_of, save, store
from ecs.ingest.http import Fetcher
from ecs.parse.dates import call_date

_TRANSCRIPT = re.compile(r"trans?cri?pt|analysttrans", re.I)
# Calls with lenders or the press, not with equity analysts.
_OTHER_CALL = re.compile(r"\bdebt|media[ -]*(conference|call)|press[ -]*conference", re.I)
# Quoted PDF addresses in scripts and JSON.
_PDF = re.compile(r"""["']([^"'<>]+?\.pdf(?:[/?][^"'<>\s]*)?)["'](?=(.{0,60}))""", re.I | re.S)


def page_links(body: bytes, page: str) -> dict[str, tuple[int, int] | None]:
    """Transcript PDFs on a page, with the quarter that their name or label gives, if any."""
    text = body.decode("utf-8", errors="ignore")
    soup = BeautifulSoup(text, "html.parser")
    if base := soup.find("base", href=True):
        page = urljoin(page, base["href"])
    candidates = [
        (a["href"], f"{a.get_text(' ', strip=True)} {a.get('title', '')}")
        for a in soup.find_all("a", href=True)
        if ".pdf" in a["href"].lower()
    ]
    candidates = [(link, label) for link, label in candidates if _TRANSCRIPT.search(link + label)]
    for m in _PDF.finditer(re.sub(r"\\+([/\"])", r"\1", html.unescape(text))):
        if "/" in m[1] and _TRANSCRIPT.search(m[1]):  # a bare file name is not an address
            candidates.append((m[1], m[2]))
    found: dict[str, tuple[int, int] | None] = {}
    for link, label in candidates:
        name = re.split(r"\.pdf", link, flags=re.I)[0].rsplit("/", 1)[-1]
        if _OTHER_CALL.search(f"{name.replace('_', ' ')} {label}"):
            continue
        found.setdefault(urljoin(page, link.strip()), quarter_of(name) or quarter_of(label))
    return found


def _lt_pages(fetcher: Fetcher, page: str, years: list[int]) -> Iterator[bytes]:
    """Larsen & Toubro shows a year only after its form is sent back."""
    page = page.split("?")[0]
    first = fetcher.get(page, starts_with=b"<")
    if first is None:
        return
    fields = {i["name"]: i.get("value", "") for i in BeautifulSoup(first, "html.parser")("input")}
    for year in years:
        data = {**fields, "__EVENTTARGET": "ddlDtYr", "ddlDtYr": f"FY{year}"}
        answer = fetcher.session.post(page, data=data, timeout=fetcher.timeout)
        if answer.ok:
            yield answer.content


def _opening(body: bytes) -> str:
    with pdfplumber.open(BytesIO(body)) as doc:
        return "\n".join(p.extract_text() or "" for p in doc.pages[:3])[:4000]


def match_by_date(opening: str, letters: pd.DataFrame) -> int | None:
    """Index of the letter filed soonest after the call date printed in the transcript."""
    for letter in letters.sort_values("filed_at").itertuples():
        if call_date(opening, letter.filed_at) is not None:
            return letter.Index
    return None


def main() -> None:
    http = settings()["http"]
    fetcher = Fetcher(
        path("raw"), http["user_agent"], http["min_interval_seconds"], http["timeout_seconds"]
    )
    reader = SiteReader(fetcher)
    calls = pd.read_parquet(path("processed") / "calls.parquet")
    waiting = calls[calls.status == "cover_letter_only"]
    rows, asked = [], Counter()
    for source in pd.read_csv(ROOT / "config" / "investor_pages.csv").itertuples():
        letters = waiting[waiting.symbol == source.symbol]
        asked[source.symbol] = len(letters)
        quarters = {
            (int(y), int(q)): i
            for i, y, q in zip(
                letters.index, letters.fiscal_year, letters.fiscal_quarter, strict=True
            )
        }
        links: dict[str, tuple[int, int] | None] = {}
        if source.symbol == "LT":
            for body in _lt_pages(fetcher, source.url, sorted({y for y, _ in quarters})):
                links |= page_links(body, source.url)
        else:
            for url in {source.url.format(year=y, quarter=q) for y, q in quarters}:
                if body := reader.get(url, b""):
                    links |= page_links(body, url)
        for url, when in sorted(links.items(), key=lambda link: link[1] is None):
            if letters.empty:
                break
            # A named quarter that isn't wanted needs no download; an unnamed one does.
            if when and when not in quarters:
                continue
            if (body := reader.get(url, b"%PDF")) is None:
                continue
            index = quarters.get(when) if when else match_by_date(_opening(body), letters)
            if index is not None and index in letters.index:
                rows.append(store(letters.loc[index], url, body))
                letters = letters.drop(index)
    if rows:
        save(rows)
    got = Counter(r["symbol"] for r in rows)
    print("\n".join(f"{s}: {got[s]} of {n} letters" for s, n in asked.items()))


if __name__ == "__main__":
    main()
