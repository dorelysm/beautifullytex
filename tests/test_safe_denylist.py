"""Regression tests for the deny-list (safe.py), md2tex scan, MAIN_OWN_LINE_RE, kbd, _same_file, markboth.

Run: python -m pytest tests/test_safe_denylist.py -q
"""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402
from btx import config, safe, texdist  # noqa: E402
from btx.config import load_config  # noqa: E402
from btx.md2tex import Converter  # noqa: E402

# Flagged by deny_tokens and by the Converter scan (math and {=latex}).
GENERAL = [r"\csuse{directlua}{x}", r"\csletcs{a}{b}", r"\expandcsonce\x", r"\readline16 to \x",
           r"\pdffiledump{0}{9}{x}", r"\luaescapestring{x}", r"\begin{directlua}{x}", r"\begin { input }{x}",
           r"\RequirePackageWithOptions{x}", r"\LoadClass{x}", r"\usetikzlibrary{x}", r"\includepdf{x}",
           r"\@@write", r"\protected@write", r"\string", r"\lowercase"]
# Only dangerous inside math.
MATH_ONLY = [r"\href{run:x}{y}", r"\includegraphics{x}", r"\begin{foo}x\end{foo}"]
ALLOWED = [r"\csc x", r"\csch x", r"\begin{pmatrix}a\end{pmatrix}", r"\begin{aligned}a\end{aligned}",
           r"\begin{cases}a\end{cases}", r"\frac{a}{b}", r"\sqrt{x}", r"\sum_i x", r"\int x", r"\alpha",
           r"\mathbf{x}", r"\text{hi}", r"\operatorname{f}(x)", r"\left( x \right)"]


def denied(text, **kw):
    c = Converter("report", **kw)
    c.convert(text)
    return c.denied


def project(tmp_path, yaml_text, body="# A\n\nText.\n"):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "document.yaml").write_text(yaml_text, encoding="utf-8")
    (tmp_path / "content").mkdir(exist_ok=True)
    (tmp_path / "content" / "01-a.md").write_text(body, encoding="utf-8")
    return tmp_path


def render(proj):
    cfg = load_config(proj)
    bd = Path(proj) / "build"
    bd.mkdir(exist_ok=True)
    files, _w, used = build.convert_sections(cfg, bd, build.make_srs(cfg))
    build.render_main(cfg, files, bd, None, used)
    return (bd / "main.tex").read_text(encoding="utf-8")


# ---------------------------------------------------------------- safe.py
@pytest.mark.parametrize("snip", GENERAL)
def test_deny_tokens_flags(snip):
    assert safe.deny_tokens(snip)


@pytest.mark.parametrize("snip", GENERAL + MATH_ONLY)
def test_deny_in_math_flags(snip):
    assert safe.deny_in_math("a $" + snip + "$ b")


@pytest.mark.parametrize("snip", MATH_ONLY)
def test_math_only_tokens(snip):
    assert safe.deny_math_tokens(snip)
    assert not safe.deny_tokens(snip)


def test_filecontents_star_env_flagged():
    assert safe.deny_tokens("\\begin{filecontents*}{a}x\\end{filecontents*}")


@pytest.mark.parametrize("snip", ALLOWED)
def test_allowed_math_not_flagged(snip):
    assert safe.deny_tokens(snip) == []
    assert safe.deny_math_tokens(snip) == []
    assert safe.deny_in_math("a $" + snip + "$ b") == []


def test_csvreader_not_flagged():
    assert safe.deny_tokens("\\csvreader{x}{}{}") == []
    assert denied("```{=latex}\n\\csvreader{x}{}{}\n```\n") == []


def test_escaped_directlua_not_flagged_in_text_and_code():
    assert safe.lint_tex("\\textbackslash{}directlua and \\textbackslash{}begin\\{directlua\\}") == []
    assert denied("Use `\\directlua` and `\\begin{directlua}` here.\n") == []
    assert denied("```\n\\directlua{x}\n\\begin{directlua}\n```\n") == []


# ---------------------------------------------------------------- Converter scan
@pytest.mark.parametrize("snip", GENERAL + MATH_ONLY)
def test_converter_scans_inline_math(snip):
    assert denied("Text $" + snip + "$ end.\n")


@pytest.mark.parametrize("snip", GENERAL + MATH_ONLY)
def test_converter_scans_display_math(snip):
    assert denied("$$\n" + snip + "\n$$\n")


@pytest.mark.parametrize("snip", GENERAL)
def test_converter_scans_raw_latex_block(snip):
    assert denied("```{=latex}\n" + snip + "\n```\n")


