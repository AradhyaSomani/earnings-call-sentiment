"""The regressions of abnormal returns on tone."""

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.multitest import multipletests

CONTROLS = ["profit_yoy", "revenue_yoy", "log_market_cap", "ret_before", "vol_before"]
GROWTH = ["profit_yoy", "revenue_yoy"]


def clip_tails(x: pd.Series) -> pd.Series:
    return x.clip(x.quantile(0.01), x.quantile(0.99))


def design(panel: pd.DataFrame, signals: list[str], industry: bool = False) -> pd.DataFrame:
    """Signals, controls with separate growth slopes for lenders, and quarter dummies."""
    x = panel[signals].astype(float)
    for name in CONTROLS:
        value = clip_tails(panel[name].astype(float))
        x[name] = (value - value.mean()) / value.std()
    lender = panel.lender.astype(float)
    x["lender"] = lender
    for name in GROWTH:
        x[f"{name}_lender"] = x[name] * lender
    quarter = panel.fiscal_year.astype(int) * 10 + panel.fiscal_quarter.astype(int)
    effects = [quarter.rename("quarter")]
    if industry:
        effects.append(panel.industry)
    for effect in effects:
        x = x.join(pd.get_dummies(effect, prefix=effect.name, drop_first=True, dtype=float))
    x = x.loc[:, x.nunique() > 1]  # a sample without lenders has no lender terms
    return sm.add_constant(x)


def fit(panel: pd.DataFrame, target: str, signals: list[str], industry: bool = False):
    """OLS with standard errors clustered by company and by quarter."""
    used = panel.dropna(subset=[target, *signals, *CONTROLS])
    quarter = used.fiscal_year.astype(int) * 10 + used.fiscal_quarter.astype(int)
    groups = np.column_stack([pd.factorize(used.symbol)[0], pd.factorize(quarter)[0]])
    return sm.OLS(used[target].astype(float), design(used, signals, industry)).fit(
        cov_type="cluster", cov_kwds={"groups": groups}, use_t=True
    )


def effect(result, signal: str) -> dict:
    """The effect in basis points for one standard deviation of the signal."""
    low, high = result.conf_int().loc[signal]
    return {
        "bps": 1e4 * result.params[signal],
        "se_bps": 1e4 * result.bse[signal],
        "low_bps": 1e4 * low,
        "high_bps": 1e4 * high,
        "t": result.tvalues[signal],
        "p": result.pvalues[signal],
        "n": int(result.nobs),
    }


def fama_macbeth(panel: pd.DataFrame, target: str, signal: str) -> dict:
    """The mean of the slopes from one regression per quarter."""
    slopes = []
    used = panel.dropna(subset=[target, signal, *CONTROLS])
    for _, quarter in used.groupby(["fiscal_year", "fiscal_quarter"]):
        x = design(quarter, [signal])
        if len(quarter) > x.shape[1] + 10:
            slopes.append(sm.OLS(quarter[target].astype(float), x).fit().params[signal])
    s = pd.Series(slopes)
    t = s.mean() / (s.std() / np.sqrt(len(s)))
    return {"bps": 1e4 * s.mean(), "t": t, "quarters": len(s)}


def holm(p: pd.Series) -> pd.Series:
    return pd.Series(multipletests(p, method="holm")[1], p.index)


def shuffled(
    panel: pd.DataFrame, target: str, signal: str, times: int = 1000, seed: int = 0
) -> float:
    """Share of within-quarter shuffles of the signal whose coefficient is at least as large."""
    used = panel.dropna(subset=[target, signal, *CONTROLS]).reset_index(drop=True)
    x = design(used, [signal])
    others = x.drop(columns=signal).to_numpy()
    basis, _ = np.linalg.qr(others)

    def residual(v: np.ndarray) -> np.ndarray:
        return v - basis @ (basis.T @ v)

    y = residual(used[target].to_numpy(float))

    def slope(tone: np.ndarray) -> float:
        e = residual(tone)
        return e @ y / (e @ e)

    tone = used[signal].to_numpy(float)
    actual = abs(slope(tone))
    rng = np.random.default_rng(seed)
    rows = list(used.groupby(["fiscal_year", "fiscal_quarter"]).indices.values())
    count = 0
    for _ in range(times):
        mixed = tone.copy()
        for r in rows:
            mixed[r] = tone[rng.permutation(r)]
        count += abs(slope(mixed)) >= actual
    return (count + 1) / (times + 1)
