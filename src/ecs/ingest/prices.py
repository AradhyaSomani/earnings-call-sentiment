"""Daily prices from Yahoo's chart endpoint (the one yfinance wraps)."""

import json
from datetime import UTC, datetime
from urllib.parse import quote

import pandas as pd

from ecs.config import path, settings
from ecs.ingest.http import Fetcher, RateLimited
from ecs.ingest.universe import load_membership

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}?period1={}&period2={}&interval=1d"


def parse_chart(body: bytes) -> pd.DataFrame:
    result = json.loads(body)["chart"]["result"][0]
    quote_ = result["indicators"]["quote"][0]
    adjusted = result["indicators"].get("adjclose", [{}])[0].get("adjclose", quote_["close"])
    dates = pd.to_datetime(result["timestamp"], unit="s", utc=True)
    frame = pd.DataFrame(
        {
            "trade_date": dates.tz_convert("Asia/Kolkata").tz_localize(None).normalize(),
            **{c: quote_[c] for c in ("open", "high", "low", "close", "volume")},
            "adj_close": adjusted,
        }
    )
    # During market hours Yahoo appends a live row for today; keep the last per date.
    return frame.dropna(subset=["adj_close"]).drop_duplicates("trade_date", keep="last")


def download(fetcher: Fetcher, ticker: str, start: str, end: str) -> pd.DataFrame | None:
    p1, p2 = (int(datetime.fromisoformat(d).replace(tzinfo=UTC).timestamp()) for d in (start, end))
    body = fetcher.get(URL.format(quote(ticker), p1, p2), starts_with=b"{")
    return None if body is None else parse_chart(body)


def drop_non_trading_days(prices: pd.DataFrame, benchmark: str) -> pd.DataFrame:
    """Yahoo carries zero-volume stock rows on some NSE holidays; the index has none there."""
    trading_days = prices.loc[prices.ticker == benchmark, "trade_date"]
    if trading_days.empty:
        raise ValueError(f"no prices for {benchmark}, so trading days are unknown")
    return prices[prices.trade_date.isin(trading_days)].reset_index(drop=True)


def main() -> None:
    cfg = settings()
    http = cfg["http"]
    fetcher = Fetcher(
        path("raw"),
        http["user_agent"],
        http["prices_min_interval_seconds"],
        http["timeout_seconds"],
    )
    start, end = str(cfg["dates"]["prices_start"]), datetime.now(UTC).date().isoformat()
    symbols = sorted(load_membership(path("index_membership")).symbol.unique())
    tickers = [cfg["market"]["benchmark"]] + [f"{symbol}.NS" for symbol in symbols]
    frames, failed = [], []
    for ticker in tickers:
        try:
            frame = download(fetcher, ticker, start, end)
        except RateLimited as error:
            # What was fetched is cached, so the next run carries on from here.
            raise SystemExit(f"{len(frames)} of {len(tickers)} tickers done. {error}") from error
        if frame is None:
            failed.append(ticker)
        else:
            frames.append(frame.assign(ticker=ticker))
    if frames:
        out = path("interim")
        out.mkdir(parents=True, exist_ok=True)
        prices = drop_non_trading_days(pd.concat(frames), cfg["market"]["benchmark"])
        prices.to_parquet(out / "yahoo_prices.parquet", index=False)
    print(f"prices for {len(frames)} of {len(tickers)} tickers")
    if failed:
        # Expected for companies that have merged or delisted, so not an error.
        print(f"none for {', '.join(failed)} (see data/raw/failures.csv)")


if __name__ == "__main__":
    main()
