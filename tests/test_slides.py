"""Tests for phase 4: slides type (config), md2tex slides mode, new.py, render, texlog.

Run: python -m pytest tests/test_slides.py -q
"""
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402
from btx import texlog  # noqa: E402
from btx.config import ConfigError, load_config  # noqa: E402
from btx.md2tex import Converter, SlidesOpts  # noqa: E402

EXAMPLES = ROOT / "examples"


# ---------------------------------------------------------------- helpers
def project(tmp_path, yaml_text, files=("content/01-a.md",)):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "document.yaml").write_text(yaml_text, encoding="utf-8")
    for f in files:
        p = tmp_path / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# Intro\n\n## Hi\n\nText.\n", encoding="utf-8")
    return tmp_path


def slides_yaml(slides="", extra="", typ="slides"):
    block = "slides:\n" + "".join(f"  {l}\n" for l in slides.strip().splitlines()) if slides.strip() else ""
    return f'type: {typ}\ntitle: "T"\n{block}{extra}'


def cfg_of(tmp_path, **kw):
    return load_config(project(tmp_path, slides_yaml(**kw)))


def fails(tmp_path, match, **kw):
    with pytest.raises(ConfigError, match=match) as ei:
        cfg_of(tmp_path, **kw)
    return ei.value


def conv(text, engine="ltx-talk", handout=False, section_slides=True):
    c = Converter("article", slides=SlidesOpts(engine=engine, handout=handout, section_slides=section_slides))
    return c.convert(text), c


def warned(c, frag):
    return any(frag in m for _, m in c.warnings)


def errored(c, frag):
    return any(frag in m for _, m in c.errors)


# ---------------------------------------------------------------- config
def test_defaults(tmp_path):
    c = cfg_of(tmp_path)
    assert (c.type, c.engine, c.aspect) == ("slides", "ltx-talk", "16:9")
    assert (c.section_slides, c.progress, c.handout, c.notes) == (True, True, False, "none")
    assert c.closing is None
    assert c.toc is False
    assert c.compliance == "accessible"


def test_beamer_defaults_archival(tmp_path):
    c = cfg_of(tmp_path, slides="engine: beamer")
    assert c.engine == "beamer" and c.compliance == "archival"


def test_beamer_with_accessible_errors(tmp_path):
    fails(tmp_path, "accessible", slides="engine: beamer", extra="compliance: accessible\n")


def test_beamer_with_none_ok(tmp_path):
    assert cfg_of(tmp_path, slides="engine: beamer", extra="compliance: none\n").compliance == "none"


@pytest.mark.parametrize("asp", ['"16:9"', '"4:3"', "16:9", "4:3"])
def test_aspect_quoted_and_unquoted(tmp_path, asp):
    c = cfg_of(tmp_path, slides=f"aspect: {asp}")
    assert c.aspect == asp.strip('"')


@pytest.mark.parametrize("slides,key", [
    ("engine: powerpoint", "slides.engine"),
    ("aspect: '21:9'", "slides.aspect"),
    ("aspect: 5", "slides.aspect"),
    ("notes: loud", "slides.notes"),
    ("section_slides: yes please", "slides.section_slides"),
    ("progress: 1", "slides.progress"),
    ("handout: maybe", "slides.handout"),
])
def test_invalid_values_clear_error(tmp_path, slides, key):
    e = fails(tmp_path, key, slides=slides)
    assert key in str(e)


def test_invalid_enum_lists_options(tmp_path):
    e = fails(tmp_path, "slides.engine", slides="engine: x")
    assert "invalid" in str(e) and "options" in str(e)


def test_bool_options(tmp_path):
    c = cfg_of(tmp_path, slides="section_slides: false\nprogress: false\nhandout: true")
    assert (c.section_slides, c.progress, c.handout) == (False, False, True)


def test_unknown_slides_key(tmp_path):
    fails(tmp_path, "unknown key", slides="colour: red")


def test_slides_not_mapping(tmp_path):
    p = project(tmp_path, 'type: slides\ntitle: "T"\nslides: [a]\n')
    with pytest.raises(ConfigError, match="mapping"):
        load_config(p)


@pytest.mark.parametrize("notes", ["show", "only"])
def test_notes_ltx_talk_warns(tmp_path, notes):
    c = cfg_of(tmp_path, slides=f"notes: {notes}")
    assert c.notes == notes
    assert any("slides.notes" in w for w in c.warnings)


