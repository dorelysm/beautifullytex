---
name: beautifullytex
description: Create beautiful, accessible LaTeX/PDF documents (reports, software requirements specifications (SRS), papers, slides, CVs, books, manuals) from Markdown plus a small YAML file, compiled locally with LuaLaTeX (tagged PDF, PDF/UA and PDF/A, English and Spanish, biblatex citations). Use whenever the user asks for a LaTeX document, a PDF report, a formatted paper, specification or manual, or wants to restyle or fix an existing one.
---

# beautifullytex

Styling lives in `assets/tex/beautifullytex.sty` and `assets/templates/`. You only edit **small YAML and Markdown files**; never regenerate styling and never hand-write LaTeX unless a Markdown construct is missing (then use a raw ```` ```{=latex} ```` block).

Project types: `report`, `srs` (software requirements specification, ISO/IEC/IEEE 29148 structure), `paper` (IEEE or APA 7), `slides` (`ltx-talk` engine, tagged, or `beamer`), `book`, `manual` and `cv`. **For `type: srs`, read `references/srs.md` first** (requirements.yaml data model, directives, checks). **For `type: slides`, read the Slides sections** of `references/markdown-syntax.md` and `references/yaml-schema.md`. **For `book`, `manual` or `cv`, read the matching keys in `references/yaml-schema.md` and the Headings and CV sections of `references/markdown-syntax.md`.**

## Workflow

1. **New project**: `python scripts/new.py report|srs|paper|slides|book|manual|cv <dir> [--format apa] [--engine beamer]` (`--format` is for `paper` only, default `ieee`; `--engine` is for `slides` only, default `ltx-talk`, and `beamer` sets `compliance: archival`; refuses to overwrite a non-empty dir). It copies `assets/templates/<type>/`: `document.yaml` and `content/*.md`, plus the files that type needs (`references.bib`, `figures/`, `appendices/`, `preface.md`).
2. **Edit sources**: set title, authors, lang, palette in `document.yaml`; write text in `content/NN-name.md`; add bibliography entries to the `.bib`.
3. **Build**: `python scripts/build.py <dir>` prints a compact summary (status, pages, first errors, box counts, undefined refs/citations, tagging warnings) and copies the PDF to `<dir>/<title-slug>.pdf`. Use `--quiet` for one line, `--preview 1,3-4` or `--preview all` for PNGs at 60 dpi in `<dir>/build/preview/`.
4. **Check**: `python scripts/check.py <dir>` reports missing metadata and alt text, tables without captions, heading jumps, unknown citation keys, palette contrast, PDF metadata, and veraPDF results if installed. Fix every line marked with the cross symbol.
5. Repeat 2-4 until the build is OK and check exits 0. `OK (with warnings)` means the PDF exists but a citation, reference or biber problem is listed; fix it too.

## Rules

- **Never edit** `build/main.tex`, `build/content/*.tex` or the `.sty`: they are regenerated or shared. Change the sources instead.
- Only open preview PNGs of **flagged pages** (overfull boxes, errors, a page you just changed). Do not read raw `.log` files; the summaries are enough. If one error needs context, read only the lines around it.
- Every figure needs alt text (the quoted title in `![Caption](f.png "Alt text")`). Every table needs `Table: Caption`.
- Requirements: Python 3.10+ with `pip install -r requirements.txt` (pyyaml, jinja2), MiKTeX or TeX Live with LuaLaTeX, latexmk, biber. `pdftoppm` and `pdfinfo` (poppler) are optional; `verapdf` is optional.
- No `--shell-escape` is used, so do not add packages that need it (minted, etc.).
- Tagged PDF (`accessible`/`archival`) needs TeX Live 2026 (kernel 2026-11-01+). If the quick probe shows the distribution cannot compile `\DocumentMetadata` (e.g. MiKTeX 26.5), the build prints a cross line first, falls back to `compliance: none` (untagged), ends `OK (with warnings)` and **exits 3** (pass `--allow-untagged` to accept exit 0). Tell the user and point them to `BTX_TEXBIN`/TeX Live. Exception: `slides` with `engine: ltx-talk` does not fall back; it stops with exit 2.
- Slides with `engine: beamer` are untagged and cannot take `compliance: accessible` (build error). Recommend `ltx-talk` for accessible decks.
- Unsafe TeX (raw primitives such as `\directlua`, `\write`, `\input` in math, `{=latex}` blocks or `document.yaml` text) makes `build.py` print `FAILED: ... unsafe TeX ...` and exit 2. Remove them. Do not pass `--allow-unsafe-tex` unless the user has said the project is trusted.

## Environment variables

- `BTX_TEXBIN`: directory with `lualatex` and `latexmk` (relative paths resolve against the current directory). Without it, the newest TeX Live under `~/texlive/*/bin/*` (or `/usr/local/texlive`, `/opt/texlive`, `C:/texlive`) is used and **outranks PATH**; PATH is the last resort.
- `BTX_TIMEOUT`: latexmk timeout in seconds (default 300; must be a positive integer).
- `BTX_OPENIN`: TeX `openin_any` policy, `p` (default) or `r`. It does not stop reads (`\input{../file}` works under `p`); use `r` only if a trusted project needs files outside the project.

## Trust model

`{=latex}` fences and math (including the YAML `abstract`'s math) are executable TeX. **Only build trusted documents.** Untrusted input must be built in an OS sandbox or VM with only the project mounted and no network. Math is allowlisted to a fixed set of environments, and `\begin`/`\end` must use a literal `{name}`. Unsafe TeX (file, Lua, catcode, package-loading primitives, and similar) fails the build with exit 2; `--allow-unsafe-tex` downgrades it to warnings, for trusted input only. The deny-list is a trip-wire, **not a security barrier**: bypasses exist. Lua can read any file and write inside the project. `lualatex --safer` cannot be used because luaotfload refuses to run with it.

## When to read the references

| Need | File |
|------|------|
| Any `document.yaml` key, defaults, examples (including `paper:`, `book:`, `cv:` and `revisions:` keys) | `references/yaml-schema.md` |
| SRS: `requirements.yaml`, directives (`{=requirements}`, `{=traceability}`), `@FR-001` refs, checks, writing rules | `references/srs.md` |
| Which Markdown constructs exist (callouts, tables, figures, math, citations, footnotes, cross-refs, slide structure) | `references/markdown-syntax.md` |
| Palettes, font sets, IEEE and APA paper looks, book/manual/cv layouts, how to customize or add a palette | `references/styling.md` |
| PDF/UA and PDF/A, compliance modes, alt text, incompatible packages | `references/accessibility.md` |

Read a reference only when the task needs it; the quick facts below cover common cases.

## Quick facts

- `# Heading {#sec:id}` -> chapter (report, srs) or section (paper); `##` is the next level down. Cross-reference with `@sec:id`, `@fig:id`, `@tbl:id`, `@eq:id`; cite with `[@key]`, `[@a; @b]`, `[see @key, p. 4]` or `@key` in running text. Footnotes: `text[^id]` plus a `[^id]: note` line.
- Paper: `paper.format` is `ieee` (default) or `apa`; `citations.style` follows it. APA body headings are unnumbered, so `@sec:` to a body section prints `??`.
- Callouts: `> [!NOTE]`, `[!TIP]`, `[!WARNING]`, `[!IMPORTANT]`, `[!CAUTION]`.
- Extra packages: `packages:` takes only `todonotes`, `cancel`, `lua-ul`, `mhchem` (with their option keys); other names need `--allow-unsafe-tex` (any installed package; equivalent to arbitrary code execution, trusted input only). `{>> note <<}` is a margin todo and `{>>! note <<}` an inline one, only with `todonotes`; `todos: true` prints the list. Draft aids: `check.py` counts the notes that remain. See `references/yaml-schema.md` and `references/markdown-syntax.md`.
- Keys and menus (manual documents only; elsewhere left as text): `[[Ctrl+S]]` (key caps), `[[File > Save As]]` (menu path; spaces around `>`). Tokens starting with `@`, or with `^` followed by more text, are not keys (citation and footnote shapes); `[[^]]` and `[[Ctrl+@]]` are valid keys.
- Book: `#` = chapter; group chapters with `- part: "Title"` entries in `sections:` (two parts in a row, or a trailing part, is an error); `book.preface` is an unnumbered chapter and must not also be in `sections` or `appendices`; `book.dedication` is a page after the title. Labels on the preface heading are dropped with a warning.
- Manual: top-level `revisions:` prints a revision table after the title page, listed in the table of contents.
- CV: `cv:` block (`name` required, no `title`); `##` = section; `### Role | Organization | Dates | Location` = entry (write a literal pipe as `\|`; a pipe inside `code` or `$math$` does not split; an all-blank entry is an error; labels on entries are dropped with a warning).
- `lof`/`lot` set to true with no captioned figures/tables warn (the list is empty).
- Palettes: `ocean` (default), `ember`, `forest`, `violet`, `mono`. Fonts: `plex` (default), `source`, `libertinus`.
- `lang: en` or `es`. Citation style `ieee` (default), `apa`, or any biblatex style name.
- Compliance: `accessible` (default, tagged PDF/UA-2 + PDF/A-4f), `archival` (PDF/A-2b), `none`. Slides with beamer default to `archival`, which is not PDF/A.
- Slides: `#` = section with a divider, `##` = slide, `---` = untitled slide; `<!-- pause -->`, `<!-- incremental -->`, `::: columns` / `::: column {width=40%}`, `::: notes` (beamer). Settings under `slides:` (`engine`, `aspect` quoted as `"16:9"`, `section_slides`, `progress`, `handout`, `notes`, `closing`).
