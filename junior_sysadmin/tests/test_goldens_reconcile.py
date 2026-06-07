from junior_sysadmin import goldens, projects, sessions
from junior_sysadmin.index import Index
from tests.fakes import FakeRuntime


def _setup(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    rt = FakeRuntime()
    g = goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
    return workspace, idx, rt, g


def test_reconcile_all_cleans_stale_builder_sessions(tmp_path):
    workspace, idx, rt, g = _setup(tmp_path)
    session = goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    root = workspace / "projects" / "corp-lab"
    assert (root / "run" / f"{g.id}.json").exists()

    rt.kill(session["pid"])              # simulate a crash before restart
    goldens.reconcile_all(workspace, rt, idx)

    assert not (root / "run" / f"{g.id}.json").exists()
    assert sessions.is_running(root, g.id, rt) is False


def test_reconcile_all_tolerates_empty_workspace(tmp_path):
    rt = FakeRuntime()
    idx = Index.open(tmp_path / "index.db")
    goldens.reconcile_all(tmp_path / "workspace", rt, idx)  # no projects dir


def test_reconcile_all_recovers_stuck_finalizing(tmp_path):
    workspace, idx, rt, g = _setup(tmp_path)
    root = workspace / "projects" / "corp-lab"
    # Simulate a crash mid-finalize: state FINALIZING + a leftover .tmp file.
    _, lab, gs = goldens._load(workspace, "corp-lab")
    gs[0].state = "finalizing"
    goldens._save(root, lab, gs)
    (root / "goldens").mkdir(parents=True, exist_ok=True)
    tmp = root / "goldens" / f"{gs[0].slug}.qcow2.tmp"
    tmp.write_text("partial")

    goldens.reconcile_all(workspace, rt, idx)

    _, lab2, gs2 = goldens._load(workspace, "corp-lab")
    assert gs2[0].state == "draft"             # reverted
    assert gs2[0].builder is not None          # builder preserved for retry
    assert not tmp.exists()                     # partial .tmp cleaned
    assert any(e["operation"] == "golden.finalize" and e["severity"] == "warning"
               for e in idx.list_events())
