"""Tests for phase 5: book, manual and cv types (config, md2tex, render, new.py).

Run: python -m pytest tests/test_phase5.py -q
"""
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402
from btx import texdist  # noqa: E402
from btx.config import ConfigError, load_config  # noqa: E402
from btx.md2tex import Converter  # noqa: E402


# ---------------------------------------------------------------- helpers
def project(tmp_path, yaml_text, files=("content/01-a.md",), extra_files=()):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "document.yaml").write_text(yaml_text, encoding="utf-8")
    for f in tuple(files) + tuple(extra_files):
        p = tmp_path / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# Intro\n\nText.\n", encoding="utf-8")
    return tmp_path


def indent(block):
    return "".join(f"  {l}\n" for l in block.strip().splitlines())


def book_yaml(book="", extra="", head='type: book\ntitle: "T"\n'):
    return head + ("book:\n" + indent(book) if book.strip() else "") + extra


def cv_yaml(cv='name: "Alex Sample"', extra=""):
    return "type: cv\n" + ("cv:\n" + indent(cv) if cv.strip() else "") + extra


def contact_yaml(**fields):
    lines = "\n".join(f"{k}: '{v}'" for k, v in fields.items())
    return cv_yaml('name: "Alex"\ncontact:\n' + indent(lines))


def fails(tmp_path, yaml_text, match, **kw):
    with pytest.raises(ConfigError, match=match) as ei:
        load_config(project(tmp_path, yaml_text, **kw))
    return ei.value


def conv(text, **kw):
    c = Converter(kw.pop("doc_class", "report"), **kw)
    return c.convert(text), c


def tex(text, **kw):
    return conv(text, **kw)[0]


def warned(c, frag):
    return any(frag in m for _, m in c.warnings)


def errored(c, frag):
    return any(frag in m for _, m in c.errors)


def render(proj):
    cfg = load_config(proj)
    bd = Path(proj) / "build"
    bd.mkdir(exist_ok=True)
    files, _warns, used = build.convert_sections(cfg, bd, build.make_srs(cfg))
    build.render_main(cfg, files, bd, None, used)
    return (bd / "main.tex").read_text(encoding="utf-8")


def pos(text, needle):
    i = text.find(needle)
    assert i >= 0, f"{needle!r} not found in rendered tex"
    return i


# ---------------------------------------------------------------- config: type-only keys
def test_types_accepted(tmp_path):
    assert load_config(project(tmp_path / "b", 'type: book\ntitle: "T"\n')).type == "book"
    assert load_config(project(tmp_path / "m", 'type: manual\ntitle: "T"\n')).type == "manual"
    assert load_config(project(tmp_path / "c", cv_yaml())).type == "cv"


@pytest.mark.parametrize("typ", ["report", "paper", "slides", "manual"])
def test_book_key_rejected_for_other_types(tmp_path, typ):
    fails(tmp_path, f'type: {typ}\ntitle: "T"\nbook:\n  twoside: true\n', "only valid for type book")


@pytest.mark.parametrize("typ", ["report", "paper", "book", "manual"])
def test_cv_key_rejected_for_other_types(tmp_path, typ):
    fails(tmp_path, f'type: {typ}\ntitle: "T"\ncv:\n  name: "A"\n', "only valid for type cv")


@pytest.mark.parametrize("key", ["lof", "lot"])
@pytest.mark.parametrize("typ", ["paper", "slides", "cv"])
def test_lof_lot_rejected_for_other_types(tmp_path, typ, key):
    extra = f"{key}: true\n"
    yaml = cv_yaml(extra=extra) if typ == "cv" else f'type: {typ}\ntitle: "T"\n{extra}'
    fails(tmp_path, yaml, key)


@pytest.mark.parametrize("typ", ["report", "book", "manual"])
def test_lof_lot_accepted(tmp_path, typ):
    c = load_config(project(tmp_path, f'type: {typ}\ntitle: "T"\nlof: true\nlot: true\n'))
    assert c.lof is True and c.lot is True


def test_lof_lot_default_false_and_bad_value(tmp_path):
    c = load_config(project(tmp_path / "a", 'type: book\ntitle: "T"\n'))
    assert (c.lof, c.lot) == (False, False)
    fails(tmp_path / "b", 'type: book\ntitle: "T"\nlof: "yes"\n', "true or false")


def test_part_entries_only_for_book(tmp_path):
    yaml = 'type: manual\ntitle: "T"\nsections:\n  - part: "X"\n  - content/01-a.md\n'
    fails(tmp_path, yaml, "only valid for type book")


def test_book_parts_positions(tmp_path):
    yaml = ('type: book\ntitle: "T"\nsections:\n  - part: "One"\n  - content/01-a.md\n'
            '  - part: "Two"\n  - content/02-b.md\n')
    c = load_config(project(tmp_path, yaml, files=("content/01-a.md", "content/02-b.md")))
    assert c.parts == [(0, "One"), (1, "Two")]
    assert c.sections == ["content/01-a.md", "content/02-b.md"]


def test_book_parts_cap(tmp_path):
    items = "".join(f'  - part: "P{i}"\n' for i in range(51)) + "  - content/01-a.md\n"
    fails(tmp_path, 'type: book\ntitle: "T"\nsections:\n' + items, "at most 50 parts")


def test_book_part_title_limits_and_shape(tmp_path):
    fails(tmp_path / "a", 'type: book\ntitle: "T"\nsections:\n  - part: ""\n  - content/01-a.md\n', "title")
    fails(tmp_path / "b", f'type: book\ntitle: "T"\nsections:\n  - part: "{"x" * 201}"\n  - content/01-a.md\n',
          "title")
    fails(tmp_path / "c", 'type: book\ntitle: "T"\nsections:\n  - {part: "X", other: 1}\n  - content/01-a.md\n',
          "exactly")


