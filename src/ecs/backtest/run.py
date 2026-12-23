"""Backtest every signal on FY23 to FY25: python -m ecs.backtest.run

python -m ecs.backtest.run --holdout   FY26, refused before the holdout-frozen tag
"""

import sys

import pandas as pd
import statsmodels.api as sm

from ecs.backtest.portfolio import YEAR, metrics, sides, simulate, trim, weights
from ecs.config import ROOT, path, settings
from ecs.events.panel import sample_years
from ecs.events.results import KEYS, SIGN, family
from ecs.events.returns import return_table, without

COSTS = (5, 15, 30)
MAIN_COST = 15


def market_returns() -> tuple[pd.DataFrame, pd.Series]:
    """Daily returns by symbol and of the index. A demerger day counts as zero in the backtests,
    because the return on it isn't really known."""
    benchmark = settings()["market"]["benchmark"]
    returns = return_table(pd.read_parquet(path("processed") / "prices.parquet"), benchmark)
    index = returns.pop(benchmark)
    returns.columns = returns.columns.str.removesuffix(".NS")
    split_off = pd.read_csv(path("interim") / "demergers.csv", parse_dates=["ex_date"])
    return without(returns, split_off.rename(columns={"symbol": "ticker"})), index


def with_signal(
    events: pd.DataFrame, signals: pd.DataFrame, scorer: str, signal: str
) -> pd.DataFrame:
    """Calls with their raw signal, turned so that high is expected to be good. The signal is not
    standardised by quarter, because that would use calls still to come."""
    own = signals[signals.scorer == scorer][["call_id", signal]]
    out = events[["call_id", *KEYS, "day0", "filed_at"]].merge(own, on="call_id")
    return out.assign(signal=out[signal] * SIGN[signal])


def against_index(daily: pd.Series, index: pd.Series) -> dict[str, float]:
    """Annual alpha and beta to the index, with Newey-West errors over the holding period."""
    x = sm.add_constant(index.reindex(daily.index).rename("beta"))
    fitted = sm.OLS(daily, x).fit(cov_type="HAC", cov_kwds={"maxlags": 20})
    return {
        "alpha": fitted.params["const"] * YEAR,
        "alpha_t": fitted.tvalues["const"],
        "beta": fitted.params["beta"],
    }


def with_filing(events: pd.DataFrame, calls: pd.DataFrame) -> pd.DataFrame:
    """Events with the time their transcript reached the exchange."""
    return events.merge(calls[["call_id", "filed_at"]], on="call_id", validate="1:1")


def summary(daily: pd.DataFrame, index: pd.Series) -> dict[str, float]:
    out = {**metrics(daily.net, daily.turnover), **against_index(daily.net, index)}
    out["gross_sharpe"] = metrics(daily.gross)["sharpe"]
    out["index_return"] = metrics(index.reindex(daily.index).fillna(0))["ann_return"]
    return out


def strategies(
    positions: pd.DataFrame, waited: pd.DataFrame, shortable: set[str]
) -> dict[str, tuple]:
    """Positions and legs of each version of the strategy. `waited` has the positions entered only
    once the transcript was public; the others assume the call itself was heard and transcribed."""
    allowed = (positions.side > 0) | positions.symbol.isin(shortable)
    return {
        "long_short": (positions, "both"),
        "long_short_fno": (positions[allowed], "both"),
        "long_only": (positions, "long"),
        "long_short_filed": (waited, "both"),
        "long_only_filed": (waited, "long"),
    }


def by_industry(weight: pd.DataFrame, returns: pd.DataFrame, industry: pd.Series) -> pd.Series:
    """Each industry's part of the total gross return, in percent of capital."""
    earned = weight.shift(1).fillna(0) * returns.reindex(weight.index)[weight.columns].fillna(0)
    return earned.sum().groupby(industry.reindex(weight.columns)).sum() * 100


def main() -> None:
    sample, years = sample_years("--holdout" in sys.argv)
    folder = path("processed")
    returns, index = market_returns()
    signals = pd.read_parquet(folder / "signals.parquet")
    events = pd.read_parquet(folder / "events_dev.parquet")
    if sample == "holdout":  # the first calls of the year are ranked against the ones before
        events = pd.concat([events, pd.read_parquet(folder / "events_holdout.parquet")])
    events = events[events.symbol.isin(returns.columns)]
    events = with_filing(events, pd.read_parquet(folder / "calls.parquet"))
    shortable = set(pd.read_csv(ROOT / "config" / "fno_stocks.csv").symbol)
    companies = pd.read_csv(ROOT / "config" / "companies.csv").set_index("symbol")

    rows, curves, industries = [], [], []
    for scorer, signal in family(signals):
        calls = with_signal(events, signals, scorer, signal)
        known, waited = (sides(calls, returns.index, wait) for wait in (False, True))
        known, waited = (p[p.fiscal_year.isin(years)] for p in (known, waited))
        for strategy, (held, legs) in strategies(known, waited, shortable).items():
            name = {"scorer": scorer, "signal": signal, "strategy": strategy}
            weight = weights(held, returns.index, legs)
            for cost in COSTS:
                daily = trim(simulate(weight, returns, cost), weight)
                shorts = (held.side < 0).sum() if legs == "both" else 0
                sides_held = {"longs": (held.side > 0).sum(), "shorts": shorts}
                rows.append({**name, "cost_bps": cost, **summary(daily, index), **sides_held})
                if cost == MAIN_COST:
                    rows[-1]["exposure"] = weight.abs().sum(axis=1).reindex(daily.index).mean()
                    curves.append(daily.reset_index(names="trade_date").assign(**name))
            part = by_industry(weight, returns, companies.industry)
            industries.append(part.rename("points").reset_index().assign(**name))
    target = folder / "results"
    table = pd.DataFrame(rows)
    table.to_parquet(target / f"backtests_{sample}.parquet", index=False)
    pd.concat(curves).to_parquet(target / f"backtest_daily_{sample}.parquet", index=False)
    pd.concat(industries).to_parquet(target / f"backtest_industry_{sample}.parquet", index=False)
    shown = ["scorer", "signal", "strategy", "ann_return", "ann_vol", "gross_sharpe", "sharpe"]
    shown += ["max_drawdown", "ann_turnover", "exposure", "alpha", "alpha_t", "beta", "longs"]
    shown += ["shorts"]
    print(table[table.cost_bps == MAIN_COST][shown].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
