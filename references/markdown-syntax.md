# Supported Markdown subset

Converted by `scripts/btx/md2tex.py` (pure Python). Anything outside this list is passed through as text. For anything else use a raw LaTeX block.

## Headings

`#` to `####` map to chapter, section, subsection, subsubsection in `report`, `srs`, `book` and `manual`. In `paper` they map to section, subsection, subsubsection, paragraph (in APA, headings are unnumbered; see styling.md). In `slides` the levels mean something else (see Slides), and in `cv` they mean something else again (see CV). Optional label suffix:

```markdown
# Introduction {#sec:intro}
```

Book: each chapter file starts with `#`. Parts are not written in Markdown; they are `- part: "Title"` entries in `sections:` (see yaml-schema.md). A `#` heading in the `book.preface` file is an unnumbered chapter that is listed in the contents. Labels on that heading (`{#...}`) are not supported: the label is dropped with a warning, so references to it do not resolve.

## Inline

`**bold**`, `*italic*`, `` `code` ``, `[text](https://url)`, `<https://url>`. Straight double quotes become typographic quotes (`"like this"`). Escape specials with a backslash when needed (`\*`, `\$`). LaTeX special characters in normal text are escaped for you. Underscore emphasis (`_x_`) is not supported. Two trailing spaces force a line break.

## Lists

`-`, `*`, `+` for bullets; `1.` for numbered. Nest by indenting 2 or 4 spaces. Continuation lines indented under an item belong to it.

## Blockquotes and callouts

```markdown
> A plain quotation.

> [!NOTE]
> Callout text, **inline formatting** allowed.
```

Kinds: `NOTE`, `TIP`, `WARNING`, `IMPORTANT`, `CAUTION` (case-insensitive). Labels are translated for `lang: es`: Nota, Consejo, Advertencia, Importante, Precaución.

```markdown
> [!CAUTION]
> Exporting to an existing file name replaces that file without asking.
```

## Keys and menus

Write keyboard keys and menu paths with double brackets. This markup works only in `manual` documents. In every other type, including `slides`, the brackets are left as written text.

```markdown
Press [[Ctrl+S]] to save, or [[Ctrl+Shift+S]] to save under another name.
Choose [[File > Save As]], then [[File > Export > PDF]].
```

| Write | Result |
|-------|--------|
| `[[Ctrl+S]]` | key cap: Ctrl + S |
| `[[Ctrl+Shift+S]]` | three key caps joined by `+` |
| `[[Ctrl++]]` | key caps Ctrl and + (the plus key) |
| `[[File > Save As]]` | menu path: File, then Save As (with a separator between them) |
| `[[Edit > Preferences > Appearance]]` | menu path with three levels |

- A menu path needs ` > ` with a space on each side. `[[File>Save]]` is one key cap, not a menu.
- 1 to 8 parts, each at most 40 characters. Invalid markup stays as written text with a warning.
- A token that starts with `@`, or with `^` followed by more text (citation and footnote shapes such as `[[@key]]` or `[[^note]]`), is not key markup and stays as text without a warning. `[[^]]` and `[[Ctrl+@]]` are valid keys.
- A token that starts with `^` or `@` is not key markup (it is left as text, without a warning).
- At most 2000 key/menu conversions per document (chapter files are counted together; front-matter fields such as `abstract` have their own count). After that, the remaining tokens stay as text and one warning is printed.
- Use the markup for real key names and real menu items in the product; the converter does not check them.

## Code

````markdown
```python
print("hello")
```

```{=latex}
\clearpage   % raw LaTeX, passed through unchanged
```
````

Highlighted languages: python, bash/sh, c, cpp, java, sql, tex/latex, html, xml, r, matlab, ruby, perl, javascript. Other tags render without highlighting.

## Math

Inline `$e^{i\pi}+1=0$`; display with `$$` on its own lines. Add a label for a numbered equation:

```markdown
$$
\int_0^1 x^2\,dx = \tfrac{1}{3}
$$ {#eq:int}
```