def test_notes_beamer_no_warning(tmp_path):
    c = cfg_of(tmp_path, slides="engine: beamer\nnotes: show")
    assert not any("slides.notes" in w for w in c.warnings)


def test_notes_none_ltx_no_warning(tmp_path):
    assert not any("slides.notes" in w for w in cfg_of(tmp_path).warnings)


def test_closing_values(tmp_path):
    assert cfg_of(tmp_path, slides='closing: "Questions?"').closing == "Questions?"
    assert cfg_of(tmp_path / "e", slides='closing: ""').closing == ""


def test_closing_too_long(tmp_path):
    fails(tmp_path, "at most", slides="closing: " + "x" * 500)


@pytest.mark.parametrize("typ", ["report", "paper", "srs"])
def test_slides_key_rejected_for_other_types(tmp_path, typ):
    p = project(tmp_path, slides_yaml(slides="engine: beamer", typ=typ))
    with pytest.raises(ConfigError, match="only valid for type slides"):
        load_config(p)


def test_paper_key_rejected_for_slides(tmp_path):
    p = project(tmp_path, slides_yaml(extra="paper:\n  format: ieee\n"))
    with pytest.raises(ConfigError, match="only valid for type paper"):
        load_config(p)


def test_srs_keys_rejected_for_slides(tmp_path):
    p = project(tmp_path, slides_yaml(extra="doc_status: draft\n"))
    with pytest.raises(ConfigError, match="only valid for type srs"):
        load_config(p)


def test_appendices_rejected_for_slides(tmp_path):
    p = project(tmp_path, slides_yaml(extra="appendices: [content/01-a.md]\n"))
    with pytest.raises(ConfigError, match="appendices"):
        load_config(p)


def test_toc_true_allowed(tmp_path):
    assert load_config(project(tmp_path, slides_yaml(extra="toc: true\n"))).toc is True


def test_abstract_warns(tmp_path):
    c = load_config(project(tmp_path, slides_yaml(extra='abstract: "A"\n')))
    assert any("abstract" in w for w in c.warnings)


# ---------------------------------------------------------------- md2tex: structure
def test_section_divider_and_frame():
    tex, c = conv("# Part\n\n## Slide\n\nHello\n")
    assert "\\section{Part}" in tex and "\\btxsectionslide{Part}" in tex
    assert "\\begin{frame}{Slide}" in tex and "Hello" in tex and "\\end{frame}" in tex
    assert not c.errors and not c.warnings


def test_section_slides_off():
    tex, _ = conv("# Part\n\n## Slide\n\nHi\n", section_slides=False)
    assert "\\section{Part}" in tex and "btxsectionslide" not in tex


def test_beamer_frame_syntax():
    tex, _ = conv("## Slide\n\nHi\n", engine="beamer")
    assert "\\begin{frame}[t]{Slide}" in tex


def test_untitled_frame_from_rule():
    tex, c = conv("## A\n\none\n\n---\n\ntwo\n")
    assert tex.count("\\begin{frame}") == 2
    assert "\\begin{frame}{}" in tex
    assert not c.warnings


def test_untitled_frame_beamer_has_no_title_arg():
    tex, _ = conv("## A\n\none\n\n---\n\ntwo\n", engine="beamer")
    assert "\\begin{frame}[t]\n" in tex


def test_stray_text_warns():
    tex, c = conv("stray words\n\n## A\n\nx\n")
    assert warned(c, "untitled slide")
    assert tex.count("\\begin{frame}") == 2


def test_stray_text_after_section_warns():
    _, c = conv("# S\n\nstray\n\n## A\n\nx\n")
    assert warned(c, "after a '# section'")


def test_pause_marker():
    tex, _ = conv("## A\n\none\n\n<!-- pause -->\n\ntwo\n")
    assert "\\pause" in tex


def test_pause_dropped_in_handout():
    tex, _ = conv("## A\n\none\n\n<!-- pause -->\n\ntwo\n", handout=True)
    assert "\\pause" not in tex and "one" in tex and "two" in tex


def test_incremental_list():
    tex, c = conv("## A\n\n<!-- incremental -->\n- a\n- b\n")
    assert "[<+->]" in tex and not c.warnings


def test_incremental_list_handout_drops_overlay():
    tex, _ = conv("## A\n\n<!-- incremental -->\n- a\n- b\n", handout=True)
    assert "<+->" not in tex and "\\item" in tex


