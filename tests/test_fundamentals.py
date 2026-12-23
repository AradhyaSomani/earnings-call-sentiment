import pandas as pd
import pytest

from ecs.ingest.fundamentals import (
    first_filings,
    parse_listing,
    read_xbrl,
    to_compare,
    without_wrong_units,
    year_on_year,
)


def test_xbrl_uses_the_quarter_and_skips_unused_lines():
    body = b"""<a:RevenueFromOperations contextRef="OneD">0.00</a:RevenueFromOperations>
    <a:Income contextRef="OneD" unitRef="INR">20000000</a:Income>
    <a:Income contextRef="FourD" unitRef="INR">90000000</a:Income>
    <a:ProfitLossForPeriod contextRef="OneD" unitRef="INR">-5000000</a:ProfitLossForPeriod>
    <a:PaidUpValueOfEquityShareCapital contextRef="OneD">40000000</a:Paid>
    <a:FaceValueOfEquityShareCapital contextRef="OneD">2</a:Face>"""
    assert read_xbrl(body) == {"revenue_cr": 2.0, "net_profit_cr": -0.5, "shares_cr": 2.0}


def test_both_listings_share_one_shape_and_the_first_filing_wins():
    old = {
        "symbol": "X",
        "toDate": "31-Dec-2024",
        "consolidated": "Consolidated",
        "broadCastDate": "16-Jan-2025 19:40:13",
        "xbrl": "https://nsearchives.nseindia.in/a.xml",
    }
    new = {
        "symbol": "X",
        "qe_Date": "30-JUN-2025",
        "consolidated": "Consolidated",
        "broadcast_Date": "20-Jul-2025 18:00:00",
        "type_Sub": "Original",
        "xbrl": "https://nsearchives.nseindia.in/b.xml",
    }
    revision = {**new, "type_Sub": "Revision", "xbrl": "https://nsearchives.nseindia.in/c.xml"}
    filed = first_filings(parse_listing([old, revision, new]))
    assert filed[["fiscal_year", "fiscal_quarter"]].values.tolist() == [[2025, 3], [2026, 1]]
    assert filed.url.str[-5:].tolist() == ["a.xml", "b.xml"]


def test_growth_compares_the_same_basis():
    rows = [
        ("X", 2024, 1, False, 100.0, -10.0, "2023-07-20"),
        ("X", 2025, 1, False, 120.0, 5.0, "2024-07-20"),
        ("X", 2025, 1, True, 500.0, 50.0, "2024-07-20"),
    ]
    names = "symbol fiscal_year fiscal_quarter consolidated revenue_cr net_profit_cr announced_at"
    table = year_on_year(pd.DataFrame(rows, columns=names.split()))
    now = table[table.fiscal_year == 2025].iloc[0]
    assert not now.consolidated
    assert now.revenue_yoy == pytest.approx(0.2)
    assert now.profit_yoy == pytest.approx(1.5)  # a loss of 10 to a profit of 5


def test_only_the_filings_worth_comparing_are_read():
    rows = [("X", 2024, 1, False), ("X", 2025, 1, False), ("X", 2025, 1, True)]
    rows += [("Y", y, 1, basis) for y in (2024, 2025) for basis in (False, True)]
    names = ["symbol", "fiscal_year", "fiscal_quarter", "consolidated"]
    filings = pd.DataFrame(rows, columns=names)
    wanted = pd.DataFrame([("X", 2025, 1), ("Y", 2025, 1)], columns=names[:3])
    needed = to_compare(filings, wanted)
    assert needed[needed.symbol == "X"].consolidated.tolist() == [False, False]
    assert needed[needed.symbol == "Y"].consolidated.tolist() == [True, True]


def test_figures_in_the_wrong_unit_are_blanked():
    results = pd.DataFrame(
        {
            "symbol": "X",
            "consolidated": True,
            "revenue_cr": [100.0, 110, 1.2, 120],
            "net_profit_cr": [10.0, 11, 0.12, 12],
        }
    )
    out = without_wrong_units(results)
    assert out.revenue_cr.isna().tolist() == [False, False, True, False]
    assert out.net_profit_cr.isna().tolist() == [False, False, True, False]
