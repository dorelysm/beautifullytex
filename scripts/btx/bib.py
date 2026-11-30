"""Minimal .bib key extraction (used to tell citation keys from requirement ids)."""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import safe


def bib_keys(path: Path) -> set:
    path = Path(path)
    try:
        if not path.is_file() or os.stat(path).st_size > safe.MAX_FILE_BYTES * 5:
            return set()
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set()
    return set(re.findall(r"@\w+\s*\{\s*([^,\s]+)\s*,", text))
