"""Path validation helpers: project-relative, simple characters, contained."""
from __future__ import annotations

import re
from pathlib import Path

SAFE_RE = re.compile(r"[A-Za-z0-9._/-]+")
RESERVED = {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}


def path_problem(project: Path, value: str, exts) -> str | None:
    """Return a problem description for an unsafe project-relative path, else None."""
    value = str(value)
    if not SAFE_RE.fullmatch(value):
        return "only letters, digits, '.', '_', '-' and '/' are allowed in paths"
    if value.startswith("/") or re.match(r"^[A-Za-z]:", value):
        return "path must be relative to the project"
    if value.endswith("/"):
        return "path must name a file, not end with '/'"
    parts = value.split("/")
    if any(p == "" for p in parts):
        return "path must not contain empty segments ('//')"
    if ".." in parts or "." in parts or value.startswith("-"):
        return "path must not contain '.', '..' or start with '-'"
    for p in parts:
        if p.split(".")[0].lower() in RESERVED:
            return f"'{p}' is a reserved device name on Windows"
    if Path(value).suffix.lower().lstrip(".") not in exts:
        return f"extension must be one of: {', '.join(sorted(exts))}"
    root = Path(project).resolve()
    try:
        (root / value).resolve().relative_to(root)
    except (ValueError, OSError):
        return "path resolves outside the project"
    return None


def inside(path: Path, project: Path) -> bool:
    try:
        Path(path).resolve().relative_to(Path(project).resolve())
        return True
    except (ValueError, OSError):
        return False
