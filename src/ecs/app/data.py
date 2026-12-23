"""What the demo reads: saved tables only, from data/processed or the folder in ECS_APP_DATA."""

import os
from pathlib import Path

import pandas as pd
import streamlit as st

from ecs.config import ROOT, path, settings
from ecs.score.run import scored_text, text_key

MODELS = {"lm_dictionary": "Word list", "finbert": "FinBERT", "llm": "Qwen3-4B"}
KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]
SAMPLES = {"dev": "FY23 to FY25", "holdout": "FY26"}


def folder() -> Path:
    return Path(os.environ.get("ECS_APP_DATA", path("processed")))


def ready() -> bool:
    return (folder() / "call_features.parquet").exists()


def quarter(rows: pd.DataFrame) -> pd.Series:
    """Q1 FY25"""
    year = rows.fiscal_year.astype(int) % 100
    return "Q" + rows.fiscal_quarter.astype(int).astype(str) + " FY" + year.astype(str)


@st.cache_data
def result(name: str) -> pd.DataFrame:
    """One results table with the samples that have been run."""
    parts = []
    for sample, title in SAMPLES.items():
        file = folder() / "results" / f"{name}_{sample}.parquet"
        if file.exists():
            parts.append(pd.read_parquet(file).assign(sample=title))
    return pd.concat(parts, ignore_index=True)


@st.cache_data
def calls() -> pd.DataFrame:
    """One row per call: company, date, link and the returns that followed."""
    files = [folder() / f"events_{s}.parquet" for s in SAMPLES]
    events = pd.concat([pd.read_parquet(f) for f in files if f.exists()], ignore_index=True)
    links = pd.read_parquet(folder() / "calls.parquet", columns=["call_id", "url"])
    names = pd.read_csv(ROOT / "config" / "companies.csv")[["symbol", "name"]]
    out = events.merge(links, on="call_id").merge(names, on="symbol")
    out = out.sort_values([*KEYS]).reset_index(drop=True)
    return out.assign(quarter=quarter(out))


@st.cache_data
def features() -> pd.DataFrame:
    return pd.read_parquet(folder() / "call_features.parquet")


@st.cache_data
def signals(scorer: str) -> pd.DataFrame:
    table = pd.read_parquet(folder() / "signals.parquet")
    return table[table.scorer == scorer]


@st.cache_data
def path_of(call_id: int) -> pd.DataFrame:
    """Cumulative abnormal return of one call from five days before it."""
    for sample in SAMPLES:
        file = folder() / f"abnormal_returns_{sample}.parquet"
        if file.exists():
            days = pd.read_parquet(file, filters=[("call_id", "==", call_id)])
            if len(days):
                return days.assign(car=days.sort_values("rel_day").ar.fillna(0).cumsum())
    return pd.DataFrame(columns=["rel_day", "car"])


def has_text() -> bool:
    return (folder() / "sentences.parquet").exists()


@st.cache_data
def sentences(call_id: int, scorer: str) -> pd.DataFrame:
    """The sentences of a call in order, with the score of one model."""
    one = [("call_id", "==", call_id)]
    said = pd.read_parquet(folder() / "sentences.parquet", filters=one)
    turns = pd.read_parquet(folder() / "turns.parquet", filters=one)
    turns = turns.rename(columns={"seq_no": "turn_seq"}).drop(columns=["text", "call_id"])
    said = said.sort_values(["turn_seq", "seq_no"], ignore_index=True)
    said["key"] = text_key(scored_text(scorer, said))
    store = folder() / "sentence_scores" / f"{scorer}.parquet"
    scores = pd.read_parquet(
        store,
        columns=["key", "label", "score"],
        filters=[("key", "in", said.key.unique().tolist())],
    )
    return said.merge(turns, on="turn_seq", how="left").merge(scores, on="key", how="left")


def main_signal() -> tuple[str, str]:
    choice = settings()["strategy"]
    return choice["scorer"], choice["signal"]
