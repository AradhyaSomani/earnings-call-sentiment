import matplotlib
import pandas as pd
import pytest

from ecs.config import ROOT
from ecs.score import upload
from ecs.score.lm_dictionary import LMDictionary

CALL = (ROOT / "tests" / "fixtures" / "synthetic_call.txt").read_text()


def pdf(tmp_path, pages: int = 1) -> bytes:
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    file = tmp_path / "call.pdf"
    with PdfPages(file) as out:
        for _ in range(pages):
            fig = plt.figure(figsize=(8, 11))
            fig.text(0.1, 0.5, "Please find enclosed the transcript.\n" * 8)
            out.savefig(fig)
            plt.close(fig)
    return file.read_bytes()


@pytest.fixture
def transcript(tmp_path, monkeypatch) -> upload.Transcript:
    from ecs.parse.pdf_to_text import Document

    monkeypatch.setattr(upload, "extract", lambda file: Document(CALL, 1, [], CALL))
    return upload.read(pdf(tmp_path))


def test_files_that_are_not_transcripts_are_refused_with_a_reason(tmp_path, monkeypatch):
    with pytest.raises(upload.UnreadableTranscript, match="not a PDF"):
        upload.read(b"hello")
    with pytest.raises(upload.UnreadableTranscript, match="damaged"):
        upload.read(b"%PDF-1.4 and then nothing")
    with pytest.raises(upload.UnreadableTranscript, match="cover letter|speakers"):
        upload.read(pdf(tmp_path))
    monkeypatch.setattr(upload, "MAX_PAGES", 1)
    with pytest.raises(upload.UnreadableTranscript, match="more than 1 pages"):
        upload.read(pdf(tmp_path, pages=2))
    monkeypatch.setattr(upload, "MAX_BYTES", 10)
    with pytest.raises(upload.UnreadableTranscript, match="larger"):
        upload.read(pdf(tmp_path))


def test_an_uploaded_call_gets_the_same_signals_as_a_stored_one(transcript, monkeypatch):
    words = {"positive": {"GROWTH", "STRONG"}, "negative": {"WEAK", "DECLINE"}}
    words |= {k: set() for k in ("uncertainty", "litigious", "constraining")}
    monkeypatch.setattr(upload, "scorer", lambda name: LMDictionary(words, 3))
    rows, features = upload.score(transcript, "lm_dictionary")
    assert "moderator" not in set(rows.role)
    assert set(features.section) == {"all", "prepared", "qa"}
    found = upload.signals(features, last_tone=0.1)
    whole = (rows.label == "positive").mean() - (rows.label == "negative").mean()
    assert found["net_tone"] == pytest.approx(whole)
    assert found["tone_change_qoq"] == pytest.approx(whole - 0.1)
    assert "tone_change_qoq" not in upload.signals(features)


def test_rank_is_the_share_of_calls_below():
    history = pd.Series([0.1, 0.2, 0.3, 0.4, None])
    assert upload.rank(0.25, history) == 50
    assert upload.rank(0.2, history) == 37.5
    assert upload.rank(1, history) == 100