def test_converter_raw_filecontents_star():
    assert denied("```{=latex}\n\\begin{filecontents*}{a}x\\end{filecontents*}\n```\n")


@pytest.mark.parametrize("snip", ALLOWED)
def test_converter_allows_math(snip):
    assert denied("Text $" + snip + "$ end.\n") == []


# ---------------------------------------------------------------- build gate
@pytest.mark.parametrize("snip", GENERAL + MATH_ONLY)
def test_build_gate_math(tmp_path, snip, capsys, monkeypatch):
    p = project(tmp_path, 'type: report\ntitle: "T"\n', "# A\n\nx $" + snip + "$ y\n")
    monkeypatch.setattr(texdist, "find_texbin", lambda: (None, "path"))
    monkeypatch.setattr(texdist, "probe_documentmetadata", lambda *a, **k: True)

    def boom(*a, **k):
        raise AssertionError("latexmk must not run")
    monkeypatch.setattr(build, "run_latexmk", boom)
    assert build.main([str(p)]) == 2
    assert "unsafe TeX" in capsys.readouterr().out


# ---------------------------------------------------------------- MAIN_OWN_LINE_RE
YAMLS = {
    "report": 'type: report\ntitle: "T"\n',
    "book": 'type: book\ntitle: "T"\n',
    "cv": 'type: cv\ncv:\n  name: "Alex"\n',
    "slides": 'type: slides\ntitle: "T"\n',
}


@pytest.mark.parametrize("typ", list(YAMLS))
def test_main_own_line_re_matches_generated(tmp_path, typ):
    out = render(project(tmp_path, YAMLS[typ]))
    lines = [l.strip() for l in out.split("\n")
             if l.strip().startswith(("\\documentclass", "\\usepackage[palette"))]
    assert any(l.startswith("\\documentclass") for l in lines)
    assert any(l.startswith("\\usepackage") for l in lines)
    for l in lines:
        # render_slides never lints main.tex, and its ltx-talk options contain ':' (aspect-ratio=16:9), which
        # the documentclass branch of MAIN_OWN_LINE_RE does not accept; harmless, so only usepackage is checked.
        if typ == "slides" and l.startswith("\\documentclass"):
            continue
        assert build.MAIN_OWN_LINE_RE.match(l), l
    for l in out.split("\n"):
        if l.strip().startswith("\\input{build/content/"):
            assert build.MAIN_OWN_LINE_RE.match(l.strip()), l


@pytest.mark.parametrize("bad", [
    r"\documentclass[x=\directlua{}]{report}",
    r"\documentclass[a4paper]{report}\directlua{x}",
    r"\usepackage[palette=a,fonts=b,lang=c,citestyle=d,sorting=e,x=\directlua{}]{beautifullytex}",
    r"\usepackage[palette=a,fonts=b,lang=c,citestyle=d,sorting=e,engine=f,progress=g,x=\directlua{}]{beautifullyslides}",
    r"\usepackage[palette=a,fonts=b,lang=c,citestyle=d,sorting=e]{beautifullytex}\write18{x}",
    r"\input{build/content/../../x.tex}",
    r"\input{/etc/passwd}",
])
def test_main_own_line_re_rejects_variants(bad):
    assert not build.MAIN_OWN_LINE_RE.match(bad)


# ---------------------------------------------------------------- kbd
def kc(text):
    c = Converter("report", kbd=True)
    return c.convert(text), c


def test_kbd_ctrl_at():
    out, _ = kc("Press [[Ctrl+@]].")
    assert r"\btxkbd{Ctrl}+\btxkbd{@}" in out


def test_kbd_caret_is_key():
    out, _ = kc("Press [[^]].")
    assert r"\btxkbd{" in out and "circum" in out


def test_kbd_footnote_shaped_stays_text():
    out, c = kc("See [[^note]] here.")
    assert r"\btxkbd" not in out
    assert not any("key/menu" in m for _, m in c.warnings)   # only the undefined-footnote warning


def test_kbd_citation_shaped_not_key():
    out, _ = kc("See [[@key]] here.")
    assert r"\btxkbd" not in out


# ---------------------------------------------------------------- _same_file
def test_same_file_casefold_only_on_nt(tmp_path, monkeypatch):
    # non-existent files: resolve() must not canonicalize the case on Windows
    monkeypatch.setattr(config.os.path, "normcase", lambda s: s)   # isolate the explicit casefold
    monkeypatch.setattr(os, "name", "nt")
    assert config._same_file(tmp_path, "a.md", "A.MD")
    monkeypatch.setattr(os, "name", "posix")
    assert not config._same_file(tmp_path, "a.md", "A.MD")
    assert config._same_file(tmp_path, "a.md", "./a.md")


