"""Tests for phase 3: paper type (config), citations/footnotes (md2tex), new.py, render.

Run: python -m pytest tests/test_paper.py -q
"""
import datetime
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402
from btx.config import ConfigError, load_config  # noqa: E402
from btx.md2tex import MAX_FOOTNOTES, Converter  # noqa: E402

EXAMPLES = ROOT / "examples"


# ---------------------------------------------------------------- helpers
def project(tmp_path, yaml_text, files=("content/01-a.md",)):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "document.yaml").write_text(yaml_text, encoding="utf-8")
    for f in files:
        p = tmp_path / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# Intro\n\nText.\n", encoding="utf-8")
    return tmp_path


def paper_yaml(paper="", extra="", typ="paper"):
    block = "paper:\n" + "".join(f"  {l}\n" for l in paper.strip().splitlines()) if paper.strip() else ""
    return f'type: {typ}\ntitle: "T"\n{block}{extra}'


def cfg_of(tmp_path, **kw):
    return load_config(project(tmp_path, paper_yaml(**kw)))


def fails(tmp_path, match, **kw):
    with pytest.raises(ConfigError, match=match) as ei:
        cfg_of(tmp_path, **kw)
    return ei.value


def conv(text):
    c = Converter("article")
    return c.convert(text), c


def warned(c, frag):
    return any(frag in m for _, m in c.warnings)


# ---------------------------------------------------------------- config: paper
def test_defaults_ieee(tmp_path):
    c = cfg_of(tmp_path)
    assert (c.type, c.paper_format, c.columns, c.citation_style) == ("paper", "ieee", 2, "ieee")
    assert c.toc is False


def test_apa_defaults(tmp_path):
    c = cfg_of(tmp_path, paper="format: apa")
    assert (c.paper_format, c.columns, c.apa_variant, c.citation_style) == ("apa", 1, "professional", "apa")
    assert c.citation_sorting == "nyt"


def test_ieee_one_column_and_string_column(tmp_path):
    assert cfg_of(tmp_path, paper="columns: 1").columns == 1
    assert cfg_of(tmp_path / "x", paper='columns: "2"').columns == 2


@pytest.mark.parametrize("paper,key", [
    ("format: chicago", "paper.format"),
    ("format: apa\napa_variant: grad", "paper.apa_variant"),
    ("columns: 3", "paper.columns"),
    ("columns: true", "paper.columns"),
    ("columns: abc", "paper.columns"),
])
def test_invalid_enums_clear_error(tmp_path, paper, key):
    e = fails(tmp_path, key, paper=paper)
    assert "invalid" in str(e) and "options" in str(e)


def test_unknown_paper_key(tmp_path):
    fails(tmp_path, "unknown key", paper="colour: red")


def test_paper_not_mapping(tmp_path):
    p = project(tmp_path, 'type: paper\ntitle: "T"\npaper: [a]\n')
    with pytest.raises(ConfigError, match="mapping"):
        load_config(p)


@pytest.mark.parametrize("typ", ["report", "srs"])
def test_paper_key_rejected_for_other_types(tmp_path, typ):
    p = project(tmp_path, paper_yaml(paper="format: ieee", typ=typ))
    with pytest.raises(ConfigError, match="only valid for type paper"):
        load_config(p)


def test_srs_keys_rejected_for_paper(tmp_path):
    p = project(tmp_path, paper_yaml(extra="doc_status: draft\n"))
    with pytest.raises(ConfigError, match="only valid for type srs"):
        load_config(p)


@pytest.mark.parametrize("line", ["apa_variant: student", "running_head: X", "course: C",
                                  "instructor: I", "due_date: today", "author_note: N"])
def test_apa_only_keys_rejected_for_ieee(tmp_path, line):
    fails(tmp_path, "only valid with paper.format apa", paper="format: ieee\n" + line)


def test_running_head_cap(tmp_path):
    cfg_of(tmp_path, paper="format: apa\nrunning_head: " + "A" * 50)
    fails(tmp_path / "y", "at most 50", paper="format: apa\nrunning_head: " + "A" * 51)


