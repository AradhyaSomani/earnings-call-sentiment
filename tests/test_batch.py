import pandas as pd

from ecs.parse.batch import off_results, repeats


def test_only_a_companys_own_later_copy_is_a_repeat():
    calls = pd.DataFrame(
        {
            "symbol": ["X", "X", "Y", "X", "X"],
            "filed_at": pd.to_datetime(
                ["2025-01-20", "2024-10-20", "2024-10-20", "2025-04-20", "2025-07-20"]
            ),
            "turns": [[{"text": "Hello."}], [{"text": "Hello."}], [{"text": "Hello."}], None, []],
        }
    )
    assert repeats(calls).tolist() == [True, False, False, False, False]


def test_calls_far_from_the_results_are_not_results_calls():
    keys = {"symbol": "X", "fiscal_year": 2024, "fiscal_quarter": [1, 2, 3, 4]}
    calls = pd.DataFrame(keys)
    calls["call_date"] = pd.to_datetime(["2023-07-20", "2023-12-21", None, "2024-04-01"])
    released = pd.DataFrame(keys)
    released["released_at"] = pd.to_datetime(
        ["2023-07-20 16:00", "2023-10-28 18:00", "2024-01-20 16:00", "2024-05-01 16:00"]
    )
    assert off_results(calls, released).tolist() == [False, True, False, True]
