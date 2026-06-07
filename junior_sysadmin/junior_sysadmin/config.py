"""Runtime configuration. All values here are host-specific and never persisted
into a lab (PLAN.md: Lab Portability)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    workspace_root: Path
    db_path: Path
    host: str
    port: int


def load_config() -> Config:
    workspace_root = Path(os.environ.get("JR_WORKSPACE", "workspace")).resolve()
    db_path = Path(os.environ.get("JR_DB", "data/index.db")).resolve()
    host = os.environ.get("JR_HOST", "127.0.0.1")
    port = int(os.environ.get("JR_PORT", "8765"))
    return Config(workspace_root=workspace_root, db_path=db_path,
                  host=host, port=port)
