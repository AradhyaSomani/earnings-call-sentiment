"""Copy what the demo needs into a small folder, without any transcript text:

    python -m ecs.app.sample demo
    ECS_APP_DATA=demo streamlit run src/ecs/app/main.py

The transcripts belong to the companies, so a public copy of the demo links to them instead.
"""

import shutil
import sys
from pathlib import Path

import pandas as pd

from ecs.app.data import SAMPLES
from ecs.config import path

TABLES = ["call_features", "signals", *(f"events_{s}" for s in SAMPLES)]
TABLES += [f"abnormal_returns_{s}" for s in SAMPLES]
RESULTS = ["main", "fifths", "backtests", "backtest_daily"]


def main(target: Path) -> None:
    source = path("processed")
    (target / "results").mkdir(parents=True, exist_ok=True)
    for name in TABLES:
        shutil.copy(source / f"{name}.parquet", target)
    for name in RESULTS:
        for sample in SAMPLES:
            shutil.copy(source / "results" / f"{name}_{sample}.parquet", target / "results")
    calls = pd.read_parquet(source / "calls.parquet", columns=["call_id", "url"])
    calls.to_parquet(target / "calls.parquet", index=False)
    size = sum(f.stat().st_size for f in target.rglob("*.parquet"))
    print(f"{size / 1e6:.1f} MB in {target}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
