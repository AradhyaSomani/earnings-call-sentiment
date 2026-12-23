"""Roll sentence scores up to one row per call, scorer and section.

Nothing here looks at returns, so FY26 calls are included.
"""

import pandas as pd

from ecs.config import path
from ecs.score.run import scored_text, store_of, text_key

KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]
SIGNALS = ["net_tone", "qa_gap", "tone_change_qoq", "analyst_neg_share", "uncertainty_ratio"]


def shares(rows: pd.DataFrame) -> pd.DataFrame:
    """Share of positive and of negative sentences in each call, and their difference."""
    label = pd.DataFrame(
        {
            "call_id": rows.call_id,
            "pos_share": (rows.label == "positive").astype(float),
            "neg_share": (rows.label == "negative").astype(float),
        }
    ).groupby("call_id")
    out = label.mean()
    out.insert(0, "n_sentences", label.size())
    out["net_tone"] = out.pos_share - out.neg_share
    return out


def by_section(rows: pd.DataFrame) -> pd.DataFrame:
    """`rows` has one row per sentence: call_id, section, kind, label and, for the dictionary,
    uncertainty and n_tokens."""
    parts = []
    for section in ("all", "prepared", "qa"):
        part = rows if section == "all" else rows[rows.section == section]
        out = shares(part)
        if "uncertainty" in rows:
            words = part.groupby("call_id")[["uncertainty", "n_tokens"]].sum()
            out["uncertainty_ratio"] = words.uncertainty / words.n_tokens
        parts.append(out.assign(section=section).reset_index())
    table = pd.concat(parts, ignore_index=True)

    qa = table.section == "qa"
    for column, kind in (("analyst_neg_share", "question"), ("mgmt_neg_share", "answer")):
        side = shares(rows[(rows.section == "qa") & (rows.kind == kind)]).neg_share
        table.loc[qa, column] = table.loc[qa, "call_id"].map(side)
    return table


def tone_change(table: pd.DataFrame) -> pd.Series:
    """Net tone minus the previous quarter's. Blank when that call is missing: the change since
    an older call covers a different stretch of time."""
    quarter = table.fiscal_year * 4 + table.fiscal_quarter
    now = table[["symbol", "section", "net_tone"]].assign(quarter=quarter)
    before = now.assign(quarter=quarter + 1).rename(columns={"net_tone": "before"})
    merged = now.merge(before, on=["symbol", "section", "quarter"], how="left")
    return pd.Series((merged.net_tone - merged.before).to_numpy(), table.index)


def signals(features: pd.DataFrame) -> pd.DataFrame:
    """The five pre-registered signals, one row per call and scorer."""
    index = [*KEYS, "call_id", "scorer"]
    whole = features[features.section == "all"].set_index(index)
    prepared = features[features.section == "prepared"].set_index(index)
    qa = features[features.section == "qa"].set_index(index)
    out = whole[["net_tone", "tone_change_qoq", "uncertainty_ratio"]].copy()
    out["qa_gap"] = qa.net_tone - prepared.net_tone
    out["analyst_neg_share"] = qa.analyst_neg_share
    return out[SIGNALS].reset_index()


def standardise(table: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Winsorise at the 1st and 99th percentiles and give mean 0, deviation 1 in each quarter."""
    out = table.copy()
    for _, group in table.groupby(["scorer", "fiscal_year", "fiscal_quarter"]):
        x = group[columns].astype(float)
        x = x.clip(x.quantile(0.01), x.quantile(0.99), axis=1)
        out.loc[group.index, columns] = (x - x.mean()) / x.std()
    return out


def main() -> None:
    folder = path("processed")
    calls = pd.read_parquet(folder / "calls.parquet", columns=[*KEYS, "call_id", "status"])
    calls = calls[calls.status == "ok"].drop(columns="status")
    turns = pd.read_parquet(
        folder / "turns.parquet", columns=["call_id", "seq_no", "section", "kind"]
    ).rename(columns={"seq_no": "turn_seq"})
    sentences = pd.read_parquet(folder / "sentences.parquet").merge(
        turns, on=["call_id", "turn_seq"]
    )

    tables = []
    for store in sorted(store_of("x").parent.glob("*.parquet")):
        scores = pd.read_parquet(store)
        keys = text_key(scored_text(store.stem, sentences))
        rows = sentences.assign(key=keys).merge(scores, on="key")
        if len(rows) < len(sentences):
            print(f"{store.stem}: {len(sentences) - len(rows)} sentences not scored, left out")
            continue
        table = by_section(rows).merge(calls, on="call_id")
        table["tone_change_qoq"] = tone_change(table)
        tables.append(table.assign(scorer=store.stem, version=scores.version.iloc[0]))
    features = pd.concat(tables, ignore_index=True)
    evasive = folder / "evasiveness.parquet"
    if evasive.exists():
        by_call = pd.read_parquet(evasive).set_index("call_id").evasiveness
        features["evasiveness"] = features.call_id.map(by_call).where(features.section == "qa")
    features.to_parquet(folder / "call_features.parquet", index=False)
    raw = signals(features)
    raw.to_parquet(folder / "signals.parquet", index=False)
    standardise(raw, SIGNALS).to_parquet(folder / "signals_standardised.parquet", index=False)
    print(raw.groupby("scorer")[SIGNALS].describe().T.to_string())


if __name__ == "__main__":
    main()
