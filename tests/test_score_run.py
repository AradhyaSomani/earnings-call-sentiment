import pandas as pd

from ecs.score.run import score_new


class Counting:
    name = "counting"

    def __init__(self, version):
        self.version, self.seen = version, []

    def score(self, sentences):
        self.seen += sentences
        n = len(sentences)
        return pd.DataFrame(
            {"p_pos": [1.0] * n, "p_neg": 0.0, "p_neu": 0.0, "label": "positive", "score": 1.0}
        )


def test_sentences_are_scored_once_per_version(tmp_path):
    store = tmp_path / "scores" / "counting.parquet"
    first = Counting("a")
    assert len(score_new(first, pd.Series(["x", "y", "x"]), store)) == 2
    assert first.seen == ["x", "y"]

    again = Counting("a")
    assert len(score_new(again, pd.Series(["y", "z"]), store)) == 3
    assert again.seen == ["z"]

    newer = Counting("b")
    assert set(score_new(newer, pd.Series(["x"]), store).version) == {"b"}
