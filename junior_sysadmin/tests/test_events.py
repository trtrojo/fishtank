from junior_sysadmin.events import Event, append_event, read_events


def _event(message: str) -> Event:
    return Event(
        id="evt_aaaaaaaa",
        correlation_id="cor_bbbbbbbb",
        timestamp="2026-06-06T12:00:00Z",
        severity="info",
        actor="operator",
        target_type="project",
        target_id="corp-lab",
        operation="project.create",
        status="ok",
        message=message,
        affected_artifacts=["lab.json"],
        preserved_artifacts=[],
        remediation=None,
    )


def test_append_creates_one_line_per_event(tmp_path):
    append_event(tmp_path, _event("first"))
    append_event(tmp_path, _event("second"))
    lines = (tmp_path / "events.jsonl").read_text().strip().splitlines()
    assert len(lines) == 2


def test_read_events_roundtrip_in_order(tmp_path):
    append_event(tmp_path, _event("first"))
    append_event(tmp_path, _event("second"))
    events = read_events(tmp_path)
    assert [e.message for e in events] == ["first", "second"]
    assert events[0].affected_artifacts == ["lab.json"]
    assert events[0].remediation is None


def test_read_missing_file_is_empty(tmp_path):
    assert read_events(tmp_path) == []
