"""Small Markdown -> LaTeX converter (pure Python, no pandoc).

Line-based block parser plus an inline pass that protects code/math/links with
placeholders. Supported subset and limits are documented in
references/markdown-syntax.md.

Trust model: ```{=latex} fences and math are passed to TeX unchanged, i.e. they
are executable TeX. Only build projects you trust.
"""
from __future__ import annotations

import re
from pathlib import Path

from .latexesc import escape, escape_url
from .paths import path_problem
from . import safe
from .safe import SafeYamlError, safe_repr
from .srs import DIRECTIVES, ID_RE, ROW_END, _item

HEADING_RE = re.compile(r"^(#{1,4})\s+(.*)$")
LABEL_SUFFIX_RE = re.compile(r"\s*\{#([\w:.-]+)\}\s*$")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
HRULE_RE = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
IMAGE_RE = re.compile(r'^!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)\s*(?:\{([^}]*)\})?\s*$')
CAPTION_RE = re.compile(r"^Table:\s*(.*?)\s*(?:\{#([\w:.-]+)\})?\s*$")
CALLOUT_RE = re.compile(r"^\[!(NOTE|TIP|WARNING|IMPORTANT)\]\s*$", re.I)
XREF_PREFIXES = ("fig", "tbl", "sec", "eq")
CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
HARD_BREAK = "\ue000"
LONG_TABLE_ROWS = 15
IMAGE_EXTS = {"png", "jpg", "jpeg", "pdf"}
LINK_OK_RE = re.compile(r"^[^\s{}\\^|\"<>`]+$")

LISTINGS_LANG = {
    "python": "Python", "py": "Python", "bash": "bash", "sh": "bash", "shell": "bash",
    "c": "C", "cpp": "C++", "c++": "C++", "java": "Java", "sql": "SQL",
    "tex": "TeX", "latex": "TeX", "html": "HTML", "xml": "XML", "r": "R",
    "matlab": "Matlab", "ruby": "Ruby", "perl": "Perl", "javascript": "JavaScript",
    "js": "JavaScript",
}
CALLOUT_ENV = {"NOTE": "btxnote", "TIP": "btxtip", "WARNING": "btxwarning",
               "IMPORTANT": "btximportant"}
SECTION_CMDS = {"report": ["chapter", "section", "subsection", "subsubsection"],
                "article": ["section", "subsection", "subsubsection", "paragraph"]}


def _indent(line: str) -> int:
    e = line.expandtabs(4)
    return len(e) - len(e.lstrip())


def _width(w: str):
    """Return a LaTeX width or None when invalid."""
    w = w.strip()
    try:
        if w.endswith("%"):
            v = float(w[:-1]) / 100
            return f"{v:g}\\linewidth" if 0 < v <= 1.5 else None
        if re.fullmatch(r"\d*\.?\d+", w):
            v = float(w)
            return f"{v:g}\\linewidth" if 0 < v <= 1.5 else None
    except ValueError:
        return None
    return w if re.fullmatch(r"\d*\.?\d+(cm|mm|in|pt|em)", w) else None


def fence_open(line: str):
    return (re.match(r"^(\s*)(`{3,})([^`]*)$", line)
            or re.match(r"^(\s*)(~{3,})(.*)$", line))


def fence_closes(line: str, ch: str, n: int) -> bool:
    return bool(re.match(r"^\s*" + re.escape(ch) + "{" + str(n) + r",}\s*$", line))


def strip_comments(lines):
    """Remove HTML comments outside fenced code, keeping the line count."""
    out, fence, in_comment = [], None, False
    for l in lines:
        if in_comment:
            if "-->" in l:
                l = l.split("-->", 1)[1]
                in_comment = False
            else:
                out.append("")
                continue
        if fence:
            out.append(l)
            if fence_closes(l, *fence):
                fence = None
            continue
        fm = fence_open(l)
        if fm:
            fence = (fm.group(2)[0], len(fm.group(2)))
            out.append(l)
            continue
        l = re.sub(r"<!--.*?-->", "", l)
        if "<!--" in l:
            l = l.split("<!--", 1)[0]
            in_comment = True
        out.append(l)
    return out