def test_book_defaults_and_values(tmp_path):
    c = load_config(project(tmp_path / "a", 'type: book\ntitle: "T"\n'))
    assert (c.twoside, c.dedication, c.preface) == (False, "", "")
    c = load_config(project(tmp_path / "b", book_yaml('twoside: true\ndedication: "For you"\npreface: preface.md'),
                            extra_files=("preface.md",)))
    assert (c.twoside, c.dedication, c.preface) == (True, "For you", "preface.md")


def test_book_twoside_must_be_bool(tmp_path):
    fails(tmp_path, book_yaml('twoside: "yes"'), "book.twoside")


def test_book_unknown_key(tmp_path):
    fails(tmp_path, book_yaml("colour: red"), "unknown key")


def test_book_dedication_length(tmp_path):
    load_config(project(tmp_path / "ok", book_yaml('dedication: "' + "d" * 500 + '"')))
    fails(tmp_path / "bad", book_yaml('dedication: "' + "d" * 501 + '"'), "at most 500")


@pytest.mark.parametrize("path", ["../outside.md", "/etc/passwd.md", "missing.md", "preface.txt"])
def test_book_preface_path_must_be_inside_and_exist(tmp_path, path):
    fails(tmp_path / "p", book_yaml(f"preface: {path}"), "book.preface", extra_files=("preface.txt",))


def test_book_preface_excluded_from_default_sections(tmp_path):
    p = project(tmp_path, book_yaml("preface: content/00-preface.md"),
                files=("content/00-preface.md", "content/01-a.md"))
    assert load_config(p).sections == ["content/01-a.md"]


# ---------------------------------------------------------------- config: cv
def test_cv_requires_name(tmp_path):
    fails(tmp_path / "a", cv_yaml(cv='headline: "x"'), "cv.name")
    fails(tmp_path / "b", cv_yaml(cv='name: "  "'), "cv.name")
    fails(tmp_path / "c", "type: cv\n", "cv")


def test_cv_title_not_required_and_derived(tmp_path):
    c = load_config(project(tmp_path, cv_yaml(cv='name: "Alex Sample"\nheadline: "Eng"')))
    assert c.title == "Alex Sample" and c.cv_name == "Alex Sample" and c.cv_headline == "Eng"
    assert c.authors[0]["name"] == "Alex Sample"
    assert c.toc is False


def test_cv_name_headline_limits(tmp_path):
    fails(tmp_path / "a", cv_yaml(cv='name: "' + "n" * 121 + '"'), "at most 120")
    fails(tmp_path / "b", cv_yaml(cv='name: "A"\nheadline: "' + "h" * 201 + '"'), "at most 200")


def test_cv_photo_rejected(tmp_path):
    fails(tmp_path, cv_yaml(cv='name: "A"\nphoto: me.jpg'), "photo")


def test_cv_unknown_key(tmp_path):
    fails(tmp_path, cv_yaml(cv='name: "A"\nage: 3'), "unknown key")


def test_cv_publications_bool(tmp_path):
    fails(tmp_path, cv_yaml(cv='name: "A"\npublications: "yes"'), "cv.publications")


def test_cv_ignored_fields_warn(tmp_path):
    c = load_config(project(tmp_path, cv_yaml(extra='title: "Other"\nabstract: "x"\n')))
    assert any("title is ignored" in w for w in c.warnings)
    assert any("abstract" in w for w in c.warnings)


def test_cv_publications_without_bib_warns(tmp_path):
    c = load_config(project(tmp_path, cv_yaml(cv='name: "A"\npublications: true')))
    assert any("citations.bib" in w for w in c.warnings)


def test_cv_publications_sorting_ydnt(tmp_path):
    p = project(tmp_path, cv_yaml(cv='name: "A"\npublications: true',
                                  extra="citations:\n  bib: references.bib\n"))
    (p / "references.bib").write_text("@misc{a, title={T}, author={X}, year={2020}}\n", encoding="utf-8")
    c = load_config(p)
    assert c.citation_sorting == "ydnt" and c.publications is True


GOOD_CONTACT = {
    "email": "alex.sample@example.org", "phone": "+00 (000) 000-000", "website": "https://alex.example.org/a?b=1",
    "location": "Sampleville", "linkedin": "alex-sample", "github": "alexsample", "orcid": "0000-0002-1825-0097",
}


def test_cv_contact_all_valid(tmp_path):
    assert load_config(project(tmp_path, contact_yaml(**GOOD_CONTACT))).cv_contact == GOOD_CONTACT


def test_cv_contact_empty_values_dropped(tmp_path):
    assert load_config(project(tmp_path, contact_yaml(email="", github="x"))).cv_contact == {"github": "x"}


@pytest.mark.parametrize("key,bad", [
    ("email", "not-an-email"),
    ("email", "a@b"),
    ("email", "a b@example.org"),
    ("email", "a" * 120 + "@example.org"),
    ("phone", "call me"),
    ("phone", "12"),
    ("website", "javascript:alert(1)"),
    ("website", "ftp://example.org"),
    ("website", "example.org"),
    ("website", "https://exa mple.org"),
    ("website", 'https://example.org/a"b'),
    ("website", "https://example.org/a{b}"),
    ("website", "https://example.org/a\\b"),
    ("website", "https://example.org/" + "a" * 200),
    ("location", "x" * 101),
    ("linkedin", "https://linkedin.com/in/alex"),
    ("linkedin", "alex sample"),
    ("linkedin", "a/b"),
    ("github", "https://github.com/alex"),
    ("github", "al_ex"),
    ("github", "x" * 101),
    ("orcid", "0000-0002-1825-0098"),   # bad checksum
    ("orcid", "1234"),
    ("orcid", "0000000218250097"),
])
def test_cv_contact_invalid(tmp_path, key, bad):
    fails(tmp_path, contact_yaml(**{key: bad.replace("'", "''")}), f"cv.contact.{key}")


