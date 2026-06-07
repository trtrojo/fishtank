from junior_sysadmin.vnc.client import (
    STATUS_DISCONNECTED,
    VNCClient,
)


def test_client_constructs_disconnected():
    c = VNCClient()
    assert c.status == STATUS_DISCONNECTED
    assert c.connected is False
    assert c.alive is False


def test_input_is_noop_when_disconnected():
    c = VNCClient()
    c.send_key(0xFF0D, True)
    c.send_pointer(10, 10, 1)


def test_des_encrypt_is_deterministic_16_bytes():
    from junior_sysadmin.vnc.client import _vnc_des_encrypt
    out = _vnc_des_encrypt("secret", b"\x00" * 16)
    assert isinstance(out, bytes) and len(out) == 16
    assert _vnc_des_encrypt("secret", b"\x00" * 16) == out
