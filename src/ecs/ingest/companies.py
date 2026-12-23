"""Name and industry of every company that was in the index, written to config/companies.csv."""

import io

import pandas as pd

from ecs.config import ROOT, path, settings
from ecs.ingest.http import Fetcher
from ecs.ingest.universe import load_membership

CONSTITUENTS = "https://nsearchives.nseindia.com/content/indices/ind_niftytotalmarket_list.csv"
# Merged, delisted or renamed since, so NSE's current list no longer has them.
GONE = {
    "HDFC": ("Housing Development Finance Corporation Ltd.", "Financial Services"),
    "ICICIPRULI": ("ICICI Prudential Life Insurance Company Ltd.", "Financial Services"),
    "MINDTREE": ("Mindtree Ltd.", "Information Technology"),
    "PEL": ("Piramal Enterprises Ltd.", "Financial Services"),
    "PGHH": ("Procter & Gamble Hygiene and Health Care Ltd.", "Fast Moving Consumer Goods"),
}


def main() -> None:
    http = settings()["http"]
    fetcher = Fetcher(path("raw"), http["user_agent"], http["min_interval_seconds"])
    listed = pd.read_csv(io.BytesIO(fetcher.get(CONSTITUENTS, starts_with=b"Company")))
    listed = listed.rename(columns={"Symbol": "symbol", "Company Name": "name"})
    gone = pd.DataFrame([(s, *v) for s, v in GONE.items()], columns=["symbol", "name", "Industry"])
    known = pd.concat([listed, gone]).drop_duplicates("symbol")
    known = known.rename(columns={"Industry": "industry"})[["symbol", "name", "industry"]]
    members = load_membership(path("index_membership")).symbol.unique()
    companies = known[known.symbol.isin(members)].sort_values("symbol")
    if missing := set(members) - set(companies.symbol):
        raise ValueError(f"no name or industry for {sorted(missing)}")
    companies.to_csv(ROOT / "config" / "companies.csv", index=False)
    print(f"{len(companies)} companies in {companies.industry.nunique()} industries")


if __name__ == "__main__":
    main()
