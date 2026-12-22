import json
from datetime import date

import pytest

from ecs.ingest.transcripts import fiscal_quarter, parse_announcements, select_transcripts


@pytest.mark.parametrize(
    "filed, expected",
    [
        (date(2024, 7, 15), (2025, 1)),
        (date(2024, 10, 22), (2025, 2)),
        (date(2025, 1, 20), (2025, 3)),
        (date(2025, 2, 14), (2025, 3)),
        (date(2025, 4, 22), (2025, 4)),
        (date(2025, 6, 4), (2025, 4)),
        (date(2025, 7, 3), (2025, 4)),
    ],
)
def test_fiscal_quarter(filed, expected):
    assert fiscal_quarter(filed) == expected


def _announcement(text, file="X_1.pdf"):
    return {
        "symbol": "X",
        "an_dt": "22-Oct-2024 20:14:21",
        "desc": "Updates",
        "attchmntText": text,
        "attchmntFile": f"https://nsearchives.nseindia.in/corporate/{file}",
    }


def test_only_earnings_call_transcripts_are_kept():
    rows = [
        _announcement("about Transcript"),
        _announcement("Analyst call", "X_Q2_Trancript.pdf"),
        _announcement("Transcript of 43rd AGM"),
        _announcement("about Link of Recording"),
        _announcement("about Transcript", "-"),
    ]
    out = select_transcripts(parse_announcements(json.dumps(rows).encode()))
    assert out.text.tolist() == ["about Transcript", "Analyst call"]
    assert out.url.iloc[0] == "https://nsearchives.nseindia.com/corporate/X_1.pdf"
    assert out[["fiscal_year", "fiscal_quarter"]].iloc[0].tolist() == [2025, 2]
