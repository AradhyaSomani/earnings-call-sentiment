import pandas as pd
import pytest
from pdfplumber.utils.exceptions import MalformedPDFException

from ecs.ingest import company_sites
from ecs.ingest.company_sites import clean_link, quarter_of, transcript_links
from ecs.parse.batch import fits_quarter, site_filings


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Q2-FY25-Earnings.pdf", (2025, 2)),
        ("Q4-FY25-26_Earnings-Call-Transcript.pdf", (2026, 4)),
        ("apsez-q4fy26-earnings", (2026, 4)),
        ("Q3 FY 2023-24", (2024, 3)),
        ("3QFY24 transcript", (2024, 3)),
        ("FY2024 Q1", (2024, 1)),
        ("Transcript_Q2_FY_25", (2025, 2)),
        ("q2_fy22-23_earnings_call", (2023, 2)),
        ("SRF-Q2-and-H1FY25-Earnings", (2025, 2)),
        ("Annual report 2024", None),
    ],
)
def test_quarter_of(text, expected):
    assert quarter_of(text) == expected


def test_clean_link():
    assert clean_link("https://x.in/a.pdfKindly") == "https://x.in/a.pdf"
    wrapped = "https://ind01.safelinks.protection.outlook.com/?url=https%3A%2F%2Fx.in%2Fa.pdf&d=1"
    assert clean_link(wrapped) == "https://x.in/a.pdf"
    assert clean_link("https://x.in/pdf-viewer.aspx?src=%2F~%2Fb.pdf") == "https://x.in/~/b.pdf"


def test_transcript_links():
    html = b"""<a href="/t1.pdf">Q1 FY25 Transcript</a> <a href="/r1.pdf">Q1 FY25 Results</a>
    <a href="q2fy25-transcript.pdf">Download</a>"""
    assert transcript_links(html, "https://x.in/ir/") == {
        (2025, 1): "https://x.in/t1.pdf",
        (2025, 2): "https://x.in/ir/q2fy25-transcript.pdf",
    }


def test_damaged_link_objects_leave_the_printed_links(monkeypatch, tmp_path):
    class Page:
        @property
        def hyperlinks(self):
            raise MalformedPDFException("maximum recursion depth exceeded")

    class Doc:
        pages = [Page()]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(company_sites.pdfplumber, "open", lambda pdf: Doc())
    text = "The transcript is at https://www.example.com/q1.pdf"
    links = company_sites.letter_links(tmp_path / "letter.pdf", text)
    assert links == ["https://www.example.com/q1.pdf"]


def test_site_filings_take_the_date_of_the_letter():
    key = {"symbol": "GAIL", "fiscal_year": 2024, "fiscal_quarter": 1}
    filed = pd.Timestamp("2023-08-01 18:00")
    nse = pd.DataFrame([{**key, "filed_at": filed, "url": "a", "file": "a.pdf", "source": "nse"}])
    site = pd.DataFrame([{**key, "filed_at": filed, "url": "b", "file": "GAIL_FY2024Q1.pdf"}])
    row = site_filings(nse, site).iloc[0]
    assert (row.filed_at, row.file, row.source) == (filed, "GAIL_FY2024Q1.pdf", "company_site")


def test_fits_quarter_by_date_or_by_title():
    rows = [
        (pd.Timestamp("2023-07-31"), "Conference call"),
        (pd.NaT, "Q1 FY24 Earnings Call"),
        (pd.NaT, "Q4 FY23 Earnings Call"),
        (pd.NaT, None),
    ]
    calls = pd.DataFrame(rows, columns=["call_date", "cover"]).assign(url="https://x.in/a.pdf")
    calls = calls.assign(fiscal_year=2024.0, fiscal_quarter=1.0)
    assert fits_quarter(calls).tolist() == [True, True, False, False]
    assert fits_quarter(calls.assign(url="https://x.in/1qfy24-transcript.pdf")).all()


def test_reader_gives_up_on_a_refusing_host_but_not_after_missing_pages():
    class FakeFetcher:
        refused = False
        asked = 0

        def get(self, url, starts_with):
            self.asked += 1
            return None

    fetcher = FakeFetcher()
    reader = company_sites.SiteReader(fetcher)
    for i in range(5):
        reader.get(f"https://x.in/missing{i}.pdf", b"%PDF")
    assert fetcher.asked == 5
    fetcher.refused = True
    for i in range(5):
        reader.get(f"https://x.in/{i}.pdf", b"%PDF")
    assert fetcher.asked == 8