def test_plain_list_has_no_overlay():
    tex, _ = conv("## A\n\n- a\n- b\n")
    assert "<+->" not in tex


def test_incremental_without_list_warns():
    _, c = conv("## A\n\n<!-- incremental -->\n\nplain text\n")
    assert warned(c, "must be directly followed by a list")


def test_comments_stripped():
    tex, _ = conv("## A\n\nvisible <!-- hidden --> text\n")
    assert "hidden" not in tex


# ---------------------------------------------------------------- md2tex: columns / notes
COLS = "## A\n\n::: columns\n::: column {width=40%}\nLeft\n:::\n::: column\nRight\n:::\n:::\n"


def test_columns():
    tex, c = conv(COLS)
    assert "\\begin{columns}" in tex and "\\end{columns}" in tex
    assert tex.count("\\begin{column}") == 2
    assert "\\begin{column}{0.4\\linewidth}" in tex
    assert "Left" in tex and "Right" in tex
    assert not c.errors and not c.warnings


def test_columns_free_width_shared():
    tex, _ = conv("## A\n\n::: columns\n::: column\nL\n:::\n::: column\nR\n:::\n:::\n")
    assert tex.count("\\begin{column}{0.48\\linewidth}") == 2


def test_columns_width_fraction():
    tex, _ = conv("## A\n\n::: columns\n::: column {width=0.3}\nL\n:::\n::: column\nR\n:::\n:::\n")
    assert "\\begin{column}{0.3\\linewidth}" in tex


def test_too_many_columns():
    cols = "::: column\nx\n:::\n" * 5
    _, c = conv(f"## A\n\n::: columns\n{cols}:::\n")
    assert errored(c, "too many columns")


def test_four_columns_ok():
    cols = "::: column\nx\n:::\n" * 4
    _, c = conv(f"## A\n\n::: columns\n{cols}:::\n")
    assert not c.errors


def test_widths_over_100_warn():
    _, c = conv("## A\n\n::: columns\n::: column {width=70%}\nL\n:::\n::: column {width=60%}\nR\n:::\n:::\n")
    assert warned(c, "more than 100%")


def test_invalid_width_warns():
    _, c = conv("## A\n\n::: columns\n::: column {width=abc}\nL\n:::\n:::\n")
    assert warned(c, "invalid column width")


def test_unclosed_div_error():
    _, c = conv("## A\n\n::: columns\n::: column\nL\n:::\n")
    assert c.errors


def test_unclosed_column_error():
    _, c = conv("## A\n\n::: columns\n::: column\nL\n")
    assert errored(c, "unclosed")


def test_unknown_div_warns_keeps_content():
    tex, c = conv("## A\n\n::: weird\nkept text\n:::\n")
    assert warned(c, "unknown block") and "kept text" in tex


def test_stray_closing_fence_warns():
    _, c = conv("## A\n\n:::\n")
    assert warned(c, "closes nothing")


def test_column_outside_columns_errors():
    _, c = conv("## A\n\n::: column\nx\n:::\n")
    assert errored(c, "must be inside")


def test_columns_without_column_errors():
    _, c = conv("## A\n\n::: columns\n:::\n")
    assert errored(c, "at least one")


def test_columns_nested_in_column_errors():
    inner = "::: columns\n::: column\nx\n:::\n:::\n"
    _, c = conv(f"## A\n\n::: columns\n::: column\n{inner}:::\n:::\n")
    assert errored(c, "cannot be nested")


def test_div_depth_cap():
    text = "## A\n\n" + "::: weird\n" * 6 + "x\n" + ":::\n" * 6
    _, c = conv(text)
    assert errored(c, "nested too deeply")


def test_notes_beamer():
    tex, c = conv("## A\n\nbody\n\n::: notes\nsay this\n:::\n", engine="beamer")
    assert "\\note{" in tex and "say this" in tex and not c.warnings


def test_notes_ltx_talk_dropped_with_warning():
    tex, c = conv("## A\n\nbody\n\n::: notes\nsay this\n:::\n")
    assert "say this" not in tex and "\\note" not in tex
    assert warned(c, "speaker notes")


# ---------------------------------------------------------------- md2tex: code
CODE = "## A\n\n```python\nprint(1)\n```\n"


