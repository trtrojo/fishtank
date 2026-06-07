"""lab.json: the portable source-of-truth manifest for one lab.

M0 models only the project block. goldens/slots/management_vms are carried as
raw lists of dicts so they round-trip verbatim — M1+ can populate them without a
manifest migration. Writes are atomic (temp file + os.replace).
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA_VERSION = 1
MANIFEST_NAME = "lab.json"


@dataclass
class Network:
    mode: str
    mcast_address: str
    bind_address: str
    mac_prefix: str

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "mcast_address": self.mcast_address,
            "bind_address": self.bind_address,
            "mac_prefix": self.mac_prefix,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Network:
        return cls(
            mode=d["mode"],
            mcast_address=d["mcast_address"],
            bind_address=d["bind_address"],
            mac_prefix=d["mac_prefix"],
        )


@dataclass
class Project:
    name: str
    slug: str
    network: Network
    created_at: str

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "slug": self.slug,
            "network": self.network.to_dict(),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Project:
        return cls(
            name=d["name"],
            slug=d["slug"],
            network=Network.from_dict(d["network"]),
            created_at=d["created_at"],
        )


@dataclass
class Lab:
    schema_version: int
    project: Project
    goldens: list = field(default_factory=list)
    slots: list = field(default_factory=list)
    management_vms: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "project": self.project.to_dict(),
            "goldens": self.goldens,
            "slots": self.slots,
            "management_vms": self.management_vms,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Lab:
        return cls(
            schema_version=d["schema_version"],
            project=Project.from_dict(d["project"]),
            goldens=d.get("goldens", []),
            slots=d.get("slots", []),
            management_vms=d.get("management_vms", []),
        )


def write_lab(lab_root: Path, lab: Lab) -> None:
    lab_root = Path(lab_root)
    lab_root.mkdir(parents=True, exist_ok=True)
    target = lab_root / MANIFEST_NAME
    fd, tmp_name = tempfile.mkstemp(dir=lab_root, prefix=f"{MANIFEST_NAME}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(lab.to_dict(), indent=2) + "\n")
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def read_lab(lab_root: Path) -> Lab:
    data = json.loads((Path(lab_root) / MANIFEST_NAME).read_text(encoding="utf-8"))
    return Lab.from_dict(data)
