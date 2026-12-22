import json

from ecs.ingest.corporate_actions import parse_actions


def test_parse_actions():
    subjects = [
        "Demerger",
        "Bonus 1:2",
        "Face Value Split (Sub-Division) - From Rs 10/- Per Share To Rs 2/- Per Share",
        "Dividend - Rs 5 Per Share",
        "Scheme Of Arrangement - Bonus Ncrps 4:1",
        "Annual General Meeting",
    ]
    body = json.dumps([{"exDate": "14-Oct-2025", "subject": s} for s in subjects]).encode()
    actions = parse_actions(body, "TMPV")
    assert actions.kind.tolist() == ["demerger", "bonus", "split", "dividend", "bonus", "other"]
    assert str(actions.ex_date[0].date()) == "2025-10-14"
