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

## Layout facts

A4, 2.8 cm side margins, 1.1 line spacing, no paragraph indent with 0.7 em paragraph spacing. Title page: full-width primary-color band with title and subtitle in white, accent bar, authors, abstract box, date and version. Chapter headings show a small uppercase label, large title and a thick accent rule; sections get a thin rule. Footer: short title left, page number right (accent); header: current chapter.

## Component names (for raw LaTeX blocks)

Environments `btxnote`, `btxtip`, `btxwarning`, `btximportant`; commands `\btxhead{...}` (table header cell), `\btxzebra` (row stripes). Prefer Markdown constructs over these.
