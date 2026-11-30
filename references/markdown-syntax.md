# Supported Markdown subset

Converted by `scripts/btx/md2tex.py` (pure Python). Anything outside this list is passed through as text. For anything else use a raw LaTeX block.

## Headings

`#` to `####` map to chapter, section, subsection, subsubsection (report class). Optional label suffix:

```markdown
# Introduction {#sec:intro}
```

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

Kinds: `NOTE`, `TIP`, `WARNING`, `IMPORTANT` (labels are translated for `lang: es`).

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
| `[@knuth1984]` | parenthetical citation (numeric `[1]` in ieee) |
| `[@a; @b]` | multiple |
| `@knuth1984` in running text | narrative citation (`Knuth [1]`) |

Keys come from the `.bib` file. Emails such as `a@b.org` are not treated as citations.

## Cross-references

`@fig:id`, `@tbl:id`, `@sec:id`, `@eq:id` become "Fig. 2.1", "Table 1", "Section 3.2", "Eq. (1)" automatically (cleveref), including in Spanish. The id must be defined with `{#...}` somewhere.

## Trust model

`{=latex}` fences, math (`$...$`, `$$...$$`) and `abstract` text in `document.yaml` are passed to LaTeX unchanged, so they are **executable TeX** (they can read files, and loops can hang the build). Never build projects from untrusted sources. The build adds defense in depth (no shell escape, `openin_any/openout_any=p`, path and link validation, neutralized `\end{lstlisting}`), but these mitigations are not a sandbox; run untrusted input in a container or VM.

## Limits and validation

- **Paths** (figures, sections, bib) must be relative, use only `A-Za-z0-9._/-`, contain no `..`, resolve inside the project, and end in `.png/.jpg/.jpeg/.pdf` (figures), `.md` (sections) or `.bib`. A bad figure path fails the build.
- **Links**: only `http`, `https`, `mailto` and `#anchor` links are active. Any other scheme (`javascript:`, `file:`, ...) renders as plain text with a warning. Bare `https://...` URLs become links; `@` after `/`, `:` or a word character is never a citation.
- **Figure width**: invalid values (`width=abc`) fall back to `0.8` with a warning.
- **Tables**: rows with more cells than columns drop the extras (warning). More than 15 rows switch to a multi-page table (`longtable`/`xltabular`) with a repeated header. A `Table:` line is attached to the table directly after it, otherwise to the table directly before it, never to a table that has its own caption line.
- **Code fences**: the first word of the info string is the language (`python title=x` and `{.python}` work). An unclosed fence or `$$` produces a warning. A line containing `\end{lstlisting}` inside a code block is neutralized. Fences nested in list items are not supported (put the code block after the list).
- **Comments** `<!-- -->` are removed everywhere except inside code fences.
- **Ordered lists** keep their starting number. `---`, `***`, `___` and `- - -` make a horizontal rule. `@Fig:id` (capitalized prefix) gives a capitalized reference (`\Cref`).
- Closing hashes in headings (`## Title ##`) are stripped. Files may start with a UTF-8 BOM; other encodings are rejected with a clear error.
- Converter warnings are printed by `build.py` (first five) and by `check.py` (all, with file:line).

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

Deny-list: math and `{=latex}` blocks that contain file or Lua I/O, catcode changes, package loading or `^^` notation produce a warning in `build.py` and an error in `check.py`. The deny-list is a **tripwire that is easy to bypass** (for example with `\csname`, `\expandafter`, other catcodes or `^^` notation), not a security control. The real protection is `-no-shell-escape` plus `openin_any=p`/`openout_any=p`, and **never building untrusted sources**.
