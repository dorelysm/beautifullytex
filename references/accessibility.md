# Accessibility and archival

## Standards in short

- **PDF/UA** (ISO 14289): the PDF is *tagged* (logical structure: headings, paragraphs, lists, tables, figures with alt text), has a document title and language, so screen readers and reflow work. PDF/UA-2 is based on PDF 2.0.
- **PDF/A** (ISO 19005): long-term archiving; all fonts embedded, no external dependencies, metadata in XMP. PDF/A-4f (PDF 2.0) allows embedded files; PDF/A-2b (PDF 1.7) is the widely accepted "basic" level.

LuaLaTeX's `\DocumentMetadata` (LaTeX tagging project) produces both from one source. The build emits it as the first line of `build/main.tex`. `type: paper` (IEEE and APA) is tagged the same way as `report` and `srs`: same compliance modes, same alt text and table rules. In the paper title blocks, the accent rules are marked as artifacts (`\btxartifact`), so only the text is tagged.

## Compliance modes (`compliance` in document.yaml)

| Mode | `\DocumentMetadata` | Result |
|------|--------------------|--------|
| `accessible` (default) | `pdfversion=2.0, pdfstandard={ua-2,a-4f}, tagging=on` | tagged PDF 2.0, PDF/UA-2 and PDF/A-4f identifiers in XMP |
| `archival` | `pdfversion=1.7, pdfstandard=a-2b` | PDF/A-2b, not tagged |
| `none` | not emitted | plain PDF, no tags. Use only as a stopgap |

## TeX distribution (`BTX_TEXBIN`)

Tagging needs LaTeX kernel 2026-11-01 or newer (TeX Live 2026). A kernel and `latex-lab` that do not match make every `\DocumentMetadata` fail (error "LaTeX template Error: Incorrect variable description"); this happened with MiKTeX 26.5 (kernel 2026-06 plus newer latex-lab).

`build.py` chooses the distribution like this:

1. `BTX_TEXBIN` (a directory containing `lualatex` and `latexmk`, e.g. `C:\Users\you\texlive\2026\bin\windows`; a relative path is resolved against the current directory; an invalid value is an error);
2. otherwise the newest TeX Live found in `~/texlive/*/bin/*`, `/usr/local/texlive/*/bin/*`, `/opt/texlive/*/bin/*`, `C:/texlive/*/bin/*`;
3. otherwise whatever is on PATH. Note that an installed TeX Live in step 2 outranks a different distribution on PATH (e.g. MiKTeX).

The chosen directory is only prepended to PATH for the build subprocesses. Non-quiet output has a `tex:` line naming the distribution.

Before an `accessible` or `archival` build, a tiny `\DocumentMetadata` document is compiled once (result cached in `build/.btx-probe`, keyed by the `lualatex` path and modification time). If it fails, the build prints one line starting with the cross symbol (first line of the output, also with `--quiet`), falls back to `compliance: none` (untagged PDF), ends with `OK (with warnings)` and **exits 3**; `--allow-untagged` makes it exit 0. Timeouts and OS errors during the probe are never cached, and the cache key also includes the modification times of the lualatex format and `latex.ltx`. Set `BTX_TEXBIN` to a TeX Live 2026 `bin` directory to fix it.

## Validation

`check.py` reports `Tagged: yes`, PDF version and metadata (PDF 2.0 files keep title, author, subject and keywords only in XMP; `check.py` reads them from there). It runs veraPDF (flavours ua2 and 4f, or 2b) when `verapdf` is found, otherwise it prints that validation was skipped. veraPDF is optional and is not installed by this project.

## What was verified (TeX Live 2026, `accessible`, report example)

Structure of the example PDF: H1 per chapter, H2 per section, P, L/LI/Lbl/LBody (nested lists), BlockQuote, Table with TR/TH/TD (header row tagged TH), Figure with `/Alt`, Caption, Link (22 annotations), Formula, Code, TOC/TOCI; `Lang=en-US`, `MarkInfo/Marked=true`, `DisplayDocTitle=true`. No painting operator outside marked content (decoration is `/Artifact`). The build log has no tagging warnings.

| Component | Tagged status | What the style does |
|-----------|---------------|---------------------|
| Headings | works | `titlesec` is only *emulated* under `\DocumentMetadata` (`\titleformat` is ignored with a warning), so the style edits the kernel heading templates (`\EditInstance{heading}{...}`) and uses `titlesec` only when no `\DocumentMetadata` is active. The heading rule is drawn as an artifact. |
| Header/footer | works | `fancyhdr` is tagging-aware; header and footer are artifacts. |
| Title page | works | The colored band and accent bar are drawn through the `shipout/background` hook (an artifact); title, authors and abstract are normal tagged text. No custom `Title` structure element is used. |
| Callouts, abstract box | works | `tcolorbox` is kept; its backgrounds are artifacts. |
| Tables | works | `booktabs`, `colortbl` (`\rowcolors` stripes), `tabularx`, `longtable`/`xltabular`. Header cells are tagged through `\tagpdfsetup{table/header-rows=1}` (inside `\btxzebra`); long tables take header rows from `\endhead`. |
| Captions | replaced | The `caption` package (2023) bypasses the kernel caption tagging, so it is not loaded. Under tagging the label is styled through the kernel `caption/label` socket; otherwise `\@makecaption` and longtable's `\LT@makecaption` are redefined. Same look. |
| Code | works | `listings` (kernel `latex-lab-listings` support): Code with one Span per line. |
| Links, references | works | `hyperref`, `cleveref`, `biblatex` produce Link and Reference elements. |
| Figures | works | `\includegraphics[alt={...}]`; a figure without alt text is flagged by `check.py`. |
| Math | works | `unicode-math` with Fira Math / Libertinus Math, tagged as Formula. |

