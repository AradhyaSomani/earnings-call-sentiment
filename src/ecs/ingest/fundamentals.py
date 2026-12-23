"""Quarterly revenue and net profit with the time each result reached the exchange.

NSE lists results in two places: the older results list up to the December 2024 quarter, and
"integrated filings" after it. Both link to an XBRL file with the figures.
"""

import json
import re
from datetime import date
from urllib.parse import quote

import pandas as pd

from ecs.config import path, settings
from ecs.ingest.http import Fetcher
from ecs.ingest.transcripts import HOME, SITE, company_quarters

RESULTS = SITE + "/api/corporates-financial-results?index=equities&symbol={}&period=Quarterly"
INTEGRATED = SITE + (
    "/api/integrated-filing-results?&symbol={}&period_ended=all"
    "&type=Integrated%20Filing-%20Financials&page=1&size=100"
)
KEYS = ["symbol", "fiscal_year", "fiscal_quarter"]
CRORE = 1e7
WRONG_UNIT = 20  # times the company's usual revenue: no real quarter here comes near it
# First tag present wins. Banks report "Income", which includes other income, and no revenue line.
REVENUE = ("RevenueFromOperations", "Income", "TotalIncome")
PROFIT = (
    "ProfitOrLossAttributableToOwnersOfParent",
    "ProfitLossAfterTaxesMinorityInterestAndShareOfProfitLossOfAssociates",
    "ProfitLossForPeriod",
    "ProfitLossForThePeriod",
)


def quarter_ended(day: date) -> tuple[int, int]:
    """Fiscal year and quarter that end on this date."""
    quarter = {6: 1, 9: 2, 12: 3, 3: 4}[day.month]
    return day.year + (quarter < 4), quarter


def parse_listing(rows: list[dict]) -> pd.DataFrame:
    """One row per filed result from either list, with common column names."""
    out = pd.DataFrame(
        [
            {
                "symbol": r["symbol"],
                "ended": r.get("toDate") or r.get("qe_Date"),
                "consolidated": r.get("consolidated") == "Consolidated",
                "announced_at": r.get("broadCastDate") or r.get("broadcast_Date"),
                "revised": r.get("type_Sub") == "Revision",
                "url": (r.get("xbrl") or "").replace("nseindia.in", "nseindia.com"),
            }
            for r in rows
        ],
        columns=["symbol", "ended", "consolidated", "announced_at", "revised", "url"],
    )
    out["ended"] = pd.to_datetime(out.ended, format="%d-%b-%Y")
    out["announced_at"] = pd.to_datetime(out.announced_at, format="%d-%b-%Y %H:%M:%S")
    out = out[out.ended.dt.month.isin([3, 6, 9, 12]) & out.url.str.endswith(".xml")]
    out = out.dropna(subset="announced_at")
    ended = [quarter_ended(d) for d in out.ended]
    return out.assign(
        fiscal_year=[y for y, _ in ended], fiscal_quarter=[q for _, q in ended]
    ).reset_index(drop=True)


def first_filings(listing: pd.DataFrame) -> pd.DataFrame:
    """What the market saw first: the earliest filing per quarter and basis, not later revisions."""
    ordered = listing.sort_values(["revised", "announced_at"])
    return ordered.drop_duplicates([*KEYS, "consolidated"]).reset_index(drop=True)


def to_compare(filings: pd.DataFrame, wanted: pd.DataFrame) -> pd.DataFrame:
    """The filings needed for growth: consolidated ones when a quarter has them for both years,
    otherwise standalone, otherwise whatever this year has."""
    last_year = filings[[*KEYS, "consolidated"]].assign(fiscal_year=filings.fiscal_year + 1)
    now = filings.merge(wanted, on=KEYS)[[*KEYS, "consolidated"]]
    now = now.merge(last_year, how="left", indicator="paired")
    now["paired"] = now.paired == "both"
    basis = now.sort_values(["paired", "consolidated"], ascending=False).drop_duplicates(KEYS)
    chosen = basis[[*KEYS, "consolidated"]]
    before = chosen.assign(fiscal_year=chosen.fiscal_year - 1)
    needed = pd.concat([chosen, before]).drop_duplicates()
    return filings.merge(needed, on=[*KEYS, "consolidated"])


