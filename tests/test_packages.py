"""Tests for `packages:` / `todos:` in document.yaml and {>> todo <<} CriticMarkup (todonotes).

Run: python -m pytest tests/test_packages.py -q
"""
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402
from btx import texdist  # noqa: E402
from btx.config import PACKAGE_OPTIONS, ConfigError, load_config, package_line  # noqa: E402
from btx.md2tex import MAX_TODOS, Converter, todo_warnings  # noqa: E402


# ---------------------------------------------------------------- helpers
def project(tmp_path, yaml_text, body="# Intro\n\nText.\n"):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "document.yaml").write_text(yaml_text, encoding="utf-8")
    p = tmp_path / "content" / "01-a.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")
    return tmp_path


def head(extra="", t="report"):
    return f'type: {t}\ntitle: "T"\n' + extra


def cfg_of(tmp_path, extra, **kw):
    return load_config(project(tmp_path, head(extra)), **kw)


def fails(tmp_path, extra, match, **kw):
    with pytest.raises(ConfigError, match=match):
        load_config(project(tmp_path, head(extra)), **kw)


def render(proj, **kw):
    cfg = load_config(proj, **kw)
    bd = Path(proj) / "build"
    bd.mkdir(exist_ok=True)
    files, warns, used = build.convert_sections(cfg, bd, build.make_srs(cfg))
    unsafe, front_warns = build.render_main(cfg, files, bd, None, used)
    return (bd / "main.tex").read_text(encoding="utf-8"), unsafe, warns + front_warns


def conv(text, todo=True, **kw):
    c = Converter("report", todo=todo, **kw)
    return c.convert(text), c


def warned(c, frag):
    return any(frag in m for _, m in c.warnings)


# ---------------------------------------------------------------- config
def test_packages_default_empty(tmp_path):
    c = cfg_of(tmp_path, "")
    assert c.packages == [] and c.todos is False


def test_packages_names_and_options(tmp_path):
    c = cfg_of(tmp_path, "packages:\n  - cancel\n  - todonotes:\n      color: green\n      disable: false\n"
                         "      colorinlistoftodos: true\n  - mhchem:\n      version: 4\n")
    d = dict(c.packages)
    assert list(d) == ["cancel", "todonotes", "mhchem"]
    assert d["todonotes"] == [("color", "green"), ("disable", False), ("colorinlistoftodos", True)]
    assert d["mhchem"] == [("version", "4")]


@pytest.mark.parametrize("name", ["foo", "tikz", "shellesc", "minted"])
def test_unknown_package_is_error(tmp_path, name):
    fails(tmp_path, f"packages:\n  - {name}\n", "not allowed")


@pytest.mark.parametrize("bad", ["a b", "x}\\input{y", "a/b", "", "n" * 41])
def test_invalid_package_name(tmp_path, bad):
    fails(tmp_path, f"packages:\n  - '{bad}'\n", "packages")


def test_duplicate_package(tmp_path):
    fails(tmp_path, "packages:\n  - cancel\n  - cancel\n", "listed twice")


def test_too_many_packages(tmp_path):
    fails(tmp_path, "packages:\n" + "".join(f"  - p{i}\n" for i in range(11)), "at most")


def test_packages_must_be_list(tmp_path):
    fails(tmp_path, "packages: cancel\n", "must be a list")


def test_mapping_entry_needs_one_key(tmp_path):
    fails(tmp_path, "packages:\n  - {cancel: {}, mhchem: {}}\n", "exactly one key")


@pytest.mark.parametrize("val", ["\\directlua{os.execute('x')}", "x y", "", "a,b", "a" * 41, "[x]"])
def test_option_value_injection_rejected(tmp_path, val):
    val = val.replace("'", "''")
    fails(tmp_path, f"packages:\n  - todonotes:\n      color: '{val}'\n", "packages")


def test_unknown_option_key_rejected(tmp_path):
    fails(tmp_path, "packages:\n  - todonotes:\n      shadow: true\n", "unknown option")
    fails(tmp_path, "packages:\n  - cancel:\n      color: red\n", "unknown option")


def test_option_value_types(tmp_path):
    fails(tmp_path, "packages:\n  - todonotes:\n      color: [a]\n", "short text")
    fails(tmp_path, "packages:\n  - todonotes:\n      color: ~\n", "short text")


def test_todos_requires_todonotes(tmp_path):
    fails(tmp_path, "todos: true\n", "needs the todonotes")
    fails(tmp_path, "todos: yes please\npackages: [todonotes]\n", "true or false")


def test_todos_ignored_for_slides_and_cv(tmp_path):
    c = load_config(project(tmp_path, "type: cv\ncv:\n  name: Alex\ntodos: true\npackages: [todonotes]\n"))
    assert c.todos is False and any("todos is ignored" in w for w in c.warnings)


