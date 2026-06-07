import json
import os
import socket
import threading

from junior_sysadmin.runtime import QemuRuntime, QmpError


def test_process_alive_and_cmdline_for_self():
    rt = QemuRuntime()
    me = os.getpid()
    assert rt.process_alive(me) is True
    cmd = rt.process_cmdline(me)
    assert cmd is not None and any("python" in part for part in cmd)


def test_process_alive_false_for_unused_pid():
    rt = QemuRuntime()
    # PID 0 is never a normal user process; process_alive must report False.
    assert rt.process_alive(0) is False


def test_process_cmdline_none_for_missing():
    rt = QemuRuntime()
    assert rt.process_cmdline(2_000_000_000) is None


def _serve_one_qmp(sock_path, script):
    """A minimal QMP server: greeting, then echo canned responses per command."""
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(sock_path))
    srv.listen(1)

    def run():
        conn, _ = srv.accept()
        f = conn.makefile("rwb", buffering=0)
        f.write(b'{"QMP": {"version": {}, "capabilities": []}}\n')
        while True:
            line = f.readline()
            if not line:
                break
            msg = json.loads(line)
            resp = script.get(msg["execute"], {"return": {}})
            f.write((json.dumps(resp) + "\n").encode())
        conn.close()
        srv.close()

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def test_qmp_execute_negotiates_and_returns(tmp_path):
    sock = tmp_path / "q.qmp"
    _serve_one_qmp(sock, {
        "qmp_capabilities": {"return": {}},
        "query-status": {"return": {"status": "running", "running": True}},
    })
    rt = QemuRuntime()
    resp = rt.qmp_execute(sock, "query-status")
    assert resp["return"]["status"] == "running"


def test_qmp_execute_raises_on_missing_socket(tmp_path):
    rt = QemuRuntime()
    import pytest
    with pytest.raises(QmpError):
        rt.qmp_execute(tmp_path / "nope.qmp", "query-status")


def test_qmp_execute_skips_async_events(tmp_path):
    sock = tmp_path / "q.qmp"
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(sock))
    srv.listen(1)

    def run():
        conn, _ = srv.accept()
        f = conn.makefile("rwb", buffering=0)
        f.write(b'{"QMP": {"version": {}, "capabilities": []}}\n')
        f.readline()                                  # qmp_capabilities
        f.write(b'{"return": {}}\n')
        f.readline()                                  # query-status
        f.write(b'{"event": "STOP"}\n')               # async event -> skipped
        f.write(b'{"return": {"status": "paused"}}\n')
        conn.close()
        srv.close()

    threading.Thread(target=run, daemon=True).start()
    rt = QemuRuntime()
    resp = rt.qmp_execute(sock, "query-status")
    assert resp["return"]["status"] == "paused"


def test_process_alive_false_for_zombie():
    import subprocess
    import time
    rt = QemuRuntime()
    proc = subprocess.Popen(["true"])  # exits immediately; becomes a zombie (unreaped)
    time.sleep(0.3)
    try:
        # /proc/<pid> still exists and os.kill(pid,0) succeeds for a zombie,
        # but process_alive must treat a zombie as not alive.
        assert rt.process_alive(proc.pid) is False
    finally:
        proc.wait()  # reap
