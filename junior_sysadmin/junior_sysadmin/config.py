"""Runtime configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    data_dir: Path
    db_path: Path
    workspace_root: Path
    host: str
    port: int


def load_config() -> Config:
    data_dir = Path(os.environ.get("JUNIOR_SYSADMIN_DATA_DIR", "data")).resolve()
    workspace_root = Path(os.environ.get("JUNIOR_SYSADMIN_WORKSPACE", "workspace")).resolve()
    db_path = Path(os.environ.get("JUNIOR_SYSADMIN_DB", data_dir / "junior_sysadmin.db")).resolve()
    host = os.environ.get("JUNIOR_SYSADMIN_HOST", "127.0.0.1")
    port = int(os.environ.get("JUNIOR_SYSADMIN_PORT", "8765"))
    return Config(
        data_dir=data_dir,
        db_path=db_path,
        workspace_root=workspace_root,
        host=host,
        port=port,
    )
