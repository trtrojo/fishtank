"""Opaque, prefixed identifiers (e.g. 'evt_1a2b3c4d'). Stable and collision-safe
enough for a single-host local tool; opaque so future imports never collide."""

from __future__ import annotations

import uuid


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"
