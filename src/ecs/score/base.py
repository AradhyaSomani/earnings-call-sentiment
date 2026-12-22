"""The output format every scorer shares."""

from typing import Protocol

import pandas as pd

COLUMNS = ["p_pos", "p_neg", "p_neu", "label", "score"]


class Scorer(Protocol):
    name: str
    version: str

    def score(self, sentences: list[str]) -> pd.DataFrame:
        """One row per sentence with at least COLUMNS, where score = p_pos - p_neg."""
