"""A monthly Nifty 100 portfolio, with and without a view from call tone.

    python -m ecs.backtest.optimiser             FY23 to FY25
    python -m ecs.backtest.optimiser --holdout   FY26, refused before the holdout-frozen tag

Without a view the optimiser looks for the lowest variance. The view adds a small expected return to
companies whose latest call had an unusual signal, sized by the drift estimated on FY23 to FY25. On
those years the size is therefore known in hindsight; only FY26 is a fair test of it.
"""

import sys

import cvxpy as cp
import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.covariance import LedoitWolf

from ecs.backtest.portfolio import LOOKBACK, MIN_CALLS, YEAR, entries, metrics, simulate
from ecs.backtest.run import (
    COSTS,
    MAIN_COST,
    against_index,
    market_returns,
    with_filing,
    with_signal,
)
from ecs.config import ROOT, path, settings
from ecs.events.panel import sample_years
from ecs.ingest.universe import load_membership

HISTORY = 60  # days in the covariance
MIN_HISTORY = 55
DRIFT_DAYS = 19  # the drift is estimated over days 2 to 20
MAX_WEIGHT = 0.10
MAX_INDUSTRY = 0.30
RISK_AVERSION = 5.0


def latest_views(calls: pd.DataFrame, today: pd.Timestamp, days: pd.DatetimeIndex) -> pd.Series:
    """The signal of calls whose transcript is out and whose drift window is open at today's close,
    in standard deviations from the calls of the past 90 days."""
    at = days.get_loc(today)
    known = calls[calls.entry_at <= at]
    peers = known[known.day0 > today - LOOKBACK].signal.dropna()
    if len(peers) < MIN_CALLS:
        return pd.Series(dtype=float)
    fresh = known[known.day0_at + 1 > at - DRIFT_DAYS].dropna(subset="signal")
    fresh = fresh.sort_values("day0").drop_duplicates("symbol", keep="last").set_index("symbol")
    return ((fresh.signal - peers.mean()) / peers.std()).clip(-3, 3)


def expected(cov: np.ndarray, view: np.ndarray, effect: float, error: float) -> np.ndarray:
    """Daily expected return after a Black-Litterman update of a prior mean of zero.

    `view` is each company's signal in standard deviations, NaN without one; `effect` and `error`
    are the estimated drift per standard deviation and its standard error, per day.
    """
    has = ~np.isnan(view)
    if not has.any():
        return np.zeros(len(cov))
    prior = cov / HISTORY
    unsure = np.diag((error * view[has]) ** 2 + 1e-12)
    gain = prior[:, has] @ np.linalg.inv(prior[np.ix_(has, has)] + unsure)
    return gain @ (effect * view[has])


def solve(
    mean: np.ndarray, cov: np.ndarray, before: np.ndarray, industry: np.ndarray, cost: float
) -> np.ndarray:
    """Long-only, fully invested weights under the caps, paying for the trades they need."""
    w = cp.Variable(len(mean), nonneg=True)
    root = np.linalg.cholesky(cov + 1e-10 * np.eye(len(cov)))
    # A month of return and risk against the one-off cost of getting there.
    worth = 21 * (mean @ w - RISK_AVERSION / 2 * cp.sum_squares(root.T @ w))
    rules = [cp.sum(w) == 1, w <= MAX_WEIGHT]
    rules += [cp.sum(w[industry == i]) <= MAX_INDUSTRY for i in np.unique(industry)]
    cp.Problem(cp.Maximize(worth - cost * cp.norm1(w - before)), rules).solve(solver=cp.CLARABEL)
    held = np.maximum(w.value, 0)
    return np.where(held < 1e-5, 0, held)


def rebalance(
    returns: pd.DataFrame,
    members: dict[pd.Timestamp, list[str]],
    industry: pd.Series,
    calls: pd.DataFrame | None,
    effect: float = 0.0,
    error: float = 0.0,
) -> pd.DataFrame:
    """Weights at every close from the first rebalance: optimised on the dates in `members`, and
    drifting with returns in between."""
    held = pd.Series(0.0, returns.columns)
    out = {}
    first = min(members)
    for day in returns.index[returns.index >= first]:
        if day != first:
            r = returns.loc[day].fillna(0)
            held = held * (1 + r) / (1 + (held * r).sum())
        if day in members:
            recent = returns.loc[:day].tail(HISTORY)
            names = [s for s in members[day] if recent[s].notna().sum() >= MIN_HISTORY]
            cov = LedoitWolf().fit(recent[names].fillna(0)).covariance_
            mean = np.zeros(len(names))
            if calls is not None:
                view = latest_views(calls, day, returns.index).reindex(names).to_numpy(float)
                mean = expected(cov, view, effect, error)
            target = solve(
                mean, cov, held[names].to_numpy(), industry[names].to_numpy(), MAIN_COST / 1e4
            )
            held = pd.Series(target, names).reindex(returns.columns, fill_value=0.0)
        out[day] = held
    return pd.DataFrame(out).T


