"""Read-only API over the `ecs` schema: uvicorn ecs.api.main:app

The database comes from ECS_DATABASE_URL, by default postgresql:///ecs. Load it first with
`python -m ecs.db.load`. POST /score works in memory and writes nothing.
"""

import os
import re
from collections.abc import Iterator
from typing import Annotated, Literal

import pandas as pd
import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, UploadFile
from psycopg.rows import dict_row

from ecs.api import models
from ecs.score import upload

Scorer = Literal["lm_dictionary", "finbert", "llm"]
Feature = Literal["net_tone", "qa_gap", "tone_change_qoq", "analyst_neg_share", "uncertainty_ratio"]
Sample = Literal["dev", "holdout"]

app = FastAPI(
    title="Earnings call sentiment",
    description="Tone of Nifty 100 earnings calls, FY23 to FY26, and the returns that followed.",
)


def database() -> Iterator[psycopg.Connection]:
    url = os.environ.get("ECS_DATABASE_URL", "postgresql:///ecs")
    try:
        connection = psycopg.connect(url, row_factory=dict_row, connect_timeout=5)
    except psycopg.OperationalError as error:
        raise HTTPException(503, "The database is not reachable.") from error
    with connection:
        connection.read_only = True
        connection.execute("SET search_path TO ecs")
        yield connection


Db = Annotated[psycopg.Connection, Depends(database)]


def found(rows: list[dict], what: str) -> list[dict]:
    if not rows:
        raise HTTPException(404, f"No such {what}.")
    return rows


@app.get("/health")
def health() -> models.Health:
    calls = 0
    try:
        connections = database()
        calls = next(connections).execute("SELECT count(*) AS n FROM calls").fetchone()["n"]
        connections.close()
    except (HTTPException, psycopg.Error):
        pass
    return models.Health(database=calls > 0, calls=calls, scorers=upload.available())


@app.get("/companies")
def companies(db: Db) -> list[models.Company]:
    return db.execute(
        """SELECT nse_symbol AS symbol, name, industry, is_fno, count(call_id) AS calls
           FROM companies LEFT JOIN calls USING (company_id)
           GROUP BY company_id ORDER BY nse_symbol"""
    ).fetchall()


@app.get("/companies/{symbol}/calls")
def company_calls(symbol: str, db: Db) -> list[models.CompanyCall]:
    known = db.execute("SELECT 1 FROM companies WHERE nse_symbol = %s", [symbol.upper()])
    found(known.fetchall(), "company")
    return db.execute(
        """SELECT c.call_id, fiscal_year, fiscal_quarter, call_at, call_time_known, day0,
                  car_0_1, car_2_20, car_2_60, excluded, exclude_reason,
                  json_object_agg(s.name, net_tone) AS net_tone,
                  json_object_agg(s.name, tone_change_qoq) AS tone_change_qoq
           FROM calls c
           JOIN companies USING (company_id)
           JOIN call_features f ON f.call_id = c.call_id AND section = 'all'
           JOIN scorers s USING (scorer_id)
           LEFT JOIN events e ON e.call_id = c.call_id
           WHERE nse_symbol = %s
           GROUP BY c.call_id, e.call_id ORDER BY fiscal_year, fiscal_quarter""",
        [symbol.upper()],
    ).fetchall()


@app.get("/calls/{call_id}")
def call(call_id: int, db: Db) -> models.Call:
    rows = db.execute(
        """SELECT c.call_id, nse_symbol AS symbol, companies.name, fiscal_year, fiscal_quarter,
                  call_at, call_time_known, filed_at, source_url, day0, car_0_1, car_2_20,
                  car_2_60, excluded, exclude_reason
           FROM calls c JOIN companies USING (company_id) LEFT JOIN events USING (call_id)
           WHERE c.call_id = %s""",
        [call_id],
    ).fetchall()
    features = db.execute(
        """SELECT s.name AS scorer, f.* FROM call_features f JOIN scorers s USING (scorer_id)
           WHERE call_id = %s ORDER BY s.name, section""",
        [call_id],
    ).fetchall()
    return {**found(rows, "call")[0], "features": features}


@app.get("/calls/{call_id}/sentences")
def sentences(call_id: int, db: Db, scorer: Scorer = "finbert") -> list[models.Sentence]:
    rows = db.execute(
        """SELECT sentence_id, t.seq_no AS turn, p.name AS speaker, p.role, section, kind, s.text,
                  score, p_pos, p_neg
           FROM turns t
           JOIN sentences s USING (turn_id)
           JOIN sentence_scores USING (sentence_id)
           JOIN scorers USING (scorer_id)
           LEFT JOIN speakers p USING (speaker_id)
           WHERE t.call_id = %s AND scorers.name = %s ORDER BY t.seq_no, s.seq_no""",
        [call_id, scorer],
    ).fetchall()
    return found(rows, "call")


@app.get("/calls/{call_id}/abnormal-returns")
def abnormal_returns(call_id: int, db: Db) -> list[models.AbnormalReturn]:
    rows = db.execute(
        """SELECT rel_day, trade_date, ret, mkt_ret, ar, sum(ar) OVER (ORDER BY rel_day) AS car
           FROM abnormal_returns WHERE call_id = %s ORDER BY rel_day""",
        [call_id],
    ).fetchall()
    return found(rows, "event")


