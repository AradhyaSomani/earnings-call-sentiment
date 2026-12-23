"""How much of the returns in unseen calls each signal explains beyond the controls.

    python -m ecs.events.out_of_sample             each of FY23 to FY25 from the other two
    python -m ecs.events.out_of_sample --holdout   FY26 from FY23 to FY25, refused before the tag

Coefficients come from the training years alone. Everything is taken relative to the average of its
quarter, because the average of a new quarter can't be predicted from past ones.
"""

import sys

import numpy as np
import pandas as pd

from ecs.config import path, save_result
from ecs.events.panel import sample_years
from ecs.events.regress import CONTROLS, GROWTH
from ecs.events.results import WINDOWS, family, joined

QUARTER = ["fiscal_year", "fiscal_quarter"]


def features(rows: pd.DataFrame, train: pd.DataFrame) -> pd.DataFrame:
    """The controls, with tails and scale from the training calls."""
    x = pd.DataFrame(index=rows.index)
    for name in CONTROLS:
        low, high = train[name].quantile([0.01, 0.99])
        known = train[name].clip(low, high)
        x[name] = (rows[name].clip(low, high) - known.mean()) / known.std()
    x["lender"] = rows.lender.astype(float)
    for name in GROWTH:
        x[f"{name}_lender"] = x[name] * x.lender
    return x


def within(x: pd.DataFrame | pd.Series, rows: pd.DataFrame):
    """Values less the average of their quarter."""
    return x - x.groupby([rows[q] for q in QUARTER]).transform("mean")


def errors(train: pd.DataFrame, test: pd.DataFrame, target: str, signal: str) -> pd.DataFrame:
    """Each test call's return, and what is left of it after the controls and after the signal."""
    train, test = (d.dropna(subset=[target, signal, *CONTROLS]) for d in (train, test))
    y, y_new = within(train[target], train), within(test[target], test)
    x, x_new = (within(features(d, train), d) for d in (train, test))
    out = {"total": y_new}
    for name, extra in (("controls", []), ("signal", [signal])):
        a = pd.concat([x, within(train[extra], train)], axis=1)
        b = pd.concat([x_new, within(test[extra], test)], axis=1)
        slopes = np.linalg.lstsq(a.to_numpy(float), y.to_numpy(float), rcond=None)[0]
        out[name] = y_new - b.to_numpy(float) @ slopes
    return pd.DataFrame(out)


def gain(left: pd.DataFrame) -> dict[str, float]:
    """R² of the controls, and the further share of the error the signal removes."""
    total, controls, signal = ((left[c] ** 2).sum() for c in ("total", "controls", "signal"))
    return {"r2_controls": 1 - controls / total, "r2_signal": 1 - signal / controls, "n": len(left)}


def main() -> None:
    sample, years = sample_years("--holdout" in sys.argv)
    folder = path("processed")
    events = pd.read_parquet(folder / "events_dev.parquet")
    signals = pd.read_parquet(folder / "signals_standardised.parquet")
    if sample == "holdout":
        events = pd.concat([events, pd.read_parquet(folder / "events_holdout.parquet")])
    rows = []
    for scorer, signal in family(signals):
        panel = joined(events, signals, scorer)
        for window in WINDOWS:
            left = [
                errors(panel[panel.fiscal_year != y], panel[panel.fiscal_year == y], window, signal)
                for y in years
            ]
            found = gain(pd.concat(left))
            rows.append({"scorer": scorer, "signal": signal, "window": window, **found})
    table = pd.DataFrame(rows)
    save_result(table, folder / "results" / f"out_of_sample_{sample}.parquet")
    print(table.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
