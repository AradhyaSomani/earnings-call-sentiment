"""Score every sentence with one scorer: python -m ecs.score.run lm_dictionary

Scores are kept by the sentence's text, so parsing again never means scoring again, and a new
version of a scorer replaces only its own rows. A scorer that reads passages also scores the
labelled sentences one by one, so that its accuracy can be compared with the others.
"""

import argparse
import hashlib
from pathlib import Path

import pandas as pd

from ecs.config import ROOT, path, settings
from ecs.score.base import Scorer
from ecs.score.lm_dictionary import LMDictionary, load_word_lists
from ecs.score.passages import passage_texts

CHUNK = 20_000
BY_PASSAGE = {"llm": 1_000}  # scorers that read whole passages, and how many between saves


def text_key(text: pd.Series) -> pd.Series:
    return text.map(lambda t: hashlib.sha256(t.encode()).hexdigest()[:16])


def scored_text(name: str, sentences: pd.DataFrame) -> pd.Series:
    """What this scorer reads for each sentence: the sentence, or the passage around it."""
    return passage_texts(sentences) if name in BY_PASSAGE else sentences.text


def score_new(scorer: Scorer, texts: pd.Series, store: Path, chunk: int = CHUNK) -> pd.DataFrame:
    """Scores for every text, computing only those this version has not scored before."""
    done = pd.read_parquet(store) if store.exists() else pd.DataFrame(columns=["key", "version"])
    done = done[done.version == scorer.version]
    todo = pd.DataFrame({"key": text_key(texts), "text": texts}).drop_duplicates("key")
    todo = todo[~todo.key.isin(done.key)]
    store.parent.mkdir(parents=True, exist_ok=True)
    for start in range(0, len(todo), chunk):
        part = todo.iloc[start : start + chunk]
        scores = scorer.score(part.text.tolist())
        scores.insert(0, "key", part.key.to_numpy())
        scores.insert(1, "version", scorer.version)
        done = pd.concat([done, scores], ignore_index=True) if len(done) else scores
        partial = store.with_suffix(".tmp")
        done.to_parquet(partial, index=False)  # saved as it goes: a long run can be resumed
        partial.replace(store)
        print(f"{min(start + chunk, len(todo))} of {len(todo)} new texts", flush=True)
    return done


def build(name: str) -> Scorer:
    options = settings()["scorers"][name]
    if name == "lm_dictionary":
        words = load_word_lists(ROOT / options["master_dictionary"])
        return LMDictionary(words, options["negation_window"])
    if name == "finbert":
        from ecs.score.finbert import FinBERT  # needs torch, which the rest does without

        return FinBERT(**options)
    if name == "llm":
        from ecs.score.llm import LLM

        return LLM(**options)
    raise ValueError(f"unknown scorer: {name}")


def store_of(name: str) -> Path:
    return path("processed") / "sentence_scores" / f"{name}.parquet"


def labelled_store(name: str) -> Path:
    return path("processed") / f"labelled_{name}.parquet"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("scorer", choices=sorted(settings()["scorers"]))
    name = parser.parse_args().scorer
    sentences = pd.read_parquet(
        path("processed") / "sentences.parquet", columns=["call_id", "turn_seq", "text"]
    )
    texts = scored_text(name, sentences)
    scorer = build(name)
    if name in BY_PASSAGE:
        labelled = pd.read_csv(ROOT / "config" / "labelled_sentences.csv")
        alone = sentences.text[text_key(sentences.text).isin(labelled.key)]
        score_new(scorer, alone, labelled_store(name))
    scores = score_new(scorer, texts, store_of(name), BY_PASSAGE.get(name, CHUNK))
    print(scores.label.value_counts(normalize=True).round(3).to_string())


if __name__ == "__main__":
    main()
