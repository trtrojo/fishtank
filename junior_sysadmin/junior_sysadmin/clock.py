"""UTC timestamp helper. Centralized so flows can inject a fixed time in tests."""

from __future__ import annotations

from datetime import datetime, timezone


def utcnow_iso() -> str:
    """Current UTC time as ISO-8601 with a trailing 'Z', second precision."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