def test_code_beamer_fragile():
    tex, _ = conv(CODE, engine="beamer")
    assert "\\begin{frame}[t,fragile]{A}" in tex
    assert "\\begin{lstlisting}[language=Python]" in tex


def test_code_ltx_talk_frame_star():
    tex, _ = conv(CODE)
    assert "\\begin{frame*}{A}" in tex and "\\end{frame*}" in tex


def test_no_code_no_fragile():
    tex, _ = conv("## A\n\nplain\n", engine="beamer")
    assert "fragile" not in tex
    tex, _ = conv("## A\n\nplain\n")
    assert "frame*" not in tex


def test_fence_with_structure_not_parsed():
    text = "## A\n\n```md\n---\n# H\n## H2\n::: columns\n:::\n```\n\nafter\n"
    tex, c = conv(text)
    assert tex.count("\\begin{frame") == 1
    assert "\\begin{columns}" not in tex and "\\section" not in tex
    assert "# H" in tex and "::: columns" in tex
    assert not c.errors


def test_fence_with_structure_not_parsed_beamer():
    tex, c = conv("## A\n\n~~~\n---\n# no\n:::\n~~~\n", engine="beamer")
    assert tex.count("\\begin{frame}") == 1 and not c.errors


def test_raw_latex_verb_makes_fragile():
    tex, _ = conv("## A\n\n```{=latex}\n\\verb|x|\n```\n", engine="beamer")
    assert "fragile" in tex


def test_fence_inside_column_makes_frame_fragile():
    tex, _ = conv("## A\n\n::: columns\n::: column\n```\ncode\n```\n:::\n:::\n", engine="beamer")
    assert "fragile" in tex


# ---------------------------------------------------------------- md2tex: images / tables / cites
def test_image_fit_options():
    tex, _ = conv("## A\n\n![cap](figures/x.png){width=50%}\n")
    assert "keepaspectratio" in tex and "height=0.7\\textheight" in tex
    assert "width=0.5\\linewidth" in tex
    assert "\\btxslidecaption{cap}" in tex and "\\begin{figure}" not in tex


def test_image_label_ignored_warning():
    _, c = conv("## A\n\n![cap](figures/x.png){#fig:x}\n")
    assert warned(c, "figure label")


def test_table_no_longtable_and_row_warning():
    rows = "\n".join(f"| {i} | v{i} |" for i in range(12))
    tex, c = conv(f"## A\n\n| a | b |\n|---|---|\n{rows}\n")
    assert "longtable" not in tex and "xltabular" not in tex
    assert "\\begin{tabular}" in tex
    assert warned(c, "may not fit on one slide")


def test_small_table_no_warning():
    tex, c = conv("## A\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
    assert "\\begin{tabular}" in tex and not c.warnings


def test_table_ten_rows_no_warning():
    rows = "\n".join(f"| {i} | v{i} |" for i in range(10))
    _, c = conv(f"## A\n\n| a | b |\n|---|---|\n{rows}\n")
    assert not warned(c, "may not fit")


def test_table_label_ignored_warning():
    _, c = conv("## A\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\nTable: Cap {#tbl:x}\n")
    assert warned(c, "table label")


def test_citations_in_slides():
    c = Converter("article", slides=SlidesOpts(), bibkeys={"topp1980", "m2"})
    tex = c.convert("## A\n\nSee [@topp1980; @m2].\n")
    assert "\\parencite{topp1980,m2}" in tex
    assert [k for _, k in c.cites] == ["topp1980", "m2"]
    assert not c.warnings


def test_no_citations_no_cites():
    _, c = conv("## A\n\nNothing\n")
    assert not c.cites


def test_too_many_slides_error():
    _, c = conv("\n".join(f"## S{i}\n\nx\n" for i in range(402)))
    assert errored(c, "too many slides")


# ---------------------------------------------------------------- adversarial timing
@pytest.mark.parametrize("payload", [
    ":::\n" * 50_000,                      # ~200 KB of closing fences
    "::: columns\n" * 16_000,              # ~200 KB of unclosed divs
    "::: column\n" * 20_000,
    "::: columns\n::: column\n" * 9_000,
    ":::" * 70_000,
    "::: a{" * 30_000,
], ids=["closers", "unclosed-columns", "unclosed-column", "pairs", "colons", "open-brace"])
def test_adversarial_divs_fast(payload):
    t0 = time.perf_counter()
    conv("## A\n\n" + payload)
    assert time.perf_counter() - t0 < 2.0


def test_adversarial_unclosed_divs_across_many_frames_fast():
    t0 = time.perf_counter()
    conv("".join(f"## S{i}\n\n::: columns\n" for i in range(5000)))
    assert time.perf_counter() - t0 < 2.0


def test_adversarial_many_rules_fast():
    t0 = time.perf_counter()
    conv("---\n" * 50_000)
    assert time.perf_counter() - t0 < 2.0


# ---------------------------------------------------------------- new.py
def run_new(*args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "new.py"), *map(str, args)],
                          capture_output=True, text=True)


