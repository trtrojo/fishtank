"""YAML config loading + pydantic schema."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator


VM_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")
RAM_RE = re.compile(r"^\d+[MG]$")
BIND_RE = re.compile(r"^([\d.]+|\[[0-9a-fA-F:]+\]):(\d+)$")


class Paths(BaseModel):
    goldens: Path
    overlays: Path
    seeds: Path
    isos: Path
    run: Path


class ApiConfig(BaseModel):
    bind: str

    @field_validator("bind")
    @classmethod
    def _bind(cls, v: str) -> str:
        if not BIND_RE.match(v):
            raise ValueError(f"bind must be host:port, got {v!r}")
        return v


class Defaults(BaseModel):
    qemu_binary: str = "qemu-system-x86_64"
    grace_period: int = 30
    ready_timeout: int = 15


class Hardware(BaseModel):
    ram: str
    cpus: int = Field(ge=1, le=64)

    @field_validator("ram")
    @classmethod
    def _ram(cls, v: str) -> str:
        if not RAM_RE.match(v):
            raise ValueError(f"ram must be like '4G' or '512M', got {v!r}")
        return v


class VncConfig(BaseModel):
    bind: str

    @field_validator("bind")
    @classmethod
    def _bind(cls, v: str) -> str:
        if not BIND_RE.match(v):
            raise ValueError(f"vnc.bind must be host:port, got {v!r}")
        return v

    @property
    def host(self) -> str:
        return BIND_RE.match(self.bind).group(1).strip("[]")

    @property
    def port(self) -> int:
        return int(BIND_RE.match(self.bind).group(2))

    @property
    def display(self) -> int:
        return self.port - 5900


class GoldenRef(BaseModel):
    name: str
    version: int = Field(ge=1)


class SeedConfig(BaseModel):
    path: Path
    type: Literal["floppy", "cdrom"]


class NetworkConfig(BaseModel):
    mode: Literal["none", "user", "tap"]
    bridge: Optional[str] = None
    mac: Optional[str] = None
    restrict: bool = True
    hostfwd: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> "NetworkConfig":
        if self.mode == "tap":
            if not self.bridge:
                raise ValueError("network.bridge is required when mode=tap")
            if not self.mac:
                raise ValueError("network.mac is required when mode=tap")
        if self.mac and not MAC_RE.match(self.mac):
            raise ValueError(f"network.mac must be aa:bb:cc:dd:ee:ff form, got {self.mac!r}")
        if self.mode != "tap" and self.bridge:
            raise ValueError("network.bridge only meaningful when mode=tap")
        if self.mode != "user" and self.hostfwd:
            raise ValueError("network.hostfwd only meaningful when mode=user")
        return self


class VMConfig(BaseModel):
    name: str
    vnc: VncConfig
    hardware: Hardware
    golden: GoldenRef
    seed: Optional[SeedConfig] = None
    cdrom: Optional[Path] = None
    network: NetworkConfig
    extra_args: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if not VM_NAME_RE.match(v):
            raise ValueError(
                f"vm name must match {VM_NAME_RE.pattern}, got {v!r}"
            )
        return v


class AppConfig(BaseModel):
    paths: Paths
    api: ApiConfig
    defaults: Defaults = Field(default_factory=Defaults)
    events_log: Path = Path("./events.log")
    vms: list[VMConfig]

    @model_validator(mode="after")
    def _unique(self) -> "AppConfig":
        names = [v.name for v in self.vms]
        if len(set(names)) != len(names):
            dups = {n for n in names if names.count(n) > 1}
            raise ValueError(f"duplicate vm names: {sorted(dups)}")

        binds = [v.vnc.bind for v in self.vms]
        if len(set(binds)) != len(binds):
            dups = {b for b in binds if binds.count(b) > 1}
            raise ValueError(f"duplicate vnc binds: {sorted(dups)}")

        macs = [v.network.mac for v in self.vms if v.network.mac]
        if len(set(macs)) != len(macs):
            dups = {m for m in macs if macs.count(m) > 1}
            raise ValueError(f"duplicate macs: {sorted(dups)}")
        return self


def load_config(path: Path) -> AppConfig:
    with open(path) as f:
        raw = yaml.safe_load(f)
    return AppConfig.model_validate(raw)


def golden_path(cfg: AppConfig, ref: GoldenRef) -> Path:
    return cfg.paths.goldens / ref.name / f"v{ref.version}.qcow2"


def overlay_path(cfg: AppConfig, vm: VMConfig) -> Path:
    return cfg.paths.overlays / f"{vm.name}.qcow2"


def qmp_socket_path(cfg: AppConfig, vm: VMConfig) -> Path:
    return cfg.paths.run / f"{vm.name}.qmp"


def pidfile_path(cfg: AppConfig, vm: VMConfig) -> Path:
    return cfg.paths.run / f"{vm.name}.pid"


def list_goldens(cfg: AppConfig) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    root = cfg.paths.goldens
    if not root.exists():
        return out
    for name_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        versions = []
        for f in name_dir.iterdir():
            m = re.match(r"^v(\d+)\.qcow2$", f.name)
            if m:
                versions.append(int(m.group(1)))
        if versions:
            out[name_dir.name] = sorted(versions)
    return out


def list_isos(cfg: AppConfig) -> list[str]:
    root = cfg.paths.isos
    if not root.exists():
        return []
    return sorted(
        f.name for f in root.iterdir()
        if f.is_file() and f.suffix.lower() in (".iso", ".img")
    )


def check_misconfigured(cfg: AppConfig, vm: VMConfig) -> list[str]:
    reasons: list[str] = []
    g = golden_path(cfg, vm.golden)
    if not g.exists():
        reasons.append(f"golden missing: {g}")
    if vm.seed and not vm.seed.path.exists():
        reasons.append(f"seed missing: {vm.seed.path}")
    if vm.cdrom and not vm.cdrom.exists():
        reasons.append(f"cdrom missing: {vm.cdrom}")
    if vm.cdrom:
        try:
            vm.cdrom.resolve().relative_to(cfg.paths.isos.resolve())
        except (ValueError, OSError):
            reasons.append(f"cdrom must live under {cfg.paths.isos}: {vm.cdrom}")
    return reasons
