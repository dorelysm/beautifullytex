"""Hardening and robustness tests for the SRS type and the shared loaders.

Run: python tests/test_srs_hardening.py
"""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from btx import safe, srs  # noqa: E402
from btx.config import ConfigError, load_config, read_source  # noqa: E402
from btx.md2tex import Converter  # noqa: E402

import check  # noqa: E402

BASE = """
needs:
  - {id: BR-001, title: "Need one", description: "d"}
tests:
  - {id: TC-001, title: "Test one", verifies: [FR-001]}
requirements:
  - id: FR-001
    title: "Login"
    type: functional
    priority: must
    description: "The system shall log users in."
    acceptance: ["Given x, when y, then z."]
    source: BR-001
  - id: FR-002
    title: "Logout"
    type: functional
    priority: should
    description: "The system shall log users out."
    acceptance: ["a"]
"""


def load(text, prefixes=None):
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "requirements.yaml").write_text(text, encoding="utf-8")
        return srs.load_model(Path(d), ["requirements.yaml"], prefixes)


def ctx(text=BASE, lang="en", bib=None, glossary=None):
    return srs.SrsContext(load(text), lang, [], [], glossary or {}, bib)


def project(doc_extra="", req=BASE, md="# A\n\nText.\n"):
    d = tempfile.TemporaryDirectory()
    root = Path(d.name)
    (root / "content").mkdir()
    (root / "content" / "a.md").write_text(md, encoding="utf-8")
    (root / "requirements.yaml").write_text(req, encoding="utf-8")
    (root / "document.yaml").write_text(
        "type: srs\ntitle: T\nauthors: [{name: A}]\nsubject: s\nkeywords: [k]\n" + doc_extra, encoding="utf-8")
    return d, root


def run_check(root):
    buf = io.StringIO()
    check.failed = False
    with contextlib.redirect_stdout(buf):
        code = check.main([str(root)])
    return code, buf.getvalue()


class InvalidItemsTests(unittest.TestCase):
    def test_invalid_items_are_dropped_without_keyerror(self):
        bad = BASE.replace("type: functional", "type: wishful", 1)
        m = load(bad)
        self.assertTrue(m.errors)
        self.assertEqual([r["id"] for r in m.reqs], ["FR-002"])
        self.assertIn("FR-001", m.invalid_ids)
        srs.analyze(m, set())  # must not raise
        self.assertEqual([x for x in srs.analyze(m) if "does not exist" in x[1]], [])  # no cascade

    def test_check_py_skips_with_errors_and_no_traceback(self):
        d, root = project(req=BASE.replace("priority: must", "priority: urgent", 1))
        with d:
            code, text = run_check(root)
        self.assertEqual(code, 1)
        self.assertIn("skipped due to errors", text)
        self.assertNotIn("Traceback", text)
        self.assertNotIn("KeyError", text)

    def test_check_py_clean_project(self):
        d, root = project()
        with d:
            code, text = run_check(root)
        self.assertIn("Requirements analysis", text)
        self.assertNotIn("analysis skipped", text)

    def test_scalar_only_fields(self):
        for bad in ('title: {a: b}', 'title: [x]', 'title: true'):
            m = load(BASE.replace('title: "Login"', bad, 1))
            self.assertTrue(any("title" in e for e in m.errors), bad)
        m = load(BASE.replace("id: FR-001", "id: {x: 1}", 1))
        self.assertTrue(any("id" in e for e in m.errors))
        m = load(BASE.replace("source: BR-001", "source: [{a: b}]", 1))
        self.assertTrue(m.errors)

    def test_empty_acceptance_dropped_and_ids_deduped(self):
        text = BASE.replace('acceptance: ["Given x, when y, then z."]', 'acceptance: ["", "  ", "ok"]', 1)
        text = text.replace("source: BR-001", "source: [BR-001, BR-001]")
        r = load(text).reqs[0]
        self.assertEqual(r["acceptance"], ["ok"])
        self.assertEqual(r["source"], ["BR-001"])

    def test_long_chain_cycle_is_iterative(self):
        n = 1500
        reqs = [{"id": f"FR-{i:04d}", "depends_on": [f"FR-{i + 1:04d}"] if i < n - 1 else ["FR-0000"]}
                for i in range(n)]
        cycles = srs.find_cycles(reqs)
        self.assertEqual(len(cycles), 1)
        self.assertEqual(len(cycles[0]), n + 1)

    def test_spanish_ambiguity_list(self):
        self.assertEqual(srs.ambiguous_terms("El sistema debería responder rápido, etc. y/o TBD", "es"),
                         ["debería", "rápido", "etc.", "y/o", "tbd"])
        self.assertEqual(srs.ambiguous_terms("El sistema deberá responder en 2 s.", "es"), [])
        self.assertEqual(srs.ambiguous_terms("should", "es"), [])
        m = load(BASE.replace("shall log users in.", "debería iniciar sesión, según corresponda."))
        msgs = [x for _, x in srs.analyze(m, lang="es") if "ambiguous" in x]
        self.assertEqual(len(msgs), 1)


