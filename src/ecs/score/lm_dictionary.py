"""Loughran-McDonald dictionary scorer (the baseline)."""

import hashlib
import re
from pathlib import Path

import pandas as pd

CATEGORIES = ["positive", "negative", "uncertainty", "litigious", "constraining"]
NEGATIONS = {"no", "not", "never", "none", "neither", "nor", "without", "cannot"}
# Words that carry no tone on a call. "Question" is on the negative list, and analysts say it in
# almost every turn; "good" is usually part of a greeting.
EXCLUDED = {"question", "questions"}
_GREETING = re.compile(r"\bgood (?:morning|afternoon|evening|day|night)\b", re.I)
_TOKEN = re.compile(r"[a-z]+(?:['’-][a-z]+)*")


def load_word_lists(csv: Path) -> dict[str, set[str]]:
    """Category columns hold the year a word was added; a negative year means it was removed."""
    table = pd.read_csv(csv, keep_default_na=False, na_values=[""])
    table.columns = [c.strip().lower() for c in table.columns]
    words = table["word"].astype(str).str.lower()
    return {c: set(words[table[c] > 0]) - EXCLUDED for c in CATEGORIES}


def tokenise(sentence: str) -> list[str]:
    return _TOKEN.findall(sentence.lower())


class LMDictionary:
    name = "lm_dictionary"

    def __init__(self, words: dict[str, set[str]], negation_window: int = 3):
        self.words = words
        self.window = negation_window
        content = repr([(c, sorted(words[c])) for c in CATEGORIES] + [negation_window, "v2"])
        self.version = hashlib.sha256(content.encode()).hexdigest()[:12]

    def _counts(self, sentence: str) -> dict[str, int]:
        tokens = tokenise(_GREETING.sub(" ", sentence))
        counts = {c: sum(t in self.words[c] for t in tokens) for c in CATEGORIES}
        for i, token in enumerate(tokens):
            before = tokens[max(0, i - self.window) : i]
            negated = any(t in NEGATIONS or t.endswith(("n't", "n’t")) for t in before)
            if token in self.words["positive"] and negated:
                counts["positive"] -= 1
                counts["negative"] += 1
        return {**counts, "n_tokens": len(tokens)}

    def score(self, sentences: list[str]) -> pd.DataFrame:
        """Shares of tonal words stand in for probabilities; no tonal words means neutral."""
        rows = []
        for sentence in sentences:
            counts = self._counts(sentence)
            pos, neg = counts["positive"], counts["negative"]
            total = pos + neg
            p_pos, p_neg = (pos / total, neg / total) if total else (0.0, 0.0)
            label = "positive" if pos > neg else "negative" if neg > pos else "neutral"
            rows.append(
                {
                    "p_pos": p_pos,
                    "p_neg": p_neg,
                    "p_neu": 0.0 if total else 1.0,
                    "label": label,
                    "score": p_pos - p_neg,
                    **counts,
                }
            )
        return pd.DataFrame(rows)
