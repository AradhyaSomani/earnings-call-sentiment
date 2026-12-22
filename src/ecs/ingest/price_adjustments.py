"""Correct Yahoo's prices around demergers and its own scaling mistakes."""

import pandas as pd

from ecs.config import ROOT, path

IMPLAUSIBLE_MOVE = 0.15


def scale_before(prices: pd.DataFrame, ticker: str, day: pd.Timestamp, factor: float) -> None:
    """Multiply a stock's prices before `day` by `factor`, in place."""
    earlier = (prices.ticker == ticker) & (prices.trade_date < day)
    prices.loc[earlier, ["open", "high", "low", "close", "adj_close"]] *= factor


def adjust_demergers(prices: pd.DataFrame, actions: pd.DataFrame) -> pd.DataFrame:
    """Scale prices before a demerger that Yahoo got wrong, so the stock opens unchanged on the day.

    NSE holds a special opening auction on the ex-date, so the drop from the previous close to the
    open is the value of the business that left. The auction price can be far from where the stock
    then trades, so Yahoo's own scaling is kept unless it leaves a move of more than
    IMPLAUSIBLE_MOVE. The table that comes back lists every demerger, with factor 1 where nothing
    was changed; event windows should leave these days out, since the true return isn't known.
    """
    rows = []
    for a in (
        actions[actions.kind == "demerger"].drop_duplicates(["symbol", "ex_date"]).itertuples()
    ):
        ticker = f"{a.symbol}.NS"
        stock = prices[prices.ticker == ticker].sort_values("trade_date")
        before, after = stock[stock.trade_date < a.ex_date], stock[stock.trade_date >= a.ex_date]
        if before.empty or after.empty:
            continue
        last, first = before.iloc[-1], after.iloc[0]
        factor = 1.0
        if abs(first.close / last.close - 1) > IMPLAUSIBLE_MOVE:
            factor = first.open / last.close
            scale_before(prices, ticker, a.ex_date, factor)
        rows.append((a.symbol, a.ex_date, factor))
    return pd.DataFrame(rows, columns=["symbol", "ex_date", "factor"])


def apply_corrections(prices: pd.DataFrame, corrections: pd.DataFrame) -> None:
    """Undo mistakes in Yahoo's own scaling, listed by hand in config/price_corrections.csv."""
    for c in corrections.itertuples():
        scale_before(prices, f"{c.symbol}.NS", c.first_correct_day, c.factor)


def main() -> None:
    prices = pd.read_parquet(path("interim") / "yahoo_prices.parquet")
    corrections = ROOT / "config" / "price_corrections.csv"
    apply_corrections(prices, pd.read_csv(corrections, parse_dates=["first_correct_day"]))
    actions = pd.read_parquet(path("interim") / "corporate_actions.parquet")
    scales = adjust_demergers(prices, actions)
    scales.to_csv(path("interim") / "demergers.csv", index=False)
    path("processed").mkdir(parents=True, exist_ok=True)
    prices.to_parquet(path("processed") / "prices.parquet", index=False)
    print(scales.to_string(index=False))


if __name__ == "__main__":
    main()
