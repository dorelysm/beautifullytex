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
from btx.latexesc import escape, slugify  # noqa: E402
from btx.md2tex import Converter  # noqa: E402
from btx.paths import inside  # noqa: E402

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


def convert_sections(cfg, build_dir: Path):
    """Convert every section to build/content/NN-slug.tex; return (files, warnings)."""
    content = build_dir / "content"
    safe_rmtree(content, cfg.root)
    content.mkdir(parents=True)
    files, warnings = [], []
    for idx, rel in enumerate(cfg.sections, 1):
        conv = Converter("report", project=cfg.root)
        try:
            tex = conv.convert(read_source(cfg.root / rel))
        except ConfigError:
            raise
        except Exception as e:  # noqa: BLE001 - report any converter bug as a clean failure
            raise BuildError(f"{rel}: converter error: {type(e).__name__}: {e}")
        if conv.errors:
            ln, msg = conv.errors[0]
            raise BuildError(f"{rel}:{ln}: {msg}")
        warnings += [f"{rel}:{ln}: {msg}" for ln, msg in conv.warnings]
        slug = slugify(re.sub(r"^\d+[-_ ]*", "", Path(rel).stem), 40)
        name = f"{idx:02d}-{slug}.tex"
        (content / name).write_text(tex, encoding="utf-8", newline="\n")
        files.append(f"build/content/{name}")
    return files, warnings


def render_main(cfg, section_files, build_dir: Path):
    names = [a["name"] for a in cfg.authors]
    affils = []
    for a in cfg.authors:
        if a["affiliation"] and a["affiliation"] not in affils:
            affils.append(a["affiliation"])
    lines = [escape(x) for x in affils]
    emails = [escape(a["email"]) for a in cfg.authors if a["email"]]
    if emails:
        lines.append(", ".join(emails))
    conv = Converter("report", project=cfg.root)
    paras = [p for p in re.split(r"\n\s*\n", cfg.abstract) if p.strip()]
    abstract = " \\par ".join(conv.inline(p.strip()) for p in paras)
    ctx = dict(
        compliance=cfg.compliance, lang=cfg.lang, lang_tag=cfg.lang_tag,
        doc_class="report", palette=cfg.palette, fonts=cfg.fonts,
        citation_style=cfg.citation_style, citation_sorting=cfg.citation_sorting, bib=cfg.bib,
        title=cfg.title, subtitle=cfg.subtitle, subject=cfg.subject,
        author_names=", ".join(names), keywords_str=", ".join(cfg.keywords),
        affils=" \\\\ ".join(lines), date=pretty_date(cfg.date, cfg.lang),
        version=cfg.version, abstract=abstract, toc=cfg.toc,
        section_files=section_files)
    out = make_env().get_template("document.tex.j2").render(**ctx)
    (build_dir / "main.tex").write_text(out, encoding="utf-8", newline="\n")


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
        if cfg.compliance in texdist.PROBE_METADATA and not texdist.probe_documentmetadata(
                texbin, cfg.compliance, build_dir / ".btx-probe"):
            fallback = True
            print(f"✗ compliance '{cfg.compliance}' needs a TeX Live 2026+ kernel: "
                         f"{texdist.describe(texbin)} cannot compile \\DocumentMetadata; "
                         "set BTX_TEXBIN to a TeX Live bin dir. Built with compliance none (untagged)", flush=True)
            cfg.compliance = "none"
        files, conv_warnings = convert_sections(cfg, build_dir)
        render_main(cfg, files, build_dir)
    except (ConfigError, BuildError, ValueError, jinja2.TemplateError, OSError) as e:
        print(f"FAILED: {e}")
        return 2
    code, out = run_latexmk(project, timeout, texbin)
    summ = texlog.parse_log(build_dir / "main.log")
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
            for w in conv_warnings[:5]:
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
