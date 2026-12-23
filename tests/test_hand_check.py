"""Speaker roles and Q&A starts against 58 calls checked one by one with their PDFs.

The transcripts are not in the repo, so this runs only where the parsed data is present.
"""

from pathlib import Path

import pandas as pd
import pytest

from ecs.config import path

LABELS = Path(__file__).parent / "fixtures" / "hand_checked_speakers.csv"
KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]


def test_roles_match_the_hand_check():
    if not (path("processed") / "turns.parquet").exists():
        pytest.skip("parsed transcripts are not here")
    calls = pd.read_parquet(path("processed") / "calls.parquet", columns=[*KEYS, "call_id"])
    turns = pd.read_parquet(path("processed") / "turns.parquet")
    labels = pd.read_csv(LABELS).merge(calls, on=KEYS)

    starts = turns[turns.section == "qa"].groupby("call_id").seq_no.min()
    expected = labels.groupby("call_id").qa_starts_at.first()
    assert (starts.reindex(expected.index) == expected).mean() >= 0.95

    checked = turns.merge(labels, on=["call_id", "speaker"])
    assert len(checked) >= 0.98 * labels.turns.sum()
    assert (checked.role == checked.true_role).mean() >= 0.98
