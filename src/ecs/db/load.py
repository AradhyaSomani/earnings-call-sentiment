"""Load the processed tables into the `ecs` schema of a PostgreSQL database, replacing them.

    createdb ecs
    python -m ecs.db.load postgresql:///ecs

The primary keys in schema.sql reject duplicates, so a clean load is also the check for them.
"""

import json
import sys
from pathlib import Path

import pandas as pd
import psycopg

from ecs.backtest.portfolio import HOLD
from ecs.backtest.run import MAIN_COST
from ecs.config import ROOT, commit_of, path, settings
from ecs.ingest.calendar import IST
from ecs.ingest.universe import load_membership
from ecs.score.run import scored_text, store_of, text_key

KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]


def ist(times: pd.Series) -> pd.Series:
    """NSE's times carry no zone; they are Indian."""
    return pd.to_datetime(times).dt.tz_localize(IST)


def data_tables() -> dict[str, pd.DataFrame]:
    """Companies, prices, results and calls, in an order that satisfies the foreign keys."""
    processed, interim = path("processed"), path("interim")
    companies = pd.read_csv(ROOT / "config" / "companies.csv")
    companies.insert(0, "company_id", range(1, len(companies) + 1))
    ids = companies.set_index("symbol").company_id
    futures = pd.read_csv(ROOT / "config" / "fno_stocks.csv").symbol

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
        "companies": companies.assign(
            yf_ticker=companies.symbol + ".NS", is_fno=companies.symbol.isin(futures)
        ).rename(columns={"symbol": "nse_symbol"})[
            ["company_id", "nse_symbol", "yf_ticker", "name", "industry", "is_fno"]
        ],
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


METHODS = {"lm_dictionary": "dictionary", "finbert": "transformer", "llm": "llm"}
COUNTS = ["uncertainty", "litigious", "constraining", "n_tokens"]
SAMPLES = ("dev", "holdout")


def score_tables(calls: pd.DataFrame, turns: pd.DataFrame, sentences: pd.DataFrame) -> dict:
    """What each scorer made of the calls."""
    stores = {n: pd.read_parquet(store_of(n)) for n in METHODS if store_of(n).exists()}
    scorers = pd.DataFrame(
        [
            {"scorer_id": i, "name": n, "method": METHODS[n], "version": s.version.iloc[0]}
            for i, (n, s) in enumerate(stores.items(), 1)
        ]
    )
    ids = scorers.set_index("name").scorer_id
    said = sentences.merge(
        turns[["turn_id", "call_id", "seq_no"]], on="turn_id", suffixes=("", "_t")
    )
    said = said.rename(columns={"seq_no_t": "turn_seq"}).sort_values("sentence_id")
    scores = []
    for name, store in stores.items():
        own = said[["sentence_id"]].assign(key=text_key(scored_text(name, said)))
        own = own.merge(store, on="key").assign(scorer_id=ids[name])
        own["score"] = own.score.clip(-1, 1)  # 32-bit rounding can pass 1
        own["lm_counts"] = None
        if name == "lm_dictionary":
            own["lm_counts"] = [json.dumps(r) for r in own[COUNTS].to_dict("records")]
        scores.append(
            own[["sentence_id", "scorer_id", "p_pos", "p_neg", "p_neu", "score", "lm_counts"]]
        )
    file = path("processed") / "call_features.parquet"
    features = pd.read_parquet(file)
    features = features[features.call_id.isin(calls.call_id)]
    features = features.assign(scorer_id=features.scorer.map(ids), code_commit=commit_of(file))
    return {
        "scorers": scorers,
        "sentence_scores": pd.concat(scores).astype({"lm_counts": object}),
        "call_features": features[
            ["call_id", "scorer_id", "section", "n_sentences", "net_tone", "pos_share"]
            + ["neg_share", "uncertainty_ratio", "tone_change_qoq", "analyst_neg_share"]
            + ["mgmt_neg_share", "evasiveness", "code_commit"]
        ],
    }


def saved(name: str) -> pd.DataFrame:
    """A results table for every sample that has been run, with its commit."""
    parts = []
    for sample in SAMPLES:
        for folder in (path("processed"), path("processed") / "results"):
            file = folder / f"{name}_{sample}.parquet"
            if file.exists():
                table = pd.read_parquet(file)
                parts.append(table.assign(sample=sample, code_commit=commit_of(file)))
    return pd.concat(parts, ignore_index=True)


