#!/usr/bin/env python3
"""Build a beautifullytex project into a PDF.

Usage: python scripts/build.py <project_dir> [--preview all|1,3-4] [--quiet]
"""
from __future__ import annotations

import argparse
import datetime
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import jinja2  # noqa: E402

from btx import texdist, texlog  # noqa: E402
from btx.config import ConfigError, load_config, read_source  # noqa: E402
from btx.latexesc import escape, escape_url, slugify  # noqa: E402
from btx.md2tex import Converter, LINK_OK_RE, slides_opts  # noqa: E402
from btx.paths import inside  # noqa: E402
from btx import srs as srsmod  # noqa: E402
from btx.bib import bib_keys  # noqa: E402
from btx.safe import safe_repr  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # pragma: no cover
    pass


class BuildError(Exception):
    pass


def safe_rmtree(path: Path, project: Path):
    """Remove a directory only when it is a real directory inside the project."""
    if not path.exists():
        return
    if path.is_symlink() or not path.is_dir() or not inside(path, project):
        raise BuildError(f"{path}: refusing to delete (symlink or outside the project)")
    shutil.rmtree(path)

MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"],
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
           "septiembre", "octubre", "noviembre", "diciembre"],
}


def pretty_date(d: str, lang: str) -> str:
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", d)
    if not m:
        return d
    y, mo, da = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        datetime.date(y, mo, da)
    except ValueError:
        return d
    name = MONTHS[lang][mo - 1]
    return f"{da} de {name} de {y}" if lang == "es" else f"{da} {name} {y}"


def make_env() -> jinja2.Environment:
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(ROOT / "assets" / "templates")),
        block_start_string="\\BLOCK{", block_end_string="}",
        variable_start_string="\\VAR{", variable_end_string="}",
        comment_start_string="\\#{", comment_end_string="}",
        trim_blocks=True, lstrip_blocks=True, autoescape=False,
        undefined=jinja2.StrictUndefined, keep_trailing_newline=True)
    env.filters["tex"] = escape
    return env


def make_srs(cfg):
    """Load requirements for an srs project; None for other types."""
    if cfg.type != "srs":
        return None
    model = srsmod.load_model(cfg.root, cfg.requirements, cfg.id_prefixes)
    if model.errors:
        extra = f" (+{len(model.errors) - 10} more)" if len(model.errors) > 10 else ""
        raise BuildError("requirements: " + "; ".join(model.errors[:10]) + extra)
    bibkeys = bib_keys(cfg.root / cfg.bib) if cfg.bib else set()
    return srsmod.SrsContext(model, cfg.lang, cfg.revisions, cfg.approvals, cfg.glossary, bibkeys)


def doc_class_for(cfg) -> str:
    return "article" if cfg.type == "paper" else "report"


LABELS = {
    "en": {"corr": "Corresponding author", "email": "E-mail", "and": "\\&",
           "addr": "Correspondence concerning this article should be addressed to"},
    "es": {"corr": "Autor de correspondencia", "email": "Correo electrónico", "and": "y",
           "addr": "La correspondencia relativa a este artículo debe dirigirse a"},
}


EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _mail(addr: str, conv=None) -> str:
    if addr and EMAIL_RE.fullmatch(addr) and LINK_OK_RE.match(addr):
        return "\\href{mailto:" + escape_url(addr) + "}{" + escape(addr) + "}"
    if addr and conv is not None:
        conv.warn(0, f"author email {safe_repr(addr, 40)} is not a valid address; shown as plain text")
    return escape(addr)


def _orcid(oid: str, small=True) -> str:
    return "\\href{https://orcid.org/" + oid + "}{" + ("\\footnotesize " if small else "") + oid + "}"


