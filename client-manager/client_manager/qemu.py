"""QEMU spawn argv builder, QMP client, and liveness probe."""

from __future__ import annotations

import asyncio
import json
import socket
from pathlib import Path
from typing import Any, Optional

from .config import (
    AppConfig,
    VMConfig,
    golden_path,
    overlay_path,
    pidfile_path,
    qmp_socket_path,
)


def build_qemu_argv(cfg: AppConfig, vm: VMConfig) -> list[str]:
    overlay = overlay_path(cfg, vm)
    qmp = qmp_socket_path(cfg, vm)
    pid = pidfile_path(cfg, vm)

    argv: list[str] = [
        cfg.defaults.qemu_binary,
        "-name", vm.name,
        "-accel", "kvm",
        "-cpu", "host",
        "-m", vm.hardware.ram,
        "-smp", str(vm.hardware.cpus),
        "-vga", "vmware",
        "-device", "piix3-usb-uhci,id=usb0",
        "-device", "usb-tablet,bus=usb0.0",
        "-audiodev", "none,id=snd0",
        "-device", "intel-hda",
        "-device", "hda-duplex,audiodev=snd0",
        "-drive", f"file={overlay},if=ide,format=qcow2",
    ]

    if vm.seed:
        if vm.seed.type == "floppy":
            argv += [
                "-drive",
                f"file={vm.seed.path},if=floppy,readonly=on,format=raw",
            ]
        else:
            argv += [
                "-drive",
                f"file={vm.seed.path},media=cdrom,readonly=on,if=ide",
            ]

    argv += [
        "-drive", "if=none,id=cdrom-adhoc,media=cdrom,readonly=on"
                  + (f",file={vm.cdrom}" if vm.cdrom else ""),
        "-device", "ide-cd,drive=cdrom-adhoc,id=cd-adhoc",
    ]

    argv += _netdev_argv(vm)

    argv += list(vm.extra_args)

    argv += [
        "-vnc", f"{vm.vnc.host}:{vm.vnc.display}",
        "-qmp", f"unix:{qmp},server,nowait",
        "-pidfile", str(pid),
        "-daemonize",
    ]
    return argv


def _netdev_argv(vm: VMConfig) -> list[str]:
    n = vm.network
    if n.mode == "none":
        return ["-nic", "none"]

    if n.mode == "user":
        parts = ["user", "id=net0"]
        if n.restrict:
            parts.append("restrict=on")
        for fwd in n.hostfwd:
            parts.append(f"hostfwd={fwd}")
        argv = ["-netdev", ",".join(parts)]
        argv += ["-device", _nic_device(vm, "net0")]
        return argv

    if n.mode == "mcast":
        parts = [
            "socket", "id=net0",
            f"mcast={n.mcast}",
            f"localaddr={n.localaddr}",
        ]
        argv = ["-netdev", ",".join(parts)]
        argv += ["-device", _nic_device(vm, "net0")]
        return argv

    parts = [
        "tap", "id=net0",
        f"ifname=tap-{vm.name}",
        "script=no", "downscript=no",
    ]
    argv = ["-netdev", ",".join(parts)]
    argv += ["-device", _nic_device(vm, "net0")]
    return argv


def _nic_device(vm: VMConfig, netdev_id: str) -> str:
    mac = vm.network.mac or _default_mac(vm.name)
    return f"rtl8139,netdev={netdev_id},mac={mac}"


def _default_mac(name: str) -> str:
    h = abs(hash(name)) & 0xFFFFFF
    return f"52:54:00:{(h >> 16) & 0xFF:02x}:{(h >> 8) & 0xFF:02x}:{h & 0xFF:02x}"


def render_command(argv: list[str]) -> str:
    """Pretty-printed multi-line shell rendering of the argv."""
    import shlex

    groups: list[list[str]] = [[]]
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok.startswith("-") and i + 1 < len(argv) and not argv[i + 1].startswith("-"):
            groups[-1].append(f"{tok} {shlex.quote(argv[i + 1])}")
            i += 2
        else:
            groups[-1].append(shlex.quote(tok))
            i += 1
        if tok in ("-smp", "-drive", "-device", "-pidfile"):
            groups.append([])

    groups = [g for g in groups if g]
    lines = []
    for g in groups:
        lines.extend("    " + item for item in g)
    body = " \\\n".join(lines)
    return body.lstrip()


def is_running(cfg: AppConfig, vm: VMConfig) -> bool:
    sock_path = qmp_socket_path(cfg, vm)
    if not sock_path.exists():
        return False
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.settimeout(0.3)
        s.connect(str(sock_path))
        return True
    except OSError:
        return False
    finally:
        s.close()


def read_pid(cfg: AppConfig, vm: VMConfig) -> Optional[int]:
    p = pidfile_path(cfg, vm)
    try:
        return int(p.read_text().strip())
    except (OSError, ValueError):
        return None


def read_running_argv(cfg: AppConfig, vm: VMConfig) -> Optional[list[str]]:
    pid = read_pid(cfg, vm)
    if pid is None:
        return None
    try:
        data = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return None
    parts = data.split(b"\x00")
    return [p.decode("utf-8", errors="replace") for p in parts if p]


class QMP:
    """Minimal async QMP client. Use as `async with QMP(socket_path) as q: ...`."""

    def __init__(self, socket_path: Path, timeout: float = 5.0):
        self.socket_path = socket_path
        self.timeout = timeout
        self.reader: Optional[asyncio.StreamReader] = None
        self.writer: Optional[asyncio.StreamWriter] = None

    async def __aenter__(self) -> "QMP":
        self.reader, self.writer = await asyncio.wait_for(
            asyncio.open_unix_connection(str(self.socket_path)),
            timeout=self.timeout,
        )
        await self._read_one()  # greeting
        await self.command("qmp_capabilities")
        return self

    async def __aexit__(self, *exc) -> None:
        if self.writer is not None:
            try:
                self.writer.close()
                await self.writer.wait_closed()
            except Exception:
                pass

    async def _read_one(self) -> dict[str, Any]:
        assert self.reader is not None
        while True:
            line = await asyncio.wait_for(self.reader.readline(), timeout=self.timeout)
            if not line:
                raise ConnectionError("qmp closed")
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "event" in msg:
                continue  # ignore async events
            return msg

    async def command(self, name: str, **args: Any) -> dict[str, Any]:
        assert self.writer is not None
        payload = {"execute": name}
        if args:
            payload["arguments"] = args
        self.writer.write((json.dumps(payload) + "\r\n").encode())
        await self.writer.drain()
        resp = await self._read_one()
        if "error" in resp:
            raise RuntimeError(f"qmp {name}: {resp['error']}")
        return resp.get("return", {})
