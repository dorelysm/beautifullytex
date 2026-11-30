# beautifullytex

Beautiful, accessible LaTeX documents from Markdown and one small YAML file, compiled locally with LuaLaTeX.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![LuaLaTeX](https://img.shields.io/badge/LuaLaTeX-TeX%20Live%202026-008080.svg)](https://www.tug.org/texlive/)
[![PDF/UA-2](https://img.shields.io/badge/PDF%2FUA-2-orange.svg)](references/accessibility.md)

**beautifullytex** is a [Claude Code](https://docs.claude.com/en/docs/claude-code) skill. You describe the document, and Claude writes Markdown and YAML; the scripts turn them into a tagged PDF with a consistent, accessible design.

- **Plain sources.** Write `document.yaml` and `content/*.md`. Claude only edits these small files and never hand-writes LaTeX styling, which keeps each edit small and cheap.
- **Accessible by default.** The default `accessible` mode produces a tagged PDF 2.0 with PDF/UA-2 identifiers, alt text for figures, and AA-contrast palettes.
- **Checked before you ship.** `check.py` reports missing metadata, alt text, table captions, heading jumps, broken citations and cross-references, and palette contrast.

> **Trust note:** the build runs TeX. `{=latex}` blocks, math and the YAML `abstract` are executable TeX. Only build projects you trust. See [Trust model](#trust-model).

## Showcase

The full sample report is [examples/report/example.pdf](examples/report/example.pdf). Its source is in [examples/report/](examples/report/).

<table>
  <tr>
    <td><img src="docs/images/page-1.png" width="300" alt="Title page: full-width blue band with the report title and subtitle, an orange accent bar, authors, an abstract box and the date."></td>
    <td><img src="docs/images/page-3.png" width="300" alt="Chapter opener with a numbered section, a bulleted and numbered list, and Note and Tip callouts."></td>
  </tr>
  <tr>
    <td><img src="docs/images/page-5.png" width="300" alt="Page with a captioned table, a captioned three-stage diagram and an inline and numbered equation."></td>
    <td><img src="docs/images/page-6.png" width="300" alt="Page with a syntax-highlighted Python code block, a Tip callout and a numbered citation."></td>
  </tr>
</table>

## Features

- **Five palettes:** `ocean` (default), `ember`, `forest`, `violet`, `mono`. All foreground colors are checked against WCAG AA (4.5:1).
- **Three font sets:** `plex` (default, IBM Plex), `source` (Source Sans 3), `libertinus` (serif). Fonts must be installed on the machine.
- **English and Spanish:** `lang: en` or `lang: es` sets the language tags, date format and callout labels.
- **Compliance modes:**
  - `accessible` (default): tagged PDF 2.0, PDF/UA-2 and PDF/A-4f identifiers.
  - `archival`: PDF/A-2b identifiers, untagged.
  - `none`: plain PDF, no tags.
- **Citations:** biblatex, with `ieee` (default), `apa` or any installed biblatex style. Write `[@key]`, `[@a; @b]` or `@key` in running text.
- **Markdown extras:** callouts (`NOTE`, `TIP`, `WARNING`, `IMPORTANT`), pipe tables with captions, figures with alt text, numbered equations, cross-references (`@fig:id`, `@tbl:id`, `@sec:id`, `@eq:id`), and syntax highlighting for Python, Bash, C, C++, Java, SQL, LaTeX, HTML, XML, R, MATLAB, Ruby, Perl and JavaScript.
- **Compact build output:** `build.py` prints status, page count, first errors, overfull boxes, undefined references and citations, and tagging warnings. `--quiet` prints one line. `--preview` renders selected pages to PNG.
- **Security hardening:** no shell escape, paranoid TeX file access by default, validated paths and link schemes. It is not a sandbox (see [Trust model](#trust-model)).

Project types: `report` and `srs` (software requirements specification). See [Roadmap](#roadmap).

## SRS: requirements specifications

`python scripts/new.py srs my-srs` creates a sample **software requirements specification** (structure after ISO/IEC/IEEE 29148). Requirements live in `requirements.yaml` (id, type, priority, status, acceptance criteria, source, dependencies, tests); the Markdown chapters pull them in with directives, so cards, links, the summary and the traceability matrix are generated and never drift.

<table>
  <tr>
    <td><img src="docs/images/srs-page-cards.png" width="300" alt="Chapter page of an SRS with two requirement cards: a colored ID chip, a priority chip, title, description, attribute row, numbered acceptance criteria, rationale and dependency links."></td>
    <td><img src="docs/images/srs-page-trace.png" width="300" alt="Traceability matrix: requirements as rows, stakeholder needs and tests as columns, check marks where linked."></td>
  </tr>
</table>

- **Document control, glossary, status chip** from `document.yaml` (`revisions`, `approvals`, `glossary`, `doc_status`).
- **Directives** `{=requirements}` (filterable cards), `{=traceability}`, `{=reqsummary}`, `{=needs}`, `{=tests}`.
- **References** `@FR-001` become links; unknown ids are flagged.
- **`check.py`** reports duplicate or malformed ids, wrong prefixes, dangling links, dependency cycles, missing acceptance criteria or tests, uncovered needs, unrendered requirements and ambiguous wording ("should", "TBD", "etc.") in *must* requirements.

Details: [references/srs.md](references/srs.md). Sample: [examples/srs/example.pdf](examples/srs/example.pdf).

## Requirements

- **Python 3.10+**, with `pip install -r requirements.txt` (`pyyaml>=6.0`, `jinja2>=3.1`).
- **TeX Live 2026 (recommended).** Tagged output needs a LaTeX kernel dated 2026-11-01 or later, which TeX Live 2026 provides. The build needs `lualatex`, `latexmk` and `biber`.
- **MiKTeX** can lag behind the kernel. With MiKTeX 26.5 the tagged build fails, and the build falls back to an untagged PDF and exits with code 3. Set `BTX_TEXBIN` to a TeX Live 2026 `bin` directory to fix this.
- **Optional:** `pdftoppm` and `pdfinfo` (Poppler) for previews and PDF metadata checks; `verapdf` for PDF/UA and PDF/A validation in `check.py`.

## Installation

beautifullytex is a Claude Code skill. Install it either for all your projects or for one project.

**Personal (all projects):**

```bash
git clone https://github.com/dorelysm/beautifullytex.git ~/.claude/skills/beautifullytex
cd ~/.claude/skills/beautifullytex
pip install -r requirements.txt
```

**Project only:**

```bash
git clone https://github.com/dorelysm/beautifullytex.git .claude/skills/beautifullytex
pip install -r .claude/skills/beautifullytex/requirements.txt
```

On Windows, the personal path is `%USERPROFILE%\.claude\skills\beautifullytex`.

## Quick start

Run the commands from the folder where you keep your documents, and point at the skill's `scripts/` directory. Replace `my-report` with your project folder. The examples assume the personal install path; adjust it for a project-level install.

```bash
SKILL=~/.claude/skills/beautifullytex

# 1. Create a project from the report template (refuses to overwrite a non-empty folder)
python "$SKILL/scripts/new.py" report my-report

# 2. Edit my-report/document.yaml (title, authors, palette...) and my-report/content/*.md (text)

# 3. Build, and render pages 1 and 3-4 as PNG previews
python "$SKILL/scripts/build.py" my-report --preview 1,3-4

# 4. Check metadata, alt text, citations, contrast and PDF metadata
python "$SKILL/scripts/check.py" my-report
```

The build writes `my-report/<title-slug>.pdf` (the slug comes from `title`). Intermediate files go to `my-report/build/`, which you should not edit. Use `--quiet` for a one-line summary, or `--preview all` for every page.

**Exit codes**

| Command | Code | Meaning |
|---------|------|---------|
| `build.py` | 0 | PDF built |
| `build.py` | 1 | Build failed (LaTeX error or PDF could not be written) |
| `build.py` | 2 | Configuration or source error (`FAILED: ...`) |
| `build.py` | 3 | Built, but untagged because the TeX distribution is too old. Use `--allow-untagged` to exit 0 |
| `check.py` | 0 / 1 | No blocking problems / issues found (marked with a cross) |

## Using it from Claude

Once the skill is installed, ask in plain language. Claude reads the skill, creates the project, writes the content, and runs the build and check steps.

> Write a 6-page technical report about our new document-scanning pipeline, in English, with the `forest` palette. Cite the three papers in `references.bib` in IEEE style.

> Turn `notes.md` into a Spanish report with APA citations and the `libertinus` fonts.

> The last build says undefined citations. Fix it and rebuild.

Claude is told not to hand-write LaTeX or change the styling. It uses a raw ```` ```{=latex} ```` block only when a Markdown construct is missing.

## Configuration

Settings live in `document.yaml` at the project root. Unknown keys are rejected, and errors name the file and key. Full reference: [references/yaml-schema.md](references/yaml-schema.md).

| Key | Default | Values |
|-----|---------|--------|
| `type` | `report` | `report`, `srs` |
| `title` | required | Title page, PDF metadata and output file name |
| `subtitle` | empty | Optional |
| `authors` | empty | `{name, affiliation, email}` items, or plain names. `name` is required |
| `date` | `today` | `today`, `YYYY-MM-DD` (localized) or any text |
| `version` | empty | Shown as `v1.0`. Quote it: `"1.10"` |
| `lang` | `en` | `en`, `es` |
| `abstract` | empty | Title-page box; inline Markdown allowed |
| `keywords` | empty | List or comma-separated string (PDF metadata) |
| `subject` | empty | PDF metadata subject |
| `palette` | `ocean` | `ocean`, `ember`, `forest`, `violet`, `mono` |
| `fonts` | `plex` | `plex`, `source`, `libertinus` |
| `compliance` | `accessible` | `accessible`, `archival`, `none` |
| `citations.style` | `ieee` | Any installed biblatex style (`apa`, `authoryear`, ...) |
| `citations.bib` | none | Project-relative `.bib` file. Omit `citations` for no bibliography |
| `toc` | `true` | Table of contents on or off |
| `sections` | `content/*.md` sorted | Explicit list of `.md` files, in order |

Minimal example:

```yaml
title: "Quarterly Report"
authors: [{name: "Ana Pérez"}]
```

### Environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `BTX_TEXBIN` | auto-detect | Directory containing `lualatex` and `latexmk`. Without it, the newest TeX Live under `~/texlive`, `/usr/local/texlive`, `/opt/texlive` or `C:/texlive` is used, then PATH |
| `BTX_TIMEOUT` | `300` | `latexmk` timeout in seconds (positive integer) |
| `BTX_OPENIN` | `p` | TeX `openin_any` policy: `p` (paranoid) or `r`. Use `r` only for trusted projects that read files outside the project |

Windows example (PowerShell):

```powershell
$env:BTX_TEXBIN = "C:\texlive\2026\bin\windows"
python scripts/build.py my-report
```

## Project layout

A new project looks like this:

```text
my-report/
├── document.yaml        # settings: title, authors, palette, citations, ...
├── content/
│   ├── 01-introduction.md
│   └── 02-results.md    # numbers keep the sections in order
├── references.bib       # bibliography (optional)
├── figures/             # PNG, JPG or PDF images
├── build/               # generated: LaTeX sources, logs, previews (do not edit)
└── my-report.pdf        # output, named after the title
```

The skill itself:

```text
beautifullytex/
├── SKILL.md             # instructions Claude follows
├── scripts/             # new.py, build.py, check.py and the btx/ package
├── references/          # YAML schema, Markdown syntax, styling, accessibility, SRS
├── assets/
│   ├── tex/beautifullytex.sty   # shared styling package
│   └── templates/       # project templates (report, srs)
├── examples/report/     # sample report and example.pdf
├── examples/srs/        # sample SRS and example.pdf
├── tests/               # unit tests
├── docs/images/         # screenshots used in this README
└── requirements.txt
```

## Accessibility and standards

- **`accessible`** (default): LuaLaTeX `\DocumentMetadata` with `pdfversion=2.0`, `pdfstandard={ua-2,a-4f}` and tagging on. The example PDF has a tagged structure (headings, lists, tables with header cells, figures with alt text, links, formulas). The build log has no tagging warnings.
- **`archival`**: PDF/A-2b identifiers, untagged.
- **Alt text** is required for figures. `check.py` lists any figure without it. Tables need a `Table:` caption.
- **Validation:** `check.py` runs veraPDF if it is installed. This project has not been validated with veraPDF, and the PDF/A and PDF/UA identifiers are declared by the build, not verified by an external validator.

Details, and packages to avoid in raw LaTeX blocks: [references/accessibility.md](references/accessibility.md).

## Trust model

`{=latex}` blocks, math and the YAML `abstract` are passed to TeX unchanged, so they can read files and loops can hang the build. The build adds defense in depth (no shell escape, paranoid file access, validated paths and link schemes), but it is **not a sandbox**. Build untrusted projects only inside a container or VM.

## Roadmap

Phases 1 and 2 are implemented (`report`, `srs`). The rest is planned.

- [x] **Phase 1: Reports.**
- [x] **Phase 2: SRS.** Requirements defined in YAML, requirement cards, traceability matrix, summary, document control, glossary and consistency checks.
- [ ] **Phase 3: Papers.** IEEE and APA templates.
- [ ] **Phase 4: Slides.** Beamer, with an `ltx-talk` option.
- [ ] **Phase 5: CVs, books and manuals.**

## Contributing

Issues and pull requests are welcome. Before opening a pull request, run the unit tests:

```bash
python tests/test_md2tex.py
python tests/test_texdist.py
```

The first covers the Markdown converter and config validation; the second covers TeX distribution selection and probing. Neither needs a TeX installation.

## License

MIT. Copyright (c) 2026 Dorelys Martinez. See [LICENSE](LICENSE).
