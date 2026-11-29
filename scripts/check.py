#!/usr/bin/env python3
"""Inspect sources and the last build of a beautifullytex project.

Usage: python scripts/check.py <project_dir>
Exit code 1 if any check fails (marked with the cross symbol).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from btx import texdist, texlog  # noqa: E402
from btx.config import PALETTES, ConfigError, contrast, contrast_white, load_config, read_source  # noqa: E402
from btx.md2tex import Converter  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    OK, BAD, WARN = "\u2713", "\u2717", "!"
except Exception:  # pragma: no cover
    OK, BAD, WARN = "[ok]", "[x]", "[!]"

failed = False


def out(sym, msg):
    global failed
    if sym == BAD:
        failed = True
    print(f" {sym} {msg}")


def head(t):
    print(f"\n{t}")


def bib_keys(path: Path):
    if not path.is_file():
        return set()
    return set(re.findall(r"@\w+\s*\{\s*([^,\s]+)\s*,", path.read_text(encoding="utf-8", errors="replace")))


def pdfinfo(pdf: Path, texbin=None):
    """Info-dictionary fields plus XMP fallback (PDF 2.0 / PDF-A-4 files have no Info dict)."""
    exe = texdist.which("pdfinfo", texbin)
    if not exe:
        return None
    d = {}
    try:
        r = subprocess.run([exe, str(pdf)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
        for line in r.stdout.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                d[k.strip()] = v.strip()
        if not all(d.get(k) for k in ("Title", "Author", "Subject", "Keywords")):
            x = subprocess.run([exe, "-meta", str(pdf)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=60).stdout
            def items(tag):
                m = re.search(r"<%s>(.*?)</%s>" % (tag, tag), x, re.S)
                vals = re.findall(r"<rdf:li[^>]*>([^<]*)</rdf:li>", m.group(1)) if m else []
                return list(dict.fromkeys(v.strip() for v in vals if v.strip()))
            for key, tag in (("Title", "dc:title"), ("Author", "dc:creator"),
                             ("Subject", "dc:description"), ("Keywords", "dc:subject")):
                if not d.get(key):
                    vals = items(tag)
                    if vals:
                        d[key] = (", ".join(vals) if key in ("Author", "Keywords") else vals[0]) + " (XMP)"
    except subprocess.TimeoutExpired:
        return d or None
    return d


def main(argv) -> int:
    if len(argv) != 1:
        print("usage: python scripts/check.py <project_dir>")
        return 2
    project = Path(argv[0]).resolve()
    try:
        cfg = load_config(project)
    except ConfigError as e:
        print(f" {BAD} config: {e}")
        return 1

    try:
        texbin, _ = texdist.find_texbin()
    except ValueError as e:
        texbin = None
        head("TeX")
        out(WARN, f"{e}; falling back to automatic detection")
        try:
            os.environ.pop("BTX_TEXBIN", None)
            texbin, _ = texdist.find_texbin()
        except ValueError:
            texbin = None
    head("Metadata")
    out(OK if cfg.title else BAD, f"title: {cfg.title or 'missing'}")
    out(OK if cfg.authors else BAD, f"authors: {len(cfg.authors)}" if cfg.authors else "authors: none")
    out(OK, f"lang: {cfg.lang} ({cfg.lang_tag}), compliance: {cfg.compliance}")
    out(OK if cfg.subject else WARN, "subject: " + (cfg.subject or "missing (PDF metadata)"))
    out(OK if cfg.keywords else WARN, f"keywords: {len(cfg.keywords)}" if cfg.keywords else "keywords: missing")

    head("Sources")
    keys = bib_keys(project / cfg.bib) if cfg.bib else set()
    labels, refs, cites = set(), [], []
    issues = 0
    prev = 0  # heading level carries across files
    for rel in cfg.sections:
        try:
            text = read_source(project / rel)
            conv = Converter("report", project=project)
            conv.convert(text)
        except ConfigError as e:
            out(BAD, str(e))
            continue
        except Exception as e:  # noqa: BLE001
            out(BAD, f"{rel}: converter error: {type(e).__name__}: {e}")
            continue
        labels |= conv.labels | set(re.findall(r"\\label\{([^}]+)\}", text))
        refs += [(rel, ln, k) for ln, k in conv.refs]
        cites += [(rel, ln, k) for ln, k in conv.cites]
        for ln, msg in conv.errors:
            out(BAD, f"{rel}:{ln}: {msg}")
        for ln, msg in conv.warnings:
            out(WARN, f"{rel}:{ln}: {msg}")
            issues += 1
        for ln, src, has_alt in conv.images:
            if not has_alt:
                out(WARN, f"{rel}:{ln}: image '{src}' has no alt text (add a quoted title)")
                issues += 1
        for ln, has_cap in conv.tables:
            if not has_cap:
                out(WARN, f"{rel}:{ln}: table without caption (add 'Table: ...')")
                issues += 1
        lines = text.splitlines()
        for idx, (ln, lvl, title) in enumerate(conv.headings):
            if lvl > prev + 1:
                out(BAD, f"{rel}:{ln}: heading level jump (h{prev} -> h{lvl}): {title[:40]}")
            nxt = conv.headings[idx + 1] if idx + 1 < len(conv.headings) else None
            end = (nxt[0] - 1) if nxt else len(lines)
            body = [l for l in lines[ln:end] if l.strip()]
            if not body and (nxt is None or nxt[1] <= lvl):
                out(WARN, f"{rel}:{ln}: empty section '{title[:40]}'")
                issues += 1
            prev = lvl
    for rel, ln, k in refs:
        if k not in labels:
            out(BAD, f"{rel}:{ln}: cross-reference @{k} has no matching label")
    for rel, ln, k in cites:
        if not cfg.bib:
            out(BAD, f"{rel}:{ln}: citation '{k}' but no citations.bib configured")
        elif k not in keys:
            out(BAD, f"{rel}:{ln}: citation key '{k}' not found in {cfg.bib}")
    if not failed and not issues:
        out(OK, f"{len(cfg.sections)} section(s), {len(cites)} citation(s), {len(refs)} cross-ref(s) look fine")

    head("Design")
    pal = PALETTES[cfg.palette]
    for name in ("primary", "secondary", "accent", "text", "muted"):
        r = contrast_white(pal[name])
        out(OK if r >= 4.5 else BAD, f"palette {cfg.palette}/{name} #{pal[name]} contrast {r:.1f}:1 (AA >= 4.5)")
    for name in ("primary", "secondary", "accent", "text"):
        r = contrast(pal[name], pal["surface"])
        if r < 4.5:
            out(BAD, f"palette {cfg.palette}/{name} on surface #{pal['surface']} contrast {r:.1f}:1 (AA >= 4.5)")

    head("Build")
    log = project / "build" / "main.log"
    pdf = project / "build" / "main.pdf"
    if not log.is_file():
        out(WARN, "no build yet (run scripts/build.py)")
    else:
        s = texlog.parse_log(log)
        out(OK if s.ok else BAD, f"last build: {'OK' if s.ok else 'FAILED'}, {s.pages} pages")
        for where, msg in s.errors[:3]:
            out(BAD, f"{where}: {msg[:120]}")
        if s.undefined_refs:
            out(BAD, "undefined references: " + ", ".join(sorted(set(s.undefined_refs))[:6]))
        if s.undefined_cites:
            out(BAD, "undefined citations: " + ", ".join(sorted(set(s.undefined_cites))[:6]))
        if s.overfull:
            out(WARN, f"{len(s.overfull)} overfull box(es), worst {s.overfull[0][0]:.1f}pt at {s.overfull[0][1]}")
        if s.missing_glyphs:
            out(WARN, "missing glyphs: " + " ".join(s.missing_glyphs[:8]))
        if s.tagging:
            out(WARN, f"{len(s.tagging)} tagging/pdfstandard warning(s): {s.tagging[0][:110]}")
        if s.ok and not (s.errors or s.undefined_refs or s.undefined_cites or s.overfull or s.missing_glyphs or s.tagging):
            out(OK, "no warnings of note")

    head("PDF")
    if not pdf.is_file():
        out(WARN, "no PDF found")
    else:
        info = pdfinfo(pdf, texbin)
        if info is None:
            out(WARN, "pdfinfo not found - PDF metadata not checked")
        else:
            for k in ("Title", "Author", "Subject", "Keywords"):
                out(OK if info.get(k) else (WARN if k in ("Subject", "Keywords") else BAD),
                    f"{k}: {info.get(k, 'missing')[:60]}")
            tagged = info.get("Tagged", "no").lower() == "yes"
            if cfg.compliance == "accessible":
                out(OK if tagged else BAD, f"Tagged: {'yes' if tagged else 'no'}")
                if not tagged:
                    can = texdist.probe_documentmetadata(texbin, "accessible", project / "build" / ".btx-probe")
                    out(WARN, "probe: " + (
                        f"{texdist.describe(texbin)} cannot compile DocumentMetadata (kernel too old); "
                        "set BTX_TEXBIN to TeX Live 2026 and rebuild" if not can else
                        "the TeX distribution supports tagging; the PDF is stale or was built with "
                        "--allow-untagged/compliance none: rebuild"))
            else:
                out(OK, f"Tagged: {'yes' if tagged else 'no'} (not required for {cfg.compliance})")
            out(OK, f"PDF version: {info.get('PDF version', '?')}, pages: {info.get('Pages', '?')}")

    head("Validation")
    verapdf = texdist.which("verapdf", texbin)
    if not verapdf:
        print(f" {WARN} veraPDF not installed - skipped (optional)")
    elif pdf.is_file():
        flavours = {"accessible": ["ua2", "4f"], "archival": ["2b"], "none": []}[cfg.compliance]
        for fl in flavours:
            try:
                r = subprocess.run([verapdf, "--flavour", fl, "--format", "text", str(pdf)],
                                   capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=300)
                first = (r.stdout.strip().splitlines() or ["no output"])[0]
                out(OK if first.startswith("PASS") else BAD, f"veraPDF {fl}: {first[:100]}")
            except Exception as e:  # noqa: BLE001
                out(WARN, f"veraPDF {fl}: could not run ({e})")
    print()
    print("RESULT: " + ("issues found" if failed else "no blocking problems"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
