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
DISK_RE = re.compile(r"^\d+[MG]$")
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
    """Reference to a golden image from a VM stanza.

    Short form `golden: winxp` → name only, version resolved to latest at
    start/reload time. Object form `golden: { name: winxp, version: 1 }`
    pins to a specific mint.
    """
    name: str
    version: Optional[int] = Field(default=None, ge=1)

    @model_validator(mode="before")
    @classmethod
    def _coerce_str(cls, v):
        if isinstance(v, str):
            return {"name": v}
        return v


class SeedConfig(BaseModel):
    path: Path
    type: Literal["floppy", "cdrom"]


class InstallSpec(BaseModel):
    """How to mint a base golden from install media."""
    iso: str
    answer: SeedConfig
    hardware: Hardware
    disk_size: str
    ready: Literal["shutdown"] = "shutdown"
    timeout: int = 5400

    @field_validator("disk_size")
    @classmethod
    def _disk_size(cls, v: str) -> str:
        if not DISK_RE.match(v):
            raise ValueError(f"disk_size must be like '20G' or '512M', got {v!r}")
        return v


class GoldenSpec(BaseModel):
    name: str
    install: InstallSpec

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if not VM_NAME_RE.match(v):
            raise ValueError(f"golden name must match {VM_NAME_RE.pattern}, got {v!r}")
        return v


class BuilderVncConfig(BaseModel):
    bind: str
    password: str

    @field_validator("bind")
    @classmethod
    def _bind(cls, v: str) -> str:
        if not BIND_RE.match(v):
            raise ValueError(f"builder.vnc.bind must be host:port, got {v!r}")
        return v

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str) -> str:
        if not v:
            raise ValueError("builder.vnc.password must be non-empty")
        if len(v) > 8:
            # QEMU's `set_password` truncates anything >8 chars silently.
            raise ValueError(
                f"builder.vnc.password is {len(v)} chars; QEMU silently truncates "
                f"VNC passwords to 8 chars — use a shorter random string"
            )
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


class BuilderConfig(BaseModel):
    workdir: Path
    vnc: BuilderVncConfig


class NetworkConfig(BaseModel):
    mode: Literal["none", "user", "tap", "mcast"]
    bridge: Optional[str] = None
    mac: Optional[str] = None
    restrict: bool = True
    hostfwd: list[str] = Field(default_factory=list)
    # mcast-only: UDP multicast group as host:port (e.g. 230.0.0.1:1234)
    # and the local interface to bind sends/receives to. localaddr=127.0.0.1
    # keeps the segment on loopback; omitting it would leak frames onto the
    # host LAN via the default-route interface.
    mcast: Optional[str] = None
    localaddr: str = "127.0.0.1"

    @model_validator(mode="after")
    def _check(self) -> "NetworkConfig":
        if self.mode == "tap":
            if not self.bridge:
                raise ValueError("network.bridge is required when mode=tap")
            if not self.mac:
                raise ValueError("network.mac is required when mode=tap")
        if self.mode == "mcast":
            if not self.mcast:
                raise ValueError("network.mcast is required when mode=mcast")
            if not BIND_RE.match(self.mcast):
                raise ValueError(
                    f"network.mcast must be host:port, got {self.mcast!r}"
                )
            if not self.mac:
                raise ValueError("network.mac is required when mode=mcast")
        if self.mac and not MAC_RE.match(self.mac):
            raise ValueError(f"network.mac must be aa:bb:cc:dd:ee:ff form, got {self.mac!r}")
        if self.mode != "tap" and self.bridge:
            raise ValueError("network.bridge only meaningful when mode=tap")
        if self.mode != "user" and self.hostfwd:
            raise ValueError("network.hostfwd only meaningful when mode=user")
        if self.mode != "mcast" and self.mcast:
            raise ValueError("network.mcast only meaningful when mode=mcast")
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
    builder: Optional[BuilderConfig] = None
    goldens: list[GoldenSpec] = Field(default_factory=list)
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

        gnames = [g.name for g in self.goldens]
        if len(set(gnames)) != len(gnames):
            dups = {n for n in gnames if gnames.count(n) > 1}
            raise ValueError(f"duplicate golden names: {sorted(dups)}")

        if self.goldens and self.builder is None:
            raise ValueError(
                "builder: section is required when goldens: are declared"
            )

        if self.vms and self.builder is not None:
            if self.builder.vnc.bind in {v.vnc.bind for v in self.vms}:
                raise ValueError(
                    f"builder.vnc.bind {self.builder.vnc.bind!r} collides with a VM vnc.bind"
                )
        return self


def load_config(path: Path) -> AppConfig:
    with open(path) as f:
        raw = yaml.safe_load(f)
    return AppConfig.model_validate(raw)


def golden_path(cfg: AppConfig, ref: GoldenRef) -> Path:
    """Resolve a GoldenRef to a concrete qcow2 path.

    For implicit-latest refs (version=None), resolves to the highest version
    currently on disk. For pinned refs, returns the pinned path directly —
    even if that file is missing (the caller can check existence and surface
    "misconfigured: golden missing").
    """
    version = ref.version
    if version is None:
        version = resolve_golden_version(cfg, ref)
        if version is None:
            return cfg.paths.goldens / ref.name / "vNONE.qcow2"
    return cfg.paths.goldens / ref.name / f"v{version}.qcow2"


def resolve_golden_version(cfg: AppConfig, ref: GoldenRef) -> Optional[int]:
    """Return the int version this ref resolves to right now, or None."""
    if ref.version is not None:
        return ref.version
    versions = list_goldens(cfg).get(ref.name, [])
    return max(versions) if versions else None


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
    resolved = resolve_golden_version(cfg, vm.golden)
    if resolved is None:
        if vm.golden.version is None:
            reasons.append(
                f"no version of golden {vm.golden.name!r} has been built yet"
            )
        else:
            reasons.append(
                f"golden missing: {vm.golden.name} v{vm.golden.version}"
            )
    elif not golden_path(cfg, vm.golden).exists():
        reasons.append(f"golden missing: {golden_path(cfg, vm.golden)}")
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


def install_iso_path(cfg: AppConfig, spec: InstallSpec) -> Path:
    return cfg.paths.isos / spec.iso


def check_golden_misconfigured(cfg: AppConfig, golden: GoldenSpec) -> list[str]:
    """Reasons a golden cannot currently be built (apart from queue state)."""
    reasons: list[str] = []
    iso = install_iso_path(cfg, golden.install)
    if not iso.exists():
        reasons.append(f"install iso missing: {iso}")
    if not golden.install.answer.path.exists():
        reasons.append(f"install answer missing: {golden.install.answer.path}")
    return reasons
