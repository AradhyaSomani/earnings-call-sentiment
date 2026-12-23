"""Load the processed tables into the `ecs` schema of a PostgreSQL database, replacing them.

    createdb ecs
    python -m ecs.db.load postgresql:///ecs

The primary keys in schema.sql reject duplicates, so a clean load is also the check for them.
"""

import sys
from pathlib import Path

import pandas as pd
import psycopg

from ecs.config import ROOT, path, settings
from ecs.ingest.calendar import IST
from ecs.ingest.universe import load_membership

KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]


def ist(times: pd.Series) -> pd.Series:
    """NSE's times carry no zone; they are Indian."""
    return pd.to_datetime(times).dt.tz_localize(IST)


def tables() -> dict[str, pd.DataFrame]:
    """Every table of the data phase, in an order that satisfies the foreign keys."""
    processed, interim = path("processed"), path("interim")
    companies = pd.read_csv(ROOT / "config" / "companies.csv")
    companies.insert(0, "company_id", range(1, len(companies) + 1))
    ids = companies.set_index("symbol").company_id

    spells = load_membership(path("index_membership"))
    prices = pd.read_parquet(processed / "prices.parquet")
    index = prices[prices.ticker == settings()["market"]["benchmark"]]
    stocks = prices[prices.ticker.str.endswith(".NS")]
    stocks = stocks.assign(company_id=stocks.ticker.str.removesuffix(".NS").map(ids))
    stocks = stocks[stocks.trade_date.isin(index.trade_date)].dropna(subset="company_id")

    results = pd.read_parquet(processed / "fundamentals.parquet")
    results = results.dropna(subset="announced_at")

    calls = pd.read_parquet(processed / "calls.parquet")
    times = pd.read_parquet(interim / "call_times.parquet")[[*KEYS, "call_at"]]
    calls = calls[calls.status == "ok"].merge(times, on=KEYS, how="left")
    calls["call_time_known"] = calls.call_at.notna()
    calls["call_at"] = calls.call_at.fillna(calls.call_date)
    calls = calls.dropna(subset="call_at")

    turns = pd.read_parquet(processed / "turns.parquet")
    turns = turns[turns.call_id.isin(calls.call_id)].reset_index(names="turn_id")
    turn_ids = turns.set_index(["call_id", "seq_no"]).turn_id
    who = turns[["call_id", "speaker", "role"]].drop_duplicates()
    who = who.reset_index(drop=True).reset_index(names="speaker_id")
    turns = turns.merge(who, on=["call_id", "speaker", "role"])
    asked = pd.MultiIndex.from_frame(turns[["call_id", "answers_turn"]])
    turns["answers_turn"] = turn_ids.reindex(asked).to_numpy()

    sentences = pd.read_parquet(processed / "sentences.parquet")
    said = pd.MultiIndex.from_frame(sentences[["call_id", "turn_seq"]])
    sentences["turn_id"] = turn_ids.reindex(said).to_numpy()
    sentences = sentences.dropna(subset="turn_id").reset_index(names="sentence_id")

    return {
        "companies": companies.assign(yf_ticker=companies.symbol + ".NS").rename(
            columns={"symbol": "nse_symbol"}
        )[["company_id", "nse_symbol", "yf_ticker", "name", "industry"]],
        "index_membership": spells.assign(company_id=spells.symbol.map(ids))[
            ["company_id", "index_name", "start_date", "end_date"]
        ],
        "trading_days": index[["trade_date"]],
        "prices": stocks[["company_id", "trade_date", "close", "adj_close", "volume"]],
        "index_prices": index.assign(index_name="NIFTY50")[["index_name", "trade_date", "close"]],
        "fundamentals": results.assign(
            company_id=results.symbol.map(ids), announced_at=ist(results.announced_at)
        )[
            ["company_id", "fiscal_year", "fiscal_quarter", "revenue_cr", "net_profit_cr"]
            + ["revenue_yoy", "profit_yoy", "announced_at"]
        ],
        "calls": calls.assign(
            company_id=calls.symbol.map(ids),
            call_at=ist(calls.call_at),
            filed_at=ist(calls.filed_at),
            source_url=calls.url,
        )[
            ["call_id", "company_id", "fiscal_year", "fiscal_quarter", "call_at"]
            + ["call_time_known", "filed_at", "source", "source_url"]
        ],
        "speakers": who.rename(columns={"speaker": "name"}),
        "turns": turns.sort_values("turn_id")[
            [
                "turn_id",
                "call_id",
                "speaker_id",
                "section",
                "kind",
                "seq_no",
                "answers_turn",
                "text",
            ]
        ],
        "sentences": sentences[["sentence_id", "turn_id", "seq_no", "text"]],
    }


_WHOLE = {"company_id", "fiscal_year", "fiscal_quarter", "volume", "turn_id", "answers_turn"}


def copy(cursor: psycopg.Cursor, name: str, frame: pd.DataFrame) -> None:
    frame = frame.copy()
    for column in _WHOLE & set(frame.columns):
        frame[column] = frame[column].astype("Int64")
    rows = frame.astype(object).where(frame.notna(), None)
    with cursor.copy(f"COPY {name} ({', '.join(frame.columns)}) FROM STDIN") as out:
        for row in rows.itertuples(index=False, name=None):
            out.write_row(row)


def main(url: str) -> None:
    schema = Path(__file__).with_name("schema.sql").read_text()
    with psycopg.connect(url) as db, db.cursor() as cursor:
        cursor.execute(
            "DROP SCHEMA IF EXISTS ecs CASCADE; CREATE SCHEMA ecs; SET search_path TO ecs"
        )
        cursor.execute(schema)
        for name, frame in tables().items():
            copy(cursor, name, frame)
            print(f"{name:18}{len(frame):>9}")


if __name__ == "__main__":
    main(sys.argv[1])