def test_cv_contact_website_with_single_quote(tmp_path):
    fails(tmp_path, contact_yaml(website="https://e.org/a''b"), "cv.contact.website")


def test_cv_contact_orcid_x_check_digit(tmp_path):
    c = load_config(project(tmp_path, contact_yaml(orcid="0000-0001-5109-3700")))
    assert c.cv_contact["orcid"] == "0000-0001-5109-3700"


def test_cv_contact_unknown_key(tmp_path):
    fails(tmp_path, contact_yaml(fax="1"), "unknown key")


def test_cv_contact_not_mapping(tmp_path):
    fails(tmp_path, cv_yaml('name: "A"\ncontact: "x"'), "cv.contact")


# ---------------------------------------------------------------- config: manual revisions
REV = '  - {version: "1.0", date: "2026-03-02", author: "A", changes: "First."}\n'


def test_manual_revisions_parsed(tmp_path):
    c = load_config(project(tmp_path, 'type: manual\ntitle: "T"\nrevisions:\n' + REV))
    assert len(c.revisions) == 1 and c.revisions[0]["version"] == "1.0"


def test_manual_revisions_cap_200(tmp_path):
    ok = 'type: manual\ntitle: "T"\nrevisions:\n' + REV * 200
    assert len(load_config(project(tmp_path / "ok", ok)).revisions) == 200
    fails(tmp_path / "bad", 'type: manual\ntitle: "T"\nrevisions:\n' + REV * 201, "at most 200")


def test_manual_revision_needs_version(tmp_path):
    fails(tmp_path, 'type: manual\ntitle: "T"\nrevisions:\n  - {date: "2026-01-01"}\n', "version")


@pytest.mark.parametrize("typ", ["report", "book", "paper"])
def test_revisions_rejected_for_other_types(tmp_path, typ):
    fails(tmp_path, f'type: {typ}\ntitle: "T"\nrevisions:\n' + REV, "revisions")


@pytest.mark.parametrize("key", ["requirements", "approvals", "glossary"])
def test_srs_only_keys_rejected_for_manual(tmp_path, key):
    fails(tmp_path, f'type: manual\ntitle: "T"\n{key}: []\n', "only valid for type srs")


def test_appendices_allowed_for_book_manual_not_cv(tmp_path):
    for typ in ("book", "manual"):
        c = load_config(project(tmp_path / typ, f'type: {typ}\ntitle: "T"\nappendices: [appendices/a.md]\n',
                                extra_files=("appendices/a.md",)))
        assert c.appendices == ["appendices/a.md"]
    fails(tmp_path / "cv", cv_yaml(extra="appendices: [appendices/a.md]\n"), "appendices",
          extra_files=("appendices/a.md",))


def kconv(text, **kw):
    return conv(text, kbd=True, **kw)


def ktex(text, **kw):
    return kconv(text, **kw)[0]


# ---------------------------------------------------------------- md2tex: kbd and menu
def test_kbd_single():
    assert r"\btxkbd{Enter}" in ktex("Press [[Enter]].")


def test_kbd_combo():
    assert r"\btxkbd{Ctrl}+\btxkbd{Shift}+\btxkbd{S}" in ktex("Press [[Ctrl+Shift+S]].")


def test_kbd_plus_key():
    assert r"\btxkbd{Ctrl}+\btxkbd{+}" in ktex("Zoom [[Ctrl++]].")
    assert r"\btxkbd{+}" in ktex("Key [[+]].")


def test_kbd_escapes_special_chars():
    out = ktex("Key [[Ctrl+&]] and [[Alt+_]].")
    assert r"\btxkbd{\&}" in out and r"\btxkbd{\_}" in out


def test_menu_path():
    assert r"\btxmenu{File}{Save As}" in ktex("Open [[File > Save As]].")


def test_menu_nested_more_than_two_parts():
    out = ktex("Go [[File > Export > PDF > Tagged]].")
    assert r"\btxmenu{\btxmenu{\btxmenu{File}{Export}}{PDF}}{Tagged}" in out


@pytest.mark.parametrize("token", [
    "[[Ctrl+]]", "[[+Ctrl]]", "[[x+ +y]]", "[[" + "x" * 41 + "]]", "[[" + "+".join(["k"] * 9) + "]]",
    "[[A > ]]", "[[ > B]]"])
def test_invalid_tokens_left_as_text_with_warning(token):
    out, c = kconv(f"See {token} here.")
    assert r"\btxkbd" not in out and r"\btxmenu" not in out
    assert warned(c, "left as text")
    assert not c.errors


def test_invalid_token_text_survives():
    out, _ = kconv("See [[Ctrl+]] here.")
    assert "Ctrl" in out


def test_kbd_max_parts_boundary():
    assert ktex("[[" + "+".join(["a"] * 8) + "]]").count(r"\btxkbd") == 8


def test_kbd_not_converted_in_inline_code():
    out = ktex("Type `[[Ctrl+C]]` literally.")
    assert r"\btxkbd" not in out and r"\texttt" in out


def test_kbd_not_converted_in_fence():
    out = ktex("```\n[[Ctrl+C]]\n```\n")
    assert r"\btxkbd" not in out and "Ctrl" in out