# ---------------------------------------------------------------- markboth
def test_markboth_unnumbered_chapter():
    out = Converter("report", unnumbered=True).convert("# Preface\n\nHi.\n")
    assert r"\chapter*{Preface}" in out
    assert r"\markboth{Preface}{Preface}" in out


def test_markboth_with_inline_code_title():
    out = Converter("report", unnumbered=True).convert("# The `foo` tool\n\nHi.\n")
    assert r"\chapter*{The " in out
    i = out.index(r"\markboth{")
    assert out[i:].startswith(r"\markboth{The ") and "foo" in out[i:i + 120]


def test_markboth_not_for_numbered_or_sections():
    assert r"\markboth" not in Converter("report").convert("# A\n")
    out = Converter("report", unnumbered=True).convert("# A\n\n## B\n")
    assert out.count(r"\markboth") == 1   # the chapter only, not the \section*


# ---------------------------------------------------------------- round 2: new tokens
NEW_FLAGGED = [r"\UseName{input}{x}", r"\ExpandArgs{x}", r"\NewCommandCopy{a}{b}", r"\IfFileExists{x}{}{}",
               r"\InputIfFileExists{x}{}{}", r"\lstset{escapeinside={(*}{*)}}", r"\lstdefinestyle{a}{}",
               r"\pgfkeys{x}", r"\tikzset{x}", r"\AtBeginDocument{x}", r"\AddToHook{x}{y}"]
BAD_BEGIN = [r"\begin{\a\b}", r"\begin\x", r"\begin{\expanded{a}}"]
LET_BEGIN = [r"\let\b\begin", r"\let\b=\begin"]


@pytest.mark.parametrize("snip", NEW_FLAGGED)
def test_new_tokens_flagged(snip):
    assert safe.deny_tokens(snip)
    assert safe.deny_in_math("a $" + snip + "$ b")
    assert denied("```{=latex}\n" + snip + "\n```\n")


@pytest.mark.parametrize("snip", BAD_BEGIN)
def test_dynamic_begin_flagged(snip):
    assert "begin/end" in safe.deny_tokens(snip)
    assert "begin/end" in safe.deny_tokens(r"\end" + snip[len(r"\begin"):])
    assert safe.deny_in_math("a $" + snip + "$ b")


@pytest.mark.parametrize("snip", LET_BEGIN)
def test_let_begin_flagged(snip):
    assert "let-begin" in safe.deny_tokens(snip)
    assert "let-begin" in safe.deny_tokens(snip.replace("begin", "end"))


@pytest.mark.parametrize("env", ["flalign", "flalign*", "alignat", "multlined", "rcases", "pmatrix*",
                                 "dcases*", "numcases"])
def test_new_math_envs_allowed(env):
    body = r"\begin{" + env + r"}a\end{" + env + "}"
    assert safe.deny_math_tokens(body) == []
    assert safe.deny_tokens(body) == []
    assert safe.deny_in_math("a $" + body + "$ b") == []
    assert denied("Text $" + body + "$ end.\n") == []


def test_plain_begin_end_not_flagged_as_dynamic():
    assert safe.deny_tokens(r"\begin{center}x\end{center}") == []


# ---------------------------------------------------------------- timing regressions
def _fast(fn, *a):
    import time
    t = time.perf_counter()
    fn(*a)
    assert time.perf_counter() - t < 1.0


@pytest.mark.parametrize("text", [r"\begin{" + " " * 100000, r"\let\a" + " " * 100000],
                         ids=["begin-spaces", "let-spaces"])
def test_deny_functions_linear_time(text):
    _fast(safe.deny_tokens, text)
    _fast(safe.deny_math_tokens, text)


def test_lint_tex_unterminated_listings_fast():
    _fast(safe.lint_tex, r"\begin{lstlisting}" * 10000)


def test_split_pipes_backticks_fast():
    from btx.md2tex import split_pipes
    _fast(split_pipes, "`" * 100000)


# ---------------------------------------------------------------- .sty lstset hardening
@pytest.mark.parametrize("sty", ["beautifullytex.sty", "beautifullyslides.sty"])
def test_sty_lstset_disables_escapes(sty):
    text = (ROOT / "assets" / "tex" / sty).read_text(encoding="utf-8")
    i = text.index(r"\lstset{")
    j = text.index("\n\n", i) if "\n\n" in text[i:] else len(text)
    block = text[i:j]
    flat = "".join(block.split())
    for opt in ("escapechar={}", "escapeinside={}", "mathescape=false", "texcl=false"):
        assert opt in flat, (sty, opt)
