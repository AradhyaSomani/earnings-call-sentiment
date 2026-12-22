"""Fetch transcripts from company sites when the exchange filing is only a letter with a link."""

import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urljoin, urlparse

import pandas as pd
import pdfplumber
from bs4 import BeautifulSoup
from pdfplumber.utils.exceptions import MalformedPDFException

from ecs.config import path, settings
from ecs.ingest.http import Fetcher, RateLimited

_URL = re.compile(r"https?\s*:\s*//[^\s<>)”\"]+", re.I)
_TRANSCRIPT = re.compile(r"trans?cri?pt", re.I)
_FY = r"(?:fy|f\.y\.)\s*[-_' ’]*(?:20)?(\d\d)(?:\s*[-_/]\s*(?:20)?(\d\d))?(?!\d)"
_QUARTER_YEAR = [
    (re.compile(rf"\bq\s*([1-4])[\s_,'’-]*(?:and[\s_-]*h[12][\s_-]*)?{_FY}", re.I), "q_fy"),
    (re.compile(rf"\b([1-4])\s*q[\s_,'’-]*{_FY}", re.I), "q_fy"),
    (re.compile(rf"{_FY}[\s_,'’-]*q\s*([1-4])", re.I), "fy_q"),
    (re.compile(r"\bq\s*([1-4])[\s_-]*(?:20)?(\d\d)\s*[-_/]\s*(?:20)?(\d\d)(?!\d)", re.I), "q_fy"),
]


def quarter_of(text: str) -> tuple[int, int] | None:
    """Fiscal year and quarter in a link or file name: 'Q2-FY25', 'Q4 FY 2025-26', '3QFY24'."""
    text = re.sub(r"[_%]+(?:20)?|\s+", " ", unquote(text).replace("_", " "))
    for pattern, order in _QUARTER_YEAR:
        if m := pattern.search(text):
            q, y1, y2 = m.groups() if order == "q_fy" else (m[3], m[1], m[2])
            return 2000 + int(y2 or y1), int(q)
    return None


def clean_link(url: str) -> str:
    """Unwrap mail-scanner and viewer links, and cut text glued on after '.pdf'."""
    url = re.sub(r"\s+", "", url)
    query = parse_qs(urlparse(url).query)
    if "safelinks.protection.outlook.com" in url and "url" in query:
        url = query["url"][0]
    elif "pdf-viewer" in url and "src" in query:
        url = urljoin(url, unquote(query["src"][0]))
    return re.sub(r"(\.pdf)[A-Z][A-Za-z]*.*$", r"\1", url.rstrip(".,;"))


def _live_links(pdf: Path) -> list[str]:
    """Clickable links; a page whose link objects are damaged is skipped."""
    links = []
    try:
        with pdfplumber.open(pdf) as doc:
            for page in doc.pages:
                try:
                    links += [h["uri"] for h in page.hyperlinks if h.get("uri")]
                except MalformedPDFException:
                    continue
    except MalformedPDFException:
        pass
    return links


def letter_links(pdf: Path, text: str) -> list[str]:
    """Links in the letter: live ones first, then any printed ones, rejoined across lines."""
    joined = re.sub(r"(?<=[/\w%-])\n(?=[\w/%.-])", "", text)
    links = [clean_link(u) for u in _live_links(pdf) + _URL.findall(joined)]
    return list(dict.fromkeys(u for u in links if u.lower().startswith("http")))


def transcript_links(html: bytes, page: str) -> dict[tuple[int, int], str]:
    """Transcript PDFs on an investor page, by the quarter in their link text or file name."""
    found: dict[tuple[int, int], str] = {}
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        url = clean_link(urljoin(page, a["href"]))
        label = f"{a.get_text(' ', strip=True)} {a.get('title', '')} {url.rsplit('/', 1)[-1]}"
        if ".pdf" in url.lower() and _TRANSCRIPT.search(label) and (when := quarter_of(label)):
            found.setdefault(when, url)
    return found


def _safe(url: str) -> str:
    return quote(url, safe=":/?&=%~+,;@!()'")


class SiteReader:
    """Fetches from company sites and gives up on a host after three failures in a row."""

    def __init__(self, fetcher: Fetcher):
        self.fetcher = fetcher
        self.failures: Counter[str] = Counter()
        self.pages: dict[str, dict[tuple[int, int], str]] = {}

    def _get(self, url: str, starts_with: bytes) -> bytes | None:
        host = urlparse(url).netloc
        if self.failures[host] >= 3:
            return None
        try:
            body = self.fetcher.get(_safe(url), starts_with)
        except RateLimited:
            self.failures[host] = 3
            return None
        self.failures[host] = 0 if body else self.failures[host] + 1
        return body

    def transcript(self, links: list[str], when: tuple[int, int]) -> tuple[str, bytes] | None:
        """What a letter points to: a direct PDF link, or a transcript listed on a linked page."""
        direct = [u for u in links if ".pdf" in u.lower()]
        for url in direct:
            if body := self._get(url, b"%PDF"):
                return url, body
        for page in links:
            if page in direct or urlparse(page).path in ("", "/") or re.search(r"\.mp[34]", page):
                continue
            if page not in self.pages:
                html = self._get(page, b"<")
                self.pages[page] = transcript_links(html, page) if html else {}
            url = self.pages[page].get(when)
            if url and (body := self._get(url, b"%PDF")):
                return url, body
        return None


def main() -> None:
    http = settings()["http"]
    fetcher = Fetcher(
        path("raw"), http["user_agent"], http["min_interval_seconds"], http["timeout_seconds"]
    )
    calls = pd.read_parquet(path("processed") / "calls.parquet")
    letters = calls[calls.status == "cover_letter_only"]
    raw, pages_dir = path("raw") / "transcripts", path("interim") / "pages"
    out = path("raw") / "company_sites"
    out.mkdir(parents=True, exist_ok=True)
    reader = SiteReader(fetcher)
    rows = []
    for call in letters.itertuples():
        text = "\n".join(json.loads((pages_dir / f"{Path(call.file).stem}.json").read_text()))
        when = (int(call.fiscal_year), int(call.fiscal_quarter))
        got = reader.transcript(letter_links(raw / call.file, text), when)
        if got:
            url, body = got
            name = f"{re.sub(r'[^A-Z0-9]', '_', call.symbol)}_FY{when[0]}Q{when[1]}.pdf"
            (out / name).write_bytes(body)
            rows.append(
                {
                    "symbol": call.symbol,
                    "fiscal_year": when[0],
                    "fiscal_quarter": when[1],
                    "filed_at": call.filed_at,
                    "url": url,
                    "file": name,
                }
            )
    pd.DataFrame(rows).to_parquet(path("interim") / "company_site_transcripts.parquet", index=False)
    print(f"{len(rows)} of {len(letters)} letters led to a PDF")
    for page, found in reader.pages.items():
        print(f"{len(found):3} transcripts listed on {page}")
    print("gave up on", sorted(h for h, n in reader.failures.items() if n >= 3))


if __name__ == "__main__":
    main()