def test_student_fields_and_warnings(tmp_path):
    c = cfg_of(tmp_path, paper=("format: apa\napa_variant: student\ncourse: PSY 101\n"
                                "instructor: Dr. X\ndue_date: 2026-03-01\nrunning_head: RH\nauthor_note: N"))
    assert (c.course, c.instructor, c.due_date) == ("PSY 101", "Dr. X", "2026-03-01")
    assert any("running_head" in w for w in c.warnings)
    assert any("author_note" in w for w in c.warnings)


def test_professional_with_student_fields_warns(tmp_path):
    c = cfg_of(tmp_path, paper="format: apa\ncourse: C")
    assert any("student variant" in w for w in c.warnings)


def test_due_date_today_and_invalid(tmp_path):
    c = cfg_of(tmp_path, paper="format: apa\napa_variant: student\ndue_date: today")
    assert c.due_date == datetime.date.today().isoformat()
    fails(tmp_path / "a", "not a valid date", paper="format: apa\napa_variant: student\ndue_date: \"2026-02-31\"")
    fails(tmp_path / "b", "invalid", paper="format: apa\napa_variant: student\ndue_date: tomorrow")


def test_author_note_stored(tmp_path):
    assert cfg_of(tmp_path, paper="format: apa\nauthor_note: Hello").author_note == "Hello"


# ---------------------------------------------------------------- config: citations
def test_citation_style_default_follows_format(tmp_path):
    assert cfg_of(tmp_path, paper="format: apa").citation_style == "apa"
    assert cfg_of(tmp_path / "i", paper="format: ieee").citation_style == "ieee"


def test_citation_style_default_for_report(tmp_path):
    p = project(tmp_path, 'type: report\ntitle: "T"\n')
    assert load_config(p).citation_style == "ieee"


def test_citation_style_override_and_sorting(tmp_path):
    p = project(tmp_path, paper_yaml(paper="format: apa", extra="citations:\n  style: chicago-authordate\n"))
    c = load_config(p)
    assert c.citation_style == "chicago-authordate" and c.citation_sorting == "nyt"
    p = project(tmp_path / "n", paper_yaml(extra="citations:\n  style: numeric-comp\n"))
    assert load_config(p).citation_sorting == "none"


@pytest.mark.parametrize("style", ["APA", "a_b", "a b", "x" * 41, "a/b", "a}b"])
def test_citation_style_regex_rejected(tmp_path, style):
    p = project(tmp_path, paper_yaml(extra=f'citations:\n  style: "{style}"\n'))
    with pytest.raises(ConfigError, match="citations.style"):
        load_config(p)


def test_citation_style_length_boundary(tmp_path):
    p = project(tmp_path, paper_yaml(extra=f'citations:\n  style: "{"x" * 40}"\n'))
    assert load_config(p).citation_style == "x" * 40


# ---------------------------------------------------------------- config: authors
def authors_cfg(tmp_path, body):
    return load_config(project(tmp_path, paper_yaml(extra="authors:\n" + body)))


def test_affiliation_str_and_list(tmp_path):
    c = authors_cfg(tmp_path, '  - {name: A, affiliation: "Inst"}\n  - {name: B, affiliation: ["X", "Y"]}\n')
    assert c.authors[0]["affiliations"] == ["Inst"] and c.authors[0]["affiliation"] == "Inst"
    assert c.authors[1]["affiliations"] == ["X", "Y"] and c.authors[1]["affiliation"] == "X; Y"


def test_affiliation_list_cap(tmp_path):
    items = ", ".join(f'"a{i}"' for i in range(11))
    with pytest.raises(ConfigError, match="at most 10"):
        authors_cfg(tmp_path, f"  - {{name: A, affiliation: [{items}]}}\n")


def test_author_defaults(tmp_path):
    c = authors_cfg(tmp_path, "  - Plain Name\n")
    a = c.authors[0]
    assert a["name"] == "Plain Name" and a["affiliations"] == [] and a["orcid"] == ""
    assert a["corresponding"] is False