def test_accessible_with_todonotes_warns_tagging(tmp_path):
    c = cfg_of(tmp_path, "compliance: accessible\npackages: [todonotes]\n")
    assert any("tagged" in w for w in c.warnings)
    c2 = cfg_of(tmp_path / "b", "compliance: accessible\npackages: [cancel]\n")
    assert not any("tagged" in w for w in c2.warnings)


def test_unsafe_unknown_package_allowed_with_flag(tmp_path):
    c = cfg_of(tmp_path, "packages:\n  - tikz\n", allow_unsafe_tex=True)
    assert [n for n, _ in c.packages] == ["tikz"]
    assert any("allowlist" in w and "--allow-unsafe-tex" in w for w in c.warnings)


def test_unsafe_flag_still_validates_option_values(tmp_path):
    fails(tmp_path, "packages:\n  - tikz:\n      x: '\\directlua{}'\n", "packages", allow_unsafe_tex=True)
    fails(tmp_path, "packages:\n  - tikz:\n      'a]{b': 1\n", "invalid", allow_unsafe_tex=True)


# ---------------------------------------------------------------- package_line
def test_package_line_rendering():
    assert package_line("cancel", []) == "\\usepackage{cancel}"
    assert package_line("todonotes", [("color", "green"), ("colorinlistoftodos", True)]) == \
        "\\usepackage[color=green,colorinlistoftodos]{todonotes}"
    assert package_line("todonotes", [("disable", False)]) == "\\usepackage{todonotes}"


# ---------------------------------------------------------------- MAIN_OWN_LINE_RE
@pytest.mark.parametrize("line", [
    "\\usepackage{cancel}", "\\usepackage{lua-ul}", "\\usepackage{todonotes}",
    "\\usepackage[color=green,colorinlistoftodos]{todonotes}", "\\usepackage[version=4]{mhchem}",
    "\\usepackage[disable]{todonotes}",
])
def test_own_line_accepts_allowlisted(line):
    assert build.MAIN_OWN_LINE_RE.match(line)


@pytest.mark.parametrize("line", [
    "\\usepackage{tikz}", "\\usepackage{shellesc}", "\\usepackage[color=\\directlua{x}]{todonotes}",
    "\\usepackage[color=green,\\directlua{x}]{todonotes}", "\\usepackage[evil=1]{todonotes}",
    "\\usepackage[color=a b]{todonotes}", "\\usepackage{cancel,tikz}", "\\usepackage{cancel}\\directlua{x}",
    "\\usepackage{cancel} % x", "\\usepackage[]{cancel}x", "\\usepackage[color=]{todonotes}",
])
def test_own_line_rejects_injection(line):
    assert not build.MAIN_OWN_LINE_RE.match(line)


def test_every_generated_line_is_accepted():
    vals = {"color": "red!20", "textcolor": "red", "bordercolor": "red!20!blue", "linecolor": "red",
            "size": "small", "textsize": "tiny", "version": "4"}
    for name, keys in PACKAGE_OPTIONS.items():
        opts = [(k, vals.get(k, True)) for k in sorted(keys)]
        assert build.MAIN_OWN_LINE_RE.match(package_line(name, opts)), name
    assert build.MAIN_OWN_LINE_RE.match(package_line("todonotes", [("disable", True)]))


def test_own_line_is_per_package():
    m = build.MAIN_OWN_LINE_RE.match
    assert not m("\\usepackage[color=red]{mhchem}")
    assert not m("\\usepackage[version=4]{todonotes}")
    assert not m("\\usepackage[disable]{cancel}")
    assert not m("\\usepackage[size=small]{todonotes}")   # size needs a backslash name
    assert not m("\\usepackage[size=\\directlua]{todonotes}")
    assert m("\\usepackage[size=\\small]{todonotes}")


def test_size_rendered_as_command(tmp_path):
    c = cfg_of(tmp_path, "packages:\n  - todonotes:\n      size: small\n      textsize: tiny\n")
    line = package_line(*c.packages[0])
    assert line == "\\usepackage[size=\\small,textsize=\\tiny]{todonotes}"
    assert build.MAIN_OWN_LINE_RE.match(line)


@pytest.mark.parametrize("size", ["huge", "\\small", "12pt", "Small", "small!"])
def test_invalid_size_rejected(tmp_path, size):
    fails(tmp_path, f"packages:\n  - todonotes:\n      size: '{size}'\n", "size")


