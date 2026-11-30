"""Parse LuaLaTeX/biber logs into a compact summary."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

FILE_OPEN_RE = re.compile(r"\(((?:\.{0,2}/|[A-Za-z]:[/\\])?[^()]*?\.(?:tex|sty|cls|def|cfg|bbl|aux|toc|lbx|bbx|cbx|ldf|clo|fd))(?=[\s)(]|$)")
ERR_RE = re.compile(r"^((?:[A-Za-z]:)?[^\s:][^:]*?):(\d+): (.*)$")
BOX_RE = re.compile(r"^(Overfull|Underfull) \\([hv])box \((.*?)\).*?(?:lines? (\d+)(?:--(\d+))?|detected at line (\d+)|has occurred while)")
TAG_RE = re.compile(r"tagpdf|pdfmanagement|pdfstandard|PDF/A|PDF/UA|l3backend|tagging|accessib|pdfa|alternative text|\balt\b", re.I)


@dataclass
class LogSummary:
    ok: bool = False
    pages: int = 0
    errors: list = field(default_factory=list)       # (where, message)
    overfull: list = field(default_factory=list)     # (points, where)
    overfull_frames: list = field(default_factory=list)  # (points, page): slide content taller than the slide
    underfull: int = 0
    undefined_refs: list = field(default_factory=list)
    undefined_cites: list = field(default_factory=list)
    biber: list = field(default_factory=list)
    missing_glyphs: list = field(default_factory=list)
    tagging: list = field(default_factory=list)
    other_warnings: int = 0


def _points(desc: str) -> float:
    m = re.search(r"([\d.]+)pt", desc)
    return float(m.group(1)) if m else 0.0


def parse_log(path: Path, slides: bool = False) -> LogSummary:
    r"""Summarize a LuaLaTeX log. With slides=True an overfull \vbox counts as an overfull frame."""
    s = LogSummary()
    path = Path(path)
    if not path.is_file():
        s.errors.append(("log", f"{path} not found"))
        return s
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    stack: list[str] = []
    seen_tag = set()
    missing = set()
    last_page = 0
    for i, line in enumerate(lines):
        for pm in re.finditer(r"(?:^|(?<=[\s)]))\[(\d+)(?=[\]{<]|$)", line):   # page markers, also in the middle of a line
            last_page = int(pm.group(1))
        # approximate file stack (only for locating boxes)
        for m in re.finditer(FILE_OPEN_RE.pattern + r"|\(|\)", line):
            tok = m.group(0)
            if tok == ")":
                if stack:
                    stack.pop()
            elif tok == "(":
                stack.append("")
            else:
                stack.append(m.group(1))
        cur = next((f for f in reversed(stack) if f), "?")
        m = re.match(r"Output written on .*? \((\d+) pages?", line)
        if m:
            s.pages = int(m.group(1))
        m = ERR_RE.match(line)
        if m and not line.startswith(("Overfull", "Underfull")) and re.search(r"\.(tex|sty|cls|bbl|bib|cfg|def|lua)$", m.group(1)):
            s.errors.append((f"{m.group(1)}:{m.group(2)}", m.group(3).strip()))
            continue
        if line.startswith("! ") and not any(e[1] == line[2:].strip() for e in s.errors):
            if not (i > 0 and ERR_RE.match(lines[i - 1])):
                s.errors.append(("log", line[2:].strip()))
            continue
        m = BOX_RE.match(line)
        if m:
            if m.group(1) == "Overfull":
                ln = m.group(4) or m.group(6) or "?"
                if slides and m.group(2) == "v":
                    s.overfull_frames.append((_points(m.group(3)), last_page + 1))
                else:
                    s.overfull.append((_points(m.group(3)), f"{cur}:{ln}"))
            else:
                s.underfull += 1
            continue
        m = re.search(r"Reference `([^']*)' on page (\d+) undefined", line)
        if m:
            s.undefined_refs.append(m.group(1))
            continue
        m = (re.search(r"Citation `([^']*)' on page (\d+) undefined", line)
             or re.search(r"Citation '([^']*)' undefined", line))
        if m:
            s.undefined_cites.append(m.group(1))
            continue
        m = re.search(r"Missing character: There is no (.+?) in font (.*?)!?$", line)
        if m:
            missing.add(m.group(1).strip())
            continue
        if "Warning" in line and TAG_RE.search(line):
            msg = line.strip()
            if i + 1 < len(lines) and re.match(r"\(\w+\)\s", lines[i + 1]):
                msg += " " + lines[i + 1].strip()
            if msg not in seen_tag:
                seen_tag.add(msg)
                s.tagging.append(msg[:200])
        elif re.match(r"(LaTeX|Package \w+) Warning", line):
            s.other_warnings += 1
    s.missing_glyphs = sorted(missing)
    s.overfull.sort(reverse=True)
    s.overfull_frames.sort(key=lambda x: x[1])
    s.ok = not s.errors and s.pages > 0
    return s


def parse_blg(path: Path) -> list:
    """Biber missing-entry / error lines."""
    path = Path(path)
    out = []
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if re.search(r"\b(ERROR|WARN)\b", line):
            out.append(re.sub(r"^\S+ - ", "", line).strip()[:200])
    return out


def warning_lines(s: LogSummary, biber: list | None = None) -> list[str]:
    """Problems that do not fail the build but must always be shown."""
    out = []
    if s.undefined_cites:
        out.append("✗ undefined citations: " + ", ".join(sorted(set(s.undefined_cites))[:8]))
    if s.undefined_refs:
        out.append("✗ undefined references: " + ", ".join(sorted(set(s.undefined_refs))[:8]))
    for b in (biber or [])[:3]:
        out.append("✗ biber: " + b)
    if s.overfull_frames:
        out.append("✗ overfull frames (content taller than the slide): " + overfull_text(s))
    return out


def overfull_text(s: LogSummary, limit: int = 8) -> str:
    """'page 3 (12.3pt), page 7 (4.0pt)' for the overfull frames of a slides build."""
    items = [f"page {pg} ({pts:.1f}pt)" for pts, pg in s.overfull_frames[:limit]]
    more = len(s.overfull_frames) - limit
    return ", ".join(items) + (f" (+{more} more)" if more > 0 else "")


def status_word(s: LogSummary, biber: list | None = None) -> str:
    if not s.ok:
        return "FAILED"
    return "OK (with warnings)" if warning_lines(s, biber) else "OK"


def format_summary(s: LogSummary, biber: list | None = None, limit: int = 25) -> list[str]:
    out = [f"status: {status_word(s, biber)}  pages: {s.pages}"]
    out.append(f"errors: {len(s.errors)}")
    for where, msg in s.errors[:5]:
        out.append(f"  ERR {where}: {msg[:150]}")
    out.append(f"overfull boxes: {len(s.overfull)}  underfull boxes: {s.underfull}")
    for pts, where in s.overfull[:3]:
        out.append(f"  worst overfull {pts:.1f}pt at {where}")
    out.extend(warning_lines(s, biber))
    if s.missing_glyphs:
        out.append(f"missing glyphs ({len(s.missing_glyphs)}): " + " ".join(s.missing_glyphs[:8]))
    if s.tagging:
        out.append(f"tagging/pdfstandard warnings: {len(s.tagging)}")
        for t in s.tagging[:3]:
            out.append(f"  {t}")
    out.append(f"other warnings: {s.other_warnings}")
    if any("Incorrect variable description" in m or "separator-a" in m for _, m in s.errors):
        out.append("hint: \\DocumentMetadata fails because the installed latex-lab is newer than the "
                   "LaTeX kernel (TeX distribution update needed); use compliance: none meanwhile")
    return out[:limit]