@app.get("/signals")
def signals(
    db: Db,
    quarter: Annotated[str, Query(pattern=r"^FY\d{2}Q[1-4]$", examples=["FY25Q3"])],
    feature: Feature = "tone_change_qoq",
    scorer: Scorer | None = None,
) -> list[models.Signal]:
    year, number = map(int, re.fullmatch(r"FY(\d{2})Q(\d)", quarter).groups())
    column = {  # fixed text, never the caller's
        "net_tone": "a.net_tone",
        "tone_change_qoq": "a.tone_change_qoq",
        "uncertainty_ratio": "a.uncertainty_ratio",
        "qa_gap": "q.net_tone - p.net_tone",
        "analyst_neg_share": "q.analyst_neg_share",
    }[feature]
    return db.execute(
        f"""SELECT * FROM (
                SELECT nse_symbol AS symbol, call_id, s.name AS scorer, {column} AS value
                FROM call_features a
                JOIN calls USING (call_id)
                JOIN companies USING (company_id)
                JOIN scorers s USING (scorer_id)
                LEFT JOIN call_features q USING (call_id, scorer_id)
                LEFT JOIN call_features p USING (call_id, scorer_id)
                WHERE a.section = 'all' AND q.section = 'qa' AND p.section = 'prepared'
                  AND fiscal_year = %s AND fiscal_quarter = %s
                  AND (%s::text IS NULL OR s.name = %s)
            ) x WHERE value IS NOT NULL ORDER BY scorer, value DESC""",
        [2000 + year, number, scorer, scorer],
    ).fetchall()


@app.get("/results/regressions")
def regressions(db: Db, sample: Sample = "dev", check: str = "main") -> list[models.Regression]:
    rows = db.execute(
        """SELECT spec_name AS check, s.name AS scorer, term AS signal, dep_var AS window, coef,
                  std_err, p_raw, p_holm, n_obs, sample, code_commit
           FROM regression_results JOIN scorers s USING (scorer_id)
           WHERE sample = %s AND spec_name = %s ORDER BY dep_var, p_raw""",
        [sample, check],
    ).fetchall()
    return found(rows, "check")


@app.get("/backtests")
def backtests(db: Db, sample: Sample | None = None) -> list[models.Backtest]:
    return db.execute(
        """SELECT b.*, s.name AS scorer FROM backtests b LEFT JOIN scorers s USING (scorer_id)
           WHERE %s::text IS NULL OR sample = %s ORDER BY backtest_id""",
        [sample, sample],
    ).fetchall()


@app.get("/backtests/{backtest_id}/equity")
def equity(backtest_id: int, db: Db) -> list[models.Equity]:
    rows = db.execute(
        """SELECT trade_date, gross_ret, net_ret,
                  exp(sum(ln(1 + net_ret)) OVER (ORDER BY trade_date)) AS equity
           FROM backtest_daily WHERE backtest_id = %s ORDER BY trade_date""",
        [backtest_id],
    ).fetchall()
    return found(rows, "backtest with daily returns (they are kept at 15 bps)")


def _history(db: psycopg.Connection, scorer: str) -> pd.DataFrame:
    """Net tone and the other signals of every call, for ranking a new one."""
    rows = db.execute(
        """SELECT nse_symbol AS symbol, fiscal_year * 4 + fiscal_quarter AS quarter, a.net_tone,
                  a.tone_change_qoq, a.uncertainty_ratio, q.net_tone - p.net_tone AS qa_gap,
                  q.analyst_neg_share
           FROM call_features a
           JOIN calls USING (call_id)
           JOIN companies USING (company_id)
           JOIN scorers s USING (scorer_id)
           LEFT JOIN call_features q
             ON q.call_id = a.call_id AND q.scorer_id = a.scorer_id AND q.section = 'qa'
           LEFT JOIN call_features p
             ON p.call_id = a.call_id AND p.scorer_id = a.scorer_id AND p.section = 'prepared'
           WHERE a.section = 'all' AND s.name = %s""",
        [scorer],
    ).fetchall()
    return pd.DataFrame(rows)


@app.post("/score")
def score(file: UploadFile, db: Db) -> models.ScoredTranscript:
    """Features of an uploaded transcript PDF from the dictionary and FinBERT."""
    names = [name for name, ready in upload.available().items() if ready]
    if not names:
        raise HTTPException(503, "No scorer is installed.")
    try:
        transcript = upload.read(file.file.read(upload.MAX_BYTES + 1))
    except upload.UnreadableTranscript as error:
        raise HTTPException(422, str(error)) from error
    out = {}
    for name in names:
        _, features = upload.score(transcript, name)
        found_signals = upload.signals(features)
        history = _history(db, name)
        out[name] = models.Scored(
            version=upload.scorer(name).version,
            features=features.astype(object).where(features.notna(), None).to_dict("records"),
            signals=found_signals,
            percentile={k: upload.rank(v, history[k]) for k, v in found_signals.items()},
        )
    return models.ScoredTranscript(
        status=transcript.status,
        note=upload.PROBLEMS.get(transcript.status),
        n_pages=transcript.n_pages,
        n_sentences=len(transcript.sentences),
        scorers=out,
    )