class Converter:
    def __init__(self, doc_class: str = "report", project: Path | None = None, srs=None, bibkeys=None):
        self.cmds = SECTION_CMDS.get(doc_class, SECTION_CMDS["report"])
        self.project = Path(project) if project else None
        self.images, self.tables, self.headings = [], [], []
        self.cites, self.refs, self.labels = [], [], set()
        self.warnings: list[tuple[int, str]] = []
        self.errors: list[tuple[int, str]] = []
        # SRS support (srs is a btx.srs.SrsContext or None)
        self.srs = srs
        self.bibkeys = set(bibkeys or ())
        self.denied: list[tuple[int, str, str]] = []   # (line, where, TeX token)
        self.used_directives: set = set()
        self.rendered_reqs: set = set()
        self.rendered_other: set = set()
        self.reqrefs: list[tuple[int, str]] = []
        self.unknown_refs: list[tuple[int, str]] = []

    def scan(self, ln, where, text):
        """Record dangerous TeX control sequences (file/Lua I/O, catcodes, package loading)."""
        for tok in safe.deny_tokens(text):
            self.denied.append((ln, where, tok))

    def warn(self, ln, msg):
        self.warnings.append((ln, msg))

    # ------------------------------------------------------------ public
    def convert(self, text: str) -> str:
        text = CTRL_RE.sub("", text.replace("\ufeff", ""))
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        lines = strip_comments(lines)
        return "\n\n".join(self.blocks(lines, 1)) + "\n"

    # ------------------------------------------------------------ blocks
    def blocks(self, lines, ln0):
        out, i, n = [], 0, len(lines)
        pending_caption = None
        while i < n:
            line, ln = lines[i], ln0 + i
            if not line.strip():
                i += 1
                continue
            m = fence_open(line)
            if m:
                i = self.fence(lines, i, ln, m, out)
                continue
            m = HEADING_RE.match(line)
            if m:
                body = m.group(2).strip()
                lm = LABEL_SUFFIX_RE.search(body)
                label = None
                if lm:
                    label, body = lm.group(1), body[:lm.start()]
                body = re.sub(r"\s+#+\s*$", "", body).strip()
                level = len(m.group(1))
                s = f"\\{self.cmds[level - 1]}{{{self.inline(body, ln)}}}"
                if label:
                    self.labels.add(label)
                    s += f"\\label{{{label}}}"
                self.headings.append((ln, level, body))
                out.append(s)
                i += 1
                continue
            if line.strip().startswith("$$"):
                tex, i, rest = self.display_math(lines, i, ln)
                out.append(tex)
                if rest.strip():
                    out.append(self.inline(rest.strip(), ln))
                continue
            if HRULE_RE.match(line):
                out.append("\\par\\vspace{0.5em}\\noindent{\\color{btxRule}\\rule{\\linewidth}{0.5pt}}\\par")
                i += 1
                continue
            if line.lstrip().startswith(">"):
                j, quote = i, []
                while j < n and lines[j].lstrip().startswith(">"):
                    quote.append(re.sub(r"^\s*>\s?", "", lines[j]))
                    j += 1
                out.append(self.quote(quote, ln))
                i = j
                continue
            if LIST_RE.match(line):
                tex, i = self.parse_list(lines, i, ln0)
                out.append(tex)
                continue
            if CAPTION_RE.match(line):
                j = i + 1
                while j < n and not lines[j].strip():
                    j += 1
                if j < n and self.is_table_start(lines, j):
                    pending_caption = (CAPTION_RE.match(line), ln)
                    i = j
                    continue
            if self.is_table_start(lines, i):
                tex, i = self.table(lines, i, ln0, pending_caption)
                pending_caption = None
                out.append(tex)
                continue
            im = IMAGE_RE.match(line.strip())
            if im:
                fig = self.figure(im, ln)
                if fig:
                    out.append(fig)
                i += 1
                continue
            j, para = i, []
            while j < n and lines[j].strip() and (j == i or not self.starts_block(lines, j)):
                para.append(lines[j])
                j += 1
            out.append(self.paragraph(para, ln))
            i = j
        return out

    def fence(self, lines, i, ln, m, out):
        ch, num, info = m.group(2)[0], len(m.group(2)), m.group(3).strip()
        indent = len(m.group(1))
        j, body = i + 1, []
        while j < len(lines) and not fence_closes(lines[j], ch, num):
            body.append(lines[j])
            j += 1
        if j >= len(lines):
            self.warn(ln, "unclosed code fence (rest of file treated as code)")
        body = [b[indent:] if b[:indent].strip() == "" else b for b in body]
        dm = re.fullmatch(r"\{=(" + "|".join(DIRECTIVES) + r")\}", info)
        if info == "{=latex}":
            self.scan(ln, "{=latex} block", "\n".join(body))
            out.append("\n".join(body))
        elif dm and self.directive(dm.group(1), "\n".join(body), ln, out):
            pass
        else:
            if dm is None and re.fullmatch(r"\{=\w+\}", info):
                self.warn(ln, f"unknown directive {safe_repr(info, 24)}, shown as a code block")
            lm = re.match(r"\{?\s*\.?([A-Za-z0-9+#_-]+)", info)
            lang = LISTINGS_LANG.get(lm.group(1).lower()) if lm else None
            opt = f"[language={lang}]" if lang else ""
            safe = []
            for b in body:
                if "\\end{lstlisting" in b.replace(" ", ""):
                    self.warn(ln, "code line containing \\end{lstlisting} was neutralized")
                    b = re.sub(r"\\end\s*\{\s*lstlisting", lambda _m: "\\end {lstlisting", b)
                safe.append(b)
            out.append(f"\\begin{{lstlisting}}{opt}\n" + "\n".join(safe) + "\n\\end{lstlisting}")
        return j + 1

    def directive(self, kind, body, ln, out):
        if self.srs is None:
            self.warn(ln, f"directive {{={kind}}} needs document type srs with a valid requirements model; "
                          "shown as a code block")
            return False
        if len(body) > safe.MAX_DIRECTIVE_BYTES:
            self.warn(ln, f"directive {{={kind}}}: options longer than {safe.MAX_DIRECTIVE_BYTES} characters ignored")
            body = ""
        opts = {}
        if body.strip():
            try:
                opts = safe.load_yaml(body)
            except SafeYamlError as e:
                self.warn(ln, f"directive {{={kind}}}: {e}")
                opts = {}
        tex = self.srs.render(kind, opts, self, ln)
        if tex:
            out.append(tex)
        return True

    def starts_block(self, lines, j):
        l = lines[j]
        return bool(fence_open(l) or HEADING_RE.match(l) or l.strip().startswith("$$")
                    or l.lstrip().startswith(">") or LIST_RE.match(l) or HRULE_RE.match(l)
                    or self.is_table_start(lines, j) or CAPTION_RE.match(l))

    def paragraph(self, para, ln):
        joined = "\n".join(p.rstrip() + HARD_BREAK if p.endswith("  ") else p.rstrip() for p in para)
        tex = self.inline(joined.strip(), ln)
        return tex.replace(HARD_BREAK + "\n", "\\newline\n").replace(HARD_BREAK, "")

    def display_math(self, lines, i, ln):
        rest = lines[i].strip()[2:]
        body, label, tail = [], None, ""
        j, closed = i, False
        while True:
            if "$$" in rest:
                before, after = rest.split("$$", 1)
                body.append(before)
                m = re.match(r"\s*\{#([\w:.-]+)\}", after)
                if m:
                    label, after = m.group(1), after[m.end():]
                tail, closed = after, True
                break
            body.append(rest)
            j += 1
            if j >= len(lines):
                break
            rest = lines[j]
        if not closed:
            self.warn(ln, "unclosed $$ display math")
        math = "\n".join(body).strip()
        self.scan(ln, "display math", math)
        if label:
            self.labels.add(label)
            return f"\\begin{{equation}}\\label{{{label}}}\n{math}\n\\end{{equation}}", j + 1, tail
        return f"\\begin{{equation*}}\n{math}\n\\end{{equation*}}", j + 1, tail

    def quote(self, quote, ln):
        if quote and CALLOUT_RE.match(quote[0].strip()):
            env = CALLOUT_ENV[CALLOUT_RE.match(quote[0].strip()).group(1).upper()]
            inner = "\n\n".join(self.blocks(quote[1:], ln + 1))
            return f"\\begin{{{env}}}\n{inner}\n\\end{{{env}}}"
        inner = "\n\n".join(self.blocks(quote, ln))
        return f"\\begin{{quote}}\n{inner}\n\\end{{quote}}"

    # ------------------------------------------------------------ lists
    def parse_list(self, lines, i, ln0):
        n = len(lines)
        first = LIST_RE.match(lines[i])
        indent = _indent(lines[i])
        ordered = first.group(2)[0].isdigit()
        start = int(first.group(2)[:-1]) if ordered else 1
        items = []  # [text_lines, [sub tex], line no]
        while i < n:
            line = lines[i]
            if not line.strip():
                j = i + 1
                while j < n and not lines[j].strip():
                    j += 1
                if j < n and ((LIST_RE.match(lines[j]) and _indent(lines[j]) >= indent)
                              or _indent(lines[j]) > indent):
                    i = j
                    continue
                break
            m = LIST_RE.match(line)
            ind = _indent(line)
            if m and ind == indent:
                if m.group(2)[0].isdigit() != ordered:
                    break
                items.append([[m.group(3)], [], ln0 + i])
            elif m and ind > indent and items:
                sub, i = self.parse_list(lines, i, ln0)
                items[-1][1].append(sub)
                continue
            elif m and ind < indent:
                break
            elif ind > indent and items:
                items[-1][0].append(line.strip())
            elif items and not self.starts_block(lines, i):
                items[-1][0].append(line.strip())
            else:
                break
            i += 1
        env = "enumerate" if ordered else "itemize"
        opt = f"[start={start}]" if ordered and start != 1 else ""
        parts = [f"\\begin{{{env}}}{opt}"]
        for text_lines, subs, ln in items:
            parts.append("\\item " + _item(self.inline(" ".join(text_lines), ln)))
            parts.extend(subs)
        parts.append(f"\\end{{{env}}}")
        return "\n".join(parts), i

    # ------------------------------------------------------------ tables
    @staticmethod
    def is_table_start(lines, i):
        return (i + 1 < len(lines) and "|" in lines[i] and "|" in lines[i + 1]
                and bool(TABLE_SEP_RE.match(lines[i + 1])) and "-" in lines[i + 1])

    @staticmethod
    def split_row(row):
        row = row.strip()
        if row.startswith("|"):
            row = row[1:]
        if row.endswith("|") and not row.endswith("\\|"):
            row = row[:-1]
        return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", row)]

    def table(self, lines, i, ln0, pending):
        n, ln = len(lines), ln0 + i
        header = self.split_row(lines[i])
        aligns = []
        for c in self.split_row(lines[i + 1]):
            aligns.append("c" if c.startswith(":") and c.endswith(":") else
                          "r" if c.endswith(":") else "l")
        j, rows = i + 2, []
        while j < n and lines[j].strip() and "|" in lines[j]:
            rows.append(self.split_row(lines[j]))
            j += 1
        caption = label = None
        if pending:
            caption, label = pending[0].group(1), pending[0].group(2)
        else:
            k = j
            while k < n and not lines[k].strip():
                k += 1
            if k < n and CAPTION_RE.match(lines[k]):
                m2 = k + 1
                while m2 < n and not lines[m2].strip():
                    m2 += 1
                # a caption followed by another table belongs to that table
                if not (m2 < n and self.is_table_start(lines, m2)):
                    cm = CAPTION_RE.match(lines[k])
                    caption, label = cm.group(1), cm.group(2)
                    j = k + 1
        ncol = len(aligns)
        for r_i, r in enumerate([header] + rows):
            if len(r) > ncol:
                self.warn(ln + r_i + (1 if r_i else 0),
                          f"row has {len(r)} cells but the table has {ncol} columns; extra cells dropped")
        norm = lambda r: (r + [""] * ncol)[:ncol]
        header, rows = norm(header), [norm(r) for r in rows]
        self.tables.append((ln, bool(caption)))
        maxlen = [max(len(x[c]) for x in [header] + rows) for c in range(ncol)]
        use_x = sum(maxlen) > 60
        spec = ""
        for c in range(ncol):
            if use_x and maxlen[c] > 18:
                deco = {"l": "\\raggedright", "c": "\\centering", "r": "\\raggedleft"}[aligns[c]]
                spec += f">{{{deco}\\arraybackslash}}X"
            else:
                spec += aligns[c]
        has_x = "X" in spec
        head = " & ".join(f"\\btxhead{{{self.inline(h, ln)}}}" for h in header) + ROW_END
        body = [" & ".join(_item(self.inline(c, ln)) if k == 0 else self.inline(c, ln)
                           for k, c in enumerate(r)) + ROW_END for r in rows]
        lab = ""
        if caption and label:
            self.labels.add(label)
            lab = f"\\label{{{label}}}"
        cap = self.inline(caption, ln) if caption else None
        if len(rows) > LONG_TABLE_ROWS:
            env = "xltabular" if has_x else "longtable"
            begin = f"\\begin{{xltabular}}{{\\linewidth}}{{{spec}}}" if has_x else f"\\begin{{longtable}}{{{spec}}}"
            capline = f"\\rowcolor{{white}}\\caption{{{cap}}}{lab}{ROW_END}\n" if cap else ""
            tex = ("\\begingroup\\setlength{\\LTcapwidth}{\\linewidth}" + ("\\btxzebraalt" if cap else "\\btxzebra") + "\n" + begin + "\n" + capline
                   + f"\\toprule\n{head}\n\\midrule\n\\endfirsthead\n"
                   + f"\\toprule\n{head}\n\\midrule\n\\endhead\n\\bottomrule\n\\endlastfoot\n"
                   + "\n".join(body) + f"\n\\end{{{env}}}\n\\endgroup")
            return tex, j
        begin = (f"\\begin{{tabularx}}{{\\linewidth}}{{{spec}}}" if has_x
                 else f"\\begin{{tabular}}{{{spec}}}")
        env = "tabularx" if has_x else "tabular"
        tab = begin + f"\n\\toprule\n{head}\n\\midrule\n" + "\n".join(body) + f"\n\\bottomrule\n\\end{{{env}}}"
        if cap:
            tex = (f"\\begin{{table}}[!htbp]\n\\centering\n\\caption{{{cap}}}{lab}\n"
                   f"\\btxzebra\n{tab}\n\\end{{table}}")
        else:
            tex = f"\\begin{{center}}\n\\btxzebra\n{tab}\n\\end{{center}}"
        return tex, j

    # ------------------------------------------------------------ figures
    def figure(self, m, ln):
        caption, src, alt, attrs = m.group(1), m.group(2), m.group(3), m.group(4) or ""
        problem = path_problem(self.project or Path('.'), src, IMAGE_EXTS)
        if problem:
            self.errors.append((ln, f"image '{src}' rejected: {problem}"))
            return ""
        if self.project and not (self.project / src).is_file():
            self.warn(ln, f"image file '{src}' not found")
        label, width = None, "0.8\\linewidth"
        for tok in attrs.split():
            if tok.startswith("#") and re.fullmatch(r"#[\w:.-]+", tok):
                label = tok[1:]
            elif tok.startswith("width="):
                w = _width(tok[6:])
                if w is None:
                    self.warn(ln, f"invalid image width '{tok[6:]}' (use 0.8, 80% or 6cm); using 0.8")
                else:
                    width = w
        self.images.append((ln, src, bool(alt and alt.strip())))
        opts = f"width={width}"
        if alt and alt.strip():
            opts += f",alt={{{self.alt_text(alt)}}}"
        lab = ""
        if label:
            self.labels.add(label)
            lab = f"\\label{{{label}}}"
        cap = f"\\caption{{{self.inline(caption, ln)}}}{lab}\n" if caption.strip() else ""
        return (f"\\begin{{figure}}[!htbp]\n\\centering\n"
                f"\\includegraphics[{opts}]{{{src}}}\n{cap}\\end{{figure}}")

    @staticmethod
    def alt_text(alt):
        """Plain text safe inside an \\includegraphics key: no braces or backslashes."""
        alt = re.sub(r"[\\{}$^~]", " ", CTRL_RE.sub("", alt))
        alt = re.sub(r"([%#&_])", r"\\\1", alt)
        return re.sub(r"\s+", " ", alt).strip()

    # ------------------------------------------------------------ inline
    def inline(self, text: str, ln: int = 0) -> str:
        ph: list[str] = []

        def stash(s):
            ph.append(s)
            return f"\x00{len(ph) - 1}\x00"

        text = CTRL_RE.sub("", text)
        # inline code
        text = re.sub(r"(`+)(.+?)\1", lambda m: stash(
            "\\texttt{" + re.sub(r"(/|\\_)", r"\1\\allowbreak{}", escape(m.group(2).strip())) + "}"), text)
        # math first, so backslashes inside survive the escape pass below
        def math(m, o, c):
            self.scan(ln, "math", m.group(1))
            return stash(o + m.group(1) + c)
        text = re.sub(r"\$\$(.+?)\$\$", lambda m: math(m, "\\[", "\\]"), text, flags=re.S)
        text = re.sub(r"(?<![\\$\w])\$(?!\s)([^$\n]+?)(?<![\s\\])\$(?![\w$])",
                      lambda m: math(m, "\\(", "\\)"), text)
        # backslash escapes of markdown punctuation
        text = re.sub(r"\\([*_#\[\]()@`{}!<>|~$%&\\])", lambda m: stash(escape(m.group(1))), text)
        # autolinks
        text = re.sub(r"<(https?://[^>\s]+|mailto:[^>\s]+)>",
                      lambda m: stash(self.url_cmd(m.group(1), ln)), text)
        # links [text](url)
        links: list[str | None] = []

        def link(m):
            label, url = m.group(1), m.group(2)
            if url.startswith("#") and re.fullmatch(r"#[\w:.-]+", url):
                links.append("\\hyperref[" + url[1:] + "]{")
            elif re.match(r"^(https?://|mailto:)", url, re.I) and LINK_OK_RE.match(url):
                links.append("\\href{" + escape_url(url) + "}{")
            else:
                self.warn(ln, f"link scheme not allowed or URL invalid, rendered as text: {safe_repr(url, 40)}")
                links.append(None)
            return f"\x01{len(links) - 1}\x02{label}\x03"
        text = re.sub(r'\[([^\]]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)', link, text)
        # bare URLs (protected before the citation pass)

        def bare_url(m):
            url = m.group(0)
            trail = ""
            while url and url[-1] in ".,;:!?)":
                trail, url = url[-1] + trail, url[:-1]
            if not LINK_OK_RE.match(url):
                return m.group(0)
            return stash(self.url_cmd(url, ln)) + trail
        text = re.sub(r"(?<![\w\x00-\x03])https?://[^\s<>\x00-\x03]+", bare_url, text)

        # citations [@a; @b]
        def cite(m):
            keys = [k.strip().lstrip("@") for k in m.group(1).split(";")]
            refs = [k for k in keys if self.srs is not None and ID_RE.fullmatch(k)]
            keys = [k for k in keys if k not in refs]
            for k in keys:
                self.cites.append((ln, k))
            outp = ", ".join(self.req_ref(k, ln, paren=True) for k in refs)
            if keys:
                outp += (", " if outp else "") + "\\parencite{" + ",".join(keys) + "}"
            return stash(outp)
        text = re.sub(r"\[(@[\w:.-]*\w(?:\s*;\s*@[\w:.-]*\w)*)\]", cite, text)

        # bare @key: cross refs or textcite ('@' after a word char, '/' or ':' is not a citation)
        def bare(m):
            key = m.group(1)
            if self.srs is not None and ID_RE.fullmatch(key):
                return stash(self.req_ref(key, ln))
            prefix = key.split(":")[0]
            if ":" in key and prefix.lower() in XREF_PREFIXES:
                label = prefix.lower() + key[len(prefix):]
                self.refs.append((ln, label))
                return stash(("\\Cref{" if prefix[0].isupper() else "\\cref{") + label + "}")
            self.cites.append((ln, key))
            return stash("\\textcite{" + key + "}")
        text = re.sub(r"(?<![\w@.\\/:])@([A-Za-z][\w:.-]*\w)", bare, text)

        text = escape(text)
        text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"\\textbf{\1}", text, flags=re.S)
        text = re.sub(r"(?<![*\w])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?!\*)", r"\\emph{\1}", text, flags=re.S)
        text = re.sub(r'(?<![\w\\])"([^"\n]+)"', r"\\enquote{\1}", text)
        text = re.sub(r"\x01(\d+)\x02",
                      lambda m: links[int(m.group(1))] or "{", text)
        text = text.replace("\x03", "}")
        for _ in range(4):
            if "\x00" not in text:
                break
            text = re.sub(r"\x00(\d+)\x00", lambda m: ph[int(m.group(1))], text)
        return text

    def req_ref(self, rid, ln, paren=False):
        """LaTeX for an @ID token: a requirement link, or a citation when the id is a bib key."""
        in_model = rid in self.srs.kinds
        in_bib = rid in self.bibkeys
        if in_model and in_bib:
            self.warn(ln, f"@{rid} is both a requirement id and a bibliography key; treated as the requirement")
        if not in_model and in_bib:
            self.cites.append((ln, rid))
            return ("\\parencite{" if paren else "\\textcite{") + rid + "}"
        self.reqrefs.append((ln, rid))
        tex = self.srs.ref(rid, self, ln)
        if tex is None:
            self.unknown_refs.append((ln, rid))
            self.warn(ln, f"unknown requirement id @{rid}")
            return escape(rid)
        return tex

    def url_cmd(self, url, ln):
        if not LINK_OK_RE.match(url):
            self.warn(ln, f"URL contains unsafe characters, rendered as text: {safe_repr(url, 40)}")
            return escape(url)
        return "\\url{" + escape_url(url) + "}"
