"""The public copy of the demo. It reads demo/data, which holds no transcript text."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
os.environ.setdefault("ECS_ROOT", str(HERE.parent))
os.environ.setdefault("ECS_APP_DATA", str(HERE / "data"))

from ecs.app.main import main  # noqa: E402

main()
