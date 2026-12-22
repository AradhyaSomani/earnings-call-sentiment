"""Split a turn into sentences."""

import re

_ABBREVIATION = re.compile(
    r"\b(?:mr|mrs|ms|dr|rs|no|vs|approx|ltd|pvt|co|inc|etc|viz|e\.g|i\.e|[a-z])\.$", re.I
)
_BREAK = re.compile(r"(?<=[.?!])[\"'”’)]*\s+(?=[\"'“‘(]*[A-Z0-9])")


def split_sentences(text: str) -> list[str]:
    sentences, start = [], 0
    for match in _BREAK.finditer(text):
        if _ABBREVIATION.search(text[start : match.start()]):
            continue
        sentences.append(text[start : match.end()].strip())
        start = match.end()
    if text[start:].strip():
        sentences.append(text[start:].strip())
    return sentences
