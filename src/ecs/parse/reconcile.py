"""Correct a speaker's role in one call from their roles in all the others.

An analyst who interrupts, or an executive who is missing from the participant list, can be
misread in one call. Two rules, using full names only:

- Someone who asks questions at three or more other companies is an analyst here too, unless the
  call lists them as a participant for the company or they speak for it in several calls (Raj
  Gandhi is both an analyst's name and Varun Beverages' finance chief).
- Someone who speaks for this company in most calls speaks for it in the rest.
"""

import pandas as pd

OTHER_COMPANIES = 3
OTHER_COMPANIES_TITLED = 10  # when the label gives a job title, such as "Executive Director"


def corrections(speakers: pd.DataFrame) -> pd.DataFrame:
    """Rows whose role should change, with the new role in `role`.

    `speakers` has one row per call and name: call_id, symbol, name, role, listed, titled.
    """
    known = speakers[
        speakers.name.str.contains(" ") & speakers.role.isin(["management", "analyst"])
    ]
    known = known.copy()
    asks = known[known.role == "analyst"].groupby("name").symbol.agg(set)
    others = pd.Series(
        [len(asks.get(n, set()) - {s}) for n, s in zip(known.name, known.symbol, strict=True)],
        index=known.index,
    )
    speaks = (known.role == "management").groupby([known.symbol, known.name]).transform("sum")
    calls = known.groupby(["symbol", "name"]).role.transform("size")
    visiting = others >= OTHER_COMPANIES

    well_known = others >= known.titled.map({True: OTHER_COMPANIES_TITLED, False: OTHER_COMPANIES})

    to_analyst = (known.role == "management") & well_known & ~known.listed & (speaks < 3)
    to_management = (
        (known.role == "analyst") & ~visiting & (speaks >= 2) & (speaks > calls - speaks)
    )
    known.loc[to_analyst, "role"] = "analyst"
    known.loc[to_management, "role"] = "management"
    return known[to_analyst | to_management]
