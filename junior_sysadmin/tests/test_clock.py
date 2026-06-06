from datetime import datetime

from junior_sysadmin.clock import utcnow_iso


def test_utcnow_iso_is_zulu_and_parseable():
    s = utcnow_iso()
    assert s.endswith("Z")
    # Parseable as ISO-8601 once Z is normalized to +00:00
    datetime.fromisoformat(s.replace("Z", "+00:00"))
