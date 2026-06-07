"""Deterministic, portable per-project network parameters derived from the slug.

mcast address and MAC prefix must be reproducible on any host so a relocated lab
keeps the same isolated segment identity. We use SHA-256 (not the salted built-in
hash()) so results are stable across processes and machines.
"""

from __future__ import annotations

import hashlib

# QEMU locally-administered base; last two octets are slug-derived.
_MAC_BASE = "52:54"


def _digest(slug: str) -> bytes:
    return hashlib.sha256(slug.encode("utf-8")).digest()


def mac_prefix(slug: str) -> str:
    """4-octet MAC prefix, e.g. '52:54:0c:22'. Slots append 2 more octets."""
    d = _digest(slug)
    return f"{_MAC_BASE}:{d[0]:02x}:{d[1]:02x}"


def mcast_address(slug: str) -> str:
    """Admin-scoped multicast address in 239.0.0.0/8, e.g. '239.12.34.56'."""
    d = _digest(slug)
    return f"239.{d[2]}.{d[3]}.{d[4]}"
