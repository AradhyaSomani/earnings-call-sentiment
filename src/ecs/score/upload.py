"""Score one transcript that is not in the data, without saving anything."""

import importlib.util
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd
import pdfplumber

from ecs.config import ROOT, settings
from ecs.parse.batch import describe
from ecs.parse.parts import only_press
from ecs.parse.pdf_to_text import extract
from ecs.parse.sentences import split_sentences
from ecs.parse.speakers import parse_call
from ecs.score.base import Scorer
from ecs.score.features import by_section
from ecs.score.run import build

MAX_BYTES = 20 * 2**20
MAX_PAGES = 80
SCORERS = ("lm_dictionary", "finbert")

PROBLEMS = {
    "needs_ocr": "Most pages are scans that could not be read.",
    "cover_letter_only": "This looks like a cover letter without the transcript.",
    "layout_not_recognised": "No speakers were found, so this may not be a call transcript.",
    "no_qa_found": "No question and answer session was found.",
    "roles_uncertain": "Management and analysts could not be told apart reliably.",
    "opening_not_read": "A long opening part could not be matched to a speaker.",
    "press_call": "This looks like a call with journalists, not analysts.",
}


class UnreadableTranscript(ValueError):
    """The file can't be scored; the message says why."""


@dataclass
class Transcript:
    sentences: pd.DataFrame  # turn_seq, speaker, role, section, kind, text
    n_pages: int
    status: str  # "ok", or a key of PROBLEMS


def read(data: bytes) -> Transcript:
    if len(data) > MAX_BYTES:
        raise UnreadableTranscript(f"The file is larger than {MAX_BYTES >> 20} MB.")
    if b"%PDF" not in data[:1024]:
        raise UnreadableTranscript("The file is not a PDF.")
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "upload.pdf"
        file.write_bytes(data)
        try:
            with pdfplumber.open(file) as pdf:
                n_pages = len(pdf.pages)
        except Exception as error:  # the library raises many kinds for a damaged file
            raise UnreadableTranscript("The PDF is damaged or protected.") from error
        if n_pages > MAX_PAGES:
            raise UnreadableTranscript(f"The PDF has more than {MAX_PAGES} pages.")
        doc = extract(file)
    call = parse_call(doc.text)
    row = describe(call, doc.n_pages, len(doc.ocr_pages))
    status = row["status"]
    if status == "ok" and only_press(" ".join(t.text for t in call.turns)):
        status = "press_call"
    sentences = pd.DataFrame(
        [
            {
                "turn_seq": t["seq_no"],
                **{k: t[k] for k in ("speaker", "role", "section", "kind")},
                "text": s,
            }
            for t in row["turns"]
            if t["role"] != "moderator"
            for s in split_sentences(t["text"])
        ]
    )
    if sentences.empty:
        problem = PROBLEMS.get(status, PROBLEMS["layout_not_recognised"])
        raise UnreadableTranscript(problem)
    return Transcript(sentences, doc.n_pages, status)


def available() -> dict[str, bool]:
    """Which scorers can run here: the word list is licensed and FinBERT needs PyTorch."""
    words = ROOT / settings()["scorers"]["lm_dictionary"]["master_dictionary"]
    torch = all(importlib.util.find_spec(m) for m in ("torch", "transformers"))
    return {"lm_dictionary": words.exists(), "finbert": torch}


@lru_cache
def scorer(name: str) -> Scorer:
    return build(name)


def score(transcript: Transcript, name: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The sentences with their scores, and the features of each section."""
    scores = scorer(name).score(transcript.sentences.text.tolist())
    rows = pd.concat([transcript.sentences, scores], axis=1).assign(call_id=0)
    return rows, by_section(rows).drop(columns="call_id")


def signals(features: pd.DataFrame, last_tone: float | None = None) -> dict[str, float]:
    """The pre-registered signals; the change needs the net tone of the call before."""
    by = features.set_index("section")
    out = {"net_tone": by.net_tone["all"]}
    if {"qa", "prepared"} <= set(by.index):
        out["qa_gap"] = by.net_tone["qa"] - by.net_tone["prepared"]
        out["analyst_neg_share"] = by.analyst_neg_share["qa"]
    if "uncertainty_ratio" in by:
        out["uncertainty_ratio"] = by.uncertainty_ratio["all"]
    if last_tone is not None:
        out["tone_change_qoq"] = out["net_tone"] - last_tone
    return {k: float(v) for k, v in out.items() if pd.notna(v)}


def rank(value: float, history: pd.Series) -> float:
    """Percentage of past calls below this value, counting ties as half."""
    history = history.dropna()
    return float(100 * ((history < value).mean() + (history == value).mean() / 2))
