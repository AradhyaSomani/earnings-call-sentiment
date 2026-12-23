"""Load config/settings.yaml. Paths in it are relative to the repo root."""

import os
import subprocess
from functools import lru_cache
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import yaml

ROOT = Path(os.environ.get("ECS_ROOT", Path(__file__).resolve().parents[2]))


@lru_cache
def settings() -> dict:
    return yaml.safe_load((ROOT / "config" / "settings.yaml").read_text())


def path(name: str) -> Path:
    return ROOT / settings()["paths"][name]


@lru_cache
def code_commit() -> str:
    """The commit of the running code, marked "-dirty" when files differ from it."""
    out = subprocess.run(
        ["git", "describe", "--always", "--dirty", "--abbrev=10", "--exclude=*"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    return out.stdout.strip() or "unknown"


def save_result(table: pd.DataFrame, file: Path) -> None:
    """Write a results file together with the commit that produced it."""
    table = table.copy()
    table.attrs = {"code_commit": code_commit()}
    file.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(file, index=False)


def commit_of(file: Path) -> str:
    """The commit that `save_result` recorded in a file."""
    saved = pq.read_schema(file).pandas_metadata or {}
    return saved.get("attributes", {}).get("code_commit", "unknown")