def test_new_slides_default(tmp_path):
    t = tmp_path / "s"
    r = run_new("slides", t)
    assert r.returncode == 0, r.stdout + r.stderr
    c = load_config(t)
    assert (c.type, c.engine, c.compliance) == ("slides", "ltx-talk", "accessible")


@pytest.mark.parametrize("form", [["--engine", "beamer"], ["--engine=beamer"]])
def test_new_slides_beamer(tmp_path, form):
    t = tmp_path / "s"
    assert run_new("slides", t, *form).returncode == 0
    c = load_config(t)
    assert (c.engine, c.compliance) == ("beamer", "archival")


def test_new_slides_explicit_ltx_talk(tmp_path):
    t = tmp_path / "s"
    assert run_new("slides", t, "--engine", "ltx-talk").returncode == 0
    assert load_config(t).engine == "ltx-talk"


@pytest.mark.parametrize("kind", ["report", "srs", "paper"])
def test_new_engine_rejected_for_other_types(tmp_path, kind):
    r = run_new(kind, tmp_path / "x", "--engine", "beamer")
    assert r.returncode == 2 and "--engine" in r.stdout
    assert not (tmp_path / "x").exists()


def test_new_bad_engine(tmp_path):
    r = run_new("slides", tmp_path / "x", "--engine", "powerpoint")
    assert r.returncode == 2 and not (tmp_path / "x").exists()


def test_new_format_rejected_for_slides(tmp_path):
    assert run_new("slides", tmp_path / "x", "--format", "apa").returncode == 2


# ---------------------------------------------------------------- render (no LaTeX)
def render(proj):
    cfg = load_config(proj)
    bd = Path(proj) / "build"
    bd.mkdir(exist_ok=True)
    files, _warns, used = build.convert_sections(cfg, bd, build.make_srs(cfg))
    build.render_main(cfg, files, bd, None, used)
    return (bd / "main.tex").read_text(encoding="utf-8")


@pytest.fixture
def example(tmp_path):
    def _copy(name):
        dst = tmp_path / name
        shutil.copytree(EXAMPLES / name, dst, ignore=shutil.ignore_patterns("build", "*.pdf"))
        return dst
    return _copy


def body_of(tex):
    return tex.split(r"\begin{document}")[1]