def test_kbd_coexists_with_citation():
    out, c = kconv("Use [[Ctrl+C]] as shown in [@key1] and [[File > Open]].", bibkeys={"key1"})
    assert r"\btxkbd{Ctrl}" in out and r"\btxmenu{File}{Open}" in out
    assert "cite" in out and "key1" in out
    assert not c.errors


def test_kbd_coexists_with_link_and_footnote():
    out = ktex("Press [[Esc]], see [docs](https://example.org) and a note[^1].\n\n[^1]: The note.\n")
    assert r"\btxkbd{Esc}" in out
    assert r"\href{https://example.org}{docs}" in out
    assert r"\footnote" in out


def test_kbd_inside_bold_and_list():
    out = ktex("- **Press [[Enter]]** now\n")
    assert r"\btxkbd{Enter}" in out and r"\textbf" in out


def test_caution_callout():
    out = tex("> [!CAUTION]\n> Do not unplug.\n")
    assert "btxcaution" in out and "Do not unplug." in out


# ---------------------------------------------------------------- md2tex: cv headings
def cvtex(text):
    return conv(text, doc_class="article", cv=True)


def test_cv_h1_warns_and_acts_as_section():
    out, c = cvtex("# Experience\n")
    assert r"\section{Experience}" in out
    assert warned(c, "'#' heading in a cv")


def test_cv_h2_section():
    out, c = cvtex("## Experience\n")
    assert r"\section{Experience}" in out and not c.warnings


@pytest.mark.parametrize("body,expected", [
    ("Role | Org", r"\btxcventry{Role}{Org}{}{}"),
    ("Role | Org | 2020", r"\btxcventry{Role}{Org}{2020}{}"),
    ("Role | Org | 2020 | City", r"\btxcventry{Role}{Org}{2020}{City}"),
    ("Role |", r"\btxcventry{Role}{}{}{}"),
])
def test_cv_entry_pipe_fields(body, expected):
    out, c = cvtex(f"### {body}\n")
    assert expected in out and not c.errors


def test_cv_entry_escaped_pipe_is_literal():
    out, c = cvtex("### Dev \\| Ops | Org\n")
    assert not c.errors
    entry = re.search(r"\\btxcventry\{(.*?)\}\{Org\}\{\}\{\}", out)
    assert entry and entry.group(1) != "Dev " and "Ops" in entry.group(1)


def test_cv_escaped_pipe_only_is_plain_subsection():
    out, _ = cvtex("### A \\| B\n")
    assert r"\btxcventry" not in out and r"\subsection*" in out


def test_cv_entry_too_many_fields_error():
    out, c = cvtex("### a | b | c | d | e\n")
    assert errored(c, "at most 4")
    assert r"\btxcventry" not in out


def test_cv_plain_h3_and_h4():
    out, _ = cvtex("### Skills\n\n#### Tools\n")
    assert r"\subsection*{Skills}" in out and r"\subsubsection*{Tools}" in out


def test_cv_entry_fields_are_escaped():
    out, _ = cvtex("### R&D lead | A_B & Co | 50% | #1\n")
    assert r"R\&D" in out and r"A\_B" in out and r"50\%" in out


def test_non_cv_pipe_heading_not_entry():
    assert r"\btxcventry" not in tex("### Role | Org\n")


# ---------------------------------------------------------------- md2tex: unnumbered (preface)
def test_unnumbered_h1_starred_with_toc_entry():
    out, _ = conv("# Preface\n\nHello.\n", unnumbered=True)
    assert r"\chapter*{Preface}" in out
    assert r"\addcontentsline{toc}{chapter}{Preface}" in out


def test_unnumbered_h2_starred_no_toc_entry():
    out, _ = conv("# Preface\n\n## Thanks\n", unnumbered=True)
    assert r"\section*{Thanks}" in out
    assert out.count(r"\addcontentsline") == 1


def test_numbered_default_has_no_addcontentsline():
    out, _ = conv("# Chapter\n")
    assert r"\chapter{Chapter}" in out and r"\addcontentsline" not in out


# ---------------------------------------------------------------- render: book
@pytest.fixture
def book(tmp_path):
    yaml = ('type: book\ntitle: "T"\nlof: true\nlot: true\nbook:\n  twoside: true\n  dedication: "For all"\n'
            '  preface: preface.md\ncitations:\n  bib: references.bib\n'
            'sections:\n  - part: "Part One"\n  - content/01-a.md\n  - content/02-b.md\n'
            'appendices: [appendices/a.md]\n')
    p = project(tmp_path, yaml, files=("content/01-a.md", "content/02-b.md"),
                extra_files=("appendices/a.md",))
    (p / "preface.md").write_text("# Preface\n\nHello [@k].\n", encoding="utf-8")
    (p / "references.bib").write_text("@misc{k, title={T}, author={X}, year={2020}}\n", encoding="utf-8")
    return p


def test_render_book_ordering(book):
    t = render(book)
    preface_input = re.search(r"\\input\{(build/content/\d+-preface\.tex)\}", t).group(0)
    order = [r"\frontmatter", r"\btxmaketitle", r"\btxdedication{For all}", preface_input,
             r"\tableofcontents", r"\mainmatter", r"\part{Part One}", r"\input{build/content/01-a.tex}",
             r"\btxappendix", r"\backmatter", r"\printbibliography"]
    idx = [pos(t, o) for o in order]
    assert idx == sorted(idx), list(zip(order, idx))


def test_render_book_class_and_options(book):
    t = render(book)
    assert r"\documentclass[11pt,a4paper,twoside]{book}" in t
    assert r"\listoffigures" in t and r"\listoftables" in t


