"""Kind-agnostic CD media channel.

Mount or eject an ISO in the single swappable cd0 drive of any VM (slot,
management VM, golden builder), persist the choice to that VM's manifest field
so it re-mounts on next boot, and apply it live via QMP when the VM is running.
Mirrors power.py: one channel for every VM kind, dispatching on `kind` only
where the manifest stores the path differently.
"""

from __future__ import annotations

from pathlib import Path

from . import paths, sessions
from .clock import utcnow_iso
from .events import Event, append_event
from .ids import new_id
from .index import Index
from .manifest import read_lab, write_lab
from .runtime import Runtime


class MediaError(Exception):
    pass


class MediaNotFoundError(MediaError):
    pass


# kind -> Lab list attribute
_KIND_LIST = {"slot": "slots", "management": "management_vms", "golden": "goldens"}


def resolve_iso(root: Path, iso_rel: str) -> Path:
    """Resolve an isos/-relative ISO to an absolute path, guarding that it stays
    inside the project's isos/ directory and the file exists."""
    if iso_rel != "isos" and not iso_rel.startswith("isos/"):
        raise MediaError(f"ISO path must be under isos/: {iso_rel!r}")
    p = paths.resolve(root, iso_rel)        # raises ValueError on lab-escape
    if not p.is_file():
        raise MediaError(f"ISO not found: {iso_rel}")
    return p


def _set_field(d: dict, kind: str, cd_rel: str | None) -> None:
    if kind == "slot":
        d.setdefault("launch_config", {})["cd"] = cd_rel
    elif kind == "management":
        d["cd"] = cd_rel
    elif kind == "golden":
        if not d.get("builder"):
            raise MediaError("golden has no builder to mount a CD into")
        d["builder"]["install_iso"] = cd_rel
    else:
        raise MediaError(f"unknown VM kind {kind!r}")


def set_cd(workspace_root: Path, slug: str, kind: str, vm_id: str, index: Index,
           runtime: Runtime, cd_rel: str | None,
           now_iso: str | None = None) -> bool:
    """Mount `cd_rel` (an isos/ path) or eject (None) in `vm_id`'s swappable CD.
    Persists the choice to the VM's manifest field, applies it live if the VM is
    running, and returns whether it was applied live."""
    if kind not in _KIND_LIST:
        raise MediaError(f"unknown VM kind {kind!r}")
    root = paths.lab_root(workspace_root, slug)
    if not (root / "lab.json").exists():
        from .projects import ProjectNotFoundError
        raise ProjectNotFoundError(slug)
    if cd_rel is not None:
        resolve_iso(root, cd_rel)           # validate before mutating

    lab = read_lab(root)
    items = getattr(lab, _KIND_LIST[kind])
    d = next((x for x in items if x["id"] == vm_id), None)
    if d is None:
        raise MediaNotFoundError(vm_id)
    _set_field(d, kind, cd_rel)
    write_lab(root, lab)

    applied = False
    if sessions.is_running(root, vm_id, runtime):
        s = sessions.read_session(root, vm_id)
        if s is not None:
            iso_abs = str(resolve_iso(root, cd_rel)) if cd_rel else None
            runtime.change_medium(Path(s["qmp"]), iso_abs)
            applied = True

    message = "Ejected CD" if cd_rel is None else f"Mounted {cd_rel}"
    _emit(root, slug, index, kind, vm_id, message, now_iso)
    return applied


def iso_mounts(lab) -> dict[str, list[dict]]:
    """Map each referenced ISO (its isos/ rel path) to the VMs that mount it,
    as [{kind, id, name}]. Powers the library's 'mounted by' badges and the
    delete guard."""
    out: dict[str, list[dict]] = {}

    def add(cd_rel, kind, vid, name):
        if cd_rel:
            out.setdefault(cd_rel, []).append({"kind": kind, "id": vid, "name": name})

    for d in lab.slots:
        add(d.get("launch_config", {}).get("cd"), "slot", d["id"],
            d.get("hostname") or d.get("name"))
    for d in lab.management_vms:
        add(d.get("cd"), "management", d["id"], d.get("name"))
    for d in lab.goldens:
        b = d.get("builder")
        if b:
            add(b.get("install_iso"), "golden", d["id"], d.get("name"))
    return out


def _emit(root: Path, slug: str, index: Index, kind: str, vm_id: str,
          message: str, now: str | None) -> None:
    event = Event(
        id=new_id("evt"), correlation_id=new_id("cor"),
        timestamp=now or utcnow_iso(), severity="info", actor="operator",
        target_type=kind, target_id=vm_id, operation="vm.cd",
        status="ok", message=message, affected_artifacts=[],
        preserved_artifacts=[], remediation=None,
    )
    append_event(root, event)
    index.ingest_event(slug, event)
