"""Extract text from transcript PDFs and strip repeated headers, footers and page numbers."""

import json
import logging
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
import pytesseract

os.environ.setdefault("OMP_THREAD_LIMIT", "1")  # Tesseract's threads fight the parser's processes
logging.getLogger("pdfminer").setLevel(logging.ERROR)
MIN_CHARS = 50  # a page with less text than this is probably a scan
_PAGE_NO = re.compile(r"^\W*(page\s*)?\d{1,3}(\s*(of|/)\s*\d{1,3})?\W*$", re.I)

# Joined letters that Word's Calibri font leaves without a character, by glyph number.
_JOINED = {"332": "ft", "414": "tf", "415": "ti", "425": "tt", "427": "tti", "431": "ff"}
_GLYPH = re.compile(rf"\(cid:({'|'.join(_JOINED)})\)")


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


def _words_run_together(text: str) -> bool:
    words = text.split()
    return sum(len(w) > 18 and w.isalpha() for w in words) > 0.004 * len(words)


def _pages(pdf: Path) -> list[str]:
    with pdfplumber.open(pdf) as doc:
        pages = [page.extract_text() or "" for page in doc.pages]
        if _words_run_together(" ".join(pages)):  # narrow spaces need a tighter setting
            pages = [page.extract_text(x_tolerance=1.5) or "" for page in doc.pages]
        for i, page in enumerate(doc.pages):
            if len(pages[i].strip()) < MIN_CHARS and page.images:
                pages[i] = _ocr(page)
    return pages


def _ocr(page: pdfplumber.page.Page) -> str:
    """Read a scanned page; without Tesseract installed it stays empty and is counted as such."""
    try:
        return pytesseract.image_to_string(page.to_image(resolution=200).original)
    except pytesseract.TesseractNotFoundError:
        return ""


def _document(pages: list[str]) -> Document:
    pages = [_GLYPH.sub(lambda m: _JOINED[m[1]], p) for p in pages]
    empty = [i for i, p in enumerate(pages, 1) if len(p.strip()) < MIN_CHARS]
    return Document(clean_pages(pages), len(pages), empty, "\n".join(pages)[:4000])