def read_xbrl(body: bytes) -> dict[str, float | None]:
    """Revenue and net profit of the quarter itself, in crore rupees, and crores of shares."""
    text = body.decode("utf-8", "ignore")
    facts = {
        name: float(value)
        for name, value in re.findall(
            r'<[\w-]+:(\w+)\b[^>]*contextRef="OneD"[^>]*>\s*(-?\d+(?:\.\d+)?)\s*</', text
        )
    }

    def pick(names: tuple[str, ...]) -> float | None:
        # An unused line is filed as zero.
        return next((facts[n] / CRORE for n in names if facts.get(n)), None)

    paid_up = facts.get("PaidUpValueOfEquityShareCapital")
    face = facts.get("FaceValueOfEquityShareCapital")
    return {
        "revenue_cr": pick(REVENUE),
        "net_profit_cr": pick(PROFIT),
        "shares_cr": paid_up / face / CRORE if paid_up and face else None,
    }


def without_wrong_units(results: pd.DataFrame) -> pd.DataFrame:
    """Blank the figures of a few filings that state crores or lakhs where rupees belong."""
    usual = results.groupby(["symbol", "consolidated"]).revenue_cr.transform("median")
    wrong = ~(results.revenue_cr / usual).fillna(1).between(1 / WRONG_UNIT, WRONG_UNIT)
    out = results.copy()
    out.loc[wrong, ["revenue_cr", "net_profit_cr"]] = None
    return out


def growth(now: pd.Series, before: pd.Series) -> pd.Series:
    """Year-on-year change over the size of last year's figure, so a loss turned into a profit
    counts as growth."""
    return (now - before) / before.abs()


def year_on_year(results: pd.DataFrame) -> pd.DataFrame:
    """One row per company-quarter, comparing like with like: consolidated figures when both years
    have them, otherwise standalone."""
    before = results[[*KEYS, "consolidated", "revenue_cr", "net_profit_cr"]].copy()
    before["fiscal_year"] += 1
    both = results.merge(before, on=[*KEYS, "consolidated"], how="left", suffixes=("", "_before"))
    both["revenue_yoy"] = growth(both.revenue_cr, both.revenue_cr_before)
    both["profit_yoy"] = growth(both.net_profit_cr, both.net_profit_cr_before)
    both["complete"] = both.revenue_yoy.notna() & both.profit_yoy.notna()
    both = both.sort_values(["complete", "consolidated"], ascending=False).drop_duplicates(KEYS)
    columns = [*KEYS, "consolidated", "revenue_cr", "net_profit_cr", "revenue_yoy", "profit_yoy"]
    columns += ["shares_cr"] if "shares_cr" in both else []
    return both[[*columns, "announced_at"]].sort_values(KEYS, ignore_index=True)


def find(fetcher: Fetcher, symbols: list[str]) -> pd.DataFrame:
    fetcher.visit(HOME)
    fetcher.session.headers["Referer"] = HOME
    rows = []
    for symbol in symbols:
        old = fetcher.get(RESULTS.format(quote(symbol)), starts_with=b"[")
        new = fetcher.get(INTEGRATED.format(quote(symbol)), starts_with=b"{")
        rows += json.loads(old or b"[]") + json.loads(new or b'{"data": []}')["data"]
    return parse_listing(rows)


def main() -> None:
    http = settings()["http"]
    fetcher = Fetcher(
        path("raw"), http["user_agent"], http["min_interval_seconds"], http["timeout_seconds"]
    )
    wanted = company_quarters()
    needed = pd.concat([wanted, wanted.assign(fiscal_year=wanted.fiscal_year - 1)])
    listing = find(fetcher, sorted(wanted.symbol.unique()))
    listing = listing.merge(needed.drop_duplicates(), on=KEYS)
    listing.to_parquet(path("interim") / "results_filings.parquet", index=False)
    filings = first_filings(listing)
    filings["announced_at"] = filings.groupby(KEYS).announced_at.transform("min")
    filings = to_compare(filings, wanted)
    print(f"{len(filings)} results to read")
    figures = [read_xbrl(fetcher.get(u, starts_with=b"<") or b"") for u in filings.url]
    results = pd.concat([filings, pd.DataFrame(figures)], axis=1)
    table = year_on_year(without_wrong_units(results)).merge(wanted, on=KEYS)
    # The announcement that carried the results came before the figures file.
    released = pd.read_parquet(path("interim") / "results_released.parquet")
    table = table.merge(released, on=KEYS, how="left")
    table["announced_at"] = table[["announced_at", "released_at"]].min(axis=1)
    table = table.drop(columns="released_at")
    table.to_parquet(path("processed") / "fundamentals.parquet", index=False)
    print(f"{len(table)} of {len(wanted)} company-quarters have a result")
    print(f"{table.revenue_yoy.notna().sum()} with revenue growth, ", end="")
    print(f"{table.profit_yoy.notna().sum()} with profit growth")


if __name__ == "__main__":
    main()
