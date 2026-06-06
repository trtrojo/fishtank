from junior_sysadmin.events import Event, append_event
from junior_sysadmin.index import Index
from junior_sysadmin.manifest import Lab, Network, Project, SCHEMA_VERSION, write_lab


def _lab(slug: str, name: str) -> Lab:
    return Lab(
        schema_version=SCHEMA_VERSION,
        project=Project(
            name=name,
            slug=slug,
            network=Network("socket-mcast", "239.1.2.3", "127.0.0.1", "52:54:aa:bb"),
            created_at="2026-06-06T12:00:00Z",
        ),
    )


def _event(slug: str) -> Event:
    return Event(
        id=f"evt_{slug}", correlation_id="cor_x", timestamp="2026-06-06T12:00:00Z",
        severity="info", actor="operator", target_type="project", target_id=slug,
        operation="project.create", status="ok", message="created",
        affected_artifacts=[], preserved_artifacts=[], remediation=None,
    )


def test_upsert_and_list_projects(tmp_path):
    idx = Index.open(tmp_path / "index.db")
    idx.upsert_project("corp-lab", "Corp Lab", "239.1.2.3", "52:54:aa:bb",
                       "2026-06-06T12:00:00Z", "projects/corp-lab")
    rows = idx.list_projects()
    assert len(rows) == 1
    assert rows[0]["slug"] == "corp-lab"
    assert rows[0]["name"] == "Corp Lab"


def test_upsert_is_idempotent(tmp_path):
    idx = Index.open(tmp_path / "index.db")
    for _ in range(2):
        idx.upsert_project("corp-lab", "Corp Lab", "239.1.2.3", "52:54:aa:bb",
                           "2026-06-06T12:00:00Z", "projects/corp-lab")
    assert len(idx.list_projects()) == 1


def test_delete_project(tmp_path):
    idx = Index.open(tmp_path / "index.db")
    idx.upsert_project("corp-lab", "Corp Lab", "239.1.2.3", "52:54:aa:bb",
                       "2026-06-06T12:00:00Z", "projects/corp-lab")
    idx.delete_project("corp-lab")
    assert idx.list_projects() == []


def test_ingest_and_list_events(tmp_path):
    idx = Index.open(tmp_path / "index.db")
    idx.ingest_event("corp-lab", _event("corp-lab"))
    idx.ingest_event("corp-lab", _event("corp-lab"))  # same id -> ignored
    rows = idx.list_events()
    assert len(rows) == 1
    assert rows[0]["project_slug"] == "corp-lab"


def test_rebuild_from_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    for slug, name in [("corp-lab", "Corp Lab"), ("home-lab", "Home Lab")]:
        root = workspace / "projects" / slug
        write_lab(root, _lab(slug, name))
        append_event(root, _event(slug))
    db = tmp_path / "index.db"
    # Pre-seed with stale data that rebuild must clear.
    idx = Index.open(db)
    idx.upsert_project("ghost", "Ghost", "239.9.9.9", "52:54:ff:ff",
                       "2020-01-01T00:00:00Z", "projects/ghost")
    idx.rebuild(workspace)
    slugs = sorted(r["slug"] for r in idx.list_projects())
    assert slugs == ["corp-lab", "home-lab"]
    assert len(idx.list_events()) == 2


def test_rebuild_empty_workspace_no_projects_dir(tmp_path):
    idx = Index.open(tmp_path / "index.db")
    idx.upsert_project("ghost", "Ghost", "239.9.9.9", "52:54:ff:ff",
                       "2020-01-01T00:00:00Z", "projects/ghost")
    idx.rebuild(tmp_path / "workspace")  # workspace/projects does not exist
    assert idx.list_projects() == []
    assert idx.list_events() == []
