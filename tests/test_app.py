import pandas as pd

from ecs.app.text import tinted
from ecs.config import ROOT


def turn(text: str, label: str, score: float, seq: int = 1) -> dict:
    return {
        "turn_seq": seq,
        **{"speaker": "A <b>", "role": "management", "kind": "answer"},
        **{"text": text, "label": label, "score": score},
    }


def test_words_from_a_pdf_can_not_become_markup():
    html = tinted(pd.DataFrame([turn("<script>x</script> & more", "negative", -0.9)]))
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "A &lt;b&gt;" in html


def test_only_sentences_with_a_tone_are_tinted_and_turns_stay_apart():
    rows = pd.DataFrame(
        [
            turn("Good.", "positive", 0.9),
            turn("Fine.", "neutral", 0.0),
            turn("Bad.", "negative", -1, 2),
        ]
    )
    html = tinted(rows)
    assert html.count("<span") == 2 and html.count("<p>") == 2
    assert "Fine.</span>" not in html


def test_the_public_copy_holds_no_transcript_text():
    files = list((ROOT / "demo" / "data").rglob("*.parquet"))
    assert files
    for file in files:
        columns = set(pd.read_parquet(file).columns)
        assert not columns & {"text", "speaker", "key"}, file
