# Software Requirements Specification (type `srs`)

`python scripts/new.py srs <dir>` creates a sample SRS ("Clinic Appointment Booking") structured after ISO/IEC/IEEE 29148: `document.yaml`, `requirements.yaml`, `content/01..06-*.md`, `references.bib`. Requirements live in YAML (one source of truth); the Markdown chapters pull them in with directives, so numbering, links, summary tables and the traceability matrix never drift.

## requirements.yaml

```yaml
needs:                       # optional stakeholder / business needs
  - {id: BR-001, title: "Self-service booking", description: "..."}
tests:                       # optional verification items
  - {id: TC-001, title: "Booking journey", verifies: [FR-001]}
requirements:
  - id: FR-001               # ^[A-Z]{2,5}-\d{3,4}$, unique across needs, tests and requirements
    title: "User login"
    type: functional         # functional|performance|security|usability|reliability|interface|data|constraint|compliance
    priority: must           # must|should|could|wont  (MoSCoW)
    status: approved         # proposed|approved|implemented|verified|deferred   (default proposed)
    description: "The system shall ..."      # inline Markdown allowed
    rationale: "..."                         # optional
    acceptance: ["Given ... when ... then ...", "..."]
    verification: test       # test|inspection|analysis|demonstration (default test)
    source: BR-001           # optional: need id or list
    depends_on: [FR-000]     # optional
    stakeholder: "..."       # optional
```

Rules checked when the file is loaded (a violation stops the build with the file, id and reason):

- `id` matches `[A-Z]{2,5}-\d{3,4}` and is unique across all three lists and all files.
- The id prefix matches the type: `FR` functional; `NFR` performance, security, usability, reliability, compliance; `IR` interface; `DR` data; `CR` constraint. Override with `id_prefixes` in `document.yaml`.
- `type`, `priority`, `status`, `verification` are valid values; `title` and `description` exist; texts are at most 5000 characters.
- Unknown keys produce a warning. An invalid item is **dropped** (reported, not rendered, not analyzed) so the rest still loads; any such error stops the build.
- Values must be scalars (text or numbers); lists, mappings and booleans where text is expected are errors. Empty acceptance items are dropped and duplicate ids in a list are removed.
- Limits: files up to 1 MB, 2000 items per list, 500 glossary terms, 200 revisions or approvals, 200 matrix columns. YAML anchors, aliases and merge keys (`&x`, `*x`, `<<`) are rejected in `document.yaml`, `requirements.yaml` and directive bodies (including an inline `<<: {...}`).

`document.yaml` points to the file with `requirements: requirements.yaml` (default), or to several files: `requirements: [req/core.yaml, req/extra.yaml]`. Paths follow the usual rules (relative, `A-Za-z0-9._/-`, inside the project, `.yaml` or `.yml`).

## document.yaml additions

| Key | Meaning |
|-----|---------|
| `doc_status` | Text (max 24 chars) shown as a chip on the title page, e.g. `Draft`, `Approved`. |
| `revisions` | List of `{version, date, author, changes}`: revision history on the **Document control** page after the title page. `changes` allows inline Markdown; `date` may be a YAML date (`2026-01-31`) or text. |
| `approvals` | List of `{name, role, date}` (`date` optional, filled into the Date column): sign-off table with an empty signature column. |
| `glossary` | Mapping `term: definition`; shown as a sorted table (auto-appended as an unnumbered chapter before the bibliography unless you place `{=glossary}` yourself). |
| `id_prefixes` | Optional map `type: PREFIX` overriding the defaults, e.g. `{functional: REQ}`. |

These keys are only valid for `type: srs`.

## Directives in Markdown

A fenced block whose info string is `{=name}`; the body is optional YAML options (`yaml.safe_load`, max 4000 characters). Unknown options and invalid filter values give converter warnings.

| Directive | Output | Options |
|-----------|--------|---------|
| `{=requirements}` | A card per requirement, in the order declared in `requirements.yaml` (not the order of `ids`) | `filter: {type, priority, status, verification, ids}` (each a value or a list; `ids` must be requirement ids) |
| `{=traceability}` | Matrix: requirements by needs and/or tests | `columns: [needs, tests]`, `filter` |
| `{=reqsummary}` | Counts by type and priority with totals, and counts by status | none |
| `{=needs}`, `{=tests}` | Tables of needs / tests (also the link targets of `@BR-001`, `@TC-001`) | none |
| `{=glossary}`, `{=revisions}`, `{=approvals}` | The corresponding table | none |

````markdown
```{=requirements}
filter: {type: [performance, reliability], priority: must}
```
````

**Cards** are tagged as ordinary paragraphs and lists (no tables): an ID chip colored by priority (must = primary, should = secondary, could = accent, wont = muted; all pass AA with white text), the title, the description, one attribute row (type, priority, status, verification, source, stakeholder), acceptance criteria as a numbered list, rationale in muted text and `Depends on` links. Each card has `\label{req:FR-001}` and a PDF destination. Long cards break across pages; a new card never starts in the last few lines of a page.

