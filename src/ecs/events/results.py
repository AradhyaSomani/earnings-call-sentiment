"""Every pre-registered regression and check, saved as tables: python -m ecs.events.results

python -m ecs.events.results --holdout   FY26, refused before the holdout-frozen tag
"""

import sys

import pandas as pd

from ecs.config import path, save_result
from ecs.events.panel import sample_years
from ecs.events.regress import effect, fama_macbeth, fit, holm, shuffled
from ecs.score.features import SIGNALS, standardise

KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]
WINDOWS = ["car_0_1", "car_2_20"]
SIGN = {
    "net_tone": 1,
    "qa_gap": 1,
    "tone_change_qoq": 1,
    "analyst_neg_share": -1,
    "uncertainty_ratio": -1,
}


def family(signals: pd.DataFrame) -> list[tuple[str, str]]:
    """Scorer and signal pairs: uncertainty comes from the dictionary alone."""
    return [
        (scorer, signal)
        for scorer in sorted(signals.scorer.unique())
        for signal in SIGNALS
        if signal != "uncertainty_ratio" or scorer == "lm_dictionary"
    ]


def joined(events: pd.DataFrame, signals: pd.DataFrame, scorer: str) -> pd.DataFrame:
    """Usable events with one scorer's standardised signals."""
    chosen = signals[signals.scorer == scorer].drop(columns=KEYS)
    return events[events.reason.isna()].merge(chosen, on="call_id", validate="one_to_one")


def main_table(events: pd.DataFrame, signals: pd.DataFrame) -> pd.DataFrame:
    """The whole family of tests, with Holm-adjusted p-values across all of them."""
    rows = []
    for scorer, signal in family(signals):
        panel = joined(events, signals, scorer)
        for window in WINDOWS:
            found = effect(fit(panel, window, [signal]), signal)
            rows.append({"scorer": scorer, "signal": signal, "window": window, **found})
    table = pd.DataFrame(rows)
    table["p_holm"] = holm(table.p)
    right = table.bps * table.signal.map(SIGN) > 0
    table["supported"] = right & (table.p_holm < 0.05)
    return table


def at_placebo(events: pd.DataFrame) -> pd.DataFrame:
    """The same events 30 sessions earlier, with prior return and volatility from then too."""
    names = [*WINDOWS, "ret_before", "vol_before"]
    return events.drop(columns=names).rename(columns={f"{n}_placebo": n for n in names})


