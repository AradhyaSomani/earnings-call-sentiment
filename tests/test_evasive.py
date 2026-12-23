import pandas as pd
import pytest

pytest.importorskip("torch")
from ecs.score.evasive import pairs  # noqa: E402


def test_answers_are_joined_to_their_question_and_short_ones_skipped():
    long = "one two three four five six seven eight"
    turns = pd.DataFrame(
        [
            (1, 1, "question", None, long),
            (1, 2, "answer", 1, "one two three four"),
            (1, 3, "answer", 1, "five six seven eight"),
            (1, 4, "question", None, long),
            (1, 5, "answer", 4, "Yes, sure."),
        ],
        columns=["call_id", "seq_no", "kind", "answers_turn", "text"],
    )
    found = pairs(turns)
    assert found.seq_no.tolist() == [1]
    assert found.answer.tolist() == [long]
