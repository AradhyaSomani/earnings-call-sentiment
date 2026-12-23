import numpy as np
import pandas as pd
import pytest

from ecs.events.regress import CONTROLS, effect, fama_macbeth, fit, holm, shuffled


@pytest.fixture
def panel():
    """60 companies over 8 quarters; tone moves the return by 100 bps, `noise` by nothing."""
    rng = np.random.default_rng(3)
    rows = pd.DataFrame(
        [(f"C{c}", 2023 + q // 4, q % 4 + 1, c % 5 == 0) for c in range(60) for q in range(8)],
        columns=["symbol", "fiscal_year", "fiscal_quarter", "lender"],
    )
    n = len(rows)
    for name in [*CONTROLS, "tone", "noise"]:
        rows[name] = rng.normal(size=n)
    rows["industry"] = [f"I{int(s[1:]) % 4}" for s in rows.symbol]
    market = rows.fiscal_quarter * 0.02
    rows["car"] = (
        0.01 * rows.tone + 0.02 * rows.profit_yoy * (1 + rows.lender) + market
    ) + rng.normal(0, 0.02, n)
    return rows


def test_known_effect_is_recovered(panel):
    for industry in (False, True):
        out = effect(fit(panel, "car", ["tone"], industry), "tone")
        assert out["bps"] == pytest.approx(100, abs=30)
        assert out["p"] < 0.01 and out["n"] == 480
    assert fama_macbeth(panel, "car", "tone")["bps"] == pytest.approx(100, abs=30)
    assert shuffled(panel, "car", "tone", times=200) < 0.01


def test_noise_has_no_effect(panel):
    assert abs(effect(fit(panel, "car", ["noise"]), "noise")["bps"]) < 40
    assert shuffled(panel, "car", "noise", times=200) > 0.02


def test_rows_without_a_control_are_left_out(panel):
    panel.loc[:9, "profit_yoy"] = np.nan
    assert effect(fit(panel, "car", ["tone"]), "tone")["n"] == 470


def test_a_sample_without_lenders_can_be_fitted(panel):
    out = fit(panel[~panel.lender], "car", ["tone"])
    assert "lender" not in out.params


def test_holm_scales_the_smallest_p_by_the_number_of_tests():
    assert holm(pd.Series([0.01, 0.04, 0.5])).tolist() == pytest.approx([0.03, 0.08, 0.5])
