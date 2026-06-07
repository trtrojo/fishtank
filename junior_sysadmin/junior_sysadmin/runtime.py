"""The Runtime port: the single seam between domain logic and external processes
(qemu-img, qemu-system, QMP, PID/cmdline inspection).

build_qemu_argv is pure and unit-tested directly. QemuRuntime is the real
implementation; tests use an in-memory FakeRuntime (tests/fakes.py). Domain code
depends only on the Runtime Protocol, never on subprocess directly.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass
class LaunchSpec:
    name: str                       # ownership marker, e.g. "junior:gld_01"
    disk: str                       # absolute path to the VM disk
    vnc_display: int                # QEMU VNC display N -> TCP 5900+N on loopback
    qmp_path: str                   # absolute path to the QMP unix socket
    disk_bus: str = "ide"
    nic_model: str = "rtl8139"
    ram_mb: int = 512
    cpu: int = 1
    cd_iso: str | None = None       # absolute path or None
    nat: bool = False               # build-time user-mode NIC (internet)
    accel: str | None = None        # e.g. "tcg"; None lets QEMU choose
    extra_args: list = field(default_factory=list)


def build_qemu_argv(spec: LaunchSpec, qemu_binary: str = "qemu-system-x86_64") -> list[str]:
    argv = [qemu_binary, "-name", spec.name, "-m", str(spec.ram_mb),
            "-smp", str(spec.cpu)]
    if spec.accel:
        argv += ["-accel", spec.accel]
    argv += ["-drive", f"file={spec.disk},if={spec.disk_bus},format=qcow2"]
    if spec.cd_iso:
        argv += ["-drive", f"file={spec.cd_iso},media=cdrom", "-boot", "order=dc"]
    if spec.nat:
        argv += ["-netdev", "user,id=net0",
                 "-device", f"{spec.nic_model},netdev=net0"]
    else:
        argv += ["-nic", "none"]
    argv += ["-vga", "std",
             "-vnc", f"127.0.0.1:{spec.vnc_display}",
             "-qmp", f"unix:{spec.qmp_path},server,nowait"]
    argv += list(spec.extra_args)
    return argv


class QmpError(Exception):
    pass


class Runtime(Protocol):
    """The external-process port. Implemented by QemuRuntime (real) and
    FakeRuntime (tests)."""

    def create_disk(self, path: Path, size_gb: int) -> None: ...
    def create_overlay(self, path: Path, backing: Path) -> None: ...
    def seal(self, src: Path, dst: Path) -> None: ...
    def launch(self, spec: LaunchSpec) -> int: ...
    def process_alive(self, pid: int) -> bool: ...
    def process_cmdline(self, pid: int) -> list[str] | None: ...
    def terminate(self, pid: int, force: bool = False) -> None: ...
    def qmp_execute(self, qmp_path: Path, command: str,
                    arguments: dict | None = None) -> dict: ...


# QemuRuntime is implemented in the next task.
