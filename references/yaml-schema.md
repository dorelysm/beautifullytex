# document.yaml schema (phase 1)

File lives at the project root. Loaded with `yaml.safe_load`. Unknown keys are rejected. Errors name the file and key. All text values are escaped for LaTeX automatically (write plain text; `&`, `%`, `_` are fine). Only `abstract` accepts inline Markdown.

| Key | Type | Default | Notes |
|-----|------|---------|-------|
| `type` | string | `report` | `report` or `srs`. The keys in the SRS table below are only valid for `srs`. |
| `title` | string | required | Used on the title page, PDF metadata and the output file name. |
| `subtitle` | string | empty | Optional. |
| `authors` | list | empty | Items: `{name, affiliation, email}`; a plain string means name only. `name` required. |
| `date` | `today` or `YYYY-MM-DD` or text | `today` (also when empty/null) | ISO dates are shown localized (`29 November 2026`, `29 de noviembre de 2026`); other text is shown as written. |
| `version` | string | empty | Shown as `v1.0`. **Quote it** (`"1.10"`): unquoted `1.10` is a YAML number and becomes `1.1`. |
| `lang` | `en` or `es` | `en` | Selects babel language, PDF language (`en-US`, `es-ES`), and callout labels. |
| `abstract` | string | empty | Shown in a box on the title page. Inline Markdown allowed; blank lines make paragraphs. |
| `keywords` | list or comma string | empty | PDF metadata. |
| `subject` | string | empty | PDF metadata subject. |
| `palette` | string | `ocean` | `ocean`, `ember`, `forest`, `violet`, `mono`. |
| `fonts` | string | `plex` | `plex` (IBM Plex Sans/Mono, Fira Math), `source` (Source Sans 3), `libertinus` (serif). Unknown value gives an error listing the options. |
| `compliance` | string | `accessible` | `accessible`, `archival`, `none` (see accessibility.md). |
| `citations.style` | string | `ieee` | Any biblatex style, lowercase letters, digits and `-` only (`ieee`, `apa`, `authoryear`, ...); must be installed. Sorting is `none` for `ieee`/`numeric*`, otherwise `nyt`. |
| `citations.bib` | path | none | Relative project path ending in `.bib` (no `..`, only `A-Za-z0-9._/-`); must exist. Omit the whole `citations` key for no bibliography. |
| `toc` | bool | `true` | Table of contents. |
| `sections` | list of paths | `content/*.md` sorted | Relative `.md` paths with the same path rules. Explicit order, e.g. `[content/01-intro.md, content/02-method.md]`. |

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