def paper_front(cfg, conv) -> dict:
    """TeX fragments for the paper title block (authors, affiliations, notes). All text is escaped."""
    lab = LABELS[cfg.lang]
    affs = []
    for a in cfg.authors:
        for x in a["affiliations"]:
            if x not in affs:
                affs.append(x)
    multi = len(affs) > 1
    apa = cfg.paper_format == "apa"
    names = []
    for a in cfg.authors:
        marks = []
        if multi and a["affiliations"]:
            marks.append(",".join(str(affs.index(x) + 1) for x in a["affiliations"]))
        if a["corresponding"] and not apa:
            marks.append("*")
        t = escape(a["name"])
        if marks:
            t += "\\textsuperscript{" + ",".join(marks) + "}"
        if a["orcid"] and not apa:
            t += "\\ " + _orcid(a["orcid"])
        names.append(t)
    if apa and len(names) > 1:
        authors = ", ".join(names[:-1]) + (", " if len(names) > 2 and cfg.lang == "en" else " ") + lab["and"] + " " + names[-1]
    else:
        authors = ", ".join(names) if not apa else (names[0] if names else "")
    lines = [("\\textsuperscript{%d}~" % (i + 1) if multi else "") + escape(x) for i, x in enumerate(affs)]
    corr = ""
    flagged = [a for a in cfg.authors if a["corresponding"]]
    if not apa:
        if flagged:
            parts = [escape(a["name"]) + (" (" + _mail(a["email"], conv) + ")" if a["email"] else "") for a in flagged]
            corr = "*~" + lab["corr"] + ": " + "; ".join(parts)
        else:
            mails = [_mail(a["email"], conv) for a in cfg.authors if a["email"]]
            if mails:
                corr = lab["email"] + ": " + ", ".join(mails)
    note = ""
    if apa and cfg.apa_variant == "professional":
        with conv.context("the author note"):
            paras = [conv.inline(p.strip()) for p in re.split(r"\n\s*\n", cfg.author_note) if p.strip()]
        paras += [escape(a["name"]) + " " + _orcid(a["orcid"], small=False) for a in cfg.authors if a["orcid"]]
        if flagged:
            a = flagged[0]
            who = escape(a["name"]) + (", " + escape(a["affiliation"]) if a["affiliation"] else "")
            mail = (", " + _mail(a["email"], conv)) if a["email"] else ""
            paras.append(lab["addr"] + " " + who + mail + ".")
        note = " \\par ".join(paras)
    due = pretty_date(cfg.due_date, cfg.lang) if cfg.due_date else ""
    dm = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", cfg.due_date or "")
    if dm and cfg.lang == "en":   # APA (US) date style: December 1, 2026
        due = f"{MONTHS['en'][int(dm.group(2)) - 1]} {int(dm.group(3))}, {dm.group(1)}"
    head = cfg.running_head or cfg.title[:50]
    return dict(authors_tex=authors, affils=" \\\\ ".join(lines), corr=corr, author_note=note,
                course=escape(cfg.course), instructor=escape(cfg.instructor), due_date=escape(due),
                running_head=escape(head))


def convert_sections(cfg, build_dir: Path, srs=None):
    """Convert every section to build/content/NN-slug.tex.

    Returns ((section_files, appendix_files), warnings, used directives)."""
    content = build_dir / "content"
    safe_rmtree(content, cfg.root)
    content.mkdir(parents=True)
    files, warnings, used = [], [], set()
    items = [(rel, read_source(cfg.root / rel)) for rel in cfg.sections + cfg.appendices]
    bibkeys = bib_keys(cfg.root / cfg.bib) if cfg.bib else set()
    try:
        results = srsmod.convert_all(srs, items, cfg.root, bibkeys, doc_class_for(cfg), slides=slides_opts(cfg))
    except srsmod.ConvertFailure as e:
        raise BuildError(str(e))
    cfg.cites_used = any(conv.cites for _rel, conv, _tex in results)
    unsafe = []
    for idx, (rel, conv, tex) in enumerate(results, 1):
        if conv.errors:
            ln, msg = conv.errors[0]
            raise BuildError(f"{rel}:{ln}: {msg}")
        warnings += [f"{rel}:{ln}: {msg}" for ln, msg in conv.warnings]
        unsafe += [f"unsafe TeX \\{tok} in {where} ({rel}:{ln})" for ln, where, tok in conv.denied]
        used |= conv.used_directives
        slug = slugify(re.sub(r"^\d+[-_ ]*", "", Path(rel).stem), 40)
        name = f"{idx:02d}-{slug}.tex"
        (content / name).write_text(tex, encoding="utf-8", newline="\n")
        files.append(f"build/content/{name}")
    n_main = len(cfg.sections)
    return (files[:n_main], files[n_main:]), unsafe + warnings, used