def test_new_slides_renders_both_engines(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    run_new("slides", a)
    run_new("slides", b, "--engine", "beamer")
    assert "{ltx-talk}" in render(a)
    assert "{beamer}" in render(b)


def test_render_ltx_talk_example(example):
    tex = render(example("slides-ltx-talk"))
    assert "\\documentclass[aspect-ratio=16:9" in tex and "{ltx-talk}" in tex
    assert "\\DocumentMetadata" in tex
    assert "tagging=on" in tex
    assert tex.index("\\DocumentMetadata") < tex.index("\\documentclass")
    assert "References" in body_of(tex)


def test_render_beamer_example(example):
    tex = render(example("slides-beamer"))
    assert "\\documentclass[aspectratio=169" in tex and "{beamer}" in tex
    assert "\\DocumentMetadata" not in tex
    assert "Referencias" in body_of(tex)


def test_render_aspect_4_3(tmp_path):
    p = project(tmp_path / "a", slides_yaml(slides="aspect: 4:3"))
    assert "aspect-ratio=4:3" in render(p)
    p = project(tmp_path / "b", slides_yaml(slides="engine: beamer\naspect: 4:3"))
    assert "aspectratio=43" in render(p)


def test_render_references_only_when_cites_used(example):
    proj = example("slides-ltx-talk")
    assert "References" in body_of(render(proj))
    for f in (proj / "content").glob("*.md"):
        t = f.read_text(encoding="utf-8")
        f.write_text(re.sub(r"\[@[^\]]*\]", "", t), encoding="utf-8")
    without = render(proj)
    assert "References" not in body_of(without)


def test_render_no_bib_no_references(tmp_path):
    assert "References" not in body_of(render(project(tmp_path, slides_yaml())))


def test_render_closing_empty_and_custom(tmp_path):
    assert "Questions?" in render(project(tmp_path / "a", slides_yaml(slides='closing: "Questions?"')))
    assert "Thank you" in render(project(tmp_path / "b", slides_yaml()))
    assert "Thank you" not in render(project(tmp_path / "c", slides_yaml(slides='closing: ""')))


def test_render_handout_option(tmp_path):
    pre = render(project(tmp_path, slides_yaml(slides="handout: true"))).split(r"\begin{document}")[0]
    assert "handout" in pre


def test_render_compliance_variants(tmp_path):
    a = render(project(tmp_path / "a", slides_yaml(extra="compliance: archival\n")))
    assert "pdfstandard=a-2b" in a
    n = render(project(tmp_path / "n", slides_yaml(extra="compliance: none\n")))
    assert "\\DocumentMetadata{lang=" in n and "tagging" not in n


# ---------------------------------------------------------------- texlog
def _log(tmp_path, body):
    p = tmp_path / "main.log"
    p.write_text(body, encoding="utf-8")
    return p


LOG = ("[1{x}]\n"
       "Overfull \\vbox (12.3pt too high) detected at line 40\n"
       "[2]\n"
       "Overfull \\hbox (3.0pt too wide) in paragraph at lines 5--6\n"
       "Output written on main.pdf (2 pages, 1000 bytes).\n")


def test_texlog_slides_overfull_vbox_is_frame(tmp_path):
    s = texlog.parse_log(_log(tmp_path, LOG), slides=True)
    assert s.overfull_frames == [(12.3, 2)]
    assert len(s.overfull) == 1
    assert any("overfull frames" in w and "page 2" in w for w in texlog.warning_lines(s))
    assert texlog.status_word(s) == "OK (with warnings)"


def test_texlog_non_slides_overfull_vbox_is_plain(tmp_path):
    s = texlog.parse_log(_log(tmp_path, LOG))
    assert s.overfull_frames == [] and len(s.overfull) == 2
    assert not texlog.warning_lines(s)


def test_texlog_overfull_text_truncates(tmp_path):
    body = "".join(f"[{i}]\nOverfull \\vbox (1.0pt too high) detected at line {i}\n" for i in range(1, 12))
    body += "Output written on main.pdf (12 pages, 1 bytes).\n"
    s = texlog.parse_log(_log(tmp_path, body), slides=True)
    assert len(s.overfull_frames) == 11
    assert "(+3 more)" in texlog.overfull_text(s)


# ---------------------------------------------------------------- regression (phase-4 fixes)
@pytest.mark.parametrize("engine", ["ltx-talk", "beamer"])
@pytest.mark.parametrize("line", ['print("\\end{frame*}")', 'x = "\\end{frame}"', "\\end  { frame*}", "\\end\t{frame"])
def test_code_fence_cannot_end_frame(engine, line):
    tex, c = conv(f"## A\n\n```\n{line}\n```\n", engine=engine)
    real = "\\end{frame*}" if engine == "ltx-talk" else "\\end{frame}"
    assert tex.count(real) == 1 and tex.rstrip().endswith(real)
    assert not re.search(r"\\end\{frame", tex.split("\\end{lstlisting}")[0])
    assert warned(c, "neutralized")


def test_code_fence_multiline_repro_frame_star():
    tex, _ = conv("## A\n\n```python\nprint(1)\nprint('\\end{frame*}')\nprint(2)\n```\n\nafter\n")
    assert tex.count("\\end{frame*}") == 1 and "after" in tex.split("\\end{lstlisting}")[1]


def test_frame_end_not_neutralized_outside_slides():
    c = Converter("report")
    assert "\\end {frame" not in c.convert("```\n\\end{frame}\n```\n")


def test_leading_angle_bracket_guarded():
    tex, _ = conv("## A\n\n- <3 x\n- <b>y</b>\n\n> <q\n")
    assert "\\item {}<3 x" in tex and "\\item {}<b>y" in tex
    assert "\\begin{quote}\n{}<q" in tex
    tex, _ = conv("## A\n\n<b>bold</b> text\n")
    assert "\\begin{frame}{A}\n{}<b>" in tex
    tex, _ = conv("## A\n\n::: columns\n::: column\n<c\n:::\n:::\n", engine="beamer")
    assert "\\end{column}" in tex and "{}<c" in tex
    tex, _ = conv("## A\n\n- plain\n- a < b\n")
    assert "\\item plain" in tex and "{}" not in tex.split("\\begin{itemize}")[1]


def test_short_title_braced(tmp_path):
    tex = render(project(tmp_path, slides_yaml()))
    assert "\\title[{" in tex


@pytest.mark.parametrize("w", ["1%", "0.01", "4%"])
def test_column_width_below_minimum_errors(w):
    _, c = conv(f"## A\n\n::: columns\n::: column {{width={w}}}\nL\n:::\n::: column\nR\n:::\n:::\n")
    assert errored(c, "too small")


def test_column_width_fixed_decimals_no_exponent():
    tex, c = conv("## A\n\n::: columns\n::: column {width=33.3333%}\nL\n:::\n::: column {width=0.05}\nR\n:::\n:::\n")
    assert not c.errors
    assert "e-" not in tex and "\\begin{column}{0.3333\\linewidth}" in tex and "\\begin{column}{0.05\\linewidth}" in tex


def test_width_digit_limits():
    from btx.md2tex import _width
    assert _width("12345cm") is None and _width("1.23456cm") is None
    assert _width("10.5cm") == "10.5cm" and _width("50%") == "0.5\\linewidth"
    assert _width("0.00001") is None


def test_ordered_list_start_clamped():
    tex, c = conv("## A\n\n123456789012345678901234567890. x\n2. y\n")
    assert "\\setcounter{enumi}{9998}" in tex and warned(c, "9999")
    tex, c = conv("## A\n\n9999. x\n")
    assert "\\setcounter{enumi}{9998}" in tex and not c.warnings


@pytest.mark.parametrize("raw", ["\\end{document}", "\\end { document }", "\\end{frame}", "\\end{frame*}"])
def test_latex_block_end_tokens_denied_in_slides(raw):
    _, c = conv(f"## A\n\n```{{=latex}}\n{raw}\n```\n")
    assert any(w == "{=latex} block" and t in ("end{document}", "end{frame") for _l, w, t in c.denied)


def test_texlog_mid_line_page_markers(tmp_path):
    body = ("(./a.sty) [1{x}] (./b.tex [2] [3]\n"
            "Overfull \\vbox (5.0pt too high) detected at line 9\n"
            "text [4]\n"
            "Overfull \\vbox (7.0pt too high) detected at line 19\n"
            "Output written on main.pdf (5 pages, 1 bytes).\n")
    s = texlog.parse_log(_log(tmp_path, body), slides=True)
    assert s.overfull_frames == [(5.0, 4), (7.0, 5)]


def test_div_blocks_swallow_slide_breaks():
    tex, c = conv("## A\n\n::: columns\n::: column\n---\n## inner\ntext\n:::\n:::\n\n## B\n\nz\n", engine="beamer")
    assert tex.count("\\begin{frame}") == 2
    assert warned(c, "'---' inside a ::: block is ignored as a slide break")
    assert warned(c, "inside a ::: block is ignored as a slide break") and len(c.warnings) >= 2


def test_unclosed_div_does_not_swallow_later_slides():
    tex, c = conv("## A\n\n::: columns\ntext\n\n## B\n\nz\n\n## C\n\nw\n", engine="beamer")
    assert tex.count("\\begin{frame}") == 3 and errored(c, "unclosed")


def test_slide_breaks_after_closed_div_work():
    tex, _ = conv("## A\n\n::: notes\nx\n:::\n\n---\n\ny\n", engine="beamer")
    assert tex.count("\\begin{frame}") == 2


def _sty_palettes(path, macro):
    text = (ROOT / "assets" / "tex" / path).read_text(encoding="utf-8")
    found = re.findall(r"\{\s*(\w+)\s*\}\s*\{\s*" + re.escape(macro) + r"((?:\{[0-9A-Fa-f]{6}\}){6})\s*\}", text)
    return {name: re.findall(r"[0-9A-Fa-f]{6}", vals) for name, vals in found}


@pytest.mark.parametrize("sty,macro", [("beautifullytex.sty", "\\__btx_palette:nnnnnn "),
                                       ("beautifullyslides.sty", "\\__btxs_palette:nnnnnn ")])
def test_palettes_match_sty(sty, macro):
    from btx.config import PALETTES
    found = _sty_palettes(sty, macro)
    assert set(found) == set(PALETTES)
    keys = ["primary", "secondary", "accent", "surface", "text", "muted"]
    for name, vals in found.items():
        assert [v.upper() for v in vals] == [PALETTES[name][k].upper() for k in keys], (sty, name)


@pytest.mark.parametrize("asp", ["5", "1234", "16:10"])
def test_aspect_int_not_in_map_message(tmp_path, asp):
    e = fails(tmp_path, "quote the value", slides=f"aspect: {asp}") if asp != "16:10" else None
    if e:
        assert "16:9" in str(e) and "4:3" in str(e)


def test_pause_after_incremental_list_skipped():
    tex, c = conv("## A\n\n<!-- incremental -->\n- a\n- b\n\n<!-- pause -->\n\nmore\n")
    assert "\\pause" not in tex and warned(c, "right after an incremental list")
    tex, c = conv("## A\n\n- a\n- b\n\n<!-- pause -->\n\nmore\n")
    assert "\\pause" in tex and not c.warnings
    tex, c = conv("## A\n\n<!-- incremental -->\n- a\n\ntext\n\n<!-- pause -->\n\nmore\n")
    assert "\\pause" in tex and not c.warnings


def test_notes_dropped_silently_when_notes_none():
    c = Converter("article", slides=SlidesOpts(engine="ltx-talk", notes="none"))
    tex = c.convert("## A\n\nbody\n\n::: notes\nsay\n:::\n")
    assert "say" not in tex and not c.warnings
    c = Converter("article", slides=SlidesOpts(engine="ltx-talk", notes="show"))
    c.convert("## A\n\nbody\n\n::: notes\nsay\n:::\n")
    assert warned(c, "speaker notes")


def test_template_slides_build_without_warnings(tmp_path):
    p = tmp_path / "t"
    run_new("slides", p)
    cfg = load_config(p)
    bd = p / "build"
    bd.mkdir()
    _files, warns, _used = build.convert_sections(cfg, bd, build.make_srs(cfg))
    assert not [w for w in warns if "notes" in str(w)]


# ---------------------------------------------------------------- regression (phase-4 round 2)
@pytest.mark.parametrize("src", ["## A\n\nx $\\end{frame}$ y\n", "## A\n\n$$\n\\end{frame}\n$$\n",
                                 "## A\n\n$$\\end{document}$$\n"])
def test_end_tokens_denied_in_math_in_slides(src):
    _, c = conv(src)
    assert any(t in ("end{frame", "end{document}") for _l, _w, t in c.denied)


def test_end_frame_in_math_not_denied_outside_slides():
    c = Converter("report")
    c.convert("$\\end{frame}$\n")
    assert not any(t == "end{frame" for _l, _w, t in c.denied)


@pytest.mark.parametrize("typ,extra", [("report", ""), ("slides", "slides:\n  engine: beamer\n")])
def test_empty_compliance_is_error(tmp_path, typ, extra):
    proj = project(tmp_path, f'type: {typ}\ntitle: "T"\ncompliance: ""\n{extra}')
    with pytest.raises(ConfigError, match="unknown; options"):
        load_config(proj)


def test_absent_compliance_uses_default(tmp_path):
    assert cfg_of(tmp_path).compliance == "accessible"


def test_tiny_percent_width_too_small():
    _, c = conv("## A\n\n::: columns\n::: column {width=0.0001%}\nL\n:::\n::: column\nR\n:::\n:::\n")
    assert errored(c, "too small")
    _, c = conv("## A\n\n![alt](x.png){width=0.0001%}\n")
    assert errored(c, "too small")


def test_fence_neutralization_warns_once_with_real_line():
    src = "## A\n\n```\nok\n\\end{frame}\n\\end{frame}\n```\n"
    _, c = conv(src)
    ws = [(l, m) for l, m in c.warnings if "neutralized" in m]
    assert len(ws) == 1 and ws[0][0] == 5


def test_texlog_page_marker_not_in_words(tmp_path):
    body = ("[1] [2]\n"
            "text [3 items]\n"
            "Overfull \\vbox (5.0pt too high) detected at line 9\n"
            "Output written on main.pdf (3 pages, 1 bytes).\n")
    s = texlog.parse_log(_log(tmp_path, body), slides=True)
    assert s.overfull_frames == [(5.0, 3)]
