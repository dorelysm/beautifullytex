"""Tests for the SRS document type: model, checks, directives, references.

Run: python tests/test_srs.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from btx import srs  # noqa: E402
from btx.config import ConfigError, load_config  # noqa: E402
from btx.md2tex import Converter  # noqa: E402

TEMPLATE = ROOT / "assets" / "templates" / "srs"

BASE = """
needs:
  - {id: BR-001, title: "Need one", description: "d"}
  - {id: BR-002, title: "Need two", description: "d"}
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
  - id: NFR-001
    title: "Speed"
    type: performance
    priority: should
    description: "The system shall answer in 2 s or less."
    depends_on: [FR-001]
"""


def write_model(text, name="requirements.yaml"):
    d = tempfile.TemporaryDirectory()
    (Path(d.name) / name).write_text(text, encoding="utf-8")
    return d


def load(text, prefixes=None):
    d = write_model(text)
    try:
        return srs.load_model(Path(d.name), ["requirements.yaml"], prefixes)
    finally:
        d.cleanup()


def context(text=BASE, lang="en", glossary=None, revisions=None):
    m = load(text)
    return srs.SrsContext(m, lang, revisions or [], [], glossary or {})


def render(kind, opts=None, ctx=None):
    ctx = ctx or context()
    conv = Converter("report", srs=ctx)
    tex = ctx.render(kind, opts or {}, conv, 1)
    return tex, conv


class ModelTests(unittest.TestCase):
    def test_template_requirements_are_valid_and_consistent(self):
        m = srs.load_model(TEMPLATE, ["requirements.yaml"])
        self.assertEqual(m.errors, [])
        self.assertEqual(len(m.reqs), 12)
        bad = [x for x in srs.analyze(m) if x[0] == "x"]
        self.assertEqual(bad, [])

    def test_valid_base(self):
        m = load(BASE)
        self.assertEqual((m.errors, len(m.reqs), len(m.needs), len(m.tests)), ([], 2, 2, 1))

    def test_bad_id_format(self):
        for bad in ("fr-001", "F-001", "FR-1", "FR_001", "FRXXXX-001", "FR-00001"):
            m = load(BASE.replace("id: FR-001", f"id: {bad}", 1))
            self.assertTrue(any("does not match" in e for e in m.errors), bad)

    def test_duplicate_ids_across_kinds(self):
        m = load(BASE.replace("id: TC-001", "id: FR-001"))
        self.assertTrue(any("duplicate id" in e for e in m.errors))

    def test_prefix_must_match_type(self):
        m = load(BASE.replace("id: NFR-001", "id: FR-002"))
        self.assertTrue(any("prefix must be 'NFR-'" in e for e in m.errors))
        # a custom prefix map changes the rule
        m = load(BASE.replace("id: NFR-001", "id: PF-001"), {"performance": "PF"})
        self.assertEqual(m.errors, [])

    def test_enums_validated(self):
        for key, bad in (("type: functional", "type: wishful"), ("priority: must", "priority: urgent")):
            m = load(BASE.replace(key, bad, 1))
            self.assertTrue(m.errors, bad)

    def test_description_required(self):
        m = load(BASE.replace('description: "The system shall log users in."', ""))
        self.assertTrue(any("description: is required" in e for e in m.errors))

    def test_dangling_references(self):
        m = load(BASE.replace("source: BR-001", "source: BR-099"))
        found = srs.analyze(m)
        self.assertIn(("x", "FR-001: source 'BR-099' does not exist"), found)
        m = load(BASE.replace("verifies: [FR-001]", "verifies: [FR-404]"))
        self.assertTrue(any("verifies 'FR-404'" in msg for lvl, msg in srs.analyze(m) if lvl == "x"))
        m = load(BASE.replace("depends_on: [FR-001]", "depends_on: [FR-777]"))
        self.assertTrue(any("depends_on 'FR-777'" in msg for _, msg in srs.analyze(m)))

    def test_cycles(self):
        text = BASE.replace("source: BR-001", "source: BR-001\n    depends_on: [NFR-001]")
        cycles = srs.find_cycles(load(text).reqs)
        self.assertEqual(len(cycles), 1)
        self.assertEqual(set(cycles[0]), {"FR-001", "NFR-001"})
        self.assertTrue(any("circular" in msg for _, msg in srs.analyze(load(text))))
        self.assertEqual(srs.find_cycles(load(BASE).reqs), [])

    def test_quality_warnings(self):
        m = load(BASE)
        msgs = [msg for _, msg in srs.analyze(m)]
        self.assertTrue(any("NFR-001: no acceptance criteria" in x for x in msgs))
        self.assertTrue(any("BR-002: need not covered" in x for x in msgs))
        m = load(BASE.replace("verifies: [FR-001]", "verifies: [NFR-001]"))
        self.assertTrue(any("FR-001: priority must but no test" in msg for _, msg in srs.analyze(m)))
        m = load(BASE.replace("priority: should", "priority: should\n    status: verified"))
        self.assertTrue(any("NFR-001: status verified but no test" in msg for _, msg in srs.analyze(m)))

    def test_unrendered_requirement_warns(self):
        m = load(BASE)
        msgs = [msg for _, msg in srs.analyze(m, rendered={"FR-001"})]
        self.assertTrue(any("NFR-001: not rendered" in x for x in msgs))

    def test_ambiguity_detector(self):
        self.assertEqual(srs.ambiguous_terms("The system should respond fast, etc. and/or TBD."),
                         ["should", "fast", "etc.", "and/or", "tbd"])
        self.assertEqual(srs.ambiguous_terms("The system shall answer in 2 s or less."), [])
        self.assertEqual(srs.ambiguous_terms("Mayor of the town"), [])  # whole words only
        m = load(BASE.replace("shall log users in.", "should log users in, as appropriate."))
        amb = [msg for _, msg in srs.analyze(m) if "ambiguous" in msg]
        self.assertEqual(len(amb), 1)
        self.assertIn("should", amb[0])
        self.assertIn("as appropriate", amb[0])


class DirectiveTests(unittest.TestCase):
    def test_cards_and_filter(self):
        tex, conv = render("requirements")
        self.assertIn(r"\begin{btxreq}{Must}", tex)
        self.assertIn(r"\btxreqtitle{FR-001}{Must}", tex)
        self.assertIn(r"\begin{btxreq}{Should}", tex)
        self.assertEqual(conv.rendered_reqs, {"FR-001", "NFR-001"})
        tex, conv = render("requirements", {"filter": {"type": "functional"}})
        self.assertIn("FR-001", tex)
        self.assertNotIn("NFR-001", tex.replace(r"\hyperref[req:NFR-001]", ""))
        self.assertEqual(conv.rendered_reqs, {"FR-001"})
        tex, _ = render("requirements", {"filter": {"priority": ["should"]}})
        self.assertNotIn(r"\btxreqtitle{FR-001}", tex)
        tex, _ = render("requirements", {"filter": {"ids": ["NFR-001"]}})
        self.assertIn(r"\btxreqtitle{NFR-001}", tex)

    def test_card_content(self):
        tex, _ = render("requirements", {"filter": {"ids": ["FR-001"]}})
        self.assertIn(r"\begin{enumerate}", tex)
        self.assertIn(r"\item Given x, when y, then z.", tex)
        self.assertIn(r"\hyperref[req:BR-001]{BR-001}", tex)
        tex, _ = render("requirements", {"filter": {"ids": ["NFR-001"]}})
        self.assertIn(r"\btxmuted{Depends on}{\hyperref[req:FR-001]{FR-001}}", tex)

    def test_bad_filter_values_warn(self):
        _, conv = render("requirements", {"filter": {"type": "wishful", "bogus": 1}})
        text = " ".join(m for _, m in conv.warnings)
        self.assertIn("unknown value", text)
        self.assertIn("unknown filter key", text)

    def test_hostile_text_is_escaped(self):
        evil = r"}\input{x}\write18{ls} $\undefined$ & % #"
        sq = lambda t: "'" + t + "'"
        yaml_text = BASE.replace('title: "Login"', 'title: ' + sq(evil)).replace(
            '"Given x, when y, then z."', sq(r"Then }\input{y}"))
        ctx = context(yaml_text)
        tex, conv = render("requirements", {"filter": {"ids": ["FR-001"]}}, ctx)
        self.assertNotIn(r"\input{x}", tex)
        self.assertNotIn(r"\write18", tex)
        self.assertIn(r"\textbackslash{}input\{x\}", tex)
        self.assertIn(r"\}\textbackslash{}input\{y\}", tex)
        # same for tables built from titles
        tex, _ = render("needs", {}, context(yaml_text.replace('title: "Need one"', 'title: ' + sq(evil))))
        self.assertNotIn(r"\input{x}", tex)
        tex, _ = render("traceability", {}, ctx)
        self.assertNotIn(r"\input{x}", tex)

    def test_unknown_option_and_directive_without_context(self):
        _, conv = render("requirements", {"colour": "red"})
        self.assertTrue(any("unknown option" in m for _, m in conv.warnings))
        conv = Converter("report")
        out = conv.convert("```{=requirements}\n```\n")
        self.assertIn(r"\begin{lstlisting}", out)  # shown as a code block
        self.assertTrue(any("needs document type srs" in m for _, m in conv.warnings))

    def test_directive_yaml_options_in_markdown(self):
        ctx = context()
        conv = Converter("report", srs=ctx)
        tex = conv.convert("```{=requirements}\nfilter: {type: performance}\n```\n")
        self.assertIn("NFR-001", tex)
        self.assertNotIn(r"\btxreqtitle{FR-001}", tex)
        self.assertEqual(conv.used_directives, {"requirements"})
        conv = Converter("report", srs=ctx)
        conv.convert("```{=requirements}\nfilter: [unclosed\n```\n")
        self.assertTrue(any("invalid YAML" in m for _, m in conv.warnings))

    def test_traceability_matrix(self):
        tex, conv = render("traceability")
        self.assertIn(r"\begin{xltabular}", tex)
        self.assertIn(r"\endhead", tex)
        self.assertNotIn("landscape", tex)
        rows = [l for l in tex.splitlines() if l.startswith(r"\hyperref[req:")]
        fr1 = next(l for l in rows if "FR-001" in l.split("&")[0])
        nfr1 = next(l for l in rows if "NFR-001" in l.split("&")[0])
        # columns: BR-001 BR-002 TC-001 -> FR-001 is linked to BR-001 and TC-001
        self.assertEqual([c.strip().replace("\\\\[0pt]", "").strip() for c in fr1.split("&")[1:]],
                         [r"\btxcheck", "", r"\btxcheck"])
        self.assertEqual(nfr1.count(r"\btxcheck"), 0)
        tex, _ = render("traceability", {"columns": ["tests"]})
        self.assertNotIn("BR-001", tex)

    def test_wide_matrix_goes_landscape_and_chunks(self):
        extra = "".join(f"  - {{id: TC-{n:03d}, title: \"t\", verifies: [FR-001]}}\n" for n in range(2, 20))
        text = BASE.replace("requirements:\n", extra + "requirements:\n", 1)
        tex, _ = render("traceability", {}, context(text))
        self.assertIn(r"\begin{landscape}", tex)
        self.assertGreaterEqual(tex.count(r"\begin{xltabular}"), 2)

    def test_summary_counts(self):
        tex, _ = render("reqsummary")
        self.assertIn(r"\textbf{2}", tex)  # total
        self.assertIn("Functional & 1 & 0 & 0 & 0 & \\textbf{1}", tex)
        self.assertIn("Performance & 0 & 1 & 0 & 0 & \\textbf{1}", tex)
        self.assertIn("Proposed & 2", tex)

    def test_glossary_sorted_and_escaped(self):
        ctx = context(glossary={"zeta": "last", "Alpha": "first & **bold**", "beta": "x_y"})
        tex, _ = render("glossary", {}, ctx)
        self.assertLess(tex.index("Alpha"), tex.index("beta"))
        self.assertLess(tex.index("beta"), tex.index("zeta"))
        self.assertIn(r"first \& \textbf{bold}", tex)
        self.assertIn(r"x\_y", tex)

    def test_revisions_and_control_block(self):
        rev = [{"version": "1.0", "date": "2026-01-01", "author": "A & B", "changes": "first *draft*"}]
        ctx = context(revisions=rev)
        tex, _ = render("revisions", {}, ctx)
        self.assertIn(r"A \& B", tex)
        self.assertIn(r"\emph{draft}", tex)
        block = ctx.control_block(Converter("report", srs=ctx))
        self.assertTrue(block.startswith(r"\chapter*{Document control}"))
        self.assertEqual(context().control_block(Converter("report")), "")

    def test_spanish_labels(self):
        tex, _ = render("requirements", {"filter": {"ids": ["FR-001"]}}, context(lang="es"))
        self.assertIn("Criterios de aceptación", tex)
        self.assertIn("Prioridad", tex)


class ReferenceTests(unittest.TestCase):
    def conv(self, text, ctx=True):
        c = Converter("report", srs=context() if ctx else None)
        return c.convert(text), c

    def test_requirement_refs_become_links(self):
        tex, c = self.conv("See @FR-001 and @BR-002, also @NFR-001.")
        self.assertIn(r"\hyperref[req:FR-001]{FR-001}", tex)
        self.assertIn(r"\hyperref[req:BR-002]{BR-002}", tex)
        self.assertIn(r"\hyperref[req:NFR-001]{NFR-001}.", tex)
        self.assertEqual(c.cites, [])
        self.assertEqual(c.unknown_refs, [])

    def test_unknown_id_warns_and_stays_text(self):
        tex, c = self.conv("See @FR-999.")
        self.assertNotIn("hyperref", tex)
        self.assertIn("FR-999", tex)
        self.assertEqual(c.unknown_refs, [(1, "FR-999")])
        self.assertTrue(any("unknown requirement id @FR-999" in m for _, m in c.warnings))

    def test_citations_and_crossrefs_unaffected(self):
        tex, c = self.conv("As @knuth1984 shows [@lamport1994], see @fig:flow, @sec:intro and @FR-001.")
        self.assertIn(r"\textcite{knuth1984}", tex)
        self.assertIn(r"\parencite{lamport1994}", tex)
        self.assertIn(r"\cref{fig:flow}", tex)
        self.assertIn(r"\cref{sec:intro}", tex)
        self.assertIn(r"\hyperref[req:FR-001]{FR-001}", tex)
        self.assertEqual(sorted(k for _, k in c.cites), ["knuth1984", "lamport1994"])

    def test_bracket_form_mixes_refs_and_citations(self):
        tex, c = self.conv("[@FR-001; @knuth1984]")
        self.assertIn(r"\hyperref[req:FR-001]{FR-001}, \parencite{knuth1984}", tex)

    def test_emails_urls_and_lowercase_ids_are_not_refs(self):
        tex, c = self.conv("Mail ab@FR-001.org or https://x.org/@FR-001 or @fr-001 here.")
        self.assertEqual(c.reqrefs, [])
        self.assertEqual([k for _, k in c.cites], ["fr-001"])

    def test_without_srs_context_ids_are_citations(self):
        tex, c = self.conv("See @FR-001.", ctx=False)
        self.assertIn(r"\textcite{FR-001}", tex)


class ConfigTests(unittest.TestCase):
    def project(self, extra="", reqs=True):
        d = tempfile.TemporaryDirectory()
        root = Path(d.name)
        (root / "content").mkdir()
        (root / "content" / "a.md").write_text("# A\n", encoding="utf-8")
        if reqs:
            (root / "requirements.yaml").write_text(BASE, encoding="utf-8")
        (root / "document.yaml").write_text("type: srs\ntitle: T\n" + extra, encoding="utf-8")
        return d, root

    def test_srs_config_loads(self):
        d, root = self.project("doc_status: Draft\nrevisions: [{version: '1.0', date: x, author: y, changes: z}]\n"
                               "approvals: [{name: N, role: R}]\nglossary: {A: b}\nid_prefixes: {functional: FRQ}\n")
        with d:
            c = load_config(root)
            self.assertEqual((c.type, c.requirements, c.doc_status), ("srs", ["requirements.yaml"], "Draft"))
            self.assertEqual(c.revisions[0]["version"], "1.0")
            self.assertEqual(c.glossary, {"A": "b"})
            self.assertEqual(c.id_prefixes, {"functional": "FRQ"})

    def test_requirements_path_rules(self):
        for bad in ("../r.yaml", "/etc/r.yaml", "r.txt", "a b.yaml", "nul.yaml"):
            d, root = self.project(f"requirements: '{bad}'\n")
            with d, self.assertRaises(ConfigError):
                load_config(root)
        d, root = self.project(reqs=False)
        with d, self.assertRaises(ConfigError):
            load_config(root)  # default requirements.yaml missing
        d, root = self.project("requirements: [requirements.yaml]\n")
        with d:
            self.assertEqual(load_config(root).requirements, ["requirements.yaml"])

    def test_bad_values_rejected(self):
        for extra in ("id_prefixes: {functional: fr}\n", "id_prefixes: {bogus: FR}\n",
                      "revisions: [{author: x}]\n", "approvals: [{role: x}]\n",
                      "glossary: [a, b]\n", "doc_status: " + "x" * 30 + "\n"):
            d, root = self.project(extra)
            with d, self.assertRaises(ConfigError):
                load_config(root)

    def test_srs_keys_rejected_for_report(self):
        d, root = self.project()
        with d:
            (root / "document.yaml").write_text("type: report\ntitle: T\nglossary: {A: b}\n", encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_config(root)


if __name__ == "__main__":
    unittest.main(verbosity=1)