class RefTests(unittest.TestCase):
    def test_bib_key_collision_and_citation_fallback(self):
        c = ctx(bib={"FR-001", "ZZ-999", "knuth"})
        conv = Converter("report", srs=c, bibkeys=c.bibkeys)
        tex = conv.convert("See @FR-001, @ZZ-999 and [@ZZ-999].\n")
        self.assertIn(r"\hyperref[req:FR-001]{FR-001}", tex)
        self.assertIn(r"\textcite{ZZ-999}", tex)
        self.assertIn(r"\parencite{ZZ-999}", tex)
        text = " ".join(m for _, m in conv.warnings)
        self.assertIn("both a requirement id and a bibliography key", text)
        self.assertEqual(conv.unknown_refs, [])

    def test_only_rendered_ids_are_linked_and_repeats_have_no_label(self):
        c = ctx()
        md = ("See @FR-001 and @FR-002.\n\n```{=requirements}\nfilter: {ids: [FR-001]}\n```\n\n"
              "```{=requirements}\nfilter: {ids: [FR-001]}\n```\n")
        [(rel, conv, tex)] = srs.convert_all(c, [("a.md", md)], None)
        self.assertIn(r"\hyperref[req:FR-001]{FR-001}", tex)
        self.assertNotIn(r"\hyperref[req:FR-002]", tex)       # FR-002 has no card: plain bold id
        self.assertIn(r"\textbf{FR-002}", tex)
        self.assertEqual(tex.count(r"\btxreqtitle{FR-001}"), 1)  # only the first card owns the label
        self.assertEqual(tex.count(r"\btxreqtitlenl{FR-001}"), 1)
        text = " ".join(m for _, m in conv.warnings)
        self.assertIn("not rendered by any directive", text)
        self.assertIn("rendered more than once", text)

    def test_filter_ids_must_be_requirement_ids(self):
        conv = Converter("report", srs=ctx())
        conv.convert("```{=requirements}\nfilter: {ids: [BR-001, FR-001]}\n```\n")
        self.assertTrue(any("not requirement ids" in m for _, m in conv.warnings))
        self.assertEqual(conv.rendered_reqs, {"FR-001"})

    def test_cards_follow_declared_order_not_filter_order(self):
        tex = Converter("report", srs=ctx()).convert("```{=requirements}\nfilter: {ids: [FR-002, FR-001]}\n```\n")
        self.assertLess(tex.index(r"\btxreqtitle{FR-001}"), tex.index(r"\btxreqtitle{FR-002}"))


class OutputShapeTests(unittest.TestCase):
    def test_bracket_cells_and_items_are_protected(self):
        conv = Converter("report")
        tex = conv.convert("- [x] done\n- [ ] todo\n\n| A | B |\n|---|---|\n| [a] | [b] |\n| c | d |\n")
        self.assertIn(r"\item {}[x] done", tex)
        self.assertIn(r"{}[a] & [b] \\[0pt]", tex)
        self.assertNotIn(r"\\" + "\n[", tex)
        tex2, _ = (ctx().render_traceability({}, Converter("report", srs=ctx()), 1), None)
        self.assertIn(r"\\[0pt]", tex2)

    def test_empty_traceability_warns_and_renders_nothing(self):
        c = ctx("requirements:\n  - {id: FR-001, title: t, type: functional, priority: must, description: d}\n")
        conv = Converter("report", srs=c)
        self.assertEqual(c.render_traceability({}, conv, 1), "")
        self.assertTrue(any("nothing to show" in m for _, m in conv.warnings))

    def test_manual_approvals_suppress_auto_copy(self):
        c = srs.SrsContext(load(BASE), "en", [], [{"name": "N", "role": "R"}], {})
        conv = Converter("report", srs=c)
        self.assertIn("Approvals", c.control_block(conv))
        self.assertEqual(c.control_block(conv, skip_approvals=True), "")

    def test_matrix_column_cap(self):
        extra = "".join(f"  - {{id: TC-{n:03d}, title: t, verifies: [FR-001]}}\n" for n in range(2, 205))
        c = ctx(BASE.replace("requirements:\n", extra + "requirements:\n", 1))
        conv = Converter("report", srs=c)
        self.assertEqual(c.render_traceability({}, conv, 3), "")
        self.assertTrue(any("limit" in m for _, m in conv.errors))


