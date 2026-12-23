import pandas as pd

from ecs.config import code_commit, commit_of, save_result


def test_a_results_file_names_the_commit_that_made_it(tmp_path):
    table = pd.DataFrame({"a": [1, 2]})
    save_result(table, tmp_path / "new" / "x.parquet")
    assert commit_of(tmp_path / "new" / "x.parquet") == code_commit() != "unknown"
    assert pd.read_parquet(tmp_path / "new" / "x.parquet").equals(table)
    table.to_parquet(tmp_path / "plain.parquet")
    assert commit_of(tmp_path / "plain.parquet") == "unknown"
