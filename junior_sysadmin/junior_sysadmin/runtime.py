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
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Protocol


CD_DRIVE_ID = "cd0"       # block-backend node id of the swappable CD
CD_DEVICE_ID = "cd0dev"   # qdev id QMP addresses for medium changes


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
    cd_boot: bool = False           # add -boot order=dc (installers boot the CD)
    nat: bool = False               # build-time user-mode NIC (internet)
    accel: str | None = None        # "kvm"|"tcg"; None -> QemuRuntime auto-selects
    extra_args: list = field(default_factory=list)
    mac: str | None = None             # NIC MAC (slots)
    inner_mcast: str | None = None     # project inner segment mcast group
    inner_port: int | None = None      # project inner segment port
    floppy: str | None = None          # answer-media floppy image (absolute)
    cds: list = field(default_factory=list)  # [{file, id}] cdrom devices
    external_nic: str | None = None    # None | "user" (NAT) — mgmt VM external NIC


def build_qemu_argv(spec: LaunchSpec, qemu_binary: str = "qemu-system-x86_64") -> list[str]:
    argv = [qemu_binary, "-name", spec.name, "-m", str(spec.ram_mb),
            "-smp", str(spec.cpu)]
    if spec.accel:
        argv += ["-accel", spec.accel]
        if spec.accel == "kvm":
            # expose the host CPU under hardware virt for full speed + feature set
            argv += ["-cpu", "host"]
    argv += ["-drive", f"file={spec.disk},if={spec.disk_bus},format=qcow2"]
    cd_drive = f"if=none,id={CD_DRIVE_ID},media=cdrom"
    if spec.cd_iso:
        cd_drive += f",file={spec.cd_iso},read-only=on"
    argv += ["-drive", cd_drive,
             "-device", f"ide-cd,drive={CD_DRIVE_ID},id={CD_DEVICE_ID}"]
    if spec.cd_boot:
        argv += ["-boot", "order=dc"]
    nics: list[tuple[str, str]] = []   # (netdev, device)
    if spec.inner_mcast:
        if spec.inner_port is None:
            raise ValueError("inner_port is required when inner_mcast is set")
        dev = f"{spec.nic_model},netdev=n0"
        if spec.mac:
            dev += f",mac={spec.mac}"
        nics.append((f"socket,id=n0,mcast={spec.inner_mcast}:{spec.inner_port}", dev))
    if spec.nat:
        nics.append(("user,id=net0", f"{spec.nic_model},netdev=net0"))
    if spec.external_nic == "user":
        nics.append(("user,id=ext0", f"{spec.nic_model},netdev=ext0"))
    if nics:
        for netdev, device in nics:
            argv += ["-netdev", netdev, "-device", device]
    else:
        argv += ["-nic", "none"]
    if spec.floppy:
        argv += ["-drive", f"file={spec.floppy},if=floppy,format=raw"]
    for cd in spec.cds:
        argv += ["-drive", f"file={cd['file']},media=cdrom,id={cd['id']}"]
    # USB tablet = absolute pointer, so the VNC cursor maps 1:1 with the host
    # instead of drifting like a relative PS/2 mouse. -usb adds the UHCI bus it
    # needs (USB 1.1, widely supported by the Windows guests this manages).
    argv += ["-usb", "-device", "usb-tablet"]
    # virtio-vga: paravirtual 2D adapter (more resolutions, smoother redraws
    # than std VGA once the guest virtio-gpu driver is installed). Plain virtio
    # (not virtio-vga-gl) — the VNC framebuffer path has no OpenGL surface.
    argv += ["-vga", "virtio",
             "-vnc", f"127.0.0.1:{spec.vnc_display}",
             "-qmp", f"unix:{spec.qmp_path},server,nowait"]
    argv += list(spec.extra_args)
    return argv


def kvm_available() -> bool:
    """True if hardware acceleration is usable: /dev/kvm exists and the current
    user can read/write it (i.e. is in the `kvm` group). Falls back to TCG
    software emulation when False."""
    return os.path.exists("/dev/kvm") and os.access("/dev/kvm", os.R_OK | os.W_OK)


def _medium_command(iso_path: str | None) -> tuple[str, dict]:
    """QMP (command, arguments) to load an ISO into — or eject — the swappable
    cd0 drive. None ejects (force opens a guest-locked tray); a path inserts a
    read-only medium."""
    if iso_path is None:
        return "eject", {"id": CD_DEVICE_ID, "force": True}
    return "blockdev-change-medium", {
        "id": CD_DEVICE_ID, "filename": iso_path,
        "format": "raw", "read-only-mode": "read-only",
    }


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
    def change_medium(self, qmp_path: Path, iso_path: str | None) -> None: ...


