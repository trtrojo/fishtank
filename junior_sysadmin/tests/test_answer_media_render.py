from junior_sysadmin.answer_media import (
    SUBSTITUTION_VARS,
    render,
    render_files,
)


def test_render_replaces_known_vars():
    out = render("host={{hostname}} mac={{mac}}",
                 {"hostname": "WS01", "mac": "52:54:0c:22:00:01"})
    assert out == "host=WS01 mac=52:54:0c:22:00:01"


def test_render_tolerates_inner_whitespace():
    assert render("{{ hostname }}", {"hostname": "WS01"}) == "WS01"


def test_render_leaves_unknown_placeholder_literal():
    assert render("{{nope}} {{hostname}}", {"hostname": "WS01"}) == "{{nope}} WS01"


def test_render_stringifies_nonstring_values():
    assert render("i={{index}}", {"index": 7}) == "i=7"


def test_render_files_applies_and_encodes_utf8():
    files = [{"name": "sysprep.inf", "content": "ComputerName={{hostname}}"}]
    out = render_files(files, {"hostname": "WS01"})
    assert out == [("sysprep.inf", b"ComputerName=WS01")]


def test_substitution_vars_documented_set():
    assert set(SUBSTITUTION_VARS) == {
        "hostname", "mac", "slot", "index", "project", "golden"}