def test_render_book_oneside_default(tmp_path):
    t = render(project(tmp_path, 'type: book\ntitle: "T"\n'))
    assert r"\documentclass[11pt,a4paper,oneside]{book}" in t
    assert r"\btxdedication" not in t and r"\part{" not in t and r"\listoffigures" not in t


def test_render_book_preface_is_unnumbered(book):
    render(book)
    f = next((book / "build" / "content").glob("*-preface.tex"))
    pre = f.read_text(encoding="utf-8")
    assert r"\chapter*{Preface}" in pre and r"\addcontentsline{toc}{chapter}{Preface}" in pre


def test_render_book_preface_not_a_chapter(book):
    t = render(book)
    assert t.count("-preface.tex") == 1


def test_render_book_parts_between_chapters(tmp_path):
    yaml = ('type: book\ntitle: "T"\nsections:\n  - content/01-a.md\n  - part: "Late"\n  - content/02-b.md\n')
    t = render(project(tmp_path, yaml, files=("content/01-a.md", "content/02-b.md")))
    a, late, b = (pos(t, x) for x in (r"01-a.tex", r"\part{Late}", r"02-b.tex"))
    assert a < late < b


def test_render_book_part_title_escaped(tmp_path):
    yaml = 'type: book\ntitle: "T"\nsections:\n  - part: "R&D #1"\n  - content/01-a.md\n'
    assert r"\part{R\&D \#1}" in render(project(tmp_path, yaml))


def test_render_book_dedication_escaped(tmp_path):
    t = render(project(tmp_path, book_yaml('dedication: "Tom & Jerry 50%"')))
    d = re.search(r"\\btxdedication\{.*", t).group(0)
    assert r"\&" in d and r"\%" in d


def test_render_book_dedication_paragraphs(tmp_path):
    t = render(project(tmp_path, book_yaml('dedication: "One\\n\\nTwo"')))
    assert r"One \par Two" in t


# ---------------------------------------------------------------- render: manual
def test_render_manual_revisions_before_toc(tmp_path):
    t = render(project(tmp_path, 'type: manual\ntitle: "T"\nrevisions:\n' + REV))
    assert r"\documentclass[11pt,a4paper]{report}" in t
    rev, toc = pos(t, "Revision history"), pos(t, r"\tableofcontents")
    assert pos(t, r"\btxmaketitle") < rev < toc < pos(t, r"\input{build/content/01-a.tex}")
    assert "First." in t


def test_render_manual_no_revisions_no_table(tmp_path):
    assert "Revision history" not in render(project(tmp_path, 'type: manual\ntitle: "T"\n'))


def test_render_manual_spanish_label(tmp_path):
    t = render(project(tmp_path, 'type: manual\ntitle: "T"\nlang: es\nrevisions:\n' + REV))
    assert "Historial de revisiones" in t


def test_render_manual_has_no_book_macros(tmp_path):
    t = render(project(tmp_path, 'type: manual\ntitle: "T"\nlof: true\n'))
    assert r"\frontmatter" not in t and r"\mainmatter" not in t and r"\listoffigures" in t


# ---------------------------------------------------------------- render: cv
def cv_project(tmp_path, cv='name: "Alex Sample"', extra=""):
    return project(tmp_path, cv_yaml(cv, extra))


def test_render_cv_header_and_class(tmp_path):
    t = render(cv_project(tmp_path, 'name: "Alex Sample"\nheadline: "Engineer"'))
    assert r"\documentclass[10pt,a4paper]{article}" in t
    assert r"\btxsetupcv" in t
    assert r"\btxcvheader{Alex Sample}{Engineer}{}" in t
    assert r"\btxmaketitle" not in t and r"\tableofcontents" not in t
    assert r"\printbibliography" not in t


def test_render_cv_header_escaping(tmp_path):
    cv = 'name: "A & B_C #1"\nheadline: "100% {x} $y"\ncontact:\n  location: "R&D, 50%"'
    t = render(cv_project(tmp_path, cv))
    hdr = re.search(r"\\btxcvheader\{.*", t).group(0)
    assert r"A \& B\_C \#1" in hdr
    assert r"100\% " in hdr and r"\{x\}" in hdr and r"\$y" in hdr
    assert r"R\&D, 50\%" in hdr


def test_render_cv_contact_items(tmp_path):
    cv = 'name: "A"\ncontact:\n' + indent("\n".join(f'{k}: "{v}"' for k, v in GOOD_CONTACT.items()))
    t = render(cv_project(tmp_path, cv))
    assert r"\href{mailto:alex.sample@example.org}" in t
    assert "Email: " in t and "Phone: " in t and "Web: " in t
    assert r"\href{https://linkedin.com/in/alex-sample}" in t
    assert r"\href{https://github.com/alexsample}" in t
    assert r"\href{https://orcid.org/0000-0002-1825-0097}" in t
    assert "LinkedIn: " in t and "GitHub: " in t and "ORCID: " in t


def test_render_cv_contact_spanish_labels(tmp_path):
    cv = 'name: "A"\ncontact:\n  email: "a@example.org"\n  phone: "123"\n'
    t = render(cv_project(tmp_path, cv, extra="lang: es\n"))
    assert "Correo: " in t and "Tel.: " in t


def test_render_cv_publications_ydnt_spanish(tmp_path):
    p = cv_project(tmp_path, 'name: "A"\npublications: true', extra="lang: es\ncitations:\n  bib: references.bib\n")
    (p / "references.bib").write_text("@misc{k, title={T}, author={X}, year={2020}}\n", encoding="utf-8")
    t = render(p)
    assert "sorting=ydnt" in t
    assert r"\nocite{*}" in t
    assert r"\printbibliography[heading=bibintoc,title={Publicaciones}]" in t