Math is not escaped. A dollar amount like `$5` is safe as long as the closing `$` is not directly after a space.

## Tables

Pipe tables; alignment from the separator row. Caption line right after (or before) the table:

```markdown
| Name | Qty |
|:-----|----:|
| Pens |  12 |

Table: Stock levels. {#tbl:stock}
```

Wide tables switch to wrapped columns automatically. Header cells are colored; rows are striped. A table without `Table:` has no caption and `check.py` flags it.

## Figures

```markdown
![Caption text](figures/x.png "Alt text describing the image"){#fig:x width=0.8}
```

`width` is a fraction of the line width (`0.8`), a percentage (`80%`) or a length (`6cm`). The quoted title is the **alt text**; without it the build still works but `check.py` flags the image. Use PNG, JPG or PDF files relative to the project.

## Citations

| Write | Result |
|-------|--------|
| `[@knuth1984]` | parenthetical citation (`[1]` in ieee, `(Knuth, 1984)` in apa) |
| `[@a; @b]` | several keys in one bracket |
| `[see @knuth1984, p. 4]` | prefix text (`see`, `ver`, `véase`, ...) and a locator |
| `[see @knuth1984, pp. 3-5]` | page range; `-` becomes an en dash |
| `[@a; @b, p. 2]` | locator on one key of a group (only `@b` gets it) |
| `[-@knuth1984]` | suppress the author (year only in author-year styles). One key only; a group warns and ignores it |
| `@knuth1984` in running text | narrative citation (`Knuth [1]`, `Knuth (1984)`) |
| `@knuth1984 [p. 4]` | narrative citation with a locator |

A locator after a bare `@key` needs an explicit marker. These start a locator: `p.`, `pp.`, `ch.`, `chap.`, `sec.`, `fig.`, `tbl.`, `vol.`, `no.`, `para.`, `cap.`, `pág.`, `págs.` and `§`. Any other bracket (`@key [2]`) stays as text. Inside a citation bracket (`[@key, ...]`) any locator text works, for example `[@key, 4]`.

Keys come from the `.bib` file. Bare `@key` needs at least two characters (`[@a]` works for one character). Emails such as `a@b.org` and URLs are never citations.

A bracket that contains `@` but is not a valid citation (for example `[look @ here]`) stays as text with a warning. A bracket cannot mix citations and cross-references (`[@fig:x; @key]` is left as text with a warning).

## Footnotes

Put a `[^id]` where the note goes, and define it on its own line anywhere in the file:

```markdown
Commercial probes are accurate.[^cost]

[^cost]: Prices are retail prices and exclude shipping.
```

- `id`: 1 to 40 letters, digits, `_` or `-`. The definition line is removed from the body and its text is placed at the reference.
- Continuation lines are indented by 2 or more spaces. A new paragraph inside the note follows a blank line and is indented by 4 or more spaces. An unindented line after the definition is not part of it (warning).
- Inline Markdown in the note (bold, italics, code, math, links) works. Footnotes work in paragraphs, lists and plain blockquotes.
- **Not allowed** in headings, table cells, table captions, figure captions, callouts (`> [!NOTE]`) and citation brackets, and not inside another footnote. There the `[^id]` stays as text with a warning. Move the reference to a normal paragraph.
- A `[^id]` with no definition stays as text with a warning. A definition that is never referenced also gives a warning.
- Definitions inside code fences are ignored.
- Limits: 500 footnotes per document; a definition of at most 4000 characters; footnote text of at most 200 KB in total. A duplicate definition, a definition that is too long, or going over 500 footnotes is an error and the build fails.

## Cross-references

`@fig:id`, `@tbl:id`, `@sec:id`, `@eq:id` become "Fig. 2.1", "Table 1", "Section 3.2", "Eq. (1)" automatically (cleveref), including in Spanish. The id must be defined with `{#...}` somewhere. Inside brackets, `[see @fig:id]` gives "see Fig. 2.1". A capitalized prefix (`@Fig:id`) gives a capitalized name.