@pytest.mark.parametrize("orcid", ["0000-0002-1825-0097", "0000-0002-1694-233X"])
def test_orcid_valid(tmp_path, orcid):
    c = authors_cfg(tmp_path, f'  - {{name: A, orcid: "{orcid}"}}\n')
    assert c.authors[0]["orcid"] == orcid


@pytest.mark.parametrize("orcid", ["0000-0002-1825-009", "0000000218250097", "abcd-0002-1825-0097",
                                   "0000-0002-1825-0097x", "0000-0002-1825-009x", "0000-0002-1825-0098",
                                   "0000-0002-1825-009X", "٠٠٠٠-0002-1825-0097"])
def test_orcid_invalid(tmp_path, orcid):
    with pytest.raises(ConfigError, match="orcid"):
        authors_cfg(tmp_path, f'  - {{name: A, orcid: "{orcid}"}}\n')


def test_corresponding_bool(tmp_path):
    assert authors_cfg(tmp_path, "  - {name: A, corresponding: true}\n").authors[0]["corresponding"] is True
    with pytest.raises(ConfigError, match="corresponding"):
        authors_cfg(tmp_path / "z", '  - {name: A, corresponding: "yes"}\n')


def test_author_needs_name(tmp_path):
    with pytest.raises(ConfigError, match="name"):
        authors_cfg(tmp_path, "  - {affiliation: X}\n")


# ---------------------------------------------------------------- config: appendices
def app_cfg(tmp_path, apps, typ="paper", files=("content/01-a.md", "appendices/a.md", "appendices/n.txt")):
    return load_config(project(tmp_path, paper_yaml(extra=f"appendices: {apps}\n", typ=typ), files))


def test_appendices_ok(tmp_path):
    assert app_cfg(tmp_path, "[appendices/a.md]").appendices == ["appendices/a.md"]


def test_appendices_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        app_cfg(tmp_path, "[appendices/nope.md]")


def test_appendices_must_be_md(tmp_path):
    with pytest.raises(ConfigError, match="appendices"):
        app_cfg(tmp_path, "[appendices/n.txt]")


@pytest.mark.parametrize("p", ["../outside.md", "/etc/passwd.md", "appendices/../../x.md"])
def test_appendices_containment(tmp_path, p):
    proj = tmp_path / "proj"
    (tmp_path / "outside.md").write_text("x", encoding="utf-8")
    with pytest.raises(ConfigError, match="appendices"):
        app_cfg(proj, f'["{p}"]')


def test_appendices_not_list(tmp_path):
    with pytest.raises(ConfigError, match="appendices"):
        app_cfg(tmp_path, "appendices/a.md")


def test_appendices_rejected_for_srs(tmp_path):
    with pytest.raises(ConfigError, match="appendices"):
        app_cfg(tmp_path, "[appendices/a.md]", typ="srs")


# ---------------------------------------------------------------- md2tex: citations
def test_cite_locator_page():
    tex, c = conv("As shown [@k, p. 4].")
    assert r"\parencite[p.~4]{k}" in tex
    assert (1, "k") in c.cites


def test_cite_prefix_and_page_range():
    tex, _ = conv("Text [see @k, pp. 3-5].")
    assert r"\parencite[see][pp.~3--5]{k}" in tex


def test_cite_multi_with_locator_parencites():
    tex, _ = conv("Text [@a; @b, p. 2].")
    assert r"\parencites{a}[p.~2]{b}" in tex


def test_cite_multi_plain():
    tex, _ = conv("Text [@a; @b].")
    assert r"\parencite{a,b}" in tex and "parencites" not in tex


def test_cite_suppress_author():
    tex, _ = conv("Text [-@k].")
    assert r"\parencite*{k}" in tex


def test_cite_suppress_multi_warns():
    _, c = conv("Text [-@a; @b].")
    assert warned(c, "year only")


def test_textcite_with_locator():
    tex, _ = conv("@key1 [p. 4] argued this.")
    assert r"\textcite[p.~4]{key1}" in tex and "[p. 4]" not in tex


def test_textcite_plain():
    tex, _ = conv("@smith2020 argued this.")
    assert r"\textcite{smith2020}" in tex


