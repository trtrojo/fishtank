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
        if command == "query-status":
            return {"return": {"status": "running", "running": True}}
        return {"return": {}}

    # test helper: simulate the process dying out from under us
    def kill(self, pid: int) -> None:
        self.alive.discard(pid)