**Paper with APA:** body headings are unnumbered, so `@sec:id` to a body section prints `??`. Refer to body sections by name. `@sec:id` to an appendix works, because appendix headings are numbered (`Appendix A`).

## Todo notes

Todo notes need `todonotes` in `packages:` (see [yaml-schema.md](yaml-schema.md#extra-packages-and-todos)). Without it, the markup stays as written text and the build prints one warning.

```markdown
The sample size is 30 {>> justify this number <<}.
{>>! Add the citation before submission <<}
```

| Write | Result |
|-------|--------|
| `{>> text <<}` | margin note (`\todo{text}`) |
| `{>>! text <<}` | inline todo box (`\todo[inline]{text}`) |

- Keep the spaces after `{>>` or `{>>!` and before `<<}`. Each note is one line of 1 to 500 characters.
- The text is escaped, so Markdown and TeX inside it are not interpreted.
- Not converted inside code spans and math (left as written, no warning). Inside footnotes, link text, headings, captions, table cells, callouts, and in `slides` and `cv` documents, the note stays as text with a warning.
- At most 500 notes per document. The rest stay as text with a warning.
- The build and `check.py` report `N todo notes remain (draft)`. Notes are for drafts: remove them before the final build.

## Trust model

`{=latex}` fences and math (`$...$`, `$$...$$`, including math in the `abstract` of `document.yaml`) are passed to LaTeX unchanged, so they are **executable TeX**: they can read any file, and loops can hang the build. Ordinary Markdown text and code blocks are escaped; code blocks cannot escape into LaTeX (the listings `escapechar`/`escapeinside` settings are empty). **Only build trusted documents.** Untrusted input must be built in an OS sandbox or VM with only the project mounted and no network.

- **Math environments are allowlisted.** Inside math, `\begin{NAME}` is allowed only for `equation`, `equation*`, `align`, `align*`, `alignat`, `alignat*`, `flalign`, `flalign*`, `xalignat`, `aligned`, `alignedat`, `gather`, `gather*`, `gathered`, `lgathered`, `rgathered`, `multline`, `multline*`, `multlined`, `split`, `matrix`, `matrix*`, `pmatrix`, `pmatrix*`, `bmatrix`, `bmatrix*`, `Bmatrix`, `Bmatrix*`, `vmatrix`, `vmatrix*`, `Vmatrix`, `Vmatrix*`, `smallmatrix`, `cases`, `dcases`, `dcases*`, `rcases`, `rcases*`, `numcases`, `array`, `subarray` and `substack`. Any other environment fails the build.
- **`\begin` and `\end` must be followed by a literal `{name}`.** Forms such as `\begin\x` or `\begin{\a\b}` (run-time name assembly) fail the build, and so does `\let` aliasing of `\begin` or `\end`.
- **Denied TeX.** In math, `{=latex}` blocks and `document.yaml` math, and in the generated TeX, these fail the build:
  - file I/O and TeX input: `\input`, `\include`, `\openin`, `\openout`, `\write`, `\read`, `\immediate`, `\newwrite`, `\newread`, `\closein`, `\closeout`, `\verbatiminput`, `\lstinputlisting`, `\inputminted`, `\everyeof`, `\scantokens` and similar;
  - Lua and shell: `\directlua`, `\luaexec`, `\latelua`, `\luadirect`, `\pdfshellescape`, `\ShellEscape`, `\pdffiledump`, `\pdfmdfivesum`, `\readline`, and others listed in `safe.py`;
  - catcodes and primitives: `\catcode`, `\csname`, `\string`, `\lowercase`, `\uppercase`, `\detokenize`, `\makeatletter`, `\ExplSyntaxOn`, the `^^` notation;
  - package and class loading: `\usepackage`, `\RequirePackage` and its variants, `\LoadClass` and its variants, `\documentclass`, `\usetikzlibrary`, `\usepgflibrary`, `\usepgfmodule`, `\PassOptionsToPackage`, `\PassOptionsToClass`, `\filecontents`, `\includepdf`;
  - name-forming macros: `\csuse`, `\csdef`, `\cslet`, `\ifcsname`-style `\ifcs*` tests, `\@nameuse` and similar. `\csc`, `\csch` and `\csvreader` stay allowed;
  - stopgaps added after a compiled audit of bypasses: `\UseName`, `\ExpandArgs`, `\NewCommandCopy`, `\DeclareCommandCopy`, `\RenewCommandCopy`, `\IfFileExists`, `\lstset`, `\lstdefinestyle`, `\lstdefinelanguage`, `\lstnewenvironment`, `\pgfkeys`, `\tikzset`, `\pgfset`, `\AtBeginDocument`, `\AtEndDocument`, `\AddToHook`;
  - `\begin{NAME}` and `\end{NAME}` with a denied NAME, since they expand as `\csname NAME`.
  - Math only: `\href`, `\url`, `\hyperref`, `\hyperlink`, `\includegraphics`, `\addbibresource`, `\bibliography`, `\attachfile`, `\embedfile`.
  - The full lists are `DENY_RE`, `DENY2_RE`, `_ENV_RE`, `_MATH_ENVS` and `DENY_MATH_RE` in `scripts/btx/safe.py`.
  - The build stops with `FAILED: N unsafe TeX finding(s)` and exits with code 2. `check.py` reports the same findings as errors.
- `python scripts/build.py <dir> --allow-unsafe-tex` downgrades these findings to warnings. Use it only for input you trust.
- **The deny-list is a trip-wire, not a security barrier.** Bypasses have been found (for example through `\def` name assembly, `\let` aliases, `\UseName`/`\ExpandArgs`, or `\lstset` escapes). Some are now denied as stopgaps, but the class cannot be closed.
- **Engine settings.** The build runs `latexmk -lualatex -no-shell-escape` with `shell_escape=f`, `openout_any=p` and `openin_any` from `BTX_OPENIN` (default `p`). Shell commands and TeX or Lua writes outside the project are blocked. **Reads are not blocked:** `openin_any=p` does not stop `\input{../file}`, and Lua `io.open` reads any file. Lua can also write inside the project. `lualatex --safer` cannot be used because luaotfload refuses to run with it.
- The build also has path and link validation. None of this is a sandbox: build untrusted input in an OS sandbox or VM with only the project mounted and no network.

## Limits and validation

- **Paths** (figures, sections, bib) must be relative, use only `A-Za-z0-9._/-`, contain no `..`, resolve inside the project, and end in `.png/.jpg/.jpeg/.pdf` (figures), `.md` (sections) or `.bib`. A bad figure path fails the build.
- **Links**: only `http`, `https`, `mailto` and `#anchor` links are active. Any other scheme (`javascript:`, `file:`, ...) renders as plain text with a warning. Bare `https://...` URLs become links; `@` after `/`, `:` or a word character is never a citation.
- **Figure width**: invalid values (`width=abc`) fall back to `0.8` with a warning.
- **Tables**: rows with more cells than columns drop the extras (warning). More than 15 rows switch to a multi-page table (`longtable`/`xltabular`) with a repeated header (not used in slides). A `Table:` line is attached to the table directly after it, otherwise to the table directly before it, never to a table that has its own caption line.
- **Code fences**: the first word of the info string is the language (`python title=x` and `{.python}` work). An unclosed fence or `$$` produces a warning. A line containing `\end{lstlisting}` inside a code block is neutralized. Fences nested in list items are not supported (put the code block after the list).
- **Comments** `<!-- -->` are removed everywhere except inside code fences.
- **Ordered lists** keep their starting number. `---`, `***`, `___` and `- - -` make a horizontal rule. `@Fig:id` (capitalized prefix) gives a capitalized reference (`\Cref`).
- Closing hashes in headings (`## Title ##`) are stripped. Files may start with a UTF-8 BOM; other encodings are rejected with a clear error.
- Converter warnings are printed by `build.py` (first eight) and by `check.py` (all, with file:line).

## CV (document type `cv`)

The name, headline and contact line come from the `cv:` block in `document.yaml`, not from Markdown. The Markdown files hold the sections and entries:

| Markdown | Result |
|----------|--------|
| `## Experience` | Section heading (bold, with a rule). Sections are not numbered. |
| `### Role \| Organization \| Dates \| Location` | Entry: role in bold, organization after it, dates on the right, location below in small grey text |
| `### Programming` | Plain subheading (no pipes), not an entry |
| `#### Detail` | Smaller subheading |
| `# Title` | Treated as `##`, with a warning |

```markdown
## Experience

### Senior engineer | Example Labs | 2021 – present | Sampleville

- Lead a team of four that maintains the data platform.
```

- An entry has at most four fields in this order: role, organization, dates, location. Fewer is fine (the missing ones stay empty). More than four is an error.
- Separate fields with `|`. Write a literal pipe inside a field as `\|`. A `|` inside `` `code` `` or `$math$` does not split a field.
- An entry whose fields are all blank is an error.
- A label (`{#...}`) on an entry is not supported: it is dropped with a warning.
- The bullet list after an entry holds its details.
- Publications: set `cv.publications: true` and give `citations.bib`; the list is generated from the `.bib` file, so do not write it by hand.

## Slides (document type `slides`)

For `type: slides` each `content/*.md` file is a block of slides. Most constructs above still apply (inline formatting, lists, tables, figures, citations, footnotes, math, callouts); the differences are below. Deck settings: `references/yaml-schema.md` (slides keys).

### Slide structure

| Markdown | Result |
|----------|--------|
| `# Title` | A section. With `section_slides: true` (default) it gets a divider slide. Also an outline entry. |
| `## Title` | A slide with that frame title. |
| `---` alone on a line | Starts an untitled slide. It is not a horizontal rule in slides. |
| Text before the first `#`/`##`, or straight after a `#` | Goes on an untitled slide, with a warning. Add a `## Title` line. |
| `### Sub` or `#### Sub` inside a slide | Bold sub-heading. |

```markdown
# Motivation

## Why measure soil moisture?

Most community gardeners water on a fixed schedule [@topp1980].

---

Untitled slide: no frame title.
```

- `#`, `##` or `---` inside a `:::` block is not a slide break. It is reported with a warning and kept: a heading becomes a bold sub-heading, a `---` becomes a rule.
- At most 400 slides per content file (more is a build error).

### Pauses and incremental lists

| Write | Result |
|-------|--------|
| `<!-- pause -->` on its own line | One overlay step (`\pause`). Ignored in `handout` mode. |
| `<!-- incremental -->` followed by a list | Each list item appears on its own step. Blank lines in between are allowed. |

```markdown
Most gardeners water on a fixed schedule:

<!-- incremental -->
- water is wasted after rain
- plants are stressed during dry spells
```

- `<!-- incremental -->` not followed by a list is ignored with a warning.
- A `<!-- pause -->` right after an incremental list is skipped with a warning (the list already reveals step by step).

### Columns

```markdown
::: columns
::: column {width=40%}
- Two copper traces on a coated board
- Firmware converts counts to a reading
:::
::: column {width=56%}
![Processing stages](figures/pipeline.png "Three boxes joined by arrows, the sensor firmware stages.")
:::
:::
```

- `::: column` is only valid inside `::: columns`. A `::: columns` block holds at most 4 columns.
- `width=` takes 5% to 150% (or `0.05` to `1.5`). Below 5% is an error. An invalid value or one above 150% gives a warning and an equal share. Columns without a width share the remaining space equally. Widths that add up to more than 100% give a warning.
- Attributes on `::: columns` are ignored (warning). Text placed directly in `::: columns` is ignored (warning): put it in a column.
- `:::` blocks nest at most 3 levels deep. `::: columns` cannot be nested inside another block.
- An unknown block name (for example `::: box`) gives a warning and its content is kept.

### Speaker notes

```markdown
::: notes
Open with the watering-schedule story. The table is the contract for the rest of the talk.
:::
```

- Only valid inside a slide (outside a slide: dropped with a warning).
- Beamer (`slides.engine: beamer`): the block becomes the slide's speaker note; the output depends on `slides.notes`.
- `ltx-talk`: the block is dropped. With `slides.notes` other than `none` there is also a warning.
- Code blocks inside notes are dropped with a warning.

### Code

Fenced code becomes a listing on a slide. A slide with code is built as `fragile` (beamer) or `frame*` (ltx-talk) automatically. Keep snippets short; if a slide is too tall, `check.py` reports an overfull frame (split the slide). A line containing `\end{frame}` inside code is changed with a warning.

### Images

- Images always fit the slide: height is capped at 70% of the text height and the aspect ratio is kept. `width` works as above (default `0.8`).
- The caption is a small line under the image. There is no "Figure N" numbering, so a `#fig:` label is ignored with a warning and `@fig:` references are undefined. Alt text is still required.

### Tables

- Tables are never split over pages: no `longtable`. Wide tables switch to wrapped columns, as in other types.
- More than 10 body rows gives a warning ("may not fit on one slide"). Split the table.
- A `Table:` line becomes a small caption under the table. A `{#tbl:...}` label is ignored with a warning (no numbered tables on slides).

### Citations, footnotes and the References slide

- `[@key]` and `@key` work as in other types.
- When the bibliography is set and at least one citation is used, a References slide is added after the closing slide (and before `\end{document}`). Beamer breaks it over several frames if needed; `ltx-talk` breaks automatically.
- Footnotes work in paragraphs and lists. As elsewhere they are not allowed in headings (`##` titles), table cells, captions and callouts; there they stay as text with a warning.

### Other slide rules

- In slides, raw `{=latex}` blocks and math that contain `\end{frame}` or `\end{document}` are reported as unsafe TeX (the build fails with exit 2 unless `--allow-unsafe-tex`; an error in `check.py`). See [Trust model](#trust-model).
- The closing slide is set by `slides.closing`; the Contents slide by `toc: true`.

## SRS directives and references (document type `srs`)

Fenced blocks whose info string is `{=name}` render data from `requirements.yaml`; the body is optional YAML options.

````markdown
```{=requirements}
filter: {type: functional, priority: [must, should]}
```

```{=traceability}
columns: [needs, tests]
```
````

Directives: `requirements`, `traceability`, `reqsummary`, `needs`, `tests`, `glossary`, `revisions`, `approvals`. In other document types, and for unknown `{=name}` fences, the block is shown as a code listing with a warning.

An `@` token matching `[A-Z]{2,5}-\d{3,4}` (for example `@FR-001`) is a hyperlink to that requirement, need or test; an unknown id is plain text plus a warning (and a failure in `check.py`). Other `@` forms (`@fig:x`, `@key`, emails, URLs) keep their meaning. See `references/srs.md`.

Deny-list: math, `{=latex}` blocks and `document.yaml` text that contain file or Lua I/O (`\input`, `\openin`, `\write`, `\directlua`, ...), catcode changes (`\catcode`), package loading (`\usepackage`, `\RequirePackage`), `\csname`, `\makeatletter`, `\scantokens` or `^^` notation are unsafe TeX: the build fails (exit 2) unless `--allow-unsafe-tex` is given, and `check.py` reports an error. The full list is in `scripts/btx/safe.py`. The deny-list is a **trip-wire, not a security barrier** (bypasses exist, see the Trust model above). Writes outside the project are blocked by `-no-shell-escape` plus `openout_any=p`; reads are not, so **only build trusted documents**.
