import pandas as pd

from ecs.ingest.investor_pages import match_by_date, page_links


def test_page_links_in_anchors_scripts_and_json():
    page = rb"""
    <a href="/docs/Q2FY25-Transcript.pdf">Read</a>
    <a href="/docs/77751/Results.pdf/ab-12">2nd Quarter Fy'24 Earnings Call Transcript</a>
    <a href="/docs/Q2FY25-Results.pdf">Results</a>
    <script>push("[\\"https://x.in/up/Transcript_Q4_FY_24_6fc9.pdf\\"]")</script>
    <a href="#" onclick="return get('https://x.in/up/Transcript Q3FY24.pdf');">Download</a>
    <script>{"files":"https:\/\/s3.in\/transcript.pdf?v=1","fileName":"FY 24-25 Q1"}</script>
    <a href="/docs/q4fy26_debt-call_transcript.pdf">Q4 FY26 - Debt</a>
    <a href="/docs/transcript-final.pdf">Call transcript</a>
    """
    assert page_links(page, "https://x.in/investors") == {
        "https://x.in/docs/Q2FY25-Transcript.pdf": (2025, 2),
        "https://x.in/docs/77751/Results.pdf/ab-12": (2024, 2),
        "https://x.in/up/Transcript Q3FY24.pdf": (2024, 3),
        "https://x.in/up/Transcript_Q4_FY_24_6fc9.pdf": (2024, 4),
        "https://s3.in/transcript.pdf?v=1": (2025, 1),
        "https://x.in/docs/transcript-final.pdf": None,
    }


def test_match_by_date():
    filed = pd.to_datetime(["2023-08-04 18:00", "2023-11-06 18:00"])
    letters = pd.DataFrame({"filed_at": filed}, index=[7, 9])
    assert match_by_date("Example Limited\nOctober 31, 2023", letters) == 9
    assert match_by_date("Example Limited\nMay 2, 2022", letters) is None


def test_page_links_follow_the_base_address():
    page = b'<base href="https://x.in/"><a href="up/Q1FY25-Transcript.pdf">Transcript</a>'
    assert page_links(page, "https://x.in/eng/a.php") == {
        "https://x.in/up/Q1FY25-Transcript.pdf": (2025, 1)
    }
