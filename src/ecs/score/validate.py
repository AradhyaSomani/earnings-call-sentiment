"""Checks that a tone score means something, before it meets any return."""

import pandas as pd

from ecs.config import ROOT, path, settings
from ecs.score.run import BY_PASSAGE, labelled_store, store_of

LABELS = ["positive", "negative", "neutral"]
KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]


def agreement(truth: pd.Series, guess: pd.Series) -> dict[str, float]:
    """Accuracy, the F1 of each label and their mean."""
    out = {"n": len(truth), "accuracy": (truth == guess).mean()}
    for label in LABELS:
        hits = ((truth == label) & (guess == label)).sum()
        total = (truth == label).sum() + (guess == label).sum()
        out[f"f1_{label}"] = 2 * hits / total if total else 0.0
    out["macro_f1"] = sum(out[f"f1_{label}"] for label in LABELS) / len(LABELS)
    return out


def tone_by_growth(signals: pd.DataFrame, results: pd.DataFrame) -> pd.DataFrame:
    """Net tone of calls where profit grew and where it fell, with Welch's t."""
    rows = signals.merge(results[[*KEYS, "profit_yoy"]], on=KEYS).dropna(subset="profit_yoy")
    out = []
    for scorer, group in rows.groupby("scorer"):
        grew = group.net_tone[group.profit_yoy > 0]
        fell = group.net_tone[group.profit_yoy <= 0]
        error = (grew.var() / len(grew) + fell.var() / len(fell)) ** 0.5
        out.append(
            {
                "scorer": scorer,
                "n_grew": len(grew),
                "n_fell": len(fell),
                "tone_grew": grew.mean(),
                "tone_fell": fell.mean(),
                "t": (grew.mean() - fell.mean()) / error,
            }
        )
    return pd.DataFrame(out)


def main() -> None:
    labelled = pd.read_csv(ROOT / "config" / "labelled_sentences.csv")
    scores = {s.stem: pd.read_parquet(s) for s in sorted(store_of("x").parent.glob("*.parquet"))}
    rows = {"always_neutral": agreement(labelled.label, pd.Series("neutral", labelled.index))}
    for name, table in scores.items():
        if name in BY_PASSAGE:  # the labels are for single sentences
            table = pd.read_parquet(labelled_store(name))
        both = labelled.merge(table[["key", "label"]], on="key", suffixes=("", "_model"))
        rows[name] = agreement(both.label, both.label_model)
    print(pd.DataFrame(rows).T.round(3).to_string(), "\n")

    signals = pd.read_parquet(path("processed") / "signals.parquet")
    signals = signals[signals.fiscal_year.isin(settings()["dates"]["dev_fiscal_years"])]
    results = pd.read_parquet(path("processed") / "fundamentals.parquet")
    print(tone_by_growth(signals, results).round(3).to_string(index=False), "\n")

    wide = signals.pivot(index=KEYS, columns="scorer", values="net_tone")
    print(wide.corr().round(2).to_string(), "\n")
    for name in wide:
        ranked = wide[name].dropna().sort_values()
        for title, part in (("lowest", ranked.head(10)), ("highest", ranked.tail(10)[::-1])):
            print(
                name, title, *(f"{s} FY{y:.0f}Q{q:.0f} {v:+.2f}" for (s, y, q), v in part.items())
            )


if __name__ == "__main__":
    main()
