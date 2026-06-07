from pathlib import Path

from junior_sysadmin.runtime import QemuRuntime, _medium_command


def test_mount_uses_blockdev_change_medium():
    cmd, args = _medium_command("/lab/isos/tools.iso")
    assert cmd == "blockdev-change-medium"
    assert args == {"id": "cd0dev", "filename": "/lab/isos/tools.iso",
                    "format": "raw", "read-only-mode": "read-only"}


def test_eject_uses_eject_with_force():
    cmd, args = _medium_command(None)
    assert cmd == "eject"
    assert args == {"id": "cd0dev", "force": True}


def test_change_medium_routes_through_qmp_execute(monkeypatch):
    rt = QemuRuntime()
    calls = []
    monkeypatch.setattr(
        rt, "qmp_execute",
        lambda qmp, command, arguments=None: calls.append((str(qmp), command, arguments)) or {"return": {}})
    rt.change_medium(Path("/run/x.qmp"), "/lab/isos/a.iso")
    assert calls == [("/run/x.qmp", "blockdev-change-medium",
                      {"id": "cd0dev", "filename": "/lab/isos/a.iso",
                       "format": "raw", "read-only-mode": "read-only"})]