def test_textcite_non_locator_untouched():
    tex, _ = conv("@key1 [not a locator] argued.")
    assert r"\textcite{key1}" in tex and "[not a locator]" in tex


def test_email_not_cited():
    tex, c = conv("Write to ada@example.org today.")
    assert "textcite" not in tex and c.cites == []


def test_url_at_not_cited():
    tex, c = conv("See https://example.org/@user/page and https://x.org/a@b.")
    assert "textcite" not in tex and c.cites == []


def test_locator_special_chars_escaped():
    tex, _ = conv("Text [@k, p. 4 & 5_a 50%].")
    note = tex.split(r"\parencite", 1)[1].split("{k}", 1)[0]
    assert r"\&" in note and r"\_" in note and r"\%" in note


def test_locator_cannot_inject_tex():
    tex, _ = conv(r"Text [@k, p. \input{x}].")
    assert r"\input{x}" not in tex


def test_xref_not_a_citation():
    tex, c = conv("See @fig:one.")
    assert r"\cref{fig:one}" in tex and c.cites == []


# ---------------------------------------------------------------- md2tex: footnotes
def test_footnote_basic():
    tex, c = conv("Claim.[^1]\n\n[^1]: The note.\n")
    assert r"\footnote{The note.}" in tex and "[^1]" not in tex
    assert not c.warnings and not c.errors


def test_footnote_def_line_removed_from_output():
    tex, _ = conv("Claim.[^a]\n\n[^a]: Note text.\n")
    assert tex.count("Note text.") == 1


def test_footnote_inline_markup_in_def():
    tex, _ = conv("Claim.[^1]\n\n[^1]: A **bold** and *em* and `code` and $x^2$.\n")
    fn = tex[tex.index(r"\footnote{"):]
    assert r"\textbf{bold}" in fn and r"\emph{em}" in fn and "code" in fn and "x^2" in fn


def test_footnote_special_chars_escaped():
    tex, _ = conv("Claim.[^1]\n\n[^1]: 50% & more.\n")
    assert r"50\%" in tex and r"\&" in tex


def test_footnote_continuation_lines():
    tex, _ = conv("Claim.[^1]\n\n[^1]: First line\n    second line\n    third.\n\nAfter para.\n")
    assert r"\footnote{First line second line third.}" in tex
    assert "After para." in tex


def test_footnote_unindented_line_not_continuation():
    tex, _ = conv("Claim.[^1]\n\n[^1]: First\nnot part\n")
    assert r"\footnote{First}" in tex and "not part" in tex


def test_footnote_undefined_warns_and_literal():
    tex, c = conv("Claim.[^zz]\n")
    assert warned(c, "not defined")
    assert "zz" in tex
    assert r"\footnote" not in tex


def test_footnote_unused_def_warns():
    _, c = conv("No refs here.\n\n[^1]: Unused.\n")
    assert warned(c, "defined but never referenced")


def test_footnote_duplicate_def_error():
    _, c = conv("A.[^1]\n\n[^1]: One.\n\n[^1]: Two.\n")
    assert any("duplicate footnote" in m for _, m in c.errors)


def test_footnote_defs_inside_code_fence_ignored():
    tex, c = conv("Text.\n\n```\n[^1]: not a def\n```\n")
    assert c.footnote_defs == {}
    assert "not a def" in tex and not c.warnings


def test_footnote_ref_in_code_fence_not_expanded():
    tex, _ = conv("Real.[^1]\n\n[^1]: N.\n\n```\nx[^1]\n```\n")
    assert tex.count(r"\footnote") == 1


def test_footnote_def_cap_500():
    ok = "".join(f"[^f{i}]: n\n\n" for i in range(MAX_FOOTNOTES))
    _, c = conv(ok + "x\n")
    assert len(c.footnote_defs) == MAX_FOOTNOTES and not c.errors
    _, c = conv(ok + "[^extra]: n\n")
    assert len(c.footnote_defs) == MAX_FOOTNOTES
    assert any("too many footnotes" in m for _, m in c.errors)