def study_tables(calls: pd.DataFrame, days: pd.Series, ids: pd.Series) -> dict:
    """The event study: `ids` gives the scorer_id of each scorer."""
    events = saved("events")
    events = events[events.call_id.isin(calls.call_id)]
    events = events.assign(excluded=events.reason.notna(), exclude_reason=events.reason)
    returns = saved("abnormal_returns").merge(events[["call_id", "day0"]], on="call_id")
    returns = returns.dropna(subset=["ret", "mkt_ret", "ar"])
    days = pd.DatetimeIndex(days)
    returns["trade_date"] = days[days.get_indexer(returns.day0) + returns.rel_day]
    tests = pd.concat([saved("main").assign(check="main"), saved("robustness")])
    return {
        "events": events[
            ["call_id", "day0", "alpha", "beta", "resid_sd", "est_days", "car_0_1", "car_2_20"]
            + ["car_2_60", "excluded", "exclude_reason", "code_commit"]
        ],
        "abnormal_returns": returns[["call_id", "rel_day", "trade_date", "ret", "mkt_ret", "ar"]],
        "regression_results": tests.assign(
            spec_name=tests.check,
            scorer_id=tests.scorer.map(ids),
            dep_var=tests.window,
            term=tests.signal,
            coef=tests.bps / 1e4,
            std_err=tests.se_bps / 1e4,
            p_raw=tests.p,
            n_obs=tests.n,
        )[
            ["spec_name", "scorer_id", "dep_var", "term", "coef", "std_err", "p_raw", "p_holm"]
            + ["n_obs", "sample", "code_commit"]
        ],
    }


def backtest_tables(ids: pd.Series) -> dict:
    """Every portfolio at every cost, and the daily returns at the main one."""
    choice = settings()["strategy"]
    books = saved("optimiser")
    tilted = books.strategy == "optimiser_with_tone"
    books["scorer"] = pd.Series(choice["scorer"], books.index).where(tilted)
    books["signal"] = pd.Series(choice["signal"], books.index).where(tilted)
    runs = pd.concat([saved("backtests").assign(holding_days=HOLD), books], ignore_index=True)
    runs.insert(0, "backtest_id", range(1, len(runs) + 1))
    daily = pd.concat([saved("backtest_daily"), saved("optimiser_daily")], ignore_index=True)
    daily = daily.drop(columns=["scorer", "signal"]).assign(
        scorer=daily.scorer.where(daily.strategy != "optimiser_with_tone", choice["scorer"]),
        signal=daily.signal.where(daily.strategy != "optimiser_with_tone", choice["signal"]),
    )
    named = ["strategy", "scorer", "signal", "sample"]
    main = runs[runs.cost_bps == MAIN_COST]
    daily = daily.merge(main[["backtest_id", *named]], on=named, validate="many_to_one")
    span = daily.groupby(named, dropna=False).trade_date.agg(start_date="min", end_date="max")
    runs = runs.merge(span.reset_index(), on=named, how="left")
    extra = ["alpha", "alpha_t", "beta", "gross_sharpe", "hit_rate", "longs", "shorts"]
    runs["params"] = [
        json.dumps({k: v for k, v in r.items() if pd.notna(v)})
        for r in runs[extra].to_dict("records")
    ]
    runs = runs.dropna(subset="start_date")  # the index itself is not a portfolio
    return {
        "backtests": runs.assign(scorer_id=runs.scorer.map(ids), turnover=runs.ann_turnover)[
            ["backtest_id", "strategy", "scorer_id", "signal", "holding_days", "cost_bps", "sample"]
            + ["start_date", "end_date", "sharpe", "ann_return", "ann_vol", "max_drawdown"]
            + ["turnover", "params", "code_commit"]
        ],
        "backtest_daily": daily.rename(columns={"gross": "gross_ret", "net": "net_ret"})[
            ["backtest_id", "trade_date", "gross_ret", "net_ret", "turnover"]
        ],
    }


def tables() -> dict[str, pd.DataFrame]:
    out = data_tables()
    out |= score_tables(out["calls"], out["turns"], out["sentences"])
    ids = out["scorers"].set_index("name").scorer_id
    out |= study_tables(out["calls"], out["trading_days"].trade_date, ids)
    return out | backtest_tables(ids)


_WHOLE = {"company_id", "fiscal_year", "fiscal_quarter", "volume", "turn_id", "answers_turn"}
_WHOLE |= {"scorer_id", "holding_days", "n_obs", "est_days"}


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
