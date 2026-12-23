"""Cut turns into passages, the unit the language model scores.

A question can only be judged whole, and a sentence often makes no sense without the ones around
it. An opening speech, though, is far too long for one score.
"""

import pandas as pd

MAX_WORDS = 150


def passages(sentences: pd.DataFrame, max_words: int = MAX_WORDS) -> pd.Series:
    """A passage number for each sentence: whole sentences of one turn, up to `max_words`.

    `sentences` has call_id, turn_seq and text, in the order they were said.
    """
    words = sentences.text.str.split().str.len()
    numbers, number, used, turn = [], -1, 0, None
    for call_id, turn_seq, n in zip(sentences.call_id, sentences.turn_seq, words, strict=True):
        if (call_id, turn_seq) != turn or used + n > max_words:
            number, used, turn = number + 1, 0, (call_id, turn_seq)
        used += n
        numbers.append(number)
    return pd.Series(numbers, sentences.index)


def passage_texts(sentences: pd.DataFrame) -> pd.Series:
    """The text of the passage each sentence belongs to."""
    number = passages(sentences)
    return number.map(sentences.text.groupby(number).agg(" ".join))