@pytest.mark.parametrize("col", ["red", "red!20", "red!20!blue", "red!20blue"])
def test_xcolor_mix_ok(tmp_path, col):
    c = cfg_of(tmp_path, f"packages:\n  - todonotes:\n      color: '{col}'\n")
    assert build.MAIN_OWN_LINE_RE.match(package_line(*c.packages[0]))


@pytest.mark.parametrize("col", ["red!", "!20", "red!x", "red!20!", "r3d", "red!20!blue!5", "red}"])
def test_xcolor_bad(tmp_path, col):
    fails(tmp_path, f"packages:\n  - todonotes:\n      color: '{col}'\n", "color")


def test_option_types_ok(tmp_path):
    c = cfg_of(tmp_path, "packages:\n  - todonotes:\n      disable: true\n      size: small\n"
                         "  - mhchem:\n      version: 4\n")
    assert dict(c.packages)["mhchem"] == [("version", "4")]


@pytest.mark.parametrize("val", ["1.5", "[1]", "{a: b}", "~", "10000000000000000000000", "1000001", "-1000001",
                                 '"a\\x01b"', '"a\\nb"', '"\\x7f"'])
@pytest.mark.parametrize("pkg,key", [("todonotes", "color"), ("mhchem", "version"), ("todonotes", "disable")])
def test_option_value_types_rejected_cleanly(tmp_path, pkg, key, val):
    with pytest.raises(ConfigError):
        load_config(project(tmp_path, head(f"packages:\n  - {pkg}:\n      {key}: {val}\n")))


def test_flag_option_needs_bool_and_value_option_not_bool(tmp_path):
    fails(tmp_path, "packages:\n  - todonotes:\n      disable: red\n", "true or false")
    fails(tmp_path, "packages:\n  - todonotes:\n      color: true\n", "needs a value")


def test_control_chars_in_name_rejected(tmp_path):
    fails(tmp_path, 'packages:\n  - "cancel\\x01"\n', "packages")


def test_render_allowlisted_packages_no_unsafe(tmp_path):
    p = project(tmp_path, head("packages:\n  - cancel\n  - todonotes:\n      color: green\ntodos: true\n"),
                "# A\n\nHi {>> fix <<}.\n")
    t, unsafe, _w = render(p)
    assert "\\usepackage[color=green]{todonotes}" in t and "\\usepackage{cancel}" in t
    assert t.index("{beautifullytex}") < t.index("{todonotes}")
    assert unsafe == []
    assert "\\listoftodos" in t and t.index("\\tableofcontents") < t.index("\\listoftodos")


def test_no_listoftodos_without_flag(tmp_path):
    t, _u, _w = render(project(tmp_path, head("packages: [todonotes]\n")))
    assert "\\listoftodos" not in t


def test_unknown_package_with_unsafe_flag_is_flagged(tmp_path):
    t, unsafe, warns = render(project(tmp_path, head("packages:\n  - tikz\n")), allow_unsafe_tex=True)
    assert "\\usepackage{tikz}" in t
    assert unsafe and all(u.startswith(build.UNSAFE_PREFIX) for u in unsafe)
    assert any("allowlist" in w for w in load_config(tmp_path, allow_unsafe_tex=True).warnings)


# ---------------------------------------------------------------- CriticMarkup todos
def test_todo_margin_and_inline():
    out, c = conv("Text {>> fix this <<} and {>>! big note <<} end.\n")
    assert "\\todo{fix this}" in out and "\\todo[inline]{big note}" in out
    assert c.todo_count == 2 and not c.errors


def test_todo_text_is_escaped():
    out, _c = conv("A {>> 50% & #1 _x_ \\directlua{x} $ <<} B\n")
    assert "\\directlua{" not in out.replace("\\textbackslash", "")
    body = out[out.index("\\todo{"):]
    assert "\\%" in body and "\\&" in body and "\\#" in body


def test_todo_not_in_code_or_math():
    out, c = conv("`{>> x <<}` and $a {>> y <<} b$ and\n\n```\n{>> z <<}\n```\n")
    assert "\\todo" not in out and c.todo_count == 0


def test_todo_disabled_without_todonotes_warns_once():
    out, c = conv("a {>> one <<} b {>> two <<}\n", todo=False)
    assert "\\todo" not in out and c.todo_count == 0
    assert sum("todonotes" in m for _, m in c.warnings) == 1
    assert "one" in out and "two" in out


def test_todo_requires_space_padding_and_close():
    out, c = conv("{>>nospace<<} and {>> open\n")
    assert "\\todo" not in out and c.todo_count == 0


def test_todo_needs_vs_cap_warnings_are_separate():
    _o, c = conv("{>> a <<}\n", todo=False)
    assert warned(c, "needs the todonotes") and not warned(c, "more than")
    _o, c2 = conv(" ".join("{>> n <<}" for _ in range(MAX_TODOS + 3)) + "\n")
    assert warned(c2, "more than") and not warned(c2, "needs the todonotes")


