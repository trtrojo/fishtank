import re

from junior_sysadmin.network import mac_prefix, mcast_port, slot_mac


def test_slot_mac_extends_prefix_with_index():
    pfx = mac_prefix("corp-lab")
    assert slot_mac("corp-lab", 1) == f"{pfx}:00:01"
    assert slot_mac("corp-lab", 258) == f"{pfx}:01:02"   # 0x0102


def test_slot_mac_format():
    assert re.fullmatch(r"52:54:[0-9a-f]{2}:[0-9a-f]{2}:[0-9a-f]{2}:[0-9a-f]{2}",
                        slot_mac("corp-lab", 5))


def test_mcast_port_deterministic_and_in_range():
    p = mcast_port("corp-lab")
    assert 1024 <= p <= 65535
    assert mcast_port("corp-lab") == p
