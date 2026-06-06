from junior_sysadmin.ids import new_id


def test_new_id_prefix_and_uniqueness():
    a = new_id("evt")
    b = new_id("evt")
    assert a.startswith("evt_")
    assert a != b
    assert len(a) == len("evt_") + 8
