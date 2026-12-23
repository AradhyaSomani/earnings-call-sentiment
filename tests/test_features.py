import pandas as pd
import pytest

from ecs.score.features import by_section, signals, standardise, tone_change


def rows(call_id, *sentences):
    return pd.DataFrame(sentences, columns=["section", "kind", "label"]).assign(call_id=call_id)


def test_sections_and_question_side():
    table = by_section(
        rows(
            1,
            ("prepared", "statement", "positive"),
            ("prepared", "statement", "neutral"),
            ("qa", "question", "negative"),
            ("qa", "question", "neutral"),
            ("qa", "answer", "positive"),
            ("qa", "answer", "negative"),
        )
    ).set_index("section")
    assert table.net_tone.to_dict() == pytest.approx({"all": 0, "prepared": 0.5, "qa": -0.25})
    assert table.analyst_neg_share["qa"] == 0.5 and table.mgmt_neg_share["qa"] == 0.5
    assert pd.isna(table.analyst_neg_share["all"])


def calls(*quarters):
    return pd.DataFrame(quarters, columns=["fiscal_year", "fiscal_quarter", "net_tone"]).assign(
        symbol="X", section="all"
    )


def test_tone_change_needs_the_quarter_before():
    change = tone_change(calls((2023, 4, 0.1), (2024, 1, 0.3), (2024, 3, 0.2)))
    assert change.iloc[1] == pytest.approx(0.2)
    assert change.isna().tolist() == [True, False, True]


def test_qa_gap_is_qa_minus_prepared():
    table = by_section(rows(1, ("prepared", "statement", "positive"), ("qa", "answer", "negative")))
    table = table.assign(
        symbol="X",
        fiscal_year=2023,
        fiscal_quarter=1,
        scorer="s",
        tone_change_qoq=None,
        uncertainty_ratio=0.1,
    )
    assert signals(table).qa_gap.tolist() == [-2]


def test_standardising_uses_only_the_same_quarter():
    table = pd.DataFrame(
        {
            "scorer": "s",
            "fiscal_year": 2023,
            "fiscal_quarter": [1, 1, 1, 2, 2, 2],
            "x": [1.0, 2, 3, 100, 200, 300],
        }
    )
    out = standardise(table, ["x"])
    assert out.x[:3].tolist() == pytest.approx(out.x[3:].tolist())
    assert out.x[:3].mean() == pytest.approx(0)
