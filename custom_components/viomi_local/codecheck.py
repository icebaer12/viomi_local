"""Detect whether the integration files changed since startup (no HA dependency).

Basis for the "restart required" repair issue. Rules for a manual update:
cards (.js), texts (.md) and images (.png) need no restart; neither does a version-only change
in manifest.json or const.py.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

NO_RESTART_SUFFIXES = (".js", ".md", ".png")


def _files(root: Path) -> list[Path]:
    return sorted(
        p for p in root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and not p.name.startswith(".")
    )


def _normalized(rel: str, data: bytes) -> bytes:
    if rel == "manifest.json":
        try:
            m = json.loads(data)
        except ValueError:
            return data
        m.pop("version", None)
        return json.dumps(m, sort_keys=True).encode()
    if rel == "const.py":
        return re.sub(rb'(?m)^VERSION = ".*"$', b"", data)
    return data


def stamp(root: Path) -> tuple:
    """Quick fingerprint from names, sizes and modification times (os.stat only)."""
    out = []
    for p in _files(root):
        st = p.stat()
        out.append((p.relative_to(root).as_posix(), st.st_size, st.st_mtime_ns))
    return tuple(out)


def signature(root: Path) -> str:
    """Content checksum of all files whose change requires a restart."""
    h = hashlib.sha256()
    for p in _files(root):
        rel = p.relative_to(root).as_posix()
        if rel.endswith(NO_RESTART_SUFFIXES):
            continue
        h.update(rel.encode() + b"\0" + hashlib.sha256(_normalized(rel, p.read_bytes())).digest())
    return h.hexdigest()


def disk_version(root: Path) -> str | None:
    try:
        return json.loads((root / "manifest.json").read_text())["version"]
    except (OSError, ValueError, KeyError):
        return None


class CodeWatcher:
    """Compare the files on disk with the code loaded at startup."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._baseline = signature(root)
        self._stamp = stamp(root)
        self.changed = False
        self.version: str | None = disk_version(root)

    def check(self) -> bool | None:
        """True/False = restart needed yes/no; None = nothing changed since the last call."""
        if not (self.root / "manifest.json").is_file():
            return None  # folder is being replaced right now
        current = stamp(self.root)
        if current == self._stamp:
            return None
        self._stamp = current
        self.version = disk_version(self.root)
        self.changed = signature(self.root) != self._baseline
        return self.changed
