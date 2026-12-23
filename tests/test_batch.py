import pandas as pd

from ecs.parse.batch import repeats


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
