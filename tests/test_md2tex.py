"""Regression tests for the converter and config validation (no extra deps).

Run: python tests/test_md2tex.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from btx.config import ConfigError, load_config, read_source  # noqa: E402
from btx.latexesc import slugify  # noqa: E402
from btx.md2tex import Converter  # noqa: E402
from btx.paths import path_problem  # noqa: E402


def conv(text, project=None):
    c = Converter("report", project=project)
    return c.convert(text), c


class MathTests(unittest.TestCase):
    def test_backslashes_survive_in_math(self):
        tex, _ = conv(r"Set $a \| b \! c \\ d$ here.")
        self.assertIn(r"\(a \| b \! c \\ d\)", tex)

    def test_display_math_tail_kept(self):
        tex, c = conv("$$\nx=1\n$$ {#eq:a} and more text\n")
        self.assertIn(r"\label{eq:a}", tex)
        self.assertIn("and more text", tex)
        self.assertIn("eq:a", c.labels)

    def test_unclosed_display_math_warns(self):
        _, c = conv("$$\nx=1\n")
        self.assertTrue(any("unclosed $$" in m for _, m in c.warnings))


class CommentTests(unittest.TestCase):
    def test_comment_in_code_kept(self):
        tex, _ = conv("```html\n<!-- keep me -->\n<p>x</p>\n```\n\ntext <!-- drop --> end\n")
        self.assertIn("<!-- keep me -->", tex)
        self.assertNotIn("drop", tex)

    def test_multiline_comment_removed(self):
        tex, _ = conv("a\n\n<!-- one\ntwo -->\n\nb\n")
        self.assertNotIn("one", tex)


class FigureTests(unittest.TestCase):
    def test_invalid_width_defaults_with_warning(self):
        tex, c = conv("![c](f.png \"alt\"){width=abc}\n")
        self.assertIn(r"width=0.8\linewidth", tex)
        self.assertTrue(any("invalid image width" in m for _, m in c.warnings))

    def test_width_forms(self):
        tex, _ = conv('![c](f.png "a"){width=50%}\n')
        self.assertIn(r"width=0.5\linewidth", tex)

    def test_traversal_rejected(self):
        for bad in ("../secret.png", "/etc/x.png", "a b.png", "x.svg"):
            _, c = conv(f"![c]({bad.replace(' ', '%20')} \"a\")\n")
            self.assertTrue(c.errors, bad)

    def test_alt_has_no_braces(self):
        tex, _ = conv('![c](f.png "a {b} \\\\ c_d"){#fig:x}\n')
        alt = tex.split("alt={")[1].split("}")[0]
        self.assertNotIn("{", alt)


class BomAndEncoding(unittest.TestCase):
    def test_bom_is_stripped(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.md"
            f.write_bytes(b"\xef\xbb\xbf# Title\n")
            self.assertEqual(read_source(f), "# Title\n")
            tex, _ = conv(read_source(f))
            self.assertTrue(tex.startswith(r"\chapter{Title}"))

    def test_bad_utf8_is_clean_error(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.md"
            f.write_bytes(b"\xff\xfe\x00bad")
            with self.assertRaises(ConfigError):
                read_source(f)


class CitationTests(unittest.TestCase):
    def test_url_and_email_not_citations(self):
        tex, c = conv("See https://example.com/@user/x and mail me@example.org, path/@x.\n")
        self.assertEqual(c.cites, [])
        self.assertIn(r"\url{https://example.com/@user/x}", tex)

    def test_real_citations(self):
        tex, c = conv("As @knuth shows [@a; @b], see @Fig:one and @tbl:t.\n")
        self.assertIn(r"\textcite{knuth}", tex)
        self.assertIn(r"\parencite{a,b}", tex)
        self.assertIn(r"\Cref{fig:one}", tex)
        self.assertIn(r"\cref{tbl:t}", tex)


class TableTests(unittest.TestCase):
    T = "| A | B |\n|---|---|\n| 1 | 2 |\n"

    def test_caption_not_stolen(self):
        tex, _ = conv(self.T + "\nTable: Second {#tbl:b}\n\n" + self.T)
        self.assertTrue(tex.startswith(r"\begin{center}"))  # first table has no caption
        self.assertGreater(tex.index("Second"), tex.index(r"\end{center}"))
        self.assertIn(r"\caption{Second}", tex)

    def test_trailing_caption(self):
        tex, _ = conv(self.T + "\nTable: Mine {#tbl:m}\n")
        self.assertIn(r"\caption{Mine}", tex)

    def test_extra_cells_warn(self):
        _, c = conv("| A | B |\n|---|---|\n| 1 | 2 | 3 |\n")
        self.assertTrue(any("extra cells" in m for _, m in c.warnings))

    def test_long_table(self):
        rows = "".join(f"| {i} | x |\n" for i in range(20))
        tex, _ = conv("| A | B |\n|---|---|\n" + rows)
        self.assertIn(r"\begin{longtable}", tex)
        self.assertIn(r"\endhead", tex)


class FenceTests(unittest.TestCase):
    def test_info_string_first_word_is_language(self):
        tex, _ = conv("```python title=x\nprint(1)\n```\n")
        self.assertIn(r"\begin{lstlisting}[language=Python]", tex)
        tex, _ = conv("```{.python}\nprint(1)\n```\n")
        self.assertIn("language=Python", tex)

    def test_unclosed_fence_warns(self):
        _, c = conv("```python\nprint(1)\n")
        self.assertTrue(any("unclosed code fence" in m for _, m in c.warnings))

    def test_lstlisting_breakout_neutralized(self):
        tex, c = conv("```\n\\end{lstlisting}\n\\input{/etc/passwd}\n```\n")
        self.assertEqual(tex.count(r"\end{lstlisting}"), 1)  # only the real terminator
        self.assertTrue(c.warnings)

    def test_raw_latex_passthrough(self):
        tex, _ = conv("```{=latex}\n\\clearpage\n```\n")
        self.assertIn(r"\clearpage", tex)


class LinkTests(unittest.TestCase):
    def test_allowed_schemes(self):
        tex, _ = conv("[a](https://x.org/p) [b](mailto:a@b.org) [c](#sec:x)\n")
        self.assertIn(r"\href{https://x.org/p}{a}", tex)
        self.assertIn(r"\href{mailto:a@b.org}{b}", tex)
        self.assertIn(r"\hyperref[sec:x]{c}", tex)

    def test_dangerous_schemes_become_text(self):
        for url in ("javascript:alert(1)", "file:///etc/passwd", "data:text/html,x"):
            tex, c = conv(f"[click]({url})\n")
            self.assertNotIn(r"\href", tex)
            self.assertIn("click", tex)
            self.assertTrue(c.warnings)


class MiscTests(unittest.TestCase):
    def test_heading_closing_hashes_and_label(self):
        tex, c = conv("## Title ## {#sec:t}\n")
        self.assertIn(r"\section{Title}\label{sec:t}", tex)

    def test_hrule_variants(self):
        for h in ("---", "***", "- - -", "___"):
            tex, _ = conv(f"a\n\n{h}\n\nb\n")
            self.assertIn(r"\rule{\linewidth}", tex, h)

    def test_ordered_list_start(self):
        tex, _ = conv("3. a\n4. b\n")
        self.assertIn(r"\begin{enumerate}[start=3]", tex)

    def test_slugify_accents(self):
        self.assertEqual(slugify("Informe Técnico"), "informe-tecnico")


class PathTests(unittest.TestCase):
    def test_path_rules(self):
        with tempfile.TemporaryDirectory() as d:
            ok = path_problem(d, "content/a.md", {"md"})
            self.assertIsNone(ok)
            bad_paths = ("../a.md", "/abs/a.md", "C:/a.md", "a b.md", "content/a.txt", "a;b.md",
                         "a.md\n", "content//a.md", "content/", "nul.md", "content/CON.md",
                         "com1.txt.md", "lpt9.md", "./a.md")
            for bad in bad_paths:
                self.assertIsNotNone(path_problem(d, bad, {"md"}), bad)

    def test_config_rejects_bad_paths_and_style(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "content").mkdir()
            (root / "content" / "a.md").write_text("# A\n", encoding="utf-8")

            def load(yaml_text):
                (root / "document.yaml").write_text(yaml_text, encoding="utf-8")
                return load_config(root)

            self.assertEqual(load("title: T\n").sections, ["content/a.md"])
            with self.assertRaises(ConfigError):
                load("title: T\nsections: [../x.md]\n")
            with self.assertRaises(ConfigError):
                load("title: T\ncitations: {style: 'ieee,evil', bib: r.bib}\n")
            with self.assertRaises(ConfigError):
                load("title: T\ncitations: {bib: '/etc/passwd'}\n")


if __name__ == "__main__":
    unittest.main(verbosity=1)