def test_render_cv_publications_ydnt_english(tmp_path):
    p = cv_project(tmp_path, 'name: "A"\npublications: true', extra="citations:\n  bib: references.bib\n")
    (p / "references.bib").write_text("@misc{k, title={T}, author={X}, year={2020}}\n", encoding="utf-8")
    assert "title={Publications}" in render(p)


def test_render_cv_bib_without_publications_or_cites_not_printed(tmp_path):
    p = cv_project(tmp_path, 'name: "A"', extra="citations:\n  bib: references.bib\n")
    (p / "references.bib").write_text("@misc{k, title={T}, author={X}, year={2020}}\n", encoding="utf-8")
    t = render(p)
    assert r"\printbibliography" not in t and r"\nocite" not in t


def test_render_cv_section_conversion(tmp_path):
    p = cv_project(tmp_path)
    (p / "content" / "01-a.md").write_text("## Experience\n\n### Dev | Org | 2020 | Here\n\n- did\n",
                                           encoding="utf-8")
    render(p)
    out = next((p / "build" / "content").glob("*.tex")).read_text(encoding="utf-8")
    assert r"\section{Experience}" in out and r"\btxcventry{Dev}{Org}{2020}{Here}" in out


def test_render_cv_entry_error_fails_build(tmp_path):
    p = cv_project(tmp_path)
    (p / "content" / "01-a.md").write_text("### a | b | c | d | e\n", encoding="utf-8")
    cfg = load_config(p)
    (p / "build").mkdir()
    with pytest.raises(build.BuildError, match="at most 4"):
        build.convert_sections(cfg, p / "build", build.make_srs(cfg))


# ---------------------------------------------------------------- new.py
def run_new(*args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "new.py"), *map(str, args)],
                          capture_output=True, text=True)


@pytest.mark.parametrize("kind", ["book", "manual", "cv"])
def test_new_scaffold_loads_and_renders(tmp_path, kind):
    t = tmp_path / kind
    r = run_new(kind, t)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (t / "document.yaml").is_file()
    c = load_config(t)
    assert c.type == kind and c.sections
    out = render(t)
    assert r"\begin{document}" in out and r"\end{document}" in out


def test_new_book_scaffold_contents(tmp_path):
    t = tmp_path / "b"
    assert run_new("book", t).returncode == 0
    c = load_config(t)
    assert c.preface == "preface.md" and c.dedication and c.parts
    assert (t / "references.bib").is_file()
    assert c.preface not in c.sections


def test_new_manual_scaffold_contents(tmp_path):
    t = tmp_path / "m"
    assert run_new("manual", t).returncode == 0
    c = load_config(t)
    assert len(c.revisions) >= 1 and c.lof is True
    assert "[[" in "".join((t / s).read_text(encoding="utf-8") for s in c.sections)


def test_new_cv_scaffold_contents(tmp_path):
    t = tmp_path / "c"
    assert run_new("cv", t).returncode == 0
    c = load_config(t)
    assert c.cv_name and c.publications is True and c.bib == "references.bib"
    assert set(c.cv_contact) == {"email", "phone", "website", "location", "linkedin", "github", "orcid"}
    assert c.warnings == []


@pytest.mark.parametrize("kind", ["book", "manual", "cv"])
def test_new_rejects_format_and_engine(tmp_path, kind):
    assert run_new(kind, tmp_path / "x", "--format", "apa").returncode == 2
    assert run_new(kind, tmp_path / "y", "--engine", "beamer").returncode == 2
    assert not (tmp_path / "x").exists() and not (tmp_path / "y").exists()


@pytest.mark.parametrize("kind", ["book", "manual", "cv"])
def test_new_refuses_non_empty_target(tmp_path, kind):
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    assert run_new(kind, tmp_path).returncode == 1


def test_new_unknown_type_lists_new_types(tmp_path):
    r = run_new("novel", tmp_path / "x")
    assert r.returncode == 2 and all(k in r.stdout for k in ("book", "manual", "cv"))


# ---------------------------------------------------------------- fix-round regressions
import random  # noqa: E402

from btx import safe  # noqa: E402

ALLOWED_CS = {"btxkbd", "btxmenu", "textbackslash", "textasciicircum", "textasciitilde", "enquote"}


def stray_cs(out):
    """Control sequences in generated TeX other than the allowed ones and escaped specials."""
    bad = []
    for m in re.findall(r"\\([A-Za-z]+|[^A-Za-z])", out):
        if m in ALLOWED_CS or m in list("%#$&_{}"):
            continue
        bad.append(m)
    return bad


@pytest.mark.parametrize("token", [
    "[[Ctrl+]]", "[[+Ctrl]]", "[[a+b+c+d+e+f+g+h+i]]", "[[" + "x" * 41 + "]]", "[[A > > B]]", "[[A >  ]]",
    "[[^1]]", "[[ ^x ]]",
])
def test_kbd_invalid_tokens_stay_escaped_text(token):
    out = tex(token + "\n", kbd=True)
    assert r"\btxkbd" not in out and r"\btxmenu" not in out
    assert "[[" in out and not stray_cs(out)


def test_kbd_at_led_token_is_never_kbd():
    out = tex("[[@cite]]" + chr(10), kbd=True)   # citation markup, not a key token
    assert chr(92) + "btxkbd" not in out and chr(92) + "btxmenu" not in out


def test_kbd_invalid_with_dangerous_payload_never_raw():
    out = tex("[[\\directlua{x}+]] [[\\input{a} > ]] [[^\\write18]] [[@\\input{x}]]\n", kbd=True)
    assert not stray_cs(out)
    assert safe.lint_tex(out) == []


