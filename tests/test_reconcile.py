import pandas as pd

from ecs.parse.reconcile import corrections


def speakers(rows, titled=False):
    return pd.DataFrame(rows, columns=["call_id", "symbol", "name", "role", "listed"]).assign(
        titled=titled
    )


def test_a_known_analyst_misread_once_is_corrected():
    asked = [(i, s, "a roy", "analyst", False) for i, s in enumerate("BCD")]
    changed = corrections(speakers([*asked, (9, "A", "a roy", "management", False)]))
    assert changed[["call_id", "role"]].values.tolist() == [[9, "analyst"]]


def test_an_executive_who_shares_an_analysts_name_is_kept():
    asked = [(i, s, "raj gandhi", "analyst", False) for i, s in enumerate("BCD")]
    listed = [(9, "A", "raj gandhi", "management", True)]
    regular = [(n, "E", "raj gandhi", "management", False) for n in (10, 11, 12)]
    assert corrections(speakers(asked + listed + regular)).empty


def test_a_regular_executive_misread_once_is_corrected():
    rows = [(n, "A", "ashok tyagi", "management", False) for n in (1, 2)]
    changed = corrections(speakers([*rows, (3, "A", "ashok tyagi", "analyst", False)]))
    assert changed[["call_id", "role"]].values.tolist() == [[3, "management"]]


def test_a_job_title_needs_more_evidence_to_overrule():
    asked = [(i, s, "sanjay sharma", "analyst", False) for i, s in enumerate("BCD")]
    rows = [*asked, (9, "A", "sanjay sharma", "management", False)]
    assert corrections(speakers(rows, titled=True)).empty