def test_footnote_use_cap_500():
    text = "x[^1]\n\n" * (MAX_FOOTNOTES + 3) + "[^1]: n\n"
    tex, c = conv(text)
    assert tex.count(r"\footnote") == MAX_FOOTNOTES
    assert any("too many footnotes" in m for _, m in c.errors)


def test_footnote_not_nested():
    tex, c = conv("A.[^1]\n\n[^1]: See other[^2].\n\n[^2]: Two.\n")
    assert tex.count(r"\footnote{") == 1
    assert warned(c, "nested")


# ---------------------------------------------------------------- new.py
def run_new(*args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "new.py"), *map(str, args)],
                          capture_output=True, text=True)


def test_new_paper_apa(tmp_path):
    t = tmp_path / "p"
    r = run_new("paper", t, "--format", "apa")
    assert r.returncode == 0, r.stdout + r.stderr
    c = load_config(t)
    assert (c.type, c.paper_format, c.columns, c.citation_style) == ("paper", "apa", 1, "apa")


def test_new_paper_default_ieee(tmp_path):
    t = tmp_path / "p"
    assert run_new("paper", t).returncode == 0
    c = load_config(t)
    assert (c.paper_format, c.columns, c.citation_style) == ("ieee", 2, "ieee")


def test_new_paper_format_equals_form(tmp_path):
    t = tmp_path / "p"
    assert run_new("paper", t, "--format=apa").returncode == 0
    assert load_config(t).paper_format == "apa"


def test_new_bad_format_and_wrong_type(tmp_path):
    assert run_new("paper", tmp_path / "a", "--format", "mla").returncode == 2
    assert run_new("report", tmp_path / "b", "--format", "apa").returncode == 2
    assert not (tmp_path / "a").exists() and not (tmp_path / "b").exists()


def test_new_refuses_nonempty_dir(tmp_path):
    (tmp_path / "f").write_text("x")
    assert run_new("paper", tmp_path).returncode == 1


def test_new_paper_apa_renders(tmp_path):
    t = tmp_path / "p"
    run_new("paper", t, "--format", "apa")
    assert r"\documentclass[12pt,a4paper]{article}" in render(t)


# ---------------------------------------------------------------- render (no LaTeX)
def render(proj):
    """Run config -> convert -> render main.tex without invoking LaTeX."""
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


def test_render_paper_ieee_example(example):
    proj = example("paper-ieee")
    tex = render(proj)
    assert r"\documentclass[10pt,a4paper,twocolumn]{article}" in tex
    assert "Low-Cost Soil Moisture" in tex
    assert len(list((proj / "build" / "content").glob("*.tex"))) >= 2  # sections + appendix


def test_render_paper_apa_example(example):
    proj = example("paper-apa")
    tex = render(proj)
    assert r"\documentclass[12pt,a4paper]{article}" in tex
    assert "twocolumn" not in tex.split(r"\begin{document}")[0]
    assert "HUMEDAD DEL SUELO DE BAJO COSTO" in tex


def test_render_ieee_one_column_has_no_twocolumn(tmp_path):
    p = project(tmp_path, paper_yaml(paper="columns: 1"))
    assert "twocolumn" not in render(p).split("{article}")[0]


def test_render_apa_columns_2_still_single_column(tmp_path):
    p = project(tmp_path, paper_yaml(paper="format: apa\ncolumns: 2"))
    assert "twocolumn" not in render(p).split("{article}")[0]


def test_render_student_variant(tmp_path):
    p = project(tmp_path, paper_yaml(paper=("format: apa\napa_variant: student\ncourse: PSY 101\n"
                                            "instructor: Dr. Who\ndue_date: 2026-03-01")))
    tex = render(p)
    assert "PSY 101" in tex and "Dr. Who" in tex


def test_render_escapes_title(tmp_path):
    p = project(tmp_path, 'type: paper\ntitle: "A & B_c 50%"\n')
    assert r"A \& B\_c 50\%" in render(p)


# ---------------------------------------------------------------- regression (phase-3 fixes)
# regression (phase-3 fixes) 1: bare `@key [..]` only takes explicit locator markers
def test_regress_bare_locator_needs_marker():
    t, _ = conv("See @smith [2] and @jones [p. 4] and @lee [pág. 9].")
    assert "\\textcite{smith} [2]" in t
    assert "\\textcite[p.~4]{jones}" in t
    assert "\\textcite[pág.~9]{lee}" in t
    t, _ = conv("[@k, 4]")
    assert "\\parencite[4]{k}" in t


