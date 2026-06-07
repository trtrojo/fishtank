from junior_sysadmin.console import BUTTON_MAP, send_click, type_string
from tests.fakes import FakeVNCClient


def test_type_string_presses_and_releases_each_char():
    c = FakeVNCClient()
    type_string(c, "Hi", delay=0)
    assert c.keys == [
        (ord("H"), True), (ord("H"), False),
        (ord("i"), True), (ord("i"), False),
    ]


def test_send_click_left_press_release():
    c = FakeVNCClient()
    send_click(c, 30, 40, "left", delay=0)
    assert c.pointers == [(30, 40, 0), (30, 40, 1), (30, 40, 0)]


def test_send_click_right_uses_button_mask():
    c = FakeVNCClient()
    send_click(c, 5, 6, "right", delay=0)
    assert c.pointers[1] == (5, 6, BUTTON_MAP["right"])


def test_send_click_unknown_button_defaults_left():
    c = FakeVNCClient()
    send_click(c, 1, 2, "bogus", delay=0)
    assert c.pointers[1] == (1, 2, 1)
