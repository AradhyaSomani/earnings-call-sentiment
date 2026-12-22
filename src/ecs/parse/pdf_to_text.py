"""Extract text from transcript PDFs and strip repeated headers, footers and page numbers."""

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

MIN_CHARS = 50  # a page with less text than this is probably a scan
_PAGE_NO = re.compile(r"^\W*(page\s*)?\d{1,3}(\s*(of|/)\s*\d{1,3})?\W*$", re.I)


@dataclass
class Document:
    text: str
    n_pages: int
    ocr_pages: list[int]  # 1-based pages with almost no text
    opening: str = ""  # uncleaned start: a call date repeated as a page header survives here


def _shape(line: str) -> str:
    """Digits are masked so that 'Page 3 of 20' and 'Page 4 of 20' count as one line."""
    return re.sub(r"\d+", "#", line.strip().lower())


def clean_pages(pages: list[str], edge: int = 3) -> str:
    split = [[ln.strip() for ln in p.splitlines() if ln.strip()] for p in pages]
    counts = Counter()
    for lines in split:
        counts.update({_shape(ln) for ln in lines[:edge] + lines[-edge:]})
    repeated = {s for s, n in counts.items() if n >= 3 and n > len(pages) / 2}

    kept = []
    for lines in split:
        for i, line in enumerate(lines):
            at_edge = i < edge or i >= len(lines) - edge
            if at_edge and (_shape(line) in repeated or _PAGE_NO.match(line)):
                continue
            kept.append(line)
    return "\n".join(kept)


def extract_cached(pdf: Path, folder: Path) -> Document:
    """`extract`, keeping the page text as JSON: it takes 50 times longer than parsing does."""
    cached = folder / f"{pdf.stem}.json"
    if cached.exists():
        return _document(json.loads(cached.read_text()))
    pages = _pages(pdf)
    folder.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps(pages))
    return _document(pages)


def extract(pdf: Path) -> Document:
    return _document(_pages(pdf))


def _pages(pdf: Path) -> list[str]:
    with pdfplumber.open(pdf) as doc:
        return [page.extract_text() or "" for page in doc.pages]


def _document(pages: list[str]) -> Document:
    empty = [i for i, p in enumerate(pages, 1) if len(p.strip()) < MIN_CHARS]
    return Document(clean_pages(pages), len(pages), empty, "\n".join(pages)[:4000])
