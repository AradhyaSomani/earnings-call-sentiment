from datetime import date

import pandas as pd
import pytest

from ecs.config import ROOT
from ecs.ingest.universe import (
    build_membership,
    in_sample,
    load_membership,
    members_on,
    quarter_start,
)

ROOT_CSV = ROOT / "config" / "index_membership.csv"


def test_quarter_start():
    assert [quarter_start(2025, q) for q in (1, 2, 3, 4)] == [
        date(2024, 4, 1),
        date(2024, 7, 1),
        date(2024, 10, 1),
        date(2025, 1, 1),
    ]


def test_membership_is_point_in_time(tmp_path):
    csv = tmp_path / "m.csv"
    csv.write_text(
        "symbol,index_name,start_date,end_date,source\n"
        "OLDCO,NIFTY100,2020-01-01,2024-09-30,x\nNEWCO,NIFTY100,2024-09-30,,x\n"
    )
    spells = load_membership(csv)
    assert in_sample(spells, "NIFTY100", 2025, 2) == {"OLDCO"}
    assert in_sample(spells, "NIFTY100", 2025, 3) == {"NEWCO"}
    assert members_on(spells, "NIFTY100", "2024-09-30") == {"NEWCO"}


def test_membership_is_rebuilt_backwards_and_checked():
    rows = [("2024-09-30", "in", "NEW"), ("2024-09-30", "out", "OLD")]
    changes = pd.DataFrame(rows, columns=["effective_date", "action", "symbol"])
    spells = build_membership({"NEW", "KEEP"}, changes, "X", "2022-04-01")
    assert spells.fillna("").values.tolist() == [
        ["KEEP", "X", "2022-04-01", ""],
        ["NEW", "X", "2024-09-30", ""],
        ["OLD", "X", "2022-04-01", "2024-09-30"],
    ]
    with pytest.raises(ValueError, match="do not fit"):
        build_membership({"KEEP"}, changes, "X", "2022-04-01")


def test_committed_universe_has_100_members_every_quarter():
    spells = load_membership(ROOT_CSV)
    for year in (2023, 2024, 2025, 2026):
        for quarter in (1, 2, 3, 4):
            assert len(in_sample(spells, "NIFTY100", year, quarter)) == 100