def test_kbd_fuzz_no_stray_control_sequences():
    rnd = random.Random(1234)
    alphabet = list("\\%#$&_~^{}+>") + [" ", " ", "a", "b"]
    for _ in range(3000):
        body = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(1, 30)))
        text = f"x [[{body}]] y\n"
        try:
            out = tex(text, kbd=True)
        except Exception as e:  # noqa: BLE001
            pytest.fail(f"converter crashed on {text!r}: {e!r}")
        # a user-written $...$ / $$...$$ span legitimately becomes \(...\) / \[...\] (math is not escaped)
        out = re.sub(r"\\\(.*?\\\)|\\\[.*?\\\]", "", out, flags=re.S)
        bad = stray_cs(out)
        assert not bad, f"{text!r} -> {bad} in {out!r}"
        assert safe.lint_tex(out) == [], text


def test_kbd_valid_tokens_convert():
    out = tex("[[Ctrl+C]] [[File > Open]] [[Ctrl++]]\n", kbd=True)
    assert out.count(r"\btxkbd") >= 4 and r"\btxmenu" in out


def _convert_one(tmp_path, head, md="# A\n\nPress [[1]] now.\n"):
    p = project(tmp_path, head)
    (p / "content" / "01-a.md").write_text(md, encoding="utf-8")
    cfg = load_config(p)
    bd = p / "build"
    bd.mkdir()
    res = build.convert_sections(cfg, bd, build.make_srs(cfg))
    return next((bd / "content").glob("*.tex")).read_text(encoding="utf-8"), res


@pytest.mark.parametrize("typ", ["report", "srs", "paper"])
def test_kbd_off_for_non_manual_pipeline(tmp_path, typ):
    try:
        out, _ = _convert_one(tmp_path, f'type: {typ}\ntitle: "T"\n')
    except ConfigError as e:
        pytest.skip(f"minimal {typ} project not valid: {e}")
    assert r"\btxkbd" not in out and "[[1]]" in out


def test_kbd_on_for_manual_pipeline(tmp_path):
    out, _ = _convert_one(tmp_path, 'type: manual\ntitle: "T"\n')
    assert r"\btxkbd{1}" in out


@pytest.mark.parametrize("text", [
    "[[1]](http://x)\n",
    "[link](http://example.com/[[x]])\n",
    "see http://example.com/[[x]]\n",
    "<http://example.com/[[x]]>\n",
])
def test_kbd_links_and_urls_untouched_in_manual(text):
    out = tex(text, kbd=True)
    assert r"\btxkbd" not in out and r"\btxmenu" not in out


def test_kbd_max_tokens_one_warning_last_stays_text():
    from btx.md2tex import MAX_KBD_TOKENS
    assert MAX_KBD_TOKENS == 2000
    text = " ".join(f"[[k{i}]]" for i in range(2001)) + "\n"
    out, c = conv(text, kbd=True)
    assert out.count("\\btxkbd{") == 2000
    assert sum("more than 2000" in m for _, m in c.warnings) == 1
    assert "[[k2000]]" in out and "btxkbd{k2000}" not in out


def test_kbd_budget_shared_across_files(tmp_path):
    from btx import srs as srsmod
    items = [("a.md", " ".join(f"[[k{i}]]" for i in range(1500))),
             ("b.md", " ".join(f"[[k{i}]]" for i in range(1500)))]
    res = srsmod.convert_all(None, items, tmp_path, kbd=True)
    assert sum(t.count("\\btxkbd{") for _r, _c, t in res) == 2000
    assert sum(warned(c, "more than 2000") for _r, c, _t in res) == 1


# ---- build.py unsafe gate
def _unsafe_project(tmp_path, kind):
    if kind == "dedication":
        return project(tmp_path, book_yaml('dedication: "$\\\\immediate\\\\write16{Y}$"'))
    p = project(tmp_path, 'type: report\ntitle: "T"\n')
    (p / "content" / "01-a.md").write_text("# A\n\n```{=latex}\n\\input{/etc/passwd}\n```\n", encoding="utf-8")
    return p


def _no_tex(monkeypatch):
    monkeypatch.setattr(texdist, "find_texbin", lambda: (None, "path"))
    monkeypatch.setattr(texdist, "probe_documentmetadata", lambda *a, **k: True)


@pytest.mark.parametrize("kind", ["dedication", "rawblock"])
def test_build_unsafe_tex_fails_by_default(tmp_path, kind, capsys, monkeypatch):
    p = _unsafe_project(tmp_path, kind)
    _no_tex(monkeypatch)

    def boom(*a, **k):
        raise AssertionError("latexmk must not run")
    monkeypatch.setattr(build, "run_latexmk", boom)
    assert build.main([str(p)]) == 2
    assert "unsafe TeX" in capsys.readouterr().out


@pytest.mark.parametrize("kind", ["dedication", "rawblock"])
def test_build_allow_unsafe_tex_passes_gate(tmp_path, kind, monkeypatch):
    p = _unsafe_project(tmp_path, kind)
    _no_tex(monkeypatch)

    class Reached(Exception):
        pass

    def stop(*a, **k):
        raise Reached
    monkeypatch.setattr(build, "run_latexmk", stop)
    with pytest.raises(Reached):
        build.main([str(p), "--allow-unsafe-tex"])


def test_convert_sections_reports_unsafe_prefix(tmp_path):
    p = _unsafe_project(tmp_path, "rawblock")
    cfg = load_config(p)
    bd = p / "build"
    bd.mkdir()
    _files, warns, _used = build.convert_sections(cfg, bd, None)
    assert any(w.startswith(build.UNSAFE_PREFIX) and "input" in w for w in warns)


