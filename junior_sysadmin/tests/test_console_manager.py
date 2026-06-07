from junior_sysadmin.console import ConsoleManager
from tests.fakes import FakeVNCClient


def _mgr():
    return ConsoleManager(client_factory=FakeVNCClient)


def test_get_or_connect_creates_and_connects():
    m = _mgr()
    c = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    assert isinstance(c, FakeVNCClient)
    assert (c.host, c.port) == ("127.0.0.1", 5901)
    assert c.connected is True


def test_get_or_connect_reuses_same_client():
    m = _mgr()
    a = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    b = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    assert a is b


def test_get_or_connect_replaces_dead_client():
    m = _mgr()
    a = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    a.disconnect()
    b = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    assert b is not a
    assert b.connected is True


def test_close_disconnects_and_forgets():
    m = _mgr()
    a = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    m.close("gld_01")
    assert a.disconnected is True
    b = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    assert b is not a


def test_close_unknown_is_noop():
    m = _mgr()
    m.close("nope")


def test_close_all():
    m = _mgr()
    a = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    b = m.get_or_connect("gld_02", "127.0.0.1", 5902)
    m.close_all()
    assert a.disconnected and b.disconnected
    assert m.get("gld_01") is None


def test_get_returns_none_when_absent():
    assert _mgr().get("gld_01") is None
