"""Portfolios a trader could have held, using only what was known on each entry date."""

import numpy as np
import pandas as pd

from ecs.ingest.calendar import CLOSE

LOOKBACK = pd.Timedelta(days=90)
MIN_CALLS = 20  # a rank among fewer calls says little
HOLD = 20
CAP = 0.05  # of gross, for any one name
YEAR = 252


def entries(calls: pd.DataFrame, days: pd.DatetimeIndex, wait: bool = False) -> np.ndarray:
    """Position in `days` of the close at which each call is acted on: the one after day 0, or with
    `wait` the first one at which the transcript had also been filed, if that is later."""
    at = days.get_indexer(calls.day0) + 1
    if not wait:
        return at
    closes = days + pd.Timedelta(hours=CLOSE.hour, minutes=CLOSE.minute)
    return np.maximum(at, closes.searchsorted(pd.DatetimeIndex(calls.filed_at)))


def sides(calls: pd.DataFrame, days: pd.DatetimeIndex, wait: bool = False) -> pd.DataFrame:
    """Rank each call against those of the past 90 days: +1 for the top fifth, -1 for the bottom.

    `calls` has symbol, day0 and signal, where a high signal is expected to be good. The rank is
    taken at the close of entry (see `entries`) and only calls already known by then are in it.
    """
    calls = calls.dropna(subset="signal").copy()
    calls["entry_at"] = entries(calls, days, wait)
    calls = calls[(calls.entry_at > 0) & (calls.entry_at < len(days))]
    calls["entry"] = days[calls.entry_at]
    calls = calls.sort_values(["entry", "symbol"]).reset_index(drop=True)
    side = []
    for c in calls.itertuples():
        peers = calls.signal[(calls.entry <= c.entry) & (calls.entry > c.entry - LOOKBACK)]
        rank = ((peers < c.signal).sum() + (peers <= c.signal).sum()) / (2 * len(peers))
        side.append(0 if len(peers) < MIN_CALLS else int(rank > 0.8) - int(rank < 0.2))
    return calls.assign(side=side)


def weights(positions: pd.DataFrame, days: pd.DatetimeIndex, legs: str = "both") -> pd.DataFrame:
    """Weights at each day's close. Every open position counts equally within its leg, a second
    call on the same name adds to it, and no name passes the cap; what is cut stays in cash.

    With both legs each is half of gross; "long" puts everything in the top fifth.
    """
    symbols = sorted(positions.symbol.unique())
    held = {1: np.zeros((len(days), len(symbols))), -1: np.zeros((len(days), len(symbols)))}
    column = {s: i for i, s in enumerate(symbols)}
    for p in positions[positions.side != 0].itertuples():
        held[p.side][p.entry_at : p.entry_at + HOLD, column[p.symbol]] += 1

    def leg(side: int, size: float) -> np.ndarray:
        total = held[side].sum(axis=1, keepdims=True)
        share = np.divide(held[side], total, out=np.zeros_like(held[side]), where=total > 0)
        return np.minimum(share * size, CAP)

    w = leg(1, 1.0) if legs == "long" else leg(1, 0.5) - leg(-1, 0.5)
    return pd.DataFrame(w, index=days, columns=symbols)


def simulate(weight: pd.DataFrame, returns: pd.DataFrame, cost_bps: float) -> pd.DataFrame:
    """Daily returns: yesterday's closing weights earn today's return, and trades at today's close
    pay the one-way cost. A missing return counts as zero."""
    r = returns.reindex(index=weight.index, columns=weight.columns).fillna(0)
    before = weight.shift(1).fillna(0)
    gross = (before * r).sum(axis=1)
    drifted = (before * (1 + r)).div(1 + gross, axis=0)
    turnover = (weight - drifted).abs().sum(axis=1)
    return pd.DataFrame(
        {"gross": gross, "net": gross - turnover * cost_bps / 1e4, "turnover": turnover}
    )


def trim(daily: pd.DataFrame, weight: pd.DataFrame) -> pd.DataFrame:
    """The days from the first position to the last."""
    active = weight.abs().sum(axis=1) > 0
    return daily.loc[active.idxmax() : active[::-1].idxmax()]


def metrics(daily: pd.Series, turnover: pd.Series | None = None) -> dict[str, float]:
    """Annualised figures for a series of daily returns. The Sharpe ratio takes no cash rate off:
    a long-short book funds itself, and long-only results are compared with the index instead."""
    wealth = (1 + daily).cumprod()
    out = {
        "days": len(daily),
        "ann_return": wealth.iloc[-1] ** (YEAR / len(daily)) - 1,
        "ann_vol": daily.std() * YEAR**0.5,
        "sharpe": daily.mean() / daily.std() * YEAR**0.5,
        "max_drawdown": (wealth / np.maximum(wealth.cummax(), 1) - 1).min(),
        "hit_rate": (daily > 0).mean(),
    }
    if turnover is not None:
        out["ann_turnover"] = turnover.mean() * YEAR
    return out
