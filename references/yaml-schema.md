# document.yaml schema (all document types)

File lives at the project root. Loaded with a restricted YAML loader (no aliases). Unknown keys are rejected. Errors name the file and key. Plain text values are escaped for LaTeX automatically (write plain text; `&`, `%`, `_` are fine). Inline Markdown is accepted in `abstract`, `paper.author_note`, `book.dedication` and `revisions[].changes`; elsewhere text is plain. Math (`$...$`, `$$...$$`) in these fields is passed to TeX unchanged, and unsafe TeX there (for example `\directlua`, `\write` or `\input` inside math) makes the build fail with exit 2 unless `--allow-unsafe-tex` is given. See the Trust model in `markdown-syntax.md`.

| Key | Type | Default | Notes |
|-----|------|---------|-------|
| `type` | string | `report` | `report`, `srs`, `paper`, `slides`, `book`, `manual` or `cv`. Each type block (`srs` keys, `paper:`, `slides:`, `book:`, `cv:`) is only valid for its own type. `revisions` is valid for `srs` and `manual`. |
| `title` | string | required (not for `cv`) | Used on the title page, PDF metadata and the output file name. For `cv` the name in `cv.name` is used instead. |
| `subtitle` | string | empty | Optional. Not used in `cv`. |
| `authors` | list | empty | Items: `{name, affiliation, email, orcid, corresponding}`; a plain string means name only. `name` required. Max 50. Paper rules below. Ignored in `cv` (with a warning). |
| `date` | `today` or `YYYY-MM-DD` or text | `today` (also when empty/null) | ISO dates are shown localized (`29 November 2026`, `29 de noviembre de 2026`); other text is shown as written. |
| `version` | string | empty | Shown as `v1.0`. **Quote it** (`"1.10"`): unquoted `1.10` is a YAML number and becomes `1.1`. |
| `lang` | `en` or `es` | `en` | Selects babel language, PDF language (`en-US`, `es-ES`), and callout labels. |
| `abstract` | string | empty | Shown in a box on the title page. Inline Markdown allowed; blank lines make paragraphs. Math in it is passed to TeX unchanged and is subject to the unsafe-TeX rules in [markdown-syntax.md](markdown-syntax.md#trust-model); prose is escaped. |
| `keywords` | list or comma string | empty | PDF metadata. |
| `subject` | string | empty | PDF metadata subject. |
| `palette` | string | `ocean` | `ocean`, `ember`, `forest`, `violet`, `mono`. |
| `fonts` | string | `plex` | `plex` (IBM Plex Sans/Mono, Fira Math), `source` (Source Sans 3), `libertinus` (serif). Unknown value gives an error listing the options. Slides always use the sans-serif variant (`libertinus` gives Libertinus Sans). |
| `compliance` | string | `accessible` (`archival` for `slides` with `engine: beamer`) | `accessible`, `archival`, `none` (see accessibility.md). `accessible` with `slides.engine: beamer` is an error. |
| `citations.style` | string | `ieee` (paper: follows `paper.format`) | Any biblatex style name, 1 to 40 characters of lowercase letters, digits and `-` (`ieee`, `apa`, `authoryear`, ...); must be installed. Sorting is `none` for `ieee`/`numeric*`, otherwise `nyt`. See Paper citations below. |
| `citations.bib` | path | none | Relative project path ending in `.bib` (no `..`, only `A-Za-z0-9._/-`); must exist. Omit the whole `citations` key for no bibliography. |
| `toc` | bool | `true` (`false` for `paper`, `slides` and `cv`) | Table of contents. For slides it is an outline slide ("Contents") after the title slide, listing the `#` sections. |
| `sections` | list of paths | `content/*.md` sorted | Relative `.md` paths with the same path rules. Explicit order, e.g. `[content/01-intro.md, content/02-method.md]`. In `book` the list may also hold `- part: "Title"` entries (see Book keys). |
| `appendices` | list of paths | none | Relative `.md` paths, same rules as `sections`. Only for `report`, `paper`, `book` and `manual`. Placement: see Paper appendices below and Book keys. |
| `lof` | bool | `false` | List of figures. Only for `report`, `srs`, `book` and `manual`. Lists the figures that have a caption. Set to `true` with no captioned figure, the build warns and the list is empty. |
| `lot` | bool | `false` | List of tables. Same types as `lof`. Lists the tables that have a caption. Set to `true` with no captioned table, the build warns and the list is empty. |
| `packages` | list | empty | Extra LaTeX packages from a closed allowlist (`todonotes`, `cancel`, `lua-ul`, `mhchem`). See Extra packages below. Any other name is an error unless `build.py` or `check.py` gets `--allow-unsafe-tex`. |
| `todos` | bool | `false` | Prints a list of todos (`\listoftodos`) after the table of contents and the lists of figures and tables. Needs `todonotes` in `packages`. Ignored with a warning for `slides` and `cv`. |

Defaults that depend on the type:

| `type` | LaTeX class | `toc` | Notes |
|--------|-------------|-------|-------|
| `report`, `srs`, `manual` | `report` | `true` | Chapters are `#` headings |
| `book` | `book` | `true` | Front and back matter, optional parts |
| `paper` | `article` | `false` | See Paper keys |
| `cv` | `article` | `false` | See CV keys |
| `slides` | `ltx-talk` or `beamer` | `false` | See Slides keys |

## Minimal

```yaml
title: "Quarterly Report"
authors: [{name: "Ana Pérez"}]
```

## Full example

```yaml
type: report
title: "Sistema de Gestión Documental"
subtitle: "Informe técnico"
authors:
  - name: "Ana Pérez"
    affiliation: "Universidad Ejemplo"
    email: "ana@example.org"
date: "2026-11-29"
version: "2.1"
lang: es
abstract: "Resumen con **énfasis** permitido."
keywords: [documentos, accesibilidad]
subject: "Informe técnico"
palette: forest
fonts: source
compliance: accessible
citations: {style: apa, bib: references.bib}
toc: true
sections: [content/01-introduccion.md, content/02-resultados.md]
```

Generated section files are named `build/content/NN-slug.tex` (NN = zero-padded position, slug = ASCII-safe file stem). Section order = list order (or sorted file names, so zero-pad your own numbers: `01-`, `02-`, ... `10-`).

## Extra packages and todos

```yaml
packages:
  - cancel                        # no options
  - todonotes:
      color: yellow               # option: value
      colorinlistoftodos: true    # true = flag only; false is omitted
  - mhchem: {version: 4}
todos: true                       # needs todonotes
```

- `packages` is a list of names, or `{name: {option: value}}` entries. At most 10 packages, each name once. Names are 1 to 40 letters, digits or `-`.
- Allowlist and option keys:

| Package | Option keys |
|---------|-------------|
| `todonotes` | `color`, `textcolor`, `bordercolor`, `linecolor`: a color name, optionally mixed (`red`, `red!20`, `red!20!blue`). `textsize`, `size`: one of `tiny`, `scriptsize`, `footnotesize`, `small`, `normalsize`, `large`. `disable`, `colorinlistoftodos`, `prependcaption`: `true` or `false` only |
| `cancel` | none |
| `lua-ul` | none |
| `mhchem` | `version`: 1 or 2 digits, such as `4` |

- Option values: `true` (bare key) or `false` (left out) for flags; a text value for the other keys, checked against the rule in the table; an integer up to 1000000 (written as text, so `version: 4` becomes `version=4`). Any other type (list, mapping, null, decimal) is an error, and so is `true` for a key that needs a value. At most 20 options per package.
- Keys of unlisted packages (only with `--allow-unsafe-tex`) take the text rule: 1 to 40 letters, digits, `.` and `-`.
- Any other package name is a build error. `build.py` and `check.py` accept `--allow-unsafe-tex`, which permits **any installed package**. This is equivalent to allowing arbitrary code execution: use it only for input you trust.
- The lines are written into the preamble after `beautifullytex`. Packages cannot be loaded from Markdown content (`\usepackage` stays denied, see [markdown-syntax.md](markdown-syntax.md#trust-model)).
- `siunitx` is already loaded by the style and is not in the list.
- `todos: true` prints `\listoftodos` (see [markdown-syntax.md](markdown-syntax.md#todo-notes)). It is ignored with a warning for `slides` and `cv`.
- With `compliance: accessible`, a `todonotes` build warns that its TikZ output may not be fully tagged. Use it for drafts and remove it before the final build (see [accessibility.md](accessibility.md)).

## SRS keys (`type: srs`)

Details, data model and examples: `references/srs.md`.

| Key | Type | Default | Notes |
|-----|------|---------|-------|
| `requirements` | path or list of paths | `requirements.yaml` | Relative `.yaml`/`.yml` file(s) with `needs`, `tests`, `requirements`; same path rules as `sections`. |
| `doc_status` | string (max 24) | empty | Chip on the title page (`Draft`, `Approved`, ...). |
| `revisions` | list of `{version, date, author, changes}` | empty | Revision history on the document-control page. `version` required; `changes` allows inline Markdown. Same format for `manual` (see Manual keys). |
| `approvals` | list of `{name, role}` | empty | Sign-off table. `name` required. |
| `glossary` | mapping term -> definition | empty | Sorted glossary table. |
| `id_prefixes` | mapping type -> `[A-Z]{2,5}` | FR, NFR, IR, DR, CR defaults | Allowed id prefix per requirement type. |

## Paper keys (`type: paper`)

Looks and layout: `references/styling.md`. Keys inside `paper:` are validated: unknown keys are rejected, and the APA-only keys are an error with `format: ieee`.

| Key | Type | Default | Notes |
|-----|------|---------|-------|
| `paper.format` | `ieee` or `apa` | `ieee` | Selects the layout. Also sets the default `citations.style`. |
| `paper.columns` | `1` or `2` (quoted `"1"`/`"2"` also accepted) | `2` for ieee, `1` for apa | IEEE: two-column body and title block. APA: `2` sets the body (after the title and abstract pages) in two columns; APA 7 manuscripts are single-column, so use `1` unless you need this. |
| `paper.apa_variant` | `professional` or `student` | `professional` | APA only. See the table below. |
| `paper.running_head` | string, at most 50 characters | first 50 characters of `title` | APA professional only. Printed in uppercase at the top of each page. |
| `paper.course` | string | empty | APA student only. Title page. |
| `paper.instructor` | string | empty | APA student only. Title page. |
| `paper.due_date` | `today` or `YYYY-MM-DD` | empty | APA student only. Shown as `December 1, 2026` (`1 de diciembre de 2026` with `lang: es`). An invalid date is an error. |
| `paper.author_note` | text | empty | APA professional only. Paragraphs separated by a blank line; inline Markdown. |

`paper.format: ieee` with any of `apa_variant`, `running_head`, `course`, `instructor`, `due_date` or `author_note` is an error. With `format: apa`, the student-only keys (`course`, `instructor`, `due_date`) under `professional`, or the professional-only keys (`running_head`, `author_note`) under `student`, give a warning and are ignored.

### Defaults per format

| | `ieee` (default) | `apa` |
|---|---|---|
| Body | 10 pt, two columns (`columns: 2`) | 12 pt, one column, double spaced |
| `citations.style` | `ieee` | `apa` |
| Bibliography sorting | `none` (order of first citation) | `nyt` (author-year) |
| Appendices | before the references | after the references |
| `toc` | `false` | `false` |

### APA variants

| | `professional` (default) | `student` |
|---|---|---|
| Running head | yes (`running_head`, or the title) | no; page number only |
| Title page | authors, affiliations, author note, ORCID, correspondence sentence | authors, affiliations, course, instructor, due date |
| Ignored with a warning | `course`, `instructor`, `due_date` | `running_head`, `author_note`, and author `orcid`, `email`, `corresponding` |

### Paper authors

- `affiliation`: a string, or a list of up to 10 strings (one author with several institutions). Duplicates are removed. When the paper has more than one distinct affiliation, each author's affiliations are numbered superscripts.
- `orcid`: `0000-0000-0000-000X` form (the last character may be `X`). The ISO 7064 check digit is validated, so a mistyped iD fails the build. Printed as a link to `orcid.org`: after the name in IEEE, in the author note for APA professional.
- `email`: must be a valid address, otherwise it is printed as plain text with a warning. Used for the correspondence line.
- `corresponding`: `true` or `false` (a non-boolean value is an error).
  - IEEE: each flagged author appears as `*Corresponding author: Name (email)`, several separated by `;`. If nobody is flagged, the emails are listed as `E-mail: ...`.
  - APA professional: the first flagged author gets the sentence "Correspondence concerning this article should be addressed to ...". More than one flagged author gives a warning and only the first is used.

### Paper citations

- `citations.style` defaults to `paper.format`. The pattern is the same as for other types (1 to 40 characters, `[a-z0-9-]`).
- If `paper.format` is `ieee` and the style is `apa`, or the reverse, the build prints a warning ("the citation style does not match the paper format"). The build still runs. Other styles (for example `authoryear` or `chicago-authordate`) never trigger it.

### Paper appendices

`appendices` (report, paper, book and manual) are converted after `sections`.

- IEEE and report: numbered with letters (A, B, ...) before the references.
- APA: after the references. Each appendix starts on a new page, and its label (`Appendix A`) is centered above the title.

### Paper title page

`subtitle`, `authors`, `abstract` and `keywords` are printed. `date`, `version` and `doc_status` are not printed on paper title pages; for APA student the date line comes from `paper.due_date`. Keywords are shown as "Index Terms" (IEEE) or "Keywords:" (APA).

### Paper example

```yaml
type: paper
title: "Low-Cost Soil Moisture Sensing for Urban Gardens"
authors:
  - name: "Ada Example"
    affiliation: ["Institute of Examples", "City Garden Lab"]
    email: "ada@example.org"
    orcid: "0000-0002-1825-0097"
    corresponding: true
  - name: "Grace Sample"
    affiliation: "City Garden Lab"
abstract: "One short paragraph that summarizes the paper."
keywords: [soil moisture, urban gardening]
paper:
  format: apa
  apa_variant: professional
  running_head: "Soil moisture sensing"
  author_note: "Example paper. The authors declare no conflicts of interest."
citations: {bib: references.bib}
appendices: [appendices/a-calibration.md]
```

`new.py paper <dir>` creates the IEEE template; `new.py paper <dir> --format apa` creates the APA one (sets `paper.format`, `citations.style` and `columns: 1`).

## Book keys (`type: book`)

Layout: `references/styling.md`. Heading mapping: `references/markdown-syntax.md`. Book front and back matter, in print order: title page, dedication, preface, contents, list of figures and tables (if on), chapters (with parts), appendices, bibliography. `toc` defaults to `true`; `lof` and `lot` default to `false`.

| Key | Type | Default | Notes |
|-----|------|---------|-------|
| `book.twoside` | bool | `false` | `true`: two-sided layout (the `twoside` class option). Must be `true` or `false`. |
| `book.dedication` | text, at most 500 characters | empty | Its own page after the title page, centered and italic. Inline Markdown; a blank line starts a new paragraph. |
| `book.preface` | path to a `.md` file | none | Project-relative file such as `preface.md`. Must not be listed in `sections` or `appendices` (error; it is added automatically). Its `#` heading becomes an unnumbered chapter that appears in the contents. A label on that heading is dropped with a warning. |
| `sections` | paths and `{part: "Title"}` entries | `content/*.md` sorted (the preface is excluded) | `- part: "Foundations"` starts a part before the next chapter file. A part entry has exactly one key, `part`; its title is 1 to 200 characters; at most 50 parts. Two `part` entries in a row is an error (the first would be empty). A `part` as the last entry is also an error, because it has no chapter after it. |
| `appendices` | paths | none | Printed after the last chapter and before the bibliography. |

Without `sections`, every file in `content/` is a chapter, sorted by name, and there are no parts. A `part` entry in any other type is an error.

```yaml
type: book
title: "Notes on Careful Measurement"
authors: [{name: "Ada Example"}]
book:
  twoside: false
  dedication: "For the people who check the second decimal place."
  preface: preface.md
citations: {style: ieee, bib: references.bib}
sections:
  - part: "Foundations"
  - content/01-what-is-a-measurement.md
  - content/02-choosing-an-instrument.md
  - part: "Practice"
  - content/03-recording-readings.md
```

## Manual keys (`type: manual`)

Layout: same as `report` (`references/styling.md`). Heading mapping: same as `report` (`references/markdown-syntax.md`). Valid keys are the common keys (`title`, `subtitle`, `authors`, `date`, `version`, `abstract`, `keywords`, `subject`, `palette`, `fonts`, `compliance`, `citations`, `toc`, `lof`, `lot`, `sections`, `appendices`) plus `revisions`. `doc_status`, `approvals`, `glossary`, `requirements` and `id_prefixes` are errors.

| Key | Type | Default | Notes |
|-----|------|---------|-------|
| `revisions` | list of `{version, date, author, changes}` | empty | Revision table printed after the title page and before the contents, in an unnumbered "Revision history" chapter that is also listed in the table of contents. `version` is required; `date`, `author` and `changes` are optional. `date` is shown exactly as written (not localized). `changes` takes inline Markdown. At most 200 entries. |
| `lof`, `lot` | bool | `false` | The template sets `lof: true` because it has a figure. A list shows only the figures or tables that have a caption. |
| `appendices` | paths | none | Lettered after the chapters. |

```yaml
type: manual
title: "Cuaderno Sereno 3: manual de usuario"
version: "3.2"
lang: es
revisions:
  - {version: "3.2", date: "2026-11-02", author: "G. Muestra", changes: "Procedimiento de copia de seguridad."}
  - {version: "1.0", date: "2026-02-10", author: "A. Ejemplo", changes: "Primera edición."}
sections: [content/01-primeros-pasos.md, content/02-archivos.md]
appendices: [appendices/a-atajos.md]
```

## CV keys (`type: cv`)

Layout: `article` class with a compact CV header (`references/styling.md`). Headings and entries: `references/markdown-syntax.md`, section "CV". The `cv:` block is required for `cv`, and it is an error for any other type.

| Key | Type | Default | Notes |
|-----|------|---------|-------|
| `cv.name` | text, at most 120 characters | required | Printed as the header. Also the PDF title and author, and the output file name. |
| `cv.headline` | text, at most 200 characters | empty | Printed under the name. |
| `cv.contact` | mapping | empty | Keys: `email`, `phone`, `website`, `location`, `linkedin`, `github`, `orcid`. Empty values are skipped. Any other key is an error. |
| `cv.publications` | bool | `false` | `true` prints every entry of `citations.bib`, newest first, under a "Publications" heading. Needs `citations.bib`; without it the list is skipped with a warning. |

Contact values:

| Key | Accepted | Printed as |
|-----|----------|------------|
| `email` | Valid e-mail address, at most 120 characters | Link (`mailto:`), label "Email" (Spanish: "Correo") |
| `phone` | 3 to 30 characters: digits, spaces and `+ ( ) . / -` | Text, label "Phone" ("Tel.") |
| `website` | `http://` or `https://` URL, at most 200 characters, with no spaces, quotes, braces or backslashes | Link; the scheme is not shown; label "Web" |
| `location` | Text, at most 100 characters | Text, first in the contact line |
| `linkedin` | User name: letters, digits and `-`, at most 100 characters. Not a URL | Link to `linkedin.com/in/<name>` |
| `github` | User name, same rule as `linkedin` | Link to `github.com/<name>` |
| `orcid` | `0000-0000-0000-000X` with a valid check digit | Link to `orcid.org` |

Other rules:

- `cv.photo` is an error ("photos are not supported").
- `authors` is ignored with a warning. The PDF author is `cv.name`.
- `title` is ignored with a warning when it differs from `cv.name`; the PDF title is `cv.name`. A `title` equal to `cv.name` gives no warning.
- `subtitle`, `abstract` and `version` are not printed and give a warning. `date` is not printed and gives no warning.
- Entries (`### Role | Organization | Dates | Location`): at most four fields; a `|` inside `code` or `$math$` does not split a field; an entry whose fields are all blank is an error; a label on an entry is dropped with a warning.
- `keywords` and `subject` are PDF metadata.
- `appendices`, `lof`, `lot`, `revisions`, `sections` with `part` entries, and the `book`, `paper`, `slides` and SRS keys are errors.

```yaml
type: cv
cv:
  name: "Alex Sample"
  headline: "Research software engineer"
  contact:
    email: "alex.sample@example.org"
    website: "https://alex.example.org"
    location: "Sampleville, Examplestan"
    github: "alexsample"
  publications: true
citations: {style: ieee, bib: references.bib}
```

## Slides keys (`type: slides`)

Looks: `references/styling.md`. Markdown rules for slides (`#`, `##`, `---`, pauses, columns, notes): `references/markdown-syntax.md`, section "Slides". Unknown keys under `slides:` are rejected.

| Key | Type | Default | Notes |
|-----|------|---------|-------|
| `slides.engine` | `ltx-talk` or `beamer` | `ltx-talk` | `ltx-talk`: tagged, accessible PDF (needs TeX Live 2026). `beamer`: no tagging, speaker notes supported. |
| `slides.aspect` | `"16:9"` or `"4:3"` | `"16:9"` | Quote it. YAML 1.1 reads an unquoted `16:9` as a base-60 number; the loader maps 969 and 243 back to the two ratios, so it is accepted, but any other number is an error that asks you to quote. |
| `slides.section_slides` | bool | `true` | Divider slide ("Section 1" / "Sección 1") for every `#` heading. `false`: no divider, the `#` heading is only a section entry. |
| `slides.progress` | bool | `true` | Footer progress bar and `n / N` counter. |
| `slides.handout` | bool | `false` | `true`: `<!-- pause -->` and incremental lists are collapsed (one slide per frame); the `handout` class option is set. |
| `slides.notes` | `none`, `show` or `only` | `none` | Speaker notes (`::: notes`), beamer only. `show`: notes are added to the PDF; `only`: the PDF contains only the notes. With `ltx-talk`, `show` or `only` prints a warning and the notes are dropped. |
| `slides.closing` | text, at most 120 characters | `Thank you` (`Gracias` for `lang: es`) | Closing slide after the content. `""` disables it. |

Other slide-related keys: `toc` (outline slide, default off), `sections` (default `content/*.md` sorted; each file is a block of slides), `citations` (adds a References slide after the closing slide when a citation is used), `palette`, `fonts`, `lang`, `subtitle`, `date`, `keywords` and `subject` (PDF metadata). `compliance` defaults per engine:

| `slides.engine` | Default `compliance` | Allowed | Result |
|-----------------|----------------------|---------|--------|
| `ltx-talk` | `accessible` | `accessible`, `archival`, `none` | Same as other types: `\DocumentMetadata` tagging (`accessible`) or PDF/A-2b (`archival`). |
| `beamer` | `archival` | `archival`, `none` | No `\DocumentMetadata`, so no tags and no PDF/A identifiers. `archival` is not a PDF/A claim (see accessibility.md). |

- `slides.engine: beamer` with `compliance: accessible` is a build error ("tagged PDF is not possible with slides.engine beamer"). Use `engine: ltx-talk`, or `compliance: archival` or `none` with beamer.
- With `ltx-talk` and `accessible`/`archival`, a TeX installation that cannot compile `\DocumentMetadata` stops the build with `FAILED` and exit 2. Other types fall back to untagged output with exit 3; slides do not.

Keys rejected for `type: slides`:

- Error: `paper`, `book`, `cv`, `requirements`, `doc_status`, `revisions`, `approvals`, `glossary`, `id_prefixes` (each only valid for its own type), and `appendices`, `lof`, `lot`.
- Warning, not printed: `abstract`. `slides.notes` other than `none` with `ltx-talk` also gives a warning.
- Accepted but not printed: `version`.

```yaml
type: slides
title: "Low-Cost Soil Moisture Sensing for Urban Gardens"
authors:
  - name: "Ada Example"
    affiliation: "Institute of Examples"
lang: en
palette: ocean
slides:
  engine: ltx-talk      # or beamer (untagged, speaker notes)
  aspect: "16:9"        # or "4:3"
  section_slides: true
  progress: true
  closing: "Questions?"
toc: true               # optional outline slide
citations: {style: ieee, bib: references.bib}
```

`new.py slides <dir>` creates the `ltx-talk` template; `new.py slides <dir> --engine beamer` creates the beamer one and sets `compliance: archival`.