**Traceability** is a repeating-header `xltabular` (header cells are tagged as TH). Up to 8 columns stay in portrait; more switch to a landscape page (`pdflscape`, verified with tagging) and are split into balanced tables of at most 14 columns. A check mark means: the requirement lists the need in `source`, or the test lists the requirement in `verifies`.

**Link targets:** only a requirement card, a `{=needs}` row or a `{=tests}` row creates a link target. `@ID` (also in the abstract) and the `source`/`depends_on`/`verifies`/matrix links point only to ids that are actually rendered; any other id is shown as plain bold text with a warning. A requirement rendered twice gets the target on its first card only (warning on the repeat). A requirement that no `{=requirements}` directive renders is flagged by `check.py` (warning). Placing `{=revisions}`, `{=approvals}` or `{=glossary}` yourself suppresses the automatic copy.

## References: `@FR-001`

Any token `@` followed by `[A-Z]{2,5}-\d{3,4}` (`@FR-001`, `@BR-002`, `@TC-003`) is a **requirement reference** in `srs` documents: a hyperlink showing the id, to the card or table row. `[@FR-001; @knuth1984]` mixes references and citations. An unknown id renders as plain text, gives a converter warning and a failure in `check.py`. Citation keys should be lowercase (`knuth1984`). An id that is not in the model but is a key in the `.bib` file is treated as a citation; an id that is both a requirement and a bib key is treated as the requirement, with a collision warning. In other document types the rule does not apply. Existing forms (`@fig:x`, `@tbl:x`, `@sec:x`, `@eq:x`, `@key`) are unchanged; emails and URLs containing `@` are never references.

## What check.py reports for srs

Errors (cross): invalid or duplicate ids, wrong prefix for the type, invalid enum values, dangling `source`/`depends_on`/`verifies`, circular `depends_on`, unknown `@ID` references in the text, and unsafe TeX (see the Trust model in [markdown-syntax.md](markdown-syntax.md#trust-model)). With errors in `requirements.yaml`, `check.py` reports them and skips converting the sections and the analysis ("skipped due to errors").

`build.py` stops with exit 1 and lists up to 10 errors for dangling links and cycles; structural errors in the file stop it with exit 2.

Warnings: requirement without acceptance criteria; `must` requirement with no verifying test while tests exist; status `verified` without a test; need not covered by any requirement; requirement not rendered by a directive; need or test linked but not rendered; ambiguous wording in a `must` requirement. English: `should`, `may`, `might`, `could`, `etc.`, `and/or`, `TBD`, `TBC`, `as appropriate`, `if possible`, `where possible`, `as needed`, `user-friendly`, `easy`, `fast`, `adequate`, `sufficient`, `approximately`, `and so on`. With `lang: es` the Spanish list is used (`debería`, `podría`, `puede`/`pueden`/`pueda`/`puedan`, `podrá`/`podrán`, `etc.`, `y/o`, `según corresponda`, `por determinar`, `aproximadamente`, ...); a negation such as "no puede" is not flagged.

## Writing guidance

- **Use "shall"** for binding statements; keep "should" and "may" for non-binding text, never in a `must` requirement.
- **One requirement per statement.** If the text contains "and" joining two behaviors, split it into two ids.
- **Make quality attributes measurable** with a number and a unit: "95 % of requests in 2 s or less with 500 concurrent users", not "fast". Say how it is measured in the acceptance criteria.
- **Acceptance criteria as Given / When / Then**, each independently checkable.
- **Trace everything:** every requirement has a `source` (need) and, for `must` items, a test that verifies it.
- Keep identifiers stable; deprecate with `status: deferred` instead of reusing an id.
- Put rationale only where it saves a later argument.

## Security notes

All values from `requirements.yaml` and `document.yaml` (titles, descriptions, glossary, revisions, approvals) are escaped or passed through the inline Markdown converter; ids are validated by pattern; enum values map to fixed labels. As elsewhere, math in descriptions and `{=latex}` blocks are executable TeX: build only trusted projects. A deny-list flags dangerous control sequences (`\directlua`, `\luaexec`, `\input`, `\include`, `\openin`, `\openout`, `\write`, `\read`, `\immediate`, `\catcode`, `\csname`, `\usepackage`, `\scantokens`, `\lstinputlisting`, `\verbatiminput`, `\makeatletter`, `\ExplSyntaxOn`, `\@input`, ..., and any `^^` sequence) but only where text reaches TeX unescaped: math (`$...$`, `$$...$$`) inside any field that supports inline Markdown (abstract, descriptions, rationale, acceptance criteria, glossary definitions, revision changes) and `{=latex}` blocks. Escaped prose (titles, names, terms) is never flagged because it cannot execute. Findings are de-duplicated; they fail the build (exit 2) unless `--allow-unsafe-tex` is given, and are errors in `check.py`. The deny-list is a **trip-wire, not a security barrier**: bypasses have been found (for example through `\def` name assembly, `\let` aliases, `\UseName`/`\ExpandArgs` or `\lstset` escapes), some are now denied as stopgaps, and the class cannot be closed. Lua can read any file and write inside the project. **Only build trusted documents**; untrusted input (math, `{=latex}`, YAML math) must be built in an OS sandbox or VM with only the project mounted and no network. Diagnostics never echo raw control characters and truncate untrusted text.
