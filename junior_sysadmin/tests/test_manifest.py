import json

from junior_sysadmin.manifest import (
    SCHEMA_VERSION,
    Lab,
    Network,
    Project,
    read_lab,
    write_lab,
)


def _sample_lab() -> Lab:
    return Lab(
        schema_version=SCHEMA_VERSION,
        project=Project(
            name="Corp Lab",
            slug="corp-lab",
            network=Network(
                mode="socket-mcast",
                mcast_address="239.12.34.56",
                bind_address="127.0.0.1",
                mac_prefix="52:54:0c:22",
            ),
            created_at="2026-06-06T12:00:00Z",
        ),
        goldens=[],
        slots=[],
        management_vms=[],
    )


def test_write_then_read_roundtrip(tmp_path):
    lab = _sample_lab()
    write_lab(tmp_path, lab)
    assert (tmp_path / "lab.json").exists()
    back = read_lab(tmp_path)
    assert back == lab


def test_write_is_atomic_no_tmp_left(tmp_path):
    write_lab(tmp_path, _sample_lab())
    leftovers = list(tmp_path.glob("lab.json.tmp*"))
    assert leftovers == []


def test_unknown_future_lists_round_trip_verbatim(tmp_path):
    lab = _sample_lab()
    lab.goldens = [{"id": "gld_01", "name": "winxp", "future_field": 42}]
    write_lab(tmp_path, lab)
    on_disk = json.loads((tmp_path / "lab.json").read_text())
    assert on_disk["goldens"][0]["future_field"] == 42
    assert read_lab(tmp_path).goldens == lab.goldens


def test_schema_version_present(tmp_path):
    write_lab(tmp_path, _sample_lab())
    on_disk = json.loads((tmp_path / "lab.json").read_text())
    assert on_disk["schema_version"] == SCHEMA_VERSION


def test_failed_write_preserves_existing_and_leaves_no_tmp(tmp_path, monkeypatch):
    import junior_sysadmin.manifest as m
    write_lab(tmp_path, _sample_lab())  # establish a good manifest
    good = (tmp_path / "lab.json").read_text()

    def boom(*a, **k):
        raise RuntimeError("serialize failed")

    monkeypatch.setattr(m.json, "dumps", boom)
    try:
        write_lab(tmp_path, _sample_lab())
    except RuntimeError:
        pass
    # Existing manifest is intact, and no temp file was left behind.
    assert (tmp_path / "lab.json").read_text() == good
    assert list(tmp_path.glob("lab.json.tmp*")) == []
