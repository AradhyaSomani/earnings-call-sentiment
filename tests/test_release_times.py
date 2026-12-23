import pandas as pd

from ecs.ingest.release_times import quarter_end, released_at, releases


def test_first_release_for_the_quarter():
    rows = [
        ("2024-10-01 10:00", "Outcome of Board Meeting", "approved the dividend"),
        (
            "2024-10-10 17:00",
            "Financial Result Updates",
            "the financial results for the period " "ended June 30, 2024.",
        ),
        (
            "2024-10-17 16:00",
            "Outcome of Board Meeting",
            "submitted the financial results for " "the period ended September 30, 2024.",
        ),
        ("2024-10-17 19:00", "Integrated Filing- Financial", "Unaudited Financial Results"),
    ]
    frame = pd.DataFrame(rows, columns=["filed_at", "category", "text"])
    frame["filed_at"] = pd.to_datetime(frame.filed_at)
    end = quarter_end(2025, 2)
    assert end == pd.Timestamp("2024-09-30")
    assert released_at(releases(frame), end) == pd.Timestamp("2024-10-17 16:00")
    assert released_at(releases(frame), quarter_end(2026, 2)) is None
