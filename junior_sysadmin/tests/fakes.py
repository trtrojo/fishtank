"""In-memory Runtime double for domain tests. Implements the Runtime protocol
without touching real processes or qemu."""

from __future__ import annotations

from pathlib import Path


class FakeRuntime:
    def __init__(self) -> None:
        self.disks: dict[str, dict] = {}
        self.sealed: list[tuple[str, str]] = []
        self.launched: dict[int, object] = {}   # pid -> LaunchSpec
        self.alive: set[int] = set()
        self.qmp_calls: list[tuple[str, str]] = []
        self.qmp_commands: list[dict] = []   # {qmp, command, arguments}
        self.media_changes: list[tuple[str, str | None]] = []   # (qmp_path, iso|None)
        self.terminated: list[tuple[int, bool]] = []
        self._next_pid = 1000
        self._qmp_error = None

    def make_qmp_raise(self, exc: Exception) -> None:
        self._qmp_error = exc

    def create_disk(self, path: Path, size_gb: int) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fake-qcow2")
        self.disks[str(path)] = {"size_gb": size_gb}

    def create_overlay(self, path: Path, backing: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fake-overlay")
        self.disks[str(path)] = {"backing": str(backing)}

    def seal(self, src: Path, dst: Path) -> None:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text("fake-sealed")
        self.sealed.append((str(src), str(dst)))

    def launch(self, spec) -> int:
        pid = self._next_pid
        self._next_pid += 1
        self.launched[pid] = spec
        self.alive.add(pid)
        return pid

    def process_alive(self, pid: int) -> bool:
        return pid in self.alive

    def process_cmdline(self, pid: int) -> list[str] | None:
        spec = self.launched.get(pid)
        if spec is None or pid not in self.alive:
            return None
        return ["qemu-system-x86_64", "-name", spec.name]

    def terminate(self, pid: int, force: bool = False) -> None:
        self.terminated.append((pid, force))
        self.alive.discard(pid)

    def qmp_execute(self, qmp_path: Path, command: str,
                    arguments: dict | None = None) -> dict:
        if self._qmp_error is not None:
            raise self._qmp_error
        self.qmp_calls.append((str(qmp_path), command))
        self.qmp_commands.append(
            {"qmp": str(qmp_path), "command": command, "arguments": arguments})
        if command == "query-status":
            return {"return": {"status": "running", "running": True}}
        return {"return": {}}

    def change_medium(self, qmp_path, iso_path: str | None) -> None:
        self.media_changes.append((str(qmp_path), iso_path))

    # test helper: simulate the process dying out from under us
    def kill(self, pid: int) -> None:
        self.alive.discard(pid)


class FakeVNCClient:
    """In-memory stand-in for vnc.client.VNCClient for console tests."""

    def __init__(self) -> None:
        self.host = None
        self.port = None
        self.width = 1024
        self.height = 768
        self.server_name = "fake"
        self.version = 0
        self._connected = False
        self.status = "disconnected"
        self.keys: list[tuple[int, bool]] = []
        self.pointers: list[tuple[int, int, int]] = []
        self.disconnected = False

    # connection
    def start_with_retry(self, host, port, password=None, **kw) -> None:
        self.host, self.port = host, port
        self._connected = True
        self.status = "connected"

    def connect(self, host, port=5900, password=None, **kw) -> None:
        self.start_with_retry(host, port, password)

    def disconnect(self) -> None:
        self._connected = False
        self.disconnected = True
        self.status = "disconnected"

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def alive(self) -> bool:
        return self._connected

    # frames
    def bump(self) -> None:
        self.version += 1

    def get_jpeg(self, quality=75):
        return b"\xff\xd8fakejpeg\xff\xd9", self.version

    def get_png(self):
        return b"\x89PNGfake", self.version

    # input
    def send_key(self, keysym, down=True) -> None:
        self.keys.append((keysym, down))

    def send_pointer(self, x, y, buttons=0) -> None:
        self.pointers.append((x, y, buttons))
