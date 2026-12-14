"""Repository paths and the on-disk data directory."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = ROOT / "contracts"
FIXTURES = ROOT / "engine" / "fixtures"
WEB = ROOT / "web"


def data_dir() -> Path:
    path = Path(os.environ.get("JOBBOT_DATA_DIR", ROOT / "data"))
    path.mkdir(parents=True, exist_ok=True)
    (path / "outbox").mkdir(exist_ok=True)
    return path