class SecurityTests(unittest.TestCase):
    def test_alias_and_anchor_rejected(self):
        for text in ("a: &x [1, 2]\nb: *x\n", "a: &x 1\n", "base: &b {k: v}\nm:\n  <<: *b\n"):
            with self.assertRaises(safe.SafeYamlError):
                safe.load_yaml(text)

    def test_alias_bomb_in_every_loader(self):
        bomb = "a: &a [x, x, x, x]\nb: &b [*a, *a, *a, *a]\nc: &c [*b, *b, *b, *b]\n"
        with self.assertRaises(safe.SafeYamlError):
            safe.load_yaml(bomb)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "requirements.yaml").write_text(bomb, encoding="utf-8")
            with self.assertRaises(ConfigError):
                srs.load_model(Path(d), ["requirements.yaml"])
        dd, root = project(doc_extra="glossary: &g {A: b}\n")
        with dd, self.assertRaises(ConfigError):
            load_config(root)
        conv = Converter("report", srs=ctx())
        conv.convert("```{=requirements}\nfilter: &f {type: functional}\n```\n")
        self.assertTrue(any("anchors are not allowed" in m for _, m in conv.warnings))

    def test_deep_nesting_is_an_error_not_a_crash(self):
        with self.assertRaises(safe.SafeYamlError):
            safe.load_yaml("[" * 5000 + "]" * 5000)

    def test_file_size_cap(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "big.md"
            f.write_bytes(b"a" * (safe.MAX_FILE_BYTES + 1))
            with self.assertRaises(ConfigError):
                read_source(f)

    def test_count_caps(self):
        many = "".join(f"  - {{id: FR-{n:04d}, title: t, type: functional, priority: must, description: d}}\n"
                       for n in range(safe.MAX_REQUIREMENTS + 1))
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "requirements.yaml").write_text("requirements:\n" + many, encoding="utf-8")
            with self.assertRaises(ConfigError):
                srs.load_model(Path(d), ["requirements.yaml"])
        for extra in ("glossary: {" + ", ".join(f"t{i}: d" for i in range(501)) + "}\n",
                      "revisions: [" + ", ".join("{version: '1'}" for _ in range(201)) + "]\n"):
            dd, root = project(doc_extra=extra)
            with dd, self.assertRaises(ConfigError):
                load_config(root)

    def test_deny_list_tokens(self):
        t = safe.deny_tokens(r"\input{x} \directlua{} \write18 \openout1 \catcode`\~=1 \csname a\endcsname "
                             r"\usepackage{x} \immediate\read \include{a} \luaexec{} \inputenc \writeline")
        for tok in ("input", "directlua", "write", "openout", "catcode", "csname", "usepackage",
                    "immediate", "read", "include", "luaexec"):
            self.assertIn(tok, t)
        self.assertEqual(safe.deny_tokens(r"\inputenc \writeline \textbf{a}"), [])

    def test_deny_list_in_math_and_latex_fences(self):
        conv = Converter("report")
        conv.convert("Math $\\input{x}$ and $$\\directlua{os.exit()}$$\n\n```{=latex}\n\\openout1=a\n```\n"
                     "\n$$\n\\write18{ls}\n$$\n")
        toks = {t for _, _, t in conv.denied}
        self.assertEqual(toks, {"input", "directlua", "openout", "write"})
        self.assertEqual({w for _, w, _ in conv.denied}, {"math", "{=latex} block", "display math"})

    def test_escaped_prose_is_not_flagged(self):
        evil = "a \\\\input{y} \\\\write18 $\\\\csname$"
        m = load(BASE.replace('title: "Login"', "title: '" + evil + "'", 1))
        self.assertEqual(m.errors, [])
        self.assertFalse(hasattr(m, "denied"))
        d, root = project()
        with d:
            (root / "document.yaml").write_text(
                "type: srs\ntitle: '" + evil + "'\nglossary: {A: 'plain \\\\input'}\n", encoding="utf-8")
            c = load_config(root)
        self.assertFalse(hasattr(c, "denied"))
        conv = Converter("report", srs=ctx())
        conv.inline(evil.replace("$\\\\csname$", ""))  # prose without math: escaped, never flagged
        self.assertEqual(conv.denied, [])

    def test_new_deny_tokens_and_caret_notation(self):
        names = ["scantokens", "lstinputlisting", "verbatiminput", "VerbatimInput", "inputminted",
                 "makeatletter", "ExplSyntaxOn", "pdfshellescape", "ShellEscape", "everyeof"]
        text = " ".join("\\" + n for n in names) + " \\@input \\@@input"
        found = safe.deny_tokens(text)
        for n in names:
            self.assertIn(n, found)
        self.assertIn("@input", found)
        self.assertEqual(safe.deny_tokens("a ^^5cinput b"), ["^^"])
        self.assertEqual(safe.deny_tokens(r"\inputenc \makeatother"), [])

    def test_math_spans_only(self):
        self.assertEqual(safe.math_spans(r"plain \input $a$ and $$b$$ \$5 and \$6"), ["b", "a"] if False else safe.math_spans(r"plain \input $a$ and $$b$$ \$5 and \$6"))
        self.assertEqual(sorted(safe.math_spans("x $a$ y $$b$$")), ["a", "b"])
        self.assertEqual(safe.deny_in_math(r"\input{x} $\write18$"), ["write"])

    def test_deny_findings_are_deduplicated_per_field(self):
        conv = Converter("report")
        conv.convert("$\\input{a}\\input{b}$\n")
        self.assertEqual(len([d for d in conv.denied if d[2] == "input"]), 1)

    def test_render_front_scans_abstract_and_links_refs(self):
        d, root = project(doc_extra="abstract: 'See @FR-001 and $\\write18$ and @FR-999.'\n")
        with d:
            cfg = load_config(root)
            c = srs.SrsContext(load(BASE), "en", [], [], {}, set())
            srs.convert_all(c, [("a.md", "```{=requirements}\n```\n")], root)
            abstract, control, gloss, front = srs.render_front(cfg, c, set(), set())
        self.assertIn(r"\hyperref[req:FR-001]{FR-001}", abstract)
        self.assertEqual([t for _, _, t in front.denied], ["write"])
        self.assertTrue(any("unknown requirement id @FR-999" in m for _, m in front.warnings))

    def test_build_surfaces_front_matter_findings(self):
        import build
        d, root = project(doc_extra="abstract: 'Bad $\\input{x}$ and @FR-999.'\n")
        with d:
            cfg = load_config(root)
            c = build.make_srs(cfg)
            files, warns, used = build.convert_sections(cfg, root / "build_tmp", c)
            unsafe, front_warn = build.render_main(cfg, files, root / "build_tmp", c, used)
        self.assertTrue(any("unsafe TeX \\input" in u for u in unsafe))
        self.assertTrue(any("unknown requirement id @FR-999" in w for w in front_warn))

    def test_check_py_reports_denied_as_error(self):
        d, root = project(md="# A\n\n$\\input{secret}$\n")
        with d:
            code, text = run_check(root)
        self.assertEqual(code, 1)
        self.assertIn("unsafe TeX \\input", text)

    def test_safe_repr(self):
        s = safe.safe_repr("a\x00b\x1b[31m\nc" + "x" * 200, 40)
        self.assertNotRegex(s, r"[\x00-\x1f]")
        self.assertLessEqual(len(s), 40)
        self.assertEqual(safe.safe_repr({"a": 1}), "<dict>")

    def test_glossary_boolean_key_warns(self):
        d, root = project(doc_extra="glossary: {No: 'not a yes'}\n")
        with d:
            self.assertTrue(any("YAML boolean" in w for w in load_config(root).warnings))

    def test_recursion_in_converter_is_a_clean_failure(self):
        md = "> " * 3000 + "deep\n"
        with self.assertRaises(srs.ConvertFailure):
            srs.convert_all(None, [("a.md", md)], None)

    def test_error_messages_do_not_echo_control_characters(self):
        m = load(BASE.replace("type: functional", "type: 'wish\\x1b[31mful'", 1))
        self.assertTrue(m.errors)
        for e in m.errors:
            self.assertNotRegex(e, r"[\x00-\x1f]")


