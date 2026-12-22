"""Point-in-time index membership.

config/index_membership.csv has one row per membership spell: symbol, index_name,
start_date (first day in the index), end_date (first day out; blank = still a member).

It is built by walking backwards from a constituent snapshot through the changes announced in
NSE Indices press releases: `python -m ecs.ingest.universe`.
"""

from datetime import date
from pathlib import Path

import pandas as pd

from ecs.config import ROOT, path, settings


def quarter_start(fiscal_year: int, quarter: int) -> date:
    """First day of an Indian fiscal quarter. FY25 Q1 starts on 1 April 2024."""
    if quarter not in (1, 2, 3, 4):
        raise ValueError(f"quarter must be 1 to 4, got {quarter}")
    return date(fiscal_year, 1, 1) if quarter == 4 else date(fiscal_year - 1, 1 + 3 * quarter, 1)


def load_membership(csv: Path) -> pd.DataFrame:
    spells = pd.read_csv(csv, parse_dates=["start_date", "end_date"])
    if spells.duplicated(["symbol", "index_name", "start_date"]).any():
        raise ValueError("duplicate membership spells")
    if (spells.end_date <= spells.start_date).any():
        raise ValueError("a membership spell ends on or before its start")
    return spells


def members_on(spells: pd.DataFrame, index_name: str, day) -> set[str]:
    day = pd.Timestamp(day)
    live = (
        (spells.index_name == index_name)
        & (spells.start_date <= day)
        & (spells.end_date.isna() | (spells.end_date > day))
    )
    return set(spells.loc[live, "symbol"])


def in_sample(spells: pd.DataFrame, index_name: str, fiscal_year: int, quarter: int) -> set[str]:
    """The universe rule: in the index on the first day of the reported quarter."""
    return members_on(spells, index_name, quarter_start(fiscal_year, quarter))


def build_membership(
    snapshot: set[str], changes: pd.DataFrame, index_name: str, history_start: str
) -> pd.DataFrame:
    """Rebuild spells from today's members and the dated changes.

    Raises if a change contradicts the members on that date, which is what a missing press
    release would cause. Members on `history_start` get that date as their start.
    """
    members, ends, spells = set(snapshot), {}, []
    for day, group in sorted(changes.groupby("effective_date"), reverse=True):
        added = set(group.symbol[group.action == "in"])
        removed = set(group.symbol[group.action == "out"])
        if len(added) + len(removed) != len(group):
            raise ValueError(f"{day}: duplicate symbol or unknown action")
        if added - members or removed & members:
            raise ValueError(f"{day}: changes do not fit: {added - members or removed & members}")
        spells += [(s, index_name, day, ends.pop(s, None)) for s in added]
        ends.update(dict.fromkeys(removed, day))
        members = (members - added) | removed
    spells += [(s, index_name, history_start, ends.get(s)) for s in members]
    frame = pd.DataFrame(spells, columns=["symbol", "index_name", "start_date", "end_date"])
    return frame.sort_values(["symbol", "start_date"], ignore_index=True)


def main() -> None:
    cfg = settings()["universe"]
    snapshot = set(pd.read_csv(ROOT / cfg["snapshot"]).symbol)
    changes = pd.read_csv(ROOT / cfg["changes"])
    spells = build_membership(snapshot, changes, cfg["index_name"], str(cfg["history_start"]))
    spells.to_csv(path("index_membership"), index=False)
    print(f"{len(spells)} spells, {spells.symbol.nunique()} symbols")


if __name__ == "__main__":
    main()
