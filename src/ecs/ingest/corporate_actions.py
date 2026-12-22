"""Corporate actions from NSE, used to find demergers that Yahoo's prices don't adjust for."""

import json
from datetime import UTC, datetime
from urllib.parse import quote

import pandas as pd

from ecs.config import path, settings
from ecs.ingest.http import Fetcher
from ecs.ingest.universe import load_membership

SITE = "https://www.nseindia.in"
HOME = f"{SITE}/companies-listing/corporate-filings-actions"
URL = SITE + (
    "/api/corporates-corporateActions?index=equities&symbol={}&from_date={:%d-%m-%Y}"
    "&to_date={:%d-%m-%Y}"
)
_KINDS = {
    "demerger": r"demerger|spin.?off",
    "bonus": r"\bbonus\b",
    "split": r"split|sub-?division",
    "rights": r"\brights\b",
    "dividend": r"dividend",
}


def parse_actions(body: bytes, symbol: str) -> pd.DataFrame:
    """One row per action, under the symbol asked for: NSE answers with the latest one."""
    rows = [(symbol, a["exDate"], a["subject"].strip()) for a in json.loads(body)]
    frame = pd.DataFrame(rows, columns=["symbol", "ex_date", "subject"])
    frame["ex_date"] = pd.to_datetime(frame.ex_date, format="%d-%b-%Y", errors="coerce")
    frame["kind"] = "other"
    for kind, pattern in reversed(_KINDS.items()):
        frame.loc[frame.subject.str.contains(pattern, case=False, regex=True), "kind"] = kind
    return frame.dropna(subset=["ex_date"])


def main() -> None:
    cfg = settings()
    http = cfg["http"]
    fetcher = Fetcher(
        path("raw"), http["user_agent"], http["min_interval_seconds"], http["timeout_seconds"]
    )
    fetcher.visit(HOME)
    start = datetime.fromisoformat(str(cfg["dates"]["prices_start"]))
    end = datetime.now(UTC)
    symbols = sorted(load_membership(path("index_membership")).symbol.unique())
    frames, failed = [], []
    for symbol in symbols:
        body = fetcher.get(URL.format(quote(symbol), start, end), starts_with=b"[")
        if body is None:
            failed.append(symbol)
        else:
            frames.append(parse_actions(body, symbol))
    actions = pd.concat(frames, ignore_index=True)
    actions.to_parquet(path("interim") / "corporate_actions.parquet", index=False)
    print(actions.kind.value_counts().to_string())
    print(f"{len(frames)} of {len(symbols)} companies; none for {', '.join(failed) or '-'}")


if __name__ == "__main__":
    main()
