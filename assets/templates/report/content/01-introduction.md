# Introduction {#sec:intro}

This report is written in plain Markdown. The build step converts it to LaTeX, compiles it with LuaLaTeX and produces a **tagged PDF** that screen readers can navigate. Typesetting is described by Knuth [@knuth1984], documents are prepared with LaTeX [@lamport1994], and accessible PDF follows the PDF/UA standard [@pdfua2].

Everything you see here comes from two small files: `document.yaml` for settings and `content/*.md` for text. Styling lives in the package, so editing content never means touching layout. Section @sec:method explains the approach, and @sec:results shows the output.

## Why Markdown

Markdown keeps the *source readable* and the build reproducible:

- Plain text works well with version control and review.
- Lists nest naturally:
  - second level item
  - another one, with `inline code`
- Ordered steps stay ordered:
  1. write the content
  2. run the build
  3. check the result

> [!NOTE]
> Callouts use the GitHub syntax. Four kinds exist: note, tip, warning and important.

> [!TIP]
> Keep one idea per paragraph and let the template handle the spacing.

## Links and quotes

Visit <https://www.latex-project.org> or read the [LaTeX Project](https://www.latex-project.org/about/) pages. A plain quotation looks like this:

> Premature optimization is the root of all evil.

> [!WARNING]
> Never edit `build/main.tex` by hand. It is regenerated on every build.

> [!IMPORTANT]
> Always provide alternative text for figures, so the document stays accessible.