def variants(events: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The samples and definitions each result is repeated on."""
    size = events.groupby("symbol").log_market_cap.mean()
    largest = size.nlargest(10).index
    adjusted = events.drop(columns=WINDOWS).rename(columns={f"{w}_adjusted": w for w in WINDOWS})
    return {
        "placebo date": at_placebo(events),
        "market-adjusted returns": adjusted,
        "without the 10 largest": events[~events.symbol.isin(largest)],
        "without lenders": events[~events.lender],
        "call time known": events[events.call_time_known],
        # Not pre-registered: is it the call, or the results released just before it?
        "results traded before": events[events.results_traded.fillna(False).astype(bool)],
        "results out since last close": events[~events.results_traded.fillna(True).astype(bool)],
    }


def robustness(events: pd.DataFrame, signals: pd.DataFrame) -> pd.DataFrame:
    rows = []
    samples = variants(events)
    for scorer, signal in family(signals):
        for window in WINDOWS:
            name = {"scorer": scorer, "signal": signal, "window": window}
            whole = joined(events, signals, scorer)
            sector = effect(fit(whole, window, [signal], industry=True), signal)
            rows.append({**name, "check": "industry effects", **sector})
            rows.append({**name, "check": "Fama-MacBeth", **fama_macbeth(whole, window, signal)})
            rows.append({**name, "check": "1,000 shuffles", "p": shuffled(whole, window, signal)})
            for check, sample in samples.items():
                panel = joined(sample, signals, scorer)
                rows.append(
                    {**name, "check": check, **effect(fit(panel, window, [signal]), signal)}
                )
    return pd.DataFrame(rows)


def splits(events: pd.DataFrame, signals: pd.DataFrame) -> pd.DataFrame:
    """Net tone by company size and by whether profit beat last year's quarter."""
    middle = events.log_market_cap.median()
    parts = {
        "larger companies": events.log_market_cap > middle,
        "smaller companies": events.log_market_cap <= middle,
        "profit grew": events.profit_yoy > 0,
        "profit fell": events.profit_yoy <= 0,
    }
    rows = []
    for scorer in sorted(signals.scorer.unique()):
        for title, keep in parts.items():
            for window in WINDOWS:
                panel = joined(events[keep], signals, scorer)
                found = effect(fit(panel, window, ["net_tone"]), "net_tone")
                rows.append({"scorer": scorer, "part": title, "window": window, **found})
    return pd.DataFrame(rows)


def qa_against_prepared(events: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
    """Q&A and prepared tone in one model, with a test that their coefficients are equal."""
    rows = []
    for scorer, own in features.groupby("scorer"):
        wide = own.pivot(index=[*KEYS, "call_id", "scorer"], columns="section", values="net_tone")
        wide = standardise(wide.reset_index(), ["qa", "prepared"])
        panel = joined(events, wide, scorer)
        for window in WINDOWS:
            result = fit(panel, window, ["qa", "prepared"])
            equal = result.t_test("qa - prepared = 0")
            rows.append(
                {
                    "scorer": scorer,
                    "window": window,
                    "qa_bps": 1e4 * result.params["qa"],
                    "qa_p": result.pvalues["qa"],
                    "prepared_bps": 1e4 * result.params["prepared"],
                    "prepared_p": result.pvalues["prepared"],
                    "p_equal": float(equal.pvalue),
                    "n": int(result.nobs),
                }
            )
    return pd.DataFrame(rows)


def fifths(
    events: pd.DataFrame, signals: pd.DataFrame, paths: pd.DataFrame, signal: str
) -> pd.DataFrame:
    """Average cumulative abnormal return from day -5 for each fifth of a signal in its quarter,
    with standard errors across calls."""
    out = []
    for scorer in sorted(signals.scorer.unique()):
        panel = joined(events, signals, scorer).dropna(subset=signal)
        tone = panel.groupby(["fiscal_year", "fiscal_quarter"])[signal]
        fifth = ((tone.rank(method="first") - 1) * 5 // tone.transform("size")).astype(int) + 1
        days = paths.merge(pd.DataFrame({"call_id": panel.call_id, "fifth": fifth}), on="call_id")
        days = days.sort_values(["call_id", "rel_day"])
        days["car"] = days.ar.fillna(0).groupby(days.call_id).cumsum()
        by_day = days.groupby(["fifth", "rel_day"]).car.agg(["mean", "sem", "size"])
        out.append(by_day.reset_index().assign(scorer=scorer, signal=signal))
    return pd.concat(out, ignore_index=True)


def main() -> None:
    sample, years = sample_years("--holdout" in sys.argv)
    folder = path("processed")
    events = pd.read_parquet(folder / f"events_{sample}.parquet")
    paths = pd.read_parquet(folder / f"abnormal_returns_{sample}.parquet")
    signals = pd.read_parquet(folder / "signals_standardised.parquet")
    signals = signals[signals.fiscal_year.isin(years)]
    features = pd.read_parquet(folder / "call_features.parquet")
    features = features[features.fiscal_year.isin(years)]
    tables = {
        "main": main_table(events, signals),
        "robustness": robustness(events, signals),
        "splits": splits(events, signals),
        "qa_against_prepared": qa_against_prepared(events, features),
        "fifths": pd.concat(
            fifths(events, signals, paths, s) for s in ("net_tone", "tone_change_qoq")
        ),
    }
    target = folder / "results"
    target.mkdir(exist_ok=True)
    for name, table in tables.items():
        save_result(table, target / f"{name}_{sample}.parquet")
    print(tables["main"].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
