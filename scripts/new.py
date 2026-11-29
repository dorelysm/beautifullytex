#!/usr/bin/env python3
"""Create a new project from a template.

Usage: python scripts/new.py <type> <target_dir>
Phase 1 supports type "report" only.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "assets" / "templates"
TYPES = ["report"]


def main(argv) -> int:
    if len(argv) != 2:
        print("usage: python scripts/new.py <type> <target_dir>   (types: " + ", ".join(TYPES) + ")")
        return 2
    kind, target = argv[0], Path(argv[1])
    if kind not in TYPES or not (TEMPLATES / kind).is_dir():
        print(f"error: unknown type '{kind}'. Available: {', '.join(TYPES)}")
        return 2
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        print(f"error: {target} exists and is not an empty directory; refusing to overwrite")
        return 1
    shutil.copytree(TEMPLATES / kind, target, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "build", "*.pdf~"))
    files = sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file())
    print(f"created {kind} project in {target.resolve()}")
    for f in files:
        print(f"  {f}")
    print(f"next: edit document.yaml and content/*.md, then: python scripts/build.py {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
