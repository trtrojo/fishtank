"""Entity dataclasses parsed/serialized at the service boundary.

The manifest layer keeps lab.goldens/slots/management_vms as raw lists (M0
contract); services convert dict <-> dataclass here so domain logic is typed
while the manifest stays a generic, forward-compatible container.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Golden lifecycle states (PLAN.md: Golden image).
DRAFT = "draft"
FINALIZING = "finalizing"
READY = "ready"


@dataclass
class Hardware:
    ram_mb: int = 512
    cpu: int = 1
    display: str = "1024x768"

    def to_dict(self) -> dict:
        return {"ram_mb": self.ram_mb, "cpu": self.cpu, "display": self.display}

    @classmethod
    def from_dict(cls, d: dict) -> "Hardware":
        return cls(ram_mb=d["ram_mb"], cpu=d["cpu"], display=d["display"])


@dataclass
class QemuOpts:
    nic_model: str = "rtl8139"
    disk_bus: str = "ide"
    extra_args: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"nic_model": self.nic_model, "disk_bus": self.disk_bus,
                "extra_args": self.extra_args}

    @classmethod
    def from_dict(cls, d: dict) -> "QemuOpts":
        return cls(nic_model=d["nic_model"], disk_bus=d["disk_bus"],
                   extra_args=d.get("extra_args", []))


@dataclass
class Builder:
    build_id: str
    disk: str                      # lab-relative builds/<id>/disk.qcow2
    install_iso: str | None = None  # lab-relative isos/<file> or None
    nat: bool = False

    def to_dict(self) -> dict:
        return {"build_id": self.build_id, "disk": self.disk,
                "install_iso": self.install_iso, "nat": self.nat}

    @classmethod
    def from_dict(cls, d: dict) -> "Builder":
        return cls(build_id=d["build_id"], disk=d["disk"],
                   install_iso=d.get("install_iso"), nat=d.get("nat", False))


@dataclass
class Golden:
    id: str
    name: str
    slug: str
    state: str
    generalized: bool
    disk: str | None
    hardware: Hardware
    qemu: QemuOpts
    answer_template: dict | None = None  # opaque (PLAN.md: Answer Media), M2
    builder: Builder | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "slug": self.slug,
            "state": self.state,
            "generalized": self.generalized,
            "disk": self.disk,
            "hardware": self.hardware.to_dict(),
            "qemu": self.qemu.to_dict(),
            "answer_template": self.answer_template,
            "builder": self.builder.to_dict() if self.builder else None,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Golden":
        return cls(
            id=d["id"],
            name=d["name"],
            slug=d["slug"],
            state=d["state"],
            generalized=d["generalized"],
            disk=d.get("disk"),
            hardware=Hardware.from_dict(d["hardware"]),
            qemu=QemuOpts.from_dict(d["qemu"]),
            answer_template=d.get("answer_template"),
            builder=Builder.from_dict(d["builder"]) if d.get("builder") else None,
        )
