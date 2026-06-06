import re

from junior_sysadmin.network import mac_prefix, mcast_address


def test_mac_prefix_format_and_determinism():
    a = mac_prefix("corp-lab")
    assert re.fullmatch(r"52:54:[0-9a-f]{2}:[0-9a-f]{2}", a)
    assert mac_prefix("corp-lab") == a  # deterministic


def test_mcast_address_format_and_determinism():
    a = mcast_address("corp-lab")
    assert re.fullmatch(r"239\.\d{1,3}\.\d{1,3}\.\d{1,3}", a)
    octets = [int(x) for x in a.split(".")]
    assert all(0 <= o <= 255 for o in octets)
    assert mcast_address("corp-lab") == a  # deterministic


def test_distinct_slugs_differ():
    assert mac_prefix("corp-lab") != mac_prefix("home-lab")
    assert mcast_address("corp-lab") != mcast_address("home-lab")