# regression (phase-3 fixes) 2: xref keys inside citation brackets
def test_regress_cite_xref_keys():
    t, c = conv("[see @fig:x] and [@tbl:y]")
    assert "see \\cref{fig:x}" in t and "\\cref{tbl:y}" in t
    assert "\\parencite" not in t and not c.cites
    t, c = conv("[@fig:x; @smith]")
    assert "\\parencite" not in t and warned(c, "mixes")


# regression (phase-3 fixes) 3: footnotes in unsafe contexts stay literal and warn
@pytest.mark.parametrize("md, where", [
    ("# Head[^1]\n\n[^1]: n\n", "heading"),
    ("| a |\n|---|\n| x[^1] |\n\n[^1]: n\n", "table cell"),
    ("Table: Cap[^1]\n\n| a |\n|---|\n| x |\n\n[^1]: n\n", "table caption"),
    ("> [!NOTE]\n> text[^1]\n\n[^1]: n\n", "callout"),
    ("[see @a, p. 4[^1]]\n\n[^1]: n\n", "citation locator"),
])
def test_regress_footnote_unsafe_context(md, where):
    t, c = conv(md)
    assert "\\footnote" not in t
    assert warned(c, where)


def test_regress_footnote_normal_paragraph_and_list():
    t, c = conv("Text[^1].\n\n- item[^1]\n\n[^1]: note\n")
    assert t.count("\\footnote{note}") == 2 and not c.warnings


# regression (phase-3 fixes) 4: footnote expansion caps
def test_regress_footnote_caps():
    big = "x" * 3000
    refs = " ".join("[^a]" for _ in range(100))
    t, c = conv(f"{refs}\n\n[^a]: {big}\n")
    assert c.errors and any("bytes" in m for _, m in c.errors)
    t, c = conv("A[^a]\n\n[^a]: " + "y" * 4001 + "\n")
    assert any("too long" in m for _, m in c.errors)


def test_regress_footnote_converted_once():
    c = Converter("article")
    c.footnote_defs["a"] = (1, "**b**")
    calls = []
    orig = c.inline
    c.inline = lambda text, ln=0: (calls.append(text), orig(text, ln))[1]
    c.convert("x[^a] y[^a] z[^a]\n\n[^a]: **b**\n")
    assert calls.count("**b**") == 1


# regression (phase-3 fixes) 5: linear citation parsing
def test_regress_cite_parser_fast():
    import time
    s = "[x " * 20000 + "@a" + " , y" * 20000 + "]"
    t0 = time.perf_counter()
    t, c = conv(s)
    assert time.perf_counter() - t0 < 1.0
    assert warned(c, "300 characters")


# regression (phase-3 fixes) 6-9
def test_regress_bracket_in_note_is_braced():
    t, _ = conv("[see @a, p. 4\\]]")
    assert "[{p.~4]}]{a}" in t


def test_regress_unparsed_bracket_warns():
    _t, c = conv("[look @ here, ok]")
    assert warned(c, "not a valid citation")


def test_regress_multicite_followed_by_bracket():
    t, _ = conv("[see @a; @b, p. 2][3]")
    assert "\\parencites[see][]{a}[p.~2]{b}{}[3]" in t


def test_regress_multi_paragraph_footnote():
    t, c = conv("A[^1]\n\n[^1]: first\n\n    second\n")
    assert "\\footnote{first \\par second}" in t.replace("\\par  ", "\\par ")
    t, c = conv("A[^1]\n\n[^1]: first\nlazy\n")
    assert warned(c, "not indented")


# regression (phase-3 fixes) 10-13
def test_regress_mail_strict():
    c = Converter("article")
    assert "\\href{mailto:a@b.org}" in build._mail("a@b.org", c)
    assert "\\href" not in build._mail("a b@c", c) and warned(c, "not a valid address")


