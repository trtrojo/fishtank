"""Answer-media generation: turn a definition (files + mount format +
{{placeholders}}) into a mountable image (FAT12 floppy or ISO).

OS-agnostic and pure-Python: content is opaque text, substitution fills only
known {{vars}} (unknown ones stay literal). The floppy writer is hand-rolled
(no system tools); ISO uses pycdlib. Output is deterministic.
"""

from __future__ import annotations

import re

# The initial substitution variable set (PLAN.md: Answer Media).
SUBSTITUTION_VARS = ("hostname", "mac", "slot", "index", "project", "golden")

_PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")


class AnswerMediaError(Exception):
    pass


def render(content: str, variables: dict) -> str:
    """Replace known {{var}} placeholders; leave unknown ones literal."""
    def sub(m: "re.Match") -> str:
        key = m.group(1)
        return str(variables[key]) if key in variables else m.group(0)
    return _PLACEHOLDER.sub(sub, content)


def render_files(files: list[dict], variables: dict) -> list[tuple[str, bytes]]:
    """Render each file's content and encode UTF-8. files: [{name, content}]."""
    return [(f["name"], render(f["content"], variables).encode("utf-8"))
            for f in files]
