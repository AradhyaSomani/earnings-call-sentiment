import pytest

from ecs.score.base import COLUMNS
from ecs.score.lm_dictionary import LMDictionary, load_word_lists


@pytest.fixture
def scorer(tmp_path):
    csv = tmp_path / "lm.csv"
    csv.write_text(
        "Word,Negative,Positive,Uncertainty,Litigious,Constraining\n"
        "STRONG,0,2009,0,0,0\nLOSS,2009,0,0,0,0\nMAY,0,0,2009,0,0\n"
        "OLD,-2020,0,0,0,0\nNULL,0,0,0,0,0\n"
        "QUESTION,2009,0,0,0,0\nGOOD,0,2009,0,0,0\n"
    )
    return LMDictionary(load_word_lists(csv))


def test_removed_words_are_not_loaded(scorer):
    assert scorer.words["negative"] == {"loss"}


def test_scores(scorer):
    out = scorer.score(["Strong quarter", "A loss", "Sales in crore", "strong loss", ""])
    assert set(COLUMNS) <= set(out.columns)
    assert out.label.tolist() == ["positive", "negative", "neutral", "neutral", "neutral"]
    assert out.score.tolist() == [1, -1, 0, 0, 0]
    assert (out.p_pos + out.p_neg + out.p_neu == 1).all()


def test_negation_flips_positive_words_inside_the_window(scorer):
    text = ["not a strong quarter", "wasn't strong", "not that it matters but strong"]
    assert scorer.score(text).label.tolist() == ["negative", "negative", "positive"]


def test_negation_leaves_negative_words_alone(scorer):
    assert scorer.score(["no loss"]).label.tolist() == ["negative"]


def test_uncertainty_count(scorer):
    assert scorer.score(["We may, or may not"]).uncertainty.tolist() == [2]


def test_call_boilerplate_has_no_tone(scorer):
    text = ["Good evening, my question is on margins", "It was a good quarter"]
    assert scorer.score(text).label.tolist() == ["neutral", "positive"]