# ---- lint_tex
@pytest.mark.parametrize("tok", ["directlua", "write", "input", "immediate", "catcode", "openout"])
def test_lint_tex_flags_dangerous(tok):
    assert tok in safe.lint_tex("a \\" + tok + "{x} b")


def test_lint_tex_ignores_raw_blocks_and_lstlisting():
    raw = "\\input{mine}"
    assert safe.lint_tex("a\n" + raw + "\nb", raw_blocks=[raw]) == []
    assert safe.lint_tex("\\begin{lstlisting}\n\\directlua{x}\n\\end{lstlisting}") == []
    assert safe.lint_tex("\\begin{lstlisting}\n\\write\n\\end{lstlisting}\n\\directlua{y}") == ["directlua"]


def test_lint_tex_ignores_escaped_backslash():
    assert safe.lint_tex("\\textbackslash{}directlua{x}") == []
    assert safe.lint_tex(tex("\\directlua{x} \\input{y}\n")) == []


def test_lint_tex_raw_block_from_converter():
    out, c = conv("```{=latex}\n\\input{mine}\n```\n")
    assert c.raw_latex and safe.lint_tex(out, c.raw_latex) == []
    assert safe.lint_tex(out) == ["input"]


# ---- as_text
def test_as_text_strips_x01_x7f_keeps_tab_newline():
    assert safe.as_text("a\x01b\x7fc\td\ne") == "abc\td\ne"


# ---- preface / parts config
def test_preface_label_warns_and_dropped():
    out, c = conv("# Preface {#pre}\n\nText\n", unnumbered=True)
    assert warned(c, "label 'pre'") and "\\label{pre}" not in out and "pre" not in c.labels


@pytest.mark.parametrize("listed", ["content/00-preface.md", "content/00-PREFACE.md"])
def test_preface_in_sections_is_error(tmp_path, listed):
    y = book_yaml("preface: content/00-preface.md", extra=f"sections:\n  - {listed}\n  - content/01-a.md\n")
    fails(tmp_path, y, "also listed in sections", files=("content/00-preface.md", "content/01-a.md"))


@pytest.mark.parametrize("listed", ["appendices/p.md", "appendices/P.md"])
def test_preface_in_appendices_is_error(tmp_path, listed):
    y = book_yaml("preface: appendices/p.md", extra=f"appendices:\n  - {listed}\n")
    fails(tmp_path, y, "also listed in appendices", extra_files=("appendices/p.md",))


def test_adjacent_parts_error(tmp_path):
    y = book_yaml(extra='sections:\n  - part: "One"\n  - part: "Two"\n  - content/01-a.md\n')
    fails(tmp_path, y, "no section after it")


def test_trailing_part_fails(tmp_path):
    y = book_yaml(extra='sections:\n  - content/01-a.md\n  - part: "Last"\n')
    fails(tmp_path, y, "no section after it")


# ---- CV
def test_cv_pipe_inside_code_and_math_does_not_split():
    out, c = cvtex("### Dev `a|b` | Org $x|y$ | 2020\n")
    assert not c.errors and out.count("\\btxcventry") == 1
    assert "{2020}{}" in out
    out2, c2 = cvtex("### `a | b | c | d | e`\n")
    assert not c2.errors and "\\btxcventry" not in out2


def test_cv_all_empty_pipes_error():
    out, c = cvtex("### | | |\n")
    assert errored(c, "empty") and "\\btxcventry" not in out


def test_cv_too_many_fields_mentions_escaped_pipe():
    _out, c = cvtex("### a | b | c | d | e\n")
    assert errored(c, "\\|")


def test_cv_entry_label_warns_and_dropped():
    out, c = cvtex("### Dev | Org {#lbl}\n")
    assert warned(c, "label 'lbl'") and "\\label{lbl}" not in out and "\\btxcventry" in out


# ---- manual revision history, lof/lot
def test_manual_revision_history_has_phantomsection(tmp_path):
    t = render(project(tmp_path, 'type: manual\ntitle: "T"\nrevisions:\n' + REV))
    assert "\\phantomsection\\addcontentsline" in t[pos(t, "Revision history") - 200:pos(t, "\\tableofcontents")]


@pytest.mark.parametrize("flag,frag", [("lof", "lof is true"), ("lot", "lot is true")])
def test_lof_lot_warn_when_nothing_captioned(tmp_path, flag, frag):
    p = project(tmp_path, f'type: report\ntitle: "T"\n{flag}: true\n')
    cfg = load_config(p)
    bd = p / "build"
    bd.mkdir()
    _f, warns, _u = build.convert_sections(cfg, bd, None)
    assert any(frag in w for w in warns)


def test_lof_lot_no_table_warning_when_captioned(tmp_path):
    p = project(tmp_path, 'type: report\ntitle: "T"\nlof: true\nlot: true\n')
    (p / "content" / "01-a.md").write_text(
        "# A\n\nTable: Cap\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", encoding="utf-8")
    cfg = load_config(p)
    bd = p / "build"
    bd.mkdir()
    _f, warns, _u = build.convert_sections(cfg, bd, None)
    assert not any("lot is true" in w for w in warns)
    assert any("lof is true" in w for w in warns)


# ---------------------------------------------------------------- compile (needs TeX Live; skipped otherwise)
def _texbin():
    try:
        return texdist.find_texbin()[0]
    except Exception:
        return None


@pytest.mark.skipif(_texbin() is None, reason="no TeX distribution")
@pytest.mark.parametrize("kind", ["book", "manual", "cv"])
def test_compile_scaffold(tmp_path, kind):
    t = tmp_path / kind
    assert run_new(kind, t).returncode == 0
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py"), str(t)],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout + r.stderr
    assert any(t.rglob("*.pdf"))