def equal(members: dict, returns: pd.DataFrame) -> pd.DataFrame:
    """The same rebalance dates with every member at the same weight."""
    held, out = None, {}
    for day in returns.index[returns.index >= min(members)]:
        if held is not None:
            r = returns.loc[day].fillna(0)
            held = held * (1 + r) / (1 + (held * r).sum())
        if day in members:
            held = pd.Series(1 / len(members[day]), members[day])
            held = held.reindex(returns.columns, fill_value=0.0)
        out[day] = held
    return pd.DataFrame(out).T


def main() -> None:
    sample, years = sample_years("--holdout" in sys.argv)
    folder = path("processed")
    returns, index = market_returns()
    events = pd.read_parquet(folder / "events_dev.parquet")
    if sample == "holdout":
        events = pd.concat([events, pd.read_parquet(folder / "events_holdout.parquet")])
    choice = settings()["strategy"]
    signals = pd.read_parquet(folder / "signals.parquet")
    events = with_filing(events, pd.read_parquet(folder / "calls.parquet"))
    calls = with_signal(events, signals, choice["scorer"], choice["signal"])
    calls["day0_at"] = returns.index.get_indexer(calls.day0)
    calls["entry_at"] = entries(calls, returns.index, wait=True)

    drift = pd.read_parquet(folder / "results" / "main_dev.parquet")
    drift = drift.set_index(["scorer", "signal", "window"]).loc[
        (choice["scorer"], choice["signal"], "car_2_20")
    ]
    effect, error = (drift[c] / 1e4 / DRIFT_DAYS for c in ("bps", "se_bps"))

    # The period: from the first call of the sample to the end of the last one's window.
    own = events[events.fiscal_year.isin(years)]
    last = returns.index[min(returns.index.get_loc(own.day0.max()) + 21, len(returns) - 1)]
    returns, index = returns.loc[:last], index.loc[:last]
    days = returns.index[returns.index >= own.day0.min()]
    ends = days.to_series().groupby([days.year, days.month]).max()
    ends = ends[ends < last]
    spells = load_membership(path("index_membership"))
    members = {}
    for day in ends:
        inside = (spells.start_date <= day) & (spells.end_date.isna() | (spells.end_date >= day))
        members[day] = sorted(set(spells.symbol[inside]) & set(returns.columns))
        fresh = returns.loc[:day].tail(HISTORY)
        members[day] = [s for s in members[day] if fresh[s].notna().sum() >= MIN_HISTORY]
    industry = pd.read_csv(ROOT / "config" / "companies.csv").set_index("symbol").industry

    books = {
        "equal_weight": equal(members, returns),
        "optimiser": rebalance(returns, members, industry, None),
        "optimiser_with_tone": rebalance(returns, members, industry, calls, effect, error),
    }
    rows, curves = [], []
    for name, weight in books.items():
        for cost in COSTS:
            plain = simulate(books["optimiser"], returns, cost).net
            daily = simulate(weight, returns, cost).iloc[1:]  # everyone pays to get in on day one
            row = {"strategy": name, "cost_bps": cost, **metrics(daily.net, daily.turnover)}
            row |= against_index(daily.net, index)
            gap = daily.net - plain.reindex(daily.index)
            row["gap"], row["tracking_error"] = gap.mean() * YEAR, gap.std() * YEAR**0.5
            if name != "optimiser":
                fit = sm.OLS(gap, np.ones(len(gap)))
                row["gap_t"] = fit.fit(cov_type="HAC", cov_kwds={"maxlags": 20}).tvalues.iloc[0]
            row["largest_weight"] = weight.max().max()
            rows.append(row)
            if cost == MAIN_COST:
                curves.append(daily.reset_index(names="trade_date").assign(strategy=name))
    nifty = index.loc[curves[0].trade_date.min() : curves[0].trade_date.max()]
    rows.append({"strategy": "nifty50", "cost_bps": 0, **metrics(nifty)})
    table = pd.DataFrame(rows)
    table.to_parquet(folder / "results" / f"optimiser_{sample}.parquet", index=False)
    pd.concat(curves).to_parquet(
        folder / "results" / f"optimiser_daily_{sample}.parquet", index=False
    )
    print(table[table.cost_bps.isin([0, MAIN_COST])].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
