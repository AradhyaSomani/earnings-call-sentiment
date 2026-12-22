"""Load config/settings.yaml. Paths in it are relative to the repo root."""

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("ECS_ROOT", Path(__file__).resolve().parents[2]))


@lru_cache
def settings() -> dict:
    return yaml.safe_load((ROOT / "config" / "settings.yaml").read_text())


def path(name: str) -> Path:
    return ROOT / settings()["paths"][name]