class QemuRuntime:
    """Real Runtime backed by qemu-img, qemu-system, /proc, signals, and QMP."""

    def __init__(self, qemu_binary: str = "qemu-system-x86_64",
                 qemu_img: str = "qemu-img", qmp_timeout: float = 5.0) -> None:
        self.qemu_binary = qemu_binary
        self.qemu_img = qemu_img
        self.qmp_timeout = qmp_timeout

    # --- disk ops -------------------------------------------------------
    def create_disk(self, path: Path, size_gb: int) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([self.qemu_img, "create", "-f", "qcow2",
                        str(path), f"{size_gb}G"], check=True,
                       capture_output=True)

    def create_overlay(self, path: Path, backing: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Run from the overlay's directory so a relative `backing` reference is
        # stored in the qcow2 header (portable) and resolves for the create-time
        # probe. `path` is absolute, so cwd does not affect the output location.
        subprocess.run([self.qemu_img, "create", "-f", "qcow2",
                        "-b", str(backing), "-F", "qcow2", str(path)],
                       check=True, capture_output=True, cwd=str(path.parent))

    def seal(self, src: Path, dst: Path) -> None:
        dst.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([self.qemu_img, "convert", "-O", "qcow2",
                        str(src), str(dst)], check=True, capture_output=True)

    # --- process ops ----------------------------------------------------
    @staticmethod
    def _with_default_accel(spec: LaunchSpec) -> LaunchSpec:
        """Pick the accelerator when the spec doesn't already fix one: KVM if the
        host supports it, else TCG. Skipped if accel is set explicitly or an
        -accel flag was passed via extra_args (the gated qemu tests force tcg)."""
        if spec.accel is None and "-accel" not in spec.extra_args:
            return replace(spec, accel="kvm" if kvm_available() else "tcg")
        return spec

    def launch(self, spec: LaunchSpec) -> int:
        spec = self._with_default_accel(spec)
        argv = build_qemu_argv(spec, self.qemu_binary)
        log = Path(spec.qmp_path).with_suffix(".log")
        log.parent.mkdir(parents=True, exist_ok=True)
        out = open(log, "ab")
        proc = subprocess.Popen(argv, stdout=out, stderr=out,
                                start_new_session=True)
        out.close()  # child inherited its own fd copy; release the parent's
        return proc.pid

    def process_alive(self, pid: int) -> bool:
        if pid <= 0:
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        # A zombie passes os.kill(pid, 0) but is functionally dead.
        try:
            status = Path(f"/proc/{pid}/status").read_text(encoding="utf-8")
            for line in status.splitlines():
                if line.startswith("State:") and "(zombie)" in line:
                    return False
        except (FileNotFoundError, ProcessLookupError):
            return False
        return True

    def process_cmdline(self, pid: int) -> list[str] | None:
        try:
            raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        except (FileNotFoundError, ProcessLookupError):
            return None
        parts = raw.split(b"\x00")
        return [p.decode("utf-8", "replace") for p in parts if p]

    def terminate(self, pid: int, force: bool = False) -> None:
        if not self.process_alive(pid):
            return
        try:
            os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
        except ProcessLookupError:
            pass

    # --- QMP ------------------------------------------------------------
    def qmp_execute(self, qmp_path: Path, command: str,
                    arguments: dict | None = None) -> dict:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.qmp_timeout)
        try:
            sock.connect(str(qmp_path))
        except OSError as exc:
            sock.close()
            raise QmpError(f"QMP connect failed for {qmp_path}: {exc}") from exc
        f = sock.makefile("rwb", buffering=0)
        try:
            f.readline()  # greeting
            self._qmp_send(f, "qmp_capabilities")
            self._qmp_read(f)
            self._qmp_send(f, command, arguments)
            return self._qmp_read(f)
        finally:
            f.close()
            sock.close()

    def change_medium(self, qmp_path: Path, iso_path: str | None) -> None:
        command, arguments = _medium_command(iso_path)
        self.qmp_execute(qmp_path, command, arguments)

    @staticmethod
    def _qmp_send(f, command: str, arguments: dict | None = None) -> None:
        msg = {"execute": command}
        if arguments is not None:
            msg["arguments"] = arguments
        f.write((json.dumps(msg) + "\n").encode())

    @staticmethod
    def _qmp_read(f) -> dict:
        while True:
            line = f.readline()
            if not line:
                raise QmpError("QMP connection closed unexpectedly")
            msg = json.loads(line)
            if "event" in msg:  # skip async events, wait for a return/error
                continue
            if "error" in msg:
                raise QmpError(str(msg["error"]))
            return msg
