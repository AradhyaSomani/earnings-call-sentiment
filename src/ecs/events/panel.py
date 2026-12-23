"""One row per event: day 0, abnormal returns and controls. No tone score is read here.

python -m ecs.events.panel            FY23 to FY25
python -m ecs.events.panel --holdout  FY26, refused before the holdout-frozen tag
"""

import subprocess
import sys

import numpy as np
import pandas as pd

from ecs.config import ROOT, path, settings
from ecs.events.dates import KEYS, add_day0, overlaps, shares_today
from ecs.events.returns import return_table, study, without
from ecs.ingest.calendar import CLOSE, TradingCalendar

PLACEBO_SHIFT = -30


def sample_years(holdout: bool) -> tuple[str, list[int]]:
    dates = settings()["dates"]
    if not holdout:
        return "dev", dates["dev_fiscal_years"]
    tags = subprocess.run(["git", "tag"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    if "holdout-frozen" not in tags:
        raise SystemExit("FY26 stays closed until the holdout-frozen tag")
    return "holdout", dates["holdout_fiscal_years"]


def news_days(calls: pd.DataFrame, results: pd.DataFrame) -> pd.DataFrame:
    """The day of every result and every call, each with its quarter."""
    held = calls.assign(at=calls.call_at.fillna(calls.call_date))[[*KEYS, "at"]]
    released = results.rename(columns={"announced_at": "at"})[[*KEYS, "at"]]
    return pd.concat([held, released], ignore_index=True)


def run(
    events: pd.DataFrame,
    returns: pd.DataFrame,
    benchmark: str,
    model: str = "market",
    shift: int = 0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Abnormal returns for each event and, day by day, their paths."""
    market = returns[benchmark].to_numpy()
    rows, paths = [], []
    for e in events.itertuples():
        ticker = f"{e.symbol}.NS"
        at = returns.index.get_loc(e.day0) + shift
        if ticker not in returns:
            rows.append({"call_id": e.call_id, "reason": "no_prices"})
            continue
        out = study(returns[ticker].to_numpy(), market, at, model)
        if (steps := out.pop("path", None)) is not None:
            paths.append(steps.assign(call_id=e.call_id))
        rows.append({"call_id": e.call_id, **out})
    return pd.DataFrame(rows), pd.concat(paths, ignore_index=True)


def value_before(events: pd.DataFrame, prices: pd.DataFrame, shares: pd.DataFrame) -> pd.Series:
    """Market value in crore rupees at the last close before day 0."""
    closes = prices.dropna(subset="close").sort_values("trade_date")
    closes = closes.assign(symbol=closes.ticker.str.removesuffix(".NS"))
    wanted = events[["call_id", "symbol", "day0"]].sort_values("day0")
    last = pd.merge_asof(
        wanted,
        closes[["symbol", "trade_date", "close"]],
        left_on="day0",
        right_on="trade_date",
        by="symbol",
        allow_exact_matches=False,
    )
    value = events.merge(last[["call_id", "close"]], on="call_id").merge(
        shares, on=KEYS, how="left"
    )
    return pd.Series((value.close * value.shares_today).to_numpy(), events.index)


def results_traded(events: pd.DataFrame, results: pd.DataFrame, days: pd.DatetimeIndex):
    """Whether the results reached the exchange before the last close before day 0, so that the
    market had already priced them. Missing when the release time is unknown."""
    close = days[days.get_indexer(events.day0) - 1] + pd.Timedelta(
        hours=CLOSE.hour, minutes=CLOSE.minute
    )
    at = events[KEYS].merge(results[[*KEYS, "announced_at"]], on=KEYS, how="left").announced_at
    known = (at <= close).astype("boolean").mask(at.isna())
    return pd.Series(known.array, events.index)


def main() -> None:
    sample, years = sample_years("--holdout" in sys.argv)
    benchmark = settings()["market"]["benchmark"]
    processed, interim = path("processed"), path("interim")

    prices = pd.read_parquet(processed / "prices.parquet")
    returns = return_table(prices, benchmark)
    split_off = pd.read_csv(interim / "demergers.csv", parse_dates=["ex_date"])
    returns = without(returns, split_off.assign(ticker=split_off.symbol + ".NS"))
    calendar = TradingCalendar(returns.index)

    results = pd.read_parquet(processed / "fundamentals.parquet")
    actions = pd.read_parquet(interim / "corporate_actions.parquet")
    results["shares_today"] = shares_today(results, actions)

    calls = pd.read_parquet(processed / "calls.parquet")
    times = pd.read_parquet(interim / "call_times.parquet")[[*KEYS, "call_at"]]
    calls = calls[calls.status == "ok"].merge(times, on=KEYS, how="left")
    calls = calls[calls.call_at.notna() | calls.call_date.notna()]
    news = news_days(calls, results)
    calls = calls[calls.fiscal_year.isin(years)][[*KEYS, "call_id", "call_at", "call_date"]]
    events = add_day0(calls.reset_index(drop=True), calendar)
    crowded = overlaps(events, news, calendar)

    found, paths = run(events, returns, benchmark)
    adjusted, _ = run(events, returns, benchmark, model="adjusted")
    placebo, _ = run(events, returns, benchmark, shift=PLACEBO_SHIFT)
    cars = ["car_0_1", "car_2_20"]
    table = events.merge(found, on="call_id")
    table = table.merge(adjusted[["call_id", *cars]], on="call_id", suffixes=("", "_adjusted"))
    table = table.merge(
        placebo[["call_id", *cars, "ret_before", "vol_before"]],
        on="call_id",
        suffixes=("", "_placebo"),
    )
    table["reason"] = table.reason.where(~crowded.to_numpy(), "another_quarter_in_window")
    table = table.merge(results[[*KEYS, "revenue_yoy", "profit_yoy"]], on=KEYS, how="left")
    value = value_before(table, prices, results[[*KEYS, "shares_today"]])
    table["log_market_cap"] = np.log(value)
    table["results_traded"] = results_traded(table, results, calendar.days)
    companies = pd.read_csv(ROOT / "config" / "companies.csv")
    table["industry"] = table.symbol.map(companies.set_index("symbol").industry)
    table["lender"] = table.symbol.isin(settings()["lenders"])

    table.to_parquet(processed / f"events_{sample}.parquet", index=False)
    paths.to_parquet(processed / f"abnormal_returns_{sample}.parquet", index=False)
    print(f"{len(table)} events, {table.reason.isna().sum()} usable")
    print(table.reason.value_counts().to_string())
    print(f"call time known for {table.call_time_known.mean():.0%}")


if __name__ == "__main__":
    main()
