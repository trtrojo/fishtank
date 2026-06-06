"""Slug helpers for user-visible resource names."""

from __future__ import annotations

import re


_NON_SLUG = re.compile(r"[^a-z0-9]+")


def slugify(value: str) -> str:
    """Return a stable lowercase slug for a user-provided name."""
    slug = _NON_SLUG.sub("-", value.strip().lower()).strip("-")
    return slug or "untitled"