def test_regress_config_warnings(tmp_path):
    c = cfg_of(tmp_path / "a", paper=("format: apa\napa_variant: student\n"),
               extra='authors:\n  - {name: A, affiliation: [X, X, Y], orcid: "0000-0002-1825-0097", corresponding: true}\n'
                     '  - {name: B, corresponding: true}\n')
    assert c.authors[0]["affiliations"] == ["X", "Y"]
    assert any("ignored for the APA student" in w for w in c.warnings)
    c = cfg_of(tmp_path / "b", paper="format: apa\n", extra='citations: {style: ieee}\n'
               'authors:\n  - {name: A, corresponding: true}\n  - {name: B, corresponding: true}\n')
    assert any("only the first" in w for w in c.warnings)
    assert any("does not match" in w for w in c.warnings)


def test_regress_convert_sections_split(tmp_path):
    p = project(tmp_path, paper_yaml(extra="sections: [content/01-a.md]\nappendices: [content/02-b.md]\n"),
                files=("content/01-a.md", "content/02-b.md"))
    cfg = load_config(p)
    (main, apps), _w, _u = build.convert_sections(cfg, p / "build", None)
    assert len(main) == 1 and len(apps) == 1


# regression (phase-3 round 2)
def test_r2_footnote_in_table_cell_and_abstract():
    c = Converter("article")
    c.footnote_defs["a"] = (1, "note")
    with c.context("a table cell"):
        c.inline("x[^a]", 1)
    assert warned(c, "inside a table cell")
    c2 = Converter("article")
    c2.footnote_defs["a"] = (1, "note")
    with c2.context("the abstract"):
        c2.inline("x[^a]", 1)
    assert warned(c2, "inside the abstract")


def test_r2_revisions_and_abstract_context(tmp_path):
    from btx import srs as _srs
    import inspect
    src = inspect.getsource(_srs)
    assert 'conv.context("a table cell")' in src and 'conv.context("the abstract")' in src
    assert 'conv.context("the author note")' in inspect.getsource(build)


def _timed(s, doc="article"):
    import time
    c = Converter(doc)
    t0 = time.perf_counter()
    c.convert(s)
    assert time.perf_counter() - t0 < 2.0


def test_r2_adversarial_bold():
    _timed("**a" + "x" * 200_000)
    _timed("**a " * 50_000)


def test_r2_adversarial_emphasis():
    _timed("*a " * 66_000)
    _timed("*a" + "b " * 100_000)


def test_r2_adversarial_autolink():
    _timed("<http://" * 25_000)
    _timed("<http://" + "a" * 200_000)


def test_r2_adversarial_comment():
    _timed("<!-- " * 40_000)
    _timed("<!--" * 50_000 + "-->")


def test_r2_adversarial_heading():
    _timed("# a " + "# " * 100_000 + "x")
    _timed("# a" + " " * 200_000 + "#x")


def test_r2_heading_trailing_hash_behaviour():
    t, _c = conv("# Title ##\n")
    assert "{Title}" in t
    t, _c = conv("# C#\n")
    assert r"{C\#}" in t


def test_r2_warning_cap():
    c = Converter("article")
    for i in range(50):
        c.warn(i, f"footnote [^f{i}] is not defined; left as text")
    assert len(c.warnings) == 21
    assert "30 more similar warnings suppressed" in c.warnings[-1][1]
    for i in range(30):
        c.error(i, f"image 'p{i}.png' rejected: missing")
    assert len(c.errors) == 21 and "10 more similar errors suppressed" in c.errors[-1][1]
    c.warn(1, "something else")
    assert c.warnings[-1][1] == "something else"


def test_r2_email_bracket_no_cite_warning():
    t, c = conv("See [contact: x@y.org] now.\n")
    assert not warned(c, "not a valid citation")
    t, c = conv("See [x @ y] now.\n")
    assert warned(c, "not a valid citation")


def test_r2_unconverted_link_warns():
    t, c = conv("A [a [b] c](http://example.org) link.\n")
    assert warned(c, "link not converted")
    t, c = conv("A [ok](http://example.org) link.\n")
    assert not warned(c, "link not converted")
