import pandas as pd

from ecs.score.passages import passage_texts, passages


def said(*rows):
    return pd.DataFrame(rows, columns=["call_id", "turn_seq", "text"])


def test_passages_stay_inside_a_turn_and_under_the_limit():
    sentences = said((1, 1, "a b c"), (1, 1, "d e"), (1, 1, "f g h"), (1, 2, "i"), (2, 2, "j"))
    assert passages(sentences, max_words=5).tolist() == [0, 0, 1, 2, 3]


def test_a_sentence_over_the_limit_stands_alone():
    assert passages(said((1, 1, "a b c d"), (1, 1, "e")), max_words=3).tolist() == [0, 1]


def test_every_sentence_carries_its_passage():
    texts = passage_texts(said((1, 1, "One."), (1, 1, "Two."), (1, 2, "Three.")))
    assert texts.tolist() == ["One. Two.", "One. Two.", "Three."]