SLIDE_LABELS = {
    "en": {"contents": "Contents", "references": "References", "thanks": "Thank you"},
    "es": {"contents": "Contenido", "references": "Referencias", "thanks": "Gracias"},
}


def render_slides(cfg, section_files, build_dir: Path):
    """Write build/main.tex for a slides project (template slides.tex.j2)."""
    sections, _apps = section_files
    beamer = cfg.engine == "beamer"
    lab = SLIDE_LABELS[cfg.lang]
    meta = ""
    if not beamer:   # beamer is not compatible with \DocumentMetadata (no tagging, no PDF/A claim)
        if cfg.compliance == "accessible":
            meta = f"\\DocumentMetadata{{lang={cfg.lang_tag}, pdfversion=2.0, pdfstandard={{ua-2,a-4f}}, tagging=on}}"
        elif cfg.compliance == "archival":
            meta = f"\\DocumentMetadata{{lang={cfg.lang_tag}, pdfversion=1.7, pdfstandard=a-2b}}"
        else:
            meta = f"\\DocumentMetadata{{lang={cfg.lang_tag}}}"
    if beamer:
        wide = cfg.aspect == "16:9"   # 4:3 pages are narrower: use a smaller base font
        opts = ["aspectratio=" + ("169" if wide else "43"), "12pt" if wide else "11pt"]
        class_name = "beamer"
    else:
        opts = ["aspect-ratio=" + cfg.aspect, "font-size=" + ("14pt" if cfg.aspect == "16:9" else "11pt"),
                "frame-title-arg"]
        class_name = "ltx-talk"
    if cfg.handout:
        opts.append("handout")
    names = [a["name"] for a in cfg.authors]
    affils = []
    for a in cfg.authors:
        for x in a["affiliations"]:
            if x not in affils:
                affils.append(x)
    short = cfg.title if len(cfg.title) <= 60 else cfg.title[:57].rsplit(" ", 1)[0].rstrip(",;:-") + "..."
    closing = lab["thanks"] if cfg.closing is None else cfg.closing
    ctx = dict(
        doc_metadata=meta, doc_class=class_name, class_opts=",".join(opts), engine=cfg.engine,
        beamer=beamer, notes=cfg.notes if beamer else "none", progress="true" if cfg.progress else "false",
        palette=cfg.palette, fonts=cfg.fonts, lang=cfg.lang, lang_tag=cfg.lang_tag,
        citation_style=cfg.citation_style, citation_sorting=cfg.citation_sorting, bib=cfg.bib,
        title=cfg.title, short_title=short, subtitle=cfg.subtitle, subject=cfg.subject,
        author_names=", ".join(names), authors_tex=escape(", ".join(names)),
        affils=" \\\\ ".join(escape(x) for x in affils),
        keywords_str=", ".join(cfg.keywords), date=pretty_date(cfg.date, cfg.lang),
        long_title=len(cfg.title) > (55 if cfg.aspect == "16:9" else 42),
        toc=cfg.toc, section_files=sections, closing=escape(closing),
        references=bool(cfg.bib and cfg.cites_used),
        lbl_contents=lab["contents"], lbl_references=lab["references"])
    out = make_env().get_template("slides.tex.j2").render(**ctx)
    (build_dir / "main.tex").write_text(out, encoding="utf-8", newline="\n")
    return [], []


