"""Transcript sentences as HTML, tinted by tone."""

from html import escape

import pandas as pd

TINT = {"positive": "37, 125, 224", "negative": "236, 70, 71"}


def tinted(rows: pd.DataFrame) -> str:
    """One paragraph per speaker turn. The words come from PDFs, so everything is escaped."""
    parts = []
    for _, turn in rows.groupby("turn_seq", sort=True):
        first = turn.iloc[0]
        who = f"{first.speaker or 'Unknown speaker'} ({first.role}, {first.kind})"
        said = []
        for r in turn.itertuples():
            words = escape(r.text)
            if r.label in TINT:
                strength = 0.12 + 0.28 * min(1.0, abs(r.score))
                words = (
                    f'<span title="{r.label}, {r.score:+.2f}" style="border-radius:3px;'
                    f'background:rgba({TINT[r.label]}, {strength:.2f})">{words}</span>'
                )
            said.append(words)
        parts.append(f"<p><b>{escape(who)}</b><br>{' '.join(said)}</p>")
    return "\n".join(parts)