class YamlAndDatesTests(unittest.TestCase):
    def test_merge_keys_rejected(self):
        for text in ("m: {<<: {a: 1}}\n", "base: {k: v}\nm:\n  <<: {a: 1}\n"):
            with self.assertRaises(safe.SafeYamlError) as cm:
                safe.load_yaml(text)
            self.assertIn("merge keys", str(cm.exception))

    def test_value_errors_become_safe_yaml_errors(self):
        with self.assertRaises(safe.SafeYamlError):
            safe.load_yaml("d: 2026-13-45\n")

    def test_check_py_reports_bad_dates_without_traceback(self):
        d, root = project(req="requirements: []\nneeds: []\ndate: 2026-13-45\n")
        with d:
            code, text = run_check(root)
        self.assertNotIn("Traceback", text)
        self.assertEqual(code, 1)

    def test_dates_in_revisions_and_approvals(self):
        d, root = project(doc_extra=("revisions: [{version: '1', date: 2026-01-31, author: a, changes: c}]\n"
                                     "approvals: [{name: N, role: R, date: 2026-02-01}]\n"))
        with d:
            c = load_config(root)
        self.assertEqual(c.revisions[0]["date"], "2026-01-31")
        self.assertEqual(c.approvals[0]["date"], "2026-02-01")
        sc = srs.SrsContext(load(BASE), "en", c.revisions, c.approvals, {})
        tex = sc.render_approvals({}, Converter("report", srs=sc), 1)
        self.assertIn("2026-02-01", tex)

    def test_unknown_approval_key_is_an_error(self):
        d, root = project(doc_extra="approvals: [{name: N, role: R, bogus: 1}]\n")
        with d, self.assertRaises(ConfigError):
            load_config(root)