def render_main(cfg, section_files, build_dir: Path, srs=None, used=(), doc_class=None):
    """section_files is the (sections, appendices) pair returned by convert_sections."""
    if cfg.type == "slides":
        return render_slides(cfg, section_files, build_dir)
    sections, appendices = section_files
    doc_class = doc_class or doc_class_for(cfg)
    paper = cfg.type == "paper"
    names = [a["name"] for a in cfg.authors]
    affils = []
    for a in cfg.authors:
        if a["affiliation"] and a["affiliation"] not in affils:
            affils.append(a["affiliation"])
    lines = [escape(x) for x in affils]
    emails = [escape(a["email"]) for a in cfg.authors if a["email"]]
    if emails:
        lines.append(", ".join(emails))
    bibkeys = bib_keys(cfg.root / cfg.bib) if cfg.bib else set()
    abstract, control, glossary_block, front = srsmod.render_front(cfg, srs, used, bibkeys, doc_class)
    if paper:
        opts = ("10pt" if cfg.paper_format == "ieee" else "12pt") + ",a4paper"
        if cfg.columns == 2 and cfg.paper_format == "ieee":
            opts += ",twocolumn"
    else:
        opts = "11pt,a4paper"
    ctx = dict(
        compliance=cfg.compliance, lang=cfg.lang, lang_tag=cfg.lang_tag,
        doc_class=doc_class, class_opts=opts, palette=cfg.palette, fonts=cfg.fonts,
        citation_style=cfg.citation_style, citation_sorting=cfg.citation_sorting, bib=cfg.bib,
        title=cfg.title, subtitle=cfg.subtitle, subject=cfg.subject,
        author_names=", ".join(names), authors_tex=escape(", ".join(names)),
        keywords_str=", ".join(cfg.keywords),
        keywords_tex=", ".join(escape(k) for k in cfg.keywords) if cfg.type != "srs" else "",
        affils=" \\\\ ".join(lines), date=pretty_date(cfg.date, cfg.lang),
        version=cfg.version, abstract=abstract, toc=cfg.toc,
        section_files=sections, appendix_files=appendices,
        doc_status=cfg.doc_status, control=control, glossary_block=glossary_block,
        paper=paper, paper_format=cfg.paper_format, apa_variant=cfg.apa_variant, columns=cfg.columns,
        corr="", running_head="", author_note="", course="", instructor="", due_date="")
    if paper:
        ctx.update(paper_front(cfg, front))
    out = make_env().get_template("document.tex.j2").render(**ctx)
    (build_dir / "main.tex").write_text(out, encoding="utf-8", newline="\n")
    unsafe = [f"unsafe TeX \\{tok} in {where} (document.yaml fields)" for _ln, where, tok in front.denied]
    return unsafe, [f"document.yaml: {m}" for _ln, m in front.warnings]


def _join_paths(first: str, old: str) -> str:
    parts = [first] + ([old.rstrip(os.pathsep)] if old.strip(os.pathsep) else [])
    return os.pathsep.join(parts) + os.pathsep  # trailing separator keeps the defaults


def get_openin() -> str:
    raw = os.environ.get("BTX_OPENIN", "p")
    if raw not in ("p", "r"):
        raise BuildError(f"BTX_OPENIN must be 'p' (default) or 'r', got '{raw}'")
    return raw


def latex_env(texbin=None):
    env = texdist.tool_env(texbin)
    env["TEXINPUTS"] = _join_paths((ROOT / "assets" / "tex").as_posix() + "//", env.get("TEXINPUTS", ""))
    env.update(shell_escape="f", openout_any="p", openin_any=get_openin(),
               max_print_line="10000", error_line="254", half_error_line="238")
    return env


