#!/usr/bin/env python3
"""Create a new project from a template.

Usage: python scripts/new.py <type> <target_dir> [--format ieee|apa] [--engine beamer|ltx-talk]
Types: report, srs, paper, slides, book, manual, cv. --format applies to type paper only (default ieee);
--engine applies to type slides only (default ltx-talk).
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "assets" / "templates"
TYPES = ["report", "srs", "paper", "slides", "book", "manual", "cv"]
FORMATS = ["ieee", "apa"]
ENGINES = ["ltx-talk", "beamer"]
USAGE = ("usage: python scripts/new.py <type> <target_dir> [--format ieee|apa] [--engine beamer|ltx-talk]"
         "   (types: " + ", ".join(TYPES) + ")")


def set_format(target: Path, fmt: str) -> None:
    """Switch the copied paper template to another format (document.yaml only)."""
    path = target / "document.yaml"
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"^(\s*format:\s*)ieee\b", r"\g<1>" + fmt, text, count=1, flags=re.M)
    text = re.sub(r"^(\s*style:\s*)ieee\b", r"\g<1>" + fmt, text, count=1, flags=re.M)
    if fmt == "apa":
        text = re.sub(r"^(\s*columns:\s*)2\b", r"\g<1>1", text, count=1, flags=re.M)
    path.write_text(text, encoding="utf-8", newline="\n")


def set_engine(target: Path, engine: str) -> None:
    """Switch the copied slides template to another engine (document.yaml only).

    beamer cannot produce tagged PDFs, so its compliance becomes archival."""
    path = target / "document.yaml"
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"^(\s*engine:\s*)ltx-talk\b", r"\g<1>" + engine, text, count=1, flags=re.M)
    if engine == "beamer":
        text = re.sub(r"^(compliance:\s*)accessible\b", r"\g<1>archival", text, count=1, flags=re.M)
    path.write_text(text, encoding="utf-8", newline="\n")


def main(argv) -> int:
    args, fmt, engine = [], None, None
    i = 0
    while i < len(argv):
        if argv[i] in ("--format", "--engine"):
            if i + 1 >= len(argv):
                print(USAGE)
                return 2
            if argv[i] == "--format":
                fmt = argv[i + 1]
            else:
                engine = argv[i + 1]
            i += 2
        elif argv[i].startswith("--format="):
            fmt = argv[i].split("=", 1)[1]
            i += 1
        elif argv[i].startswith("--engine="):
            engine = argv[i].split("=", 1)[1]
            i += 1
        else:
            args.append(argv[i])
            i += 1
    if len(args) != 2:
        print(USAGE)
        return 2
    kind, target = args[0], Path(args[1])
    if kind not in TYPES or not (TEMPLATES / kind).is_dir():
        print(f"error: unknown type '{kind}'. Available: {', '.join(TYPES)}")
        return 2
    if fmt is not None and kind != "paper":
        print("error: --format is only valid for type paper")
        return 2
    if fmt is not None and fmt not in FORMATS:
        print(f"error: unknown format '{fmt}'. Available: {', '.join(FORMATS)}")
        return 2
    if engine is not None and kind != "slides":
        print("error: --engine is only valid for type slides")
        return 2
    if engine is not None and engine not in ENGINES:
        print(f"error: unknown engine '{engine}'. Available: {', '.join(ENGINES)}")
        return 2
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        print(f"error: {target} exists and is not an empty directory; refusing to overwrite")
        return 1
    shutil.copytree(TEMPLATES / kind, target, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "build", "*.pdf~"))
    if fmt == "apa":
        set_format(target, fmt)
    if engine is not None and engine != "ltx-talk":
        set_engine(target, engine)
    files = sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file())
    print(f"created {kind} project in {target.resolve()}")
    for f in files:
        print(f"  {f}")
    print(f"next: edit document.yaml and content/*.md, then: python scripts/build.py {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
