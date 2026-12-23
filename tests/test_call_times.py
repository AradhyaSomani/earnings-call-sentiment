from datetime import time

import pandas as pd

from ecs.ingest.call_times import announced_start, notices, start_time

DAY = pd.Timestamp("2025-04-24")


def test_start_time_follows_the_calls_own_date():
    text = """Letter of April 10, 2025, 11:00 a.m. The call is on Thursday, April 24, 2025
    at 6:30 p.m. (IST). Singapore: 9.00 p.m."""
    assert start_time(text, DAY) == time(18, 30)
    assert start_time("at 16:00 hrs IST on 24th April 2025", DAY) == time(16, 0)
    assert start_time("on April 24, 2025. Hong Kong 7:00 p.m.; India 4:30 PM", DAY) == time(16, 30)


def test_no_time_for_another_day():
    assert start_time("The call is on April 25, 2025 at 6:30 p.m.", DAY) is None


def test_notices_leave_out_what_is_filed_after_the_call():
    rows = [
        ("Analysts/Institutional Investor Meet/Con. Call Updates", "about Schedule of meet", "a"),
        ("Analysts/Institutional Investor Meet/Con. Call Updates", "about Transcript", "b"),
        ("Shareholders meeting", "Notice of AGM to be held", "c"),
    ]
    frame = pd.DataFrame(rows, columns=["category", "text", "name"])
    frame["url"] = "https://x.in/" + frame.name + ".pdf"
    assert notices(frame).name.tolist() == ["a"]


def test_day_is_found_when_the_transcript_has_none():
    text = (
        "Letter of 18 April 2025. Results on April 24, 2025. The call is on April 25, 2025, 4 pm."
    )
    found = announced_start(text, DAY, pd.Timestamp("2025-04-30"))
    assert found == pd.Timestamp("2025-04-25 16:00")


def test_indian_time_is_read_beside_an_american_one():
    text = "Earnings call slated for Wednesday, July 23, 2025 @19:30 PM IST / 10:00 AM ET"
    assert start_time(text, pd.Timestamp("2025-07-23")) == time(19, 30)
    assert start_time("July 23, 2025 at 10:00 AM ET, 7:30 PM", pd.Timestamp("2025-07-23")) == time(
        19, 30
    )


def test_a_time_before_the_results_is_another_event():
    text = "Media meet 26 October 2023 02.30 p.m. Earnings call 26 October 2023 04.00 p.m."
    day = pd.Timestamp("2023-10-26")
    assert start_time(text, day) == time(14, 30)
    assert start_time(text, day, pd.Timestamp("2023-10-26 15:47")) == time(14, 30)
    assert start_time(text, day, pd.Timestamp("2023-10-26 17:15")) == time(16, 0)
