import pandas as pd
import pytest

from ecs.score.validate import agreement, tone_by_growth


def test_agreement_counts_the_neutral_class():
    truth = pd.Series(["positive", "negative", "neutral", "neutral"])
    out = agreement(truth, pd.Series(["positive", "neutral", "neutral", "neutral"]))
    assert out["accuracy"] == 0.75
    assert out["f1_negative"] == 0 and out["f1_neutral"] == pytest.approx(0.8)
    assert out["macro_f1"] == pytest.approx(0.6)


def test_tone_is_split_by_profit_growth():
    keys = {"symbol": list("ABCDE"), "fiscal_year": 2023, "fiscal_quarter": 1}
    signals = pd.DataFrame({**keys, "scorer": "s", "net_tone": [0.3, 0.2, 0.1, 0.0, 9]})
    results = pd.DataFrame({**keys, "profit_yoy": [0.1, 0.2, -0.1, -0.3, None]})
    row = tone_by_growth(signals, results).iloc[0]
    assert (row.n_grew, row.n_fell) == (2, 2)
    assert row.tone_grew == pytest.approx(0.25) and row.tone_fell == pytest.approx(0.05)