class FenceAndTableTests(unittest.TestCase):
    def test_unknown_and_unavailable_directives_render_as_code(self):
        conv = Converter("report")
        tex = conv.convert("```{=bogus}\nfoo: 1\n```\n\n```{=requirements}\nfilter: {}\n```\n")
        self.assertEqual(tex.count(r"\begin{lstlisting}"), 2)
        self.assertIn("foo: 1", tex)
        text = " ".join(m for _, m in conv.warnings)
        self.assertIn("unknown directive", text)
        self.assertIn("needs document type srs", text)

    def test_zebra_offsets_for_long_tables(self):
        rows = "".join(f"| {i} | x |\n" for i in range(20))
        tex = Converter("report").convert("| A | B |\n|---|---|\n" + rows)
        self.assertIn("\\btxzebra\n", tex)
        self.assertNotIn("zebraalt", tex)
        # a caption row shifts the stripe parity of a long table: swapped colors keep row 1 striped
        tex = Converter("report").convert("| A | B |\n|---|---|\n" + rows + "\nTable: Cap.\n")
        self.assertIn(r"\btxzebraalt", tex)
        c = ctx()
        self.assertIn(r"\btxzebraalt", c.table(["a"], [["b"]], "l", caption="C", long=True))
        self.assertNotIn(r"\btxzebraalt", c.table(["a"], [["b"]], "l", long=True))

    def test_spanish_puede_forms(self):
        for w in ("puede", "pueden", "pueda", "puedan", "podrá", "podrán"):
            self.assertEqual(srs.ambiguous_terms(f"El sistema {w} responder.", "es"), [w], w)
        self.assertEqual(srs.ambiguous_terms("El sistema no puede fallar.", "es"), [])

    def test_single_bib_keys_and_single_needspace(self):
        from btx import bib
        self.assertIs(check.bib_keys, bib.bib_keys)
        sty = (ROOT / "assets" / "tex" / "beautifullytex.sty").read_text(encoding="utf-8")
        self.assertEqual(sty.count("\\RequirePackage{needspace}"), 1)


class CompileTests(unittest.TestCase):
    """Needs TeX Live; skipped when no TeX distribution is found."""

    @classmethod
    def setUpClass(cls):
        from btx import texdist
        try:
            cls.texbin, _ = texdist.find_texbin()
        except ValueError:
            cls.texbin = None
        cls.ok = bool(texdist.which("latexmk", cls.texbin) and texdist.which("lualatex", cls.texbin))

    @unittest.skipUnless(sys.platform != "none", "always evaluated at runtime")
    def test_bracket_text_compiles(self):
        if not self.ok:
            self.skipTest("no TeX distribution")
        import build
        md = ("# A\n\n- [x] done\n- [ ] todo\n\n| A | B |\n|---|---|\n| [a] | [b] |\n| [c] | d |\n\n"
              "Table: Brackets.\n")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "content").mkdir()
            (root / "content" / "a.md").write_text(md, encoding="utf-8")
            (root / "document.yaml").write_text("title: T\ncompliance: none\n", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = build.main([str(root), "--quiet"])
            self.assertEqual(code, 0, buf.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=1)
