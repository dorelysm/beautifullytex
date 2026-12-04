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
from btx.bib import bib_keys  # noqa: E402
from btx.safe import SafeYamlError, lint_tex, safe_repr  # noqa: E402
from btx.config import PALETTES, ConfigError, contrast, contrast_white, doc_class_for, load_config, read_source  # noqa: E402
from btx import srs as srsmod  # noqa: E402
from btx.md2tex import Converter, float_list_warnings, slides_opts, todo_warnings  # noqa: E402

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
    allow_unsafe = "--allow-unsafe-tex" in argv
    argv = [x for x in argv if x != "--allow-unsafe-tex"]
    if len(argv) != 1:
        print("usage: python scripts/check.py <project_dir> [--allow-unsafe-tex]")
        return 2
    project = Path(argv[0]).resolve()
    try:
        cfg = load_config(project, allow_unsafe_tex=allow_unsafe)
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

    srs_ctx = None
    srs_skip = False
    keys = bib_keys(project / cfg.bib) if cfg.bib else set()
    if cfg.type == "srs":
        head("Requirements")
        model = None
        try:
            model = srsmod.load_model(project, cfg.requirements, cfg.id_prefixes)
        except (ConfigError, SafeYamlError) as e:
            out(BAD, safe_repr(e, 300))
            srs_skip = True
        if model is not None:
            for e in model.errors:
                out(BAD, safe_repr(e, 200))
            for w in model.warnings:
                out(WARN, safe_repr(w, 200))
            if model.errors:
                srs_skip = True
            else:
                if not model.warnings:
                    out(OK, f"{', '.join(cfg.requirements)}: ids, prefixes, types and enums valid")
                srs_ctx = srsmod.SrsContext(model, cfg.lang, cfg.revisions, cfg.approvals, cfg.glossary, keys)

    head("Sources")
    for w in cfg.warnings:
        out(WARN, f"document.yaml: {w}")
    labels, refs, cites = set(), [], []
    issues = 0
    prev = 1 if cfg.type in ("slides", "cv") else 0  # heading level carries across files (slides, cv may start at '##')
    items = []
    for rel in cfg.sections + cfg.appendices + ([cfg.preface] if cfg.preface else []):
        try:
            items.append((rel, read_source(project / rel)))
        except ConfigError as e:
            out(BAD, str(e))
    results = []
    if srs_skip:
        out(WARN, "sections not converted: skipped due to errors in requirements")
    else:
        try:
            results = srsmod.convert_all(srs_ctx, items, project, keys, doc_class_for(cfg),
                                         slides=slides_opts(cfg), cv=cfg.type == "cv",
                                         unnumbered={cfg.preface} if cfg.preface else (),
                                         kbd=cfg.type == "manual",
                                         todo="todonotes" in [n for n, _o in cfg.packages])
        except srsmod.ConvertFailure as e:
            out(BAD, str(e))
    texts = dict(items)
    if not srs_skip and results:
        used = set().union(*(c.used_directives for _r, c, _t in results))
        try:
            _a, _c, _g, front = srsmod.render_front(cfg, srs_ctx, used, keys, doc_class_for(cfg))
        except RecursionError:
            front = None
            out(BAD, "document.yaml: abstract or glossary nested too deeply")
        if front is not None:
            for ln, where, tok in front.denied:
                out(BAD, f"document.yaml: unsafe TeX \\{tok} in {where}")
            for ln, msg in front.warnings:
                out(WARN, f"document.yaml: {msg}")
                issues += 1
    if results:
        for w in float_list_warnings(cfg.lof, cfg.lot, results) + todo_warnings(results):
            out(WARN, f"document.yaml: {w}")
            issues += 1
    for rel, conv, _tex in results:
        text = texts[rel]
        labels |= conv.labels | set(re.findall(r"\\label\{([^}]+)\}", text))
        refs += [(rel, ln, k) for ln, k in conv.refs]
        cites += [(rel, ln, k) for ln, k in conv.cites]
        for ln, msg in conv.errors:
            out(BAD, f"{rel}:{ln}: {msg}")
        for ln, where, tok in conv.denied:
            out(BAD, f"{rel}:{ln}: unsafe TeX \\{tok} in {where}")
        seen = {tok for _ln, _w, tok in conv.denied}
        for tok in lint_tex(_tex, conv.raw_latex):
            if tok not in seen:
                out(BAD, f"{rel}: unsafe TeX \\{tok} in the generated TeX (escaping bug or injection)")
        for ln, rid in conv.unknown_refs:
            out(BAD, f"{rel}:{ln}: unknown requirement id @{rid}")
        for ln, msg in conv.warnings:
            if msg.startswith("unknown requirement id"):
                continue
            out(WARN, f"{rel}:{ln}: {msg}")
            issues += 1
        for ln, src, has_alt in conv.images:
            if not has_alt:
                out(WARN, f"{rel}:{ln}: image '{safe_repr(src, 40)}' has no alt text (add a quoted title)")
                issues += 1
        for ln, has_cap in conv.tables:
            if not has_cap:
                out(WARN, f"{rel}:{ln}: table without caption (add 'Table: ...')")
                issues += 1
        lines = text.splitlines()
        for idx, (ln, lvl, title) in enumerate(conv.headings):
            if lvl > prev + 1:
                out(BAD, f"{rel}:{ln}: heading level jump (h{prev} -> h{lvl}): {safe_repr(title, 40)}")
            nxt = conv.headings[idx + 1] if idx + 1 < len(conv.headings) else None
            end = (nxt[0] - 1) if nxt else len(lines)
            body = [l for l in lines[ln:end] if l.strip()]
            if not body and (nxt is None or nxt[1] <= lvl) and not (
                    (cfg.type == "slides" and lvl == 1) or (cfg.type == "cv" and lvl >= 3)):
                out(WARN, f"{rel}:{ln}: empty section '{safe_repr(title, 40)}'")
                issues += 1
            prev = lvl
    for rel, ln, k in refs:
        if k not in labels:
            out(BAD, f"{rel}:{ln}: cross-reference @{safe_repr(k, 40)} has no matching label")
    for rel, ln, k in cites:
        if not cfg.bib:
            out(BAD, f"{rel}:{ln}: citation '{safe_repr(k, 40)}' but no citations.bib configured")
        elif k not in keys:
            out(BAD, f"{rel}:{ln}: citation key '{safe_repr(k, 40)}' not found in {cfg.bib}")
    if cfg.type == "srs":
        head("Requirements analysis")
        if srs_ctx is None or srs_skip:
            out(WARN, "analysis skipped due to errors in requirements")
        else:
            model = srs_ctx.model
            found = srsmod.analyze(model, srs_ctx.rendered_reqs, lang=cfg.lang)
            linked = {x for r in model.reqs for x in r["source"]} | {d for t in model.tests for d in t["verifies"]}
            linked_ids = {t["id"] for t in model.tests} | {x for x in linked if model.kinds().get(x) == "need"}
            for i in sorted(linked_ids - srs_ctx.rendered_other):
                kind = model.kinds().get(i)
                if kind in ("need", "test"):
                    found.append(("!", f"{i}: {kind} is linked but not rendered by a {{={kind}s}} directive"))
            for lvl, msg in found:
                out(BAD if lvl == "x" else WARN, safe_repr(msg, 200))
            tail = "consistent" if not found else "analyzed"
            out(OK, f"{len(model.reqs)} requirement(s), {len(model.needs)} need(s), {len(model.tests)} test(s): {tail}")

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
        s = texlog.parse_log(log, slides=cfg.type == "slides")
        out(OK if s.ok else BAD, f"last build: {'OK' if s.ok else 'FAILED'}, {s.pages} pages")
        for where, msg in s.errors[:3]:
            out(BAD, f"{where}: {msg[:120]}")
        if s.undefined_refs:
            out(BAD, "undefined references: " + ", ".join(sorted(set(s.undefined_refs))[:6]))
        if s.undefined_cites:
            out(BAD, "undefined citations: " + ", ".join(sorted(set(s.undefined_cites))[:6]))
        if s.overfull:
            out(WARN, f"{len(s.overfull)} overfull box(es), worst {s.overfull[0][0]:.1f}pt at {s.overfull[0][1]}")
        if s.overfull_frames:
            out(WARN, f"{len(s.overfull_frames)} overfull frame(s), content taller than the slide: "
                      + texlog.overfull_text(s) + " (split the slide, shorten it or use a smaller image)")
        if s.missing_glyphs:
            out(WARN, "missing glyphs: " + " ".join(s.missing_glyphs[:8]))
        if s.tagging:
            out(WARN, f"{len(s.tagging)} tagging/pdfstandard warning(s): {s.tagging[0][:110]}")
        if s.ok and not (s.errors or s.undefined_refs or s.undefined_cites or s.overfull or s.overfull_frames or s.missing_glyphs or s.tagging):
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
        if cfg.type == "slides" and cfg.engine == "beamer":
            flavours = []
            if cfg.compliance == "archival":
                print(f" {WARN} slides.engine beamer cannot produce PDF/A (the class rejects \\DocumentMetadata): "
                      "archival here means PDF 1.7 with embedded fonts and metadata; validation skipped")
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
