"""Lab-relative path mapping with an inside-the-lab guard.

The lab directory is the unit of portability; persisted paths are always relative
to the lab root and resolved against it at runtime. resolve() refuses any path
that escapes the lab root (the 'paths inside the lab' preflight).
"""

from __future__ import annotations

from pathlib import Path


def lab_root(workspace_root: Path, slug: str) -> Path:
    return Path(workspace_root) / "projects" / slug


def is_inside(root: Path, target: Path) -> bool:
    try:
        target.resolve().relative_to(Path(root).resolve())
        return True
    except ValueError:
        return False


def resolve(root: Path, rel: str) -> Path:
    """Resolve a lab-relative path to an absolute one, guarding against escape."""
    target = (Path(root) / rel).resolve()
    if not is_inside(root, target):
        raise ValueError(f"path {rel!r} escapes lab root {root}")
    return target


def relativize(root: Path, target: Path) -> str:
    """Return target as a POSIX path relative to the lab root."""
    rel = Path(target).resolve().relative_to(Path(root).resolve())
    return rel.as_posix()
