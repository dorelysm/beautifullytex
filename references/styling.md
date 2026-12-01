# Styling

All design lives in `assets/tex/beautifullytex.sty`; documents select it through three keys in `document.yaml`: `palette`, `fonts`, `lang`. The build passes them as package options. To change the look, change those keys; edit the `.sty` only when adding a new palette or font set (it is shared by all projects).

## Palettes

Each palette defines six colors: `btxPrimary` (headings, title band, links, table header), `btxSecondary` (secondary links, tips), `btxAccent` (numbers, rules, page numbers, warnings), `btxSurface` (very light tint for boxes, stripes, code background), `btxText`, `btxMuted` (footers, captions).

| Palette | Primary | Secondary | Accent | Mood |
|---------|---------|-----------|--------|------|
| `ocean` (default) | `0B3C7A` | `0F766E` | `B05108` | deep blue, teal, amber |
| `ember` | `9A3412` | `B91C1C` | `0F766E` | burnt orange, red, teal |
| `forest` | `14532D` | `3F6212` | `9A3412` | green, olive, rust |
| `violet` | `5B21B6` | `7E22CE` | `BE185D` | purple, magenta |
| `mono` | `1F2937` | `374151` | `666D7A` | graphite, print-friendly |

All foreground colors reach WCAG AA (contrast 4.5:1 or more on white); `check.py` verifies this from `PALETTES` in `scripts/btx/config.py`.

### Adding a palette

1. Add a line to the `\str_case:VnF \l__btx_palette_str` block in the `.sty` (six hex values: primary, secondary, accent, surface, text, muted).
2. Add the same hex values to `PALETTES` in `scripts/btx/config.py`.
3. Run `check.py` on a project using it; every foreground color must pass.

## Font sets

| `fonts` | Text | Mono | Math |
|---------|------|------|------|
| `plex` (default) | IBM Plex Sans | IBM Plex Mono | Fira Math |
| `source` | Source Sans 3 | IBM Plex Mono | Fira Math |
| `libertinus` | Libertinus Serif / Sans | IBM Plex Mono | Libertinus Math |

Fonts are loaded by name with fontspec/LuaLaTeX; they must be installed on the machine. An unknown value stops the build with a message listing the options.

## Layout facts (report, srs and manual)

A4, 2.8 cm side margins, 1.1 line spacing, no paragraph indent with 0.7 em paragraph spacing. Title page: full-width primary-color band with title and subtitle in white, accent bar, authors, abstract box, date and version. Chapter headings show a small uppercase label, large title and a thick accent rule; sections get a thin rule. Footer: short title left, page number right (accent); header: current chapter.

A `manual` uses this layout unchanged. Its revision table (`revisions:`) is an unnumbered chapter after the title page. Keyboard keys and menu paths (`[[...]]`) are drawn as key caps (a boxed label in the surface color with a muted border) and as bold menu entries joined by a small triangle.

## Book (`type: book`)

Uses the `book` class (A4, 11 pt) with the same title page, palette, fonts and chapter headings as `report`. Front matter (title page, dedication, preface and contents) is unnumbered; chapters are numbered. The dedication is centered italic text on its own page. Each `- part:` entry in `sections` prints a part page before the next chapter. `book.twoside: true` gives a two-sided layout.

## CV (`type: cv`)

Uses the `article` class (A4, 10 pt) with a compact layout: margins of 1.6 to 1.8 cm, no section numbers, and a footer with the short title (left) and the page number (right). There is no title page. The header has the name (26 pt, bold, primary color), the headline in the secondary color, and a contact line in small muted text, separated by middle dots. A thick accent rule follows the header.

Sections are bold headings in the primary color with a thin rule. An entry shows the role in bold, the organization in the secondary color, the dates on the right and the location below them in small grey text. `cv.publications` adds a publication list in the bibliography style of `citations.style`, newest first.

## Paper (`type: paper`)

