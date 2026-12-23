import numpy as np
import pandas as pd
import pytest

from ecs.events.regress import CONTROLS
from ecs.events.results import at_placebo, family, fifths, main_table, variants


@pytest.fixture
def events():
    rng = np.random.default_rng(5)
    rows = pd.DataFrame(
        [(f"C{c}", 2023 + q // 4, q % 4 + 1) for c in range(50) for q in range(8)],
        columns=["symbol", "fiscal_year", "fiscal_quarter"],
    )
    n = len(rows)
    rows["call_id"] = range(n)
    for name in CONTROLS:
        rows[name] = rng.normal(size=n)
        rows[f"{name}_placebo"] = -rows[name]
    for name in ("car_0_1", "car_2_20"):
        for suffix in ("", "_placebo", "_adjusted"):
            rows[name + suffix] = rng.normal(0, 0.03, n)
    return rows.assign(reason=None, lender=rows.symbol.isin(["C1", "C2"]), call_time_known=True)


@pytest.fixture
def signals(events):
    keys = ["symbol", "fiscal_year", "fiscal_quarter", "call_id"]
    parts = []
    for scorer in ("finbert", "lm_dictionary"):
        part = events[keys].assign(scorer=scorer)
        for i, name in enumerate(["net_tone", "qa_gap", "tone_change_qoq", "analyst_neg_share"]):
            part[name] = np.random.default_rng(i).normal(size=len(events))
        parts.append(part.assign(uncertainty_ratio=part.net_tone.to_numpy()[::-1]))
    return pd.concat(parts, ignore_index=True)


def test_family_has_uncertainty_once(signals):
    assert len(family(signals)) == 9
    assert ("finbert", "uncertainty_ratio") not in family(signals)


def test_support_needs_the_predicted_sign(events, signals):
    tone = signals[signals.scorer == "finbert"].set_index("call_id").net_tone
    for direction in (1, -1):
        moved = events.assign(car_0_1=events.car_0_1 + direction * 0.02 * events.call_id.map(tone))
        table = main_table(moved, signals).set_index(["scorer", "signal", "window"])
        row = table.loc[("finbert", "net_tone", "car_0_1")]
        assert row.p_holm < 0.05
        assert row.supported == (direction == 1)


def test_placebo_moves_the_prior_return_too(events):
    moved = at_placebo(events)
    assert (moved.ret_before == events.ret_before_placebo).all()
    assert (moved.car_2_20 == events.car_2_20_placebo).all()
    assert variants(events)["without the 10 largest"].symbol.nunique() == 40


def test_fifths_start_from_the_first_day(events, signals):
    paths = pd.DataFrame(
        [(c, d, 0.01) for c in events.call_id for d in range(-5, 3)],
        columns=["call_id", "rel_day", "ar"],
    )
    table = fifths(events, signals, paths)
    assert table.groupby(["scorer", "fifth"]).size().eq(8).all()
    assert table[table.rel_day == 2]["mean"].tolist() == pytest.approx([0.08] * 10)
    assert table[table.rel_day == 0]["size"].tolist() == [80] * 10
