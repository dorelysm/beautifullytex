# document.yaml schema (phases 1 to 3)

File lives at the project root. Loaded with a restricted YAML loader (no aliases). Unknown keys are rejected. Errors name the file and key. All text values are escaped for LaTeX automatically (write plain text; `&`, `%`, `_` are fine). Only `abstract` and `paper.author_note` accept inline Markdown.

| Key | Type | Default | Notes |
|-----|------|---------|-------|
| `type` | string | `report` | `report`, `srs` or `paper`. The SRS keys below are only valid for `srs`; the `paper:` block is only valid for `paper`. |
| `title` | string | required | Used on the title page, PDF metadata and the output file name. |
| `subtitle` | string | empty | Optional. |
| `authors` | list | empty | Items: `{name, affiliation, email, orcid, corresponding}`; a plain string means name only. `name` required. Max 50. Paper rules below. |
| `date` | `today` or `YYYY-MM-DD` or text | `today` (also when empty/null) | ISO dates are shown localized (`29 November 2026`, `29 de noviembre de 2026`); other text is shown as written. |
| `version` | string | empty | Shown as `v1.0`. **Quote it** (`"1.10"`): unquoted `1.10` is a YAML number and becomes `1.1`. |
| `lang` | `en` or `es` | `en` | Selects babel language, PDF language (`en-US`, `es-ES`), and callout labels. |
| `abstract` | string | empty | Shown in a box on the title page. Inline Markdown allowed; blank lines make paragraphs. |
| `keywords` | list or comma string | empty | PDF metadata. |
| `subject` | string | empty | PDF metadata subject. |
| `palette` | string | `ocean` | `ocean`, `ember`, `forest`, `violet`, `mono`. |
| `fonts` | string | `plex` | `plex` (IBM Plex Sans/Mono, Fira Math), `source` (Source Sans 3), `libertinus` (serif). Unknown value gives an error listing the options. |
| `compliance` | string | `accessible` | `accessible`, `archival`, `none` (see accessibility.md). |
| `citations.style` | string | `ieee` (paper: follows `paper.format`) | Any biblatex style name, 1 to 40 characters of lowercase letters, digits and `-` (`ieee`, `apa`, `authoryear`, ...); must be installed. Sorting is `none` for `ieee`/`numeric*`, otherwise `nyt`. See Paper citations below. |
| `citations.bib` | path | none | Relative project path ending in `.bib` (no `..`, only `A-Za-z0-9._/-`); must exist. Omit the whole `citations` key for no bibliography. |
| `toc` | bool | `true` (`false` for `paper`) | Table of contents. |
| `sections` | list of paths | `content/*.md` sorted | Relative `.md` paths with the same path rules. Explicit order, e.g. `[content/01-intro.md, content/02-method.md]`. |
| `appendices` | list of paths | none | Relative `.md` paths, same rules as `sections`. Only for `report` and `paper`. Placement: see Paper appendices below. |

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

## SRS keys (`type: srs`)

Details, data model and examples: `references/srs.md`.

| Key | Type | Default | Notes |
|-----|------|---------|-------|
| `requirements` | path or list of paths | `requirements.yaml` | Relative `.yaml`/`.yml` file(s) with `needs`, `tests`, `requirements`; same path rules as `sections`. |
| `doc_status` | string (max 24) | empty | Chip on the title page (`Draft`, `Approved`, ...). |
| `revisions` | list of `{version, date, author, changes}` | empty | Revision history on the document-control page. `version` required; `changes` allows inline Markdown. |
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

`appendices` (report and paper) are converted after `sections`.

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