Palette, font set and `lang` apply to papers too. `paper.format` picks the layout; the other `paper:` keys are in `references/yaml-schema.md`.

### IEEE (`format: ieee`, default)

- 10 pt, A4, two columns (`columns: 1` for one column).
- Title block across both columns: centered bold title, subtitle, authors with superscript affiliation numbers, ORCID links, the corresponding-author line and a thin accent rule. No title page; the body starts under the title block.
- Abstract as a run-in "Abstract" paragraph, keywords as "Index Terms".
- Numbered sections (1, 1.1). Footer: short title on the left, page number on the right. No running head.
- Appendices are lettered and come before the references.

### APA 7 (`format: apa`)

- 12 pt, A4, one column, double spaced.
- Page 1 is the title page: bold centered title, authors, affiliations, then the author note (professional) or course, instructor and due date (student).
- The abstract is on its own page, with "Keywords:" in italics. The body starts with the title again, centered and bold.
- Header: running head in uppercase on the left (professional only) and the page number on the right. Student: page number only.
- Headings are unnumbered: `#` centered bold, `##` bold at the left margin, `###` bold italic, `####` a bold run-in paragraph heading ending with a period.
- Appendices come after the references, each on a new page, with "Appendix A" centered above the title.

Student and professional differ in the title page and header (table in `references/yaml-schema.md`). With `lang: es` the labels are translated ("Palabras clave", "Términos de indexación", "Nota del autor", "Apéndice", "Tabla", "Sección"), dates read `1 de diciembre de 2026`, and the last two authors are joined with "y".

## Slides (`type: slides`)

Slides use the same five palettes and the same `lang` labels. The look comes from `assets/tex/beautifullyslides.sty`, plus `beautifullyslides-ltx-talk.def` or `beautifullyslides-beamer.def` depending on `slides.engine`. Both engines share the palette, fonts, bands, rules and footer.

- **Fonts:** text is always sans-serif. `plex`: IBM Plex Sans; `source`: Source Sans 3; `libertinus`: Libertinus Sans (not the serif). Mono is IBM Plex Mono. Math is Fira Math (`plex`, `source`) or Libertinus Math (`libertinus`).
- **Sizes:** `ltx-talk` uses 14 pt for `16:9` and 11 pt for `4:3`. `beamer` uses a 12 pt base for `16:9` and 11 pt for `4:3`.
- **Title slide:** full-width primary-color band covering about half the height, with the title and subtitle in white, an accent bar under it, then authors, affiliations and date. Titles longer than 55 characters (16:9) or 42 (4:3) use a smaller title font.
- **Section divider** (`#` heading): full-bleed accent-color background, a "Section N" label, and a large white title with a short white rule. **Closing slide:** the same layout in the primary color.
- **Frame titles:** bold, primary color, with a thin accent rule underneath. Callouts keep their colors and labels (Note/Nota, Tip/Consejo, Warning/Advertencia, Important/Importante).
- **Footer:** short title on the left (cut to about 60 characters), `n / N` counter in accent on the right, and a progress bar under it when `slides.progress` is `true`.
- **Code:** listings on the surface color, small monospace, keywords in bold primary color.
- **Spanish (`lang: es`):** "Sección N", "Contenido", "Referencias", "Gracias" and the callout labels above. Dates use the same format as other types (`29 de noviembre de 2026`).

Settings that change the look are in `references/yaml-schema.md` (`slides:` keys). Slides do not use the paper or report layouts.

## Component names (for raw LaTeX blocks)

Environments `btxnote`, `btxtip`, `btxwarning`, `btximportant`, `btxcaution`; commands `\btxhead{...}` (table header cell), `\btxzebra` (row stripes), `\btxkbd{...}` (key cap), `\btxmenu{...}{...}` (menu step), `\btxdedication{...}` (book), `\btxcvheader{name}{headline}{contact}` and `\btxcventry{role}{org}{dates}{location}` (cv). Prefer Markdown constructs over these.