def get_timeout() -> int:
    raw = os.environ.get("BTX_TIMEOUT", "300")
    try:
        val = int(raw)
        if val <= 0:
            raise ValueError
    except ValueError:
        raise BuildError(f"BTX_TIMEOUT must be a positive integer (seconds), got '{raw}'")
    return val


def run_latexmk(project: Path, timeout: int, texbin=None):
    exe = texdist.which("latexmk", texbin) or "latexmk"
    cmd = [exe, "-norc", "-lualatex", "-no-shell-escape", "-interaction=nonstopmode",
           "-halt-on-error", "-file-line-error", "-outdir=build", "build/main.tex"]
    kw = texdist.popen_group_kwargs()
    try:
        proc = subprocess.Popen(cmd, cwd=project, env=latex_env(texbin), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", **kw)
    except FileNotFoundError:
        return 127, "latexmk not found on PATH"
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out or ""
    except subprocess.TimeoutExpired:
        problem = texdist.kill_tree(proc)
        try:
            proc.communicate(timeout=15)
        except Exception:  # noqa: BLE001
            pass
        if problem:
            return 124, f"latexmk timed out after {timeout}s; WARNING: {problem}"
        return 124, f"latexmk timed out after {timeout}s (process tree killed)"


def parse_pages(spec: str, total: int):
    if spec == "all":
        return [(1, total)]
    out = []
    for part in spec.split(","):
        part = part.strip()
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not m:
            raise ValueError(f"bad page spec '{part}' (use all or 1,3-4)")
        a = int(m.group(1))
        b = int(m.group(2) or a)
        out.append((max(1, a), min(total, b)))
    return out


def previews(project: Path, spec: str, total: int, texbin=None):
    pdf = project / "build" / "main.pdf"
    outdir = project / "build" / "preview"
    safe_rmtree(outdir, project)
    outdir.mkdir(parents=True)
    exe = texdist.which("pdftoppm", texbin)
    if not exe:
        return [], "pdftoppm not found on PATH; preview skipped"
    for a, b in parse_pages(spec, total):
        try:
            subprocess.run([exe, "-png", "-r", "60", "-f", str(a), "-l", str(b),
                            str(pdf), str(outdir / "page")], check=False,
                           capture_output=True, timeout=120)
        except subprocess.TimeoutExpired:
            return sorted(outdir.glob("page-*.png")), "pdftoppm timed out"
    return sorted(outdir.glob("page-*.png")), ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build a beautifullytex project")
    ap.add_argument("project")
    ap.add_argument("--preview", metavar="PAGES", help="all | 1,3-4 (PNG at 60 dpi in build/preview)")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--allow-untagged", action="store_true",
                    help="exit 0 even when the build fell back to an untagged PDF")
    a = ap.parse_args(argv)
    project = Path(a.project).resolve()
    build_dir = project / "build"
    try:
        timeout = get_timeout()
        get_openin()
        cfg = load_config(project)
        if build_dir.is_symlink() or (build_dir.exists() and not inside(build_dir, project)):
            raise BuildError(f"{build_dir}: build/ is a symlink or points outside the project; refusing to build")
        build_dir.mkdir(exist_ok=True)
        pdf_out = project / f"{slugify(cfg.title)}.pdf"
        if pdf_out.is_symlink():
            raise BuildError(f"{pdf_out}: output path is a symlink; refusing to write")
        for stale in ("main.log", "main.pdf", "main.blg", "main.fdb_latexmk"):
            (build_dir / stale).unlink(missing_ok=True)
        texbin, _src = texdist.find_texbin()
        fallback = False
        uses_metadata = not (cfg.type == "slides" and cfg.engine == "beamer")   # beamer rejects \DocumentMetadata
        if (uses_metadata and cfg.compliance in texdist.PROBE_METADATA and not texdist.probe_documentmetadata(
                texbin, cfg.compliance, build_dir / ".btx-probe")):
            if cfg.type == "slides":
                raise BuildError("slides.engine ltx-talk needs a TeX Live 2026+ kernel "
                                 f"({texdist.describe(texbin)} cannot compile \\DocumentMetadata); "
                                 "set BTX_TEXBIN to a TeX Live bin dir, or use slides.engine: beamer")
            fallback = True
            print(f"✗ compliance '{cfg.compliance}' needs a TeX Live 2026+ kernel: "
                         f"{texdist.describe(texbin)} cannot compile \\DocumentMetadata; "
                         "set BTX_TEXBIN to a TeX Live bin dir. Built with compliance none (untagged)", flush=True)
            cfg.compliance = "none"
        srs = make_srs(cfg)
        files, conv_warnings, used = convert_sections(cfg, build_dir, srs)
        conv_warnings = [f"document.yaml: {w}" for w in cfg.warnings] + conv_warnings
        if srs is not None:
            conv_warnings += [f"requirements: {w}" for w in srs.model.warnings]
            found = srsmod.analyze(srs.model, srs.rendered_reqs, lang=cfg.lang)
            conv_warnings += [f"requirements: {m}" for lvl, m in found if lvl == "!" and "not rendered" in m]
            fatal = [m for lvl, m in found if lvl == "x"]
            if fatal:
                print(f"FAILED: requirements have {len(fatal)} error(s):")
                for m in fatal[:10]:
                    print(f"  \u2717 {safe_repr(m, 160)}")
                if len(fatal) > 10:
                    print(f"  (+{len(fatal) - 10} more)")
                return 1
        front_unsafe, front_warn = render_main(cfg, files, build_dir, srs, used)
        conv_warnings = front_unsafe + conv_warnings + front_warn
    except (ConfigError, BuildError, ValueError, RecursionError, jinja2.TemplateError, OSError) as e:
        print(f"FAILED: {safe_repr(e, 600)}")
        return 2
    code, out = run_latexmk(project, timeout, texbin)
    summ = texlog.parse_log(build_dir / "main.log", slides=cfg.type == "slides")
    biber = texlog.parse_blg(build_dir / "main.blg")
    ok = summ.ok and code == 0 and (build_dir / "main.pdf").is_file()
    if not (build_dir / "main.log").is_file() or (not ok and not summ.errors):
        tail = [l for l in out.splitlines() if l.strip()][-8:]
        summ.errors.append(("latexmk", " | ".join(tail)[:300] or f"exit code {code}"))
    summ.ok = ok
    if ok:
        try:
            shutil.copyfile(build_dir / "main.pdf", pdf_out)
        except OSError as e:
            print(f"FAILED: cannot write {pdf_out}: {e.strerror or e} (is it open in a PDF viewer?)")
            return 1
    word = texlog.status_word(summ, biber)
    if ok and fallback and word == "OK":
        word = "OK (with warnings)"
    if a.quiet:
        print(f"{word} pages={summ.pages}" + (f" pdf={pdf_out}" if ok else ""))
        for l in texlog.warning_lines(summ, biber):
            print(l)
        if not ok:
            for where, msg in summ.errors[:2]:
                print(f"ERR {where}: {msg[:150]}")
    else:
        print(f"tex: {texdist.describe(texbin)}")
        for l in texlog.format_summary(summ, biber):
            print(l.replace("status: OK  ", "status: " + word + "  ", 1) if l.startswith("status: OK  ") else l)
        if conv_warnings:
            print(f"converter warnings: {len(conv_warnings)}")
            for w in conv_warnings[:8]:
                print(f"  {w}")
        if ok:
            print(f"pdf: {pdf_out}")
    if ok and a.preview:
        try:
            pngs, note = previews(project, a.preview, summ.pages, texbin)
            if note:
                print(note)
            for p in pngs:
                print(f"preview: {p}")
        except (ValueError, BuildError) as e:
            print(f"preview: {e}")
    if not ok:
        return 1
    return 3 if fallback and not a.allow_untagged else 0


if __name__ == "__main__":
    sys.exit(main())
