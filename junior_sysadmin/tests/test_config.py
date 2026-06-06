from pathlib import Path

from junior_sysadmin.config import Config, load_config


def test_defaults(monkeypatch):
    for var in ("JR_WORKSPACE", "JR_DB", "JR_HOST", "JR_PORT"):
        monkeypatch.delenv(var, raising=False)
    cfg = load_config()
    assert isinstance(cfg, Config)
    assert cfg.workspace_root.name == "workspace"
    assert cfg.host == "127.0.0.1"
    assert cfg.port == 8765


def test_env_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("JR_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setenv("JR_DB", str(tmp_path / "i.db"))
    monkeypatch.setenv("JR_HOST", "127.0.0.1")
    monkeypatch.setenv("JR_PORT", "9000")
    cfg = load_config()
    assert cfg.workspace_root == (tmp_path / "ws").resolve()
    assert cfg.db_path == (tmp_path / "i.db").resolve()
    assert cfg.port == 9000