@pytest.mark.parametrize("text,kw", [
    ("A[^1]\n\n[^1]: note {>> x <<}\n", {}),
    ("[link {>> x <<}](https://example.com)\n", {}),
    ("# Head {>> x <<}\n\nBody\n", {}),
    ("Text {>> x <<}\n", {"cv": True}),
], ids=["footnote", "link", "heading", "cv"])
def test_todo_unsupported_contexts_stay_text(text, kw):
    out, c = conv(text, **kw)
    assert "\\todo" not in out and c.todo_count == 0
    assert warned(c, "not supported inside")


def test_todo_in_slides_stays_text():
    from btx.md2tex import SlidesOpts
    out, c = conv("# S\n\nText {>> x <<}\n", slides=SlidesOpts())
    assert "\\todo" not in out and warned(c, "not supported inside slides")


def test_todo_cap_500():
    n = MAX_TODOS + 20
    out, c = conv(" ".join("{>> n <<}" for _ in range(n)) + "\n")
    assert c.todo_count == MAX_TODOS and out.count("\\todo{") == MAX_TODOS
    assert warned(c, str(MAX_TODOS))


def test_todo_length_cap_leaves_text():
    out, c = conv("{>> " + "a" * 600 + " <<}\n")
    assert "\\todo" not in out and c.todo_count == 0


def test_todo_in_heading_stays_text_with_warning():
    out, c = conv("# Title {>> note <<}\n\nBody\n")
    assert c.todo_count == 0 and "\\todo" not in out


@pytest.mark.parametrize("payload", [
    "{>> " * 20000,
    "{>>! " * 20000,
    "{>> a " * 20000,
    "{>> " + "a <<" * 25000,
    ("{>> x " + "<" * 20) * 5000,
], ids=["open", "open-inline", "open-text", "close-run", "angle-run"])
def test_todo_linear_time_adversarial(payload):
    payload = payload[:100_000]
    t0 = time.perf_counter()
    conv(payload + "\n")
    assert time.perf_counter() - t0 < 5.0


def test_todo_linear_time_big_inputs():
    for payload in [("{>> " + " " * 600 + "x") * 1600, "{>>" * 340000]:
        t0 = time.perf_counter()
        conv(payload + "\n")
        assert time.perf_counter() - t0 < 1.0


def test_check_py_accepts_allow_unsafe_tex(tmp_path):
    p = project(tmp_path, head("packages:\n  - tikz\n"))
    chk = str(ROOT / "scripts" / "check.py")
    r1 = subprocess.run([sys.executable, chk, str(p)], capture_output=True, text=True, timeout=300)
    assert "not allowed" in (r1.stdout + r1.stderr)
    r2 = subprocess.run([sys.executable, chk, str(p), "--allow-unsafe-tex"],
                        capture_output=True, text=True, timeout=300)
    assert "not allowed" not in (r2.stdout + r2.stderr)


def test_todo_warnings_count():
    _o, c1 = conv("{>> a <<} {>> b <<}\n")
    _o, c2 = conv("none\n")
    w = todo_warnings([("a", c1, ""), ("b", c2, "")])
    assert w == ["2 todo notes remain (draft)"]
    _o, c3 = conv("{>> a <<}\n")
    assert todo_warnings([("a", c3, "")]) == ["1 todo note remains (draft)".replace("remains", "remain")]
    assert todo_warnings([("b", c2, "")]) == []


def test_convert_sections_warns_draft(tmp_path):
    p = project(tmp_path, head("packages: [todonotes]\n"), "# A\n\nx {>> y <<}\n")
    _t, _u, warns = render(p)
    assert any("todo note" in w and "draft" in w for w in warns)


def test_convert_sections_without_package_warns_text(tmp_path):
    p = project(tmp_path, head(), "# A\n\nx {>> y <<}\n")
    t, _u, warns = render(p)
    assert any("todonotes" in w for w in warns)
    assert "\\todo" not in (p / "build" / "content" / "01-a.tex").read_text(encoding="utf-8")


# ---------------------------------------------------------------- compile (needs TeX Live; skipped otherwise)
def _texbin():
    try:
        return texdist.find_texbin()[0]
    except Exception:
        return None


@pytest.mark.skipif(_texbin() is None, reason="no TeX distribution")
def test_compile_todonotes(tmp_path):
    p = project(tmp_path, head("packages: [todonotes]\ntodos: true\n"), "# A\n\nHello {>> check <<} world.\n")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py"), str(p)],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout + r.stderr
    assert any(p.rglob("*.pdf"))
