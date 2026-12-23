"""Abnormal returns around each call, against the market model."""

import numpy as np
import pandas as pd

ESTIMATION = (-250, -30)
MIN_DAYS = 150
PATH = (-5, 60)
WINDOWS = {"car_0_1": (0, 1), "car_2_20": (2, 20), "car_2_60": (2, 60)}


def return_table(prices: pd.DataFrame, benchmark: str) -> pd.DataFrame:
    """Daily returns, one column per ticker, on the benchmark's trading days. A day without a
    price has no return, and neither does the day after it."""
    wide = prices.pivot(index="trade_date", columns="ticker", values="adj_close").sort_index()
    wide = wide[wide[benchmark].notna()]
    return wide / wide.shift(1) - 1


def without(returns: pd.DataFrame, days: pd.DataFrame) -> pd.DataFrame:
    """Blank the returns on demerger dates (columns ticker, ex_date): they aren't really known."""
    out = returns.copy()
    for d in days.itertuples():
        if d.ticker in out and d.ex_date in out.index:
            out.loc[d.ex_date, d.ticker] = np.nan
    return out


def _slice(values: np.ndarray, at: int, window: tuple[int, int]) -> np.ndarray:
    """The values from at+a to at+b, with NaN where that leaves the data."""
    index = np.arange(at + window[0], at + window[1] + 1)
    inside = (index >= 0) & (index < len(values))
    out = np.full(len(index), np.nan)
    out[inside] = values[index[inside]]
    return out


def study(stock: np.ndarray, market: np.ndarray, at: int, model: str = "market") -> dict:
    """Everything the event study needs for one event at position `at` of the return series.

    `model` is "market" for alpha and beta, or "adjusted" for alpha 0 and beta 1.
    """
    x, y = _slice(market, at, ESTIMATION), _slice(stock, at, ESTIMATION)
    valid = ~(np.isnan(x) | np.isnan(y))
    out = {"est_days": int(valid.sum()), "reason": None}
    if out["est_days"] < MIN_DAYS:
        return {**out, "reason": "too_little_history"}
    if model == "market":
        beta, alpha = np.polyfit(x[valid], y[valid], 1)
    else:
        alpha, beta = 0.0, 1.0
    out |= {"alpha": alpha, "beta": beta, "resid_sd": (y - alpha - beta * x)[valid].std(ddof=2)}
    ret, mkt = _slice(stock, at, PATH), _slice(market, at, PATH)
    ar = ret - (alpha + beta * mkt)
    out["path"] = pd.DataFrame(
        {"rel_day": range(PATH[0], PATH[1] + 1), "ret": ret, "mkt_ret": mkt, "ar": ar}
    )
    for name, (a, b) in WINDOWS.items():
        out[name] = ar[a - PATH[0] : b - PATH[0] + 1].sum()  # NaN if any day is missing
    before = _slice(stock, at, (-20, -1))
    out["ret_before"] = np.prod(1 + before) - 1
    out["vol_before"] = np.std(_slice(stock, at, (-60, -1)), ddof=1)
    if np.isnan(out["car_0_1"]) or np.isnan(out["car_2_20"]):
        out["reason"] = "price_missing_in_window"
    return out
