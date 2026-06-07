"""Per-lab append-only event log (events.jsonl), one JSON object per line.

Fields are fixed by PLAN.md (Recovery and Events). The log travels with the
portable lab; the global index ingests it for cross-lab queries.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

EVENTS_NAME = "events.jsonl"


@dataclass
class Event:
    id: str
    correlation_id: str
    timestamp: str
    severity: str
    actor: str
    target_type: str
    target_id: str | None
    operation: str
    status: str
    message: str
    affected_artifacts: list
    preserved_artifacts: list
    remediation: str | None


def append_event(lab_root: Path, event: Event) -> None:
    lab_root = Path(lab_root)
    lab_root.mkdir(parents=True, exist_ok=True)
    with (lab_root / EVENTS_NAME).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(asdict(event)) + "\n")


def read_events(lab_root: Path) -> list[Event]:
    path = Path(lab_root) / EVENTS_NAME
    if not path.exists():
        return []
    events: list[Event] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            events.append(Event(**json.loads(line)))
    return events