Without `\DocumentMetadata` (`compliance: none`, or the automatic fallback) the same sources build with the classic packages.

## Slides (`type: slides`)

- **`slides.engine: ltx-talk`** (default) is tagged the same way as the other types: `\DocumentMetadata` with the `accessible` or `archival` settings above, decorative bands and rules drawn as artifacts, the same alt-text and caption rules. It needs TeX Live 2026. Unlike the other types, a failed `\DocumentMetadata` probe is not downgraded to `compliance: none`: the build stops with `FAILED` and exit 2. Fix the TeX installation (`BTX_TEXBIN`). The message also names `engine: beamer`, but beamer is untagged.
- **`slides.engine: beamer`** cannot use `\DocumentMetadata`, so the PDF has no tags and no PDF/UA. `compliance: accessible` is a build error. The build skips the probe for beamer.
- **`archival` with beamer is not a PDF/A claim.** The build emits no PDF/A identifiers. `check.py` says that here "archival" means PDF 1.7 with embedded fonts and metadata, and it skips veraPDF.
- **Recommendation:** use `ltx-talk` for any deck that must be accessible. Use beamer only when speaker notes matter more than tags.

## Book, manual and cv (`type: book`, `manual`, `cv`)

- The compliance modes and tagging above apply to all three types. The "What was verified" table covers the report example only. For your own book, manual or CV, run `build.py` and then `check.py`, which reports `Tagged: yes` and the PDF version.
- The rules for figures, tables and language are the same as elsewhere: every figure needs alt text, every table needs a `Table:` caption, and `lang` must match the text.
- The CV contact fields are checked when the build reads `document.yaml` (e-mail, phone, URL, user name and ORCID formats, see yaml-schema.md). Invalid values stop the build, so they never reach the PDF.

## Alt text rules

- Every figure needs alt text: the quoted title in `![Caption](f.png "Alt text")`. `check.py` lists images without it.
- Describe the *content and purpose*, not "image of". One or two sentences; include the key numbers for a chart.
- Purely decorative images should not exist in content; the style draws its own decorations (title band, rules) as artifacts.
- Keep the caption short and the alt text descriptive; they serve different readers.
- Tables need a caption and a header row (every pipe table has one; header cells are marked).
- Set `lang` correctly; for mixed-language passages use a raw block with `\foreignlanguage{spanish}{...}`.
- Do not rely on color alone; palettes are AA-contrast checked.

## Known incompatible or risky packages

Avoid these in raw LaTeX blocks:

- `titlesec` (ignored under `\DocumentMetadata`), `caption` (bypasses caption tagging), `minted` (needs shell escape), hand-drawn TikZ/pgfplots diagrams without alt text (export to PNG/PDF and use `alt`).
- `multicol`, `wrapfig`, `floatrow`, `tabu`, `fancybox`, `mdframed`: partial or no tagging support. Use the provided callouts and tables.
- `todonotes` (`packages:` in document.yaml, and the `{>> note <<}` markup): a draft tool. Its notes are drawn as TikZ and may not be fully tagged for PDF/UA; the build warns when it is loaded with `compliance: accessible`. Remove the notes and `todonotes` before the final build; `check.py` reports the notes that remain.
- Text in `\parbox`/`\makebox` overlays, `eso-pic`/`background` for decoration: use `\btxartifact{...}` for decorative material.

If the log lists tagging warnings (shown under "tagging/pdfstandard warnings" in the build summary), fix the content that triggers them before shipping.

## Other environment variables

- `BTX_TIMEOUT`: latexmk timeout in seconds (default 300, positive integer; the whole process tree is killed on timeout).
- `BTX_OPENIN`: TeX `openin_any`, `p` (default) or `r`; any other value fails the build. `openin_any` does not stop reads: `\input{../file}` reads files outside the project under `p` too, and LuaLaTeX's Lua can read files regardless of `openin_any` and `-no-shell-escape`. Use `r` only if a trusted project needs files outside the project tree. Only build trusted documents; build untrusted ones in an OS sandbox or VM with only the project mounted and no network. See the Trust model in [markdown-syntax.md](markdown-syntax.md#trust-model).

## SRS components (type `srs`)

Requirement cards are `tcolorbox` paragraphs and lists, not tables, so they tag as P and L/LI; the ID and priority chips are colored boxes with text (priority colors are palette colors that pass AA with white text). The traceability matrix is an `xltabular` with a repeating header row (TH cells) and check marks drawn with the ZapfDingbats check glyph (`\ding{52}` from `pifont`, independent of the chosen font set) and tagged as a Span with ActualText "Yes" ("Sí" in Spanish); wide matrices use `pdflscape`, which works under tagging. Verified on TeX Live 2026: 0 errors, no unmarked content, Tagged: yes.

Headings keep with what follows: sections and subsections start only if about 5 to 7 lines fit on the page (a `\Needspace` hook on `\section`, `\subsection`, `\subsubsection`), for all document types. `lualatex --safer` is not used because luaotfload refuses to run with it (tested on TeX Live 2026). The TeX deny-list (build error, `check.py` error) is a trip-wire, not a security barrier: bypasses exist, and Lua can read any file. `-no-shell-escape` and `openout_any=p` block writes outside the project. Only build trusted documents. Long tables with a caption use swapped stripe colors (`\btxzebraalt`) because the caption row shifts the stripe parity.
