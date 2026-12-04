"""Small Markdown -> LaTeX converter (pure Python, no pandoc).

Line-based block parser plus an inline pass that protects code/math/links with
placeholders. Supported subset and limits are documented in
references/markdown-syntax.md.

Trust model: ```{=latex} fences and math are passed to TeX unchanged, i.e. they
are executable TeX. Only build projects you trust.
"""
from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass
from pathlib import Path

from .latexesc import escape, escape_url
from .paths import path_problem
from . import safe
from .safe import SafeYamlError, safe_repr
from .srs import DIRECTIVES, ID_RE, ROW_END, _item

HEADING_RE = re.compile(r"^(#{1,4})\s+(.*)$")
LABEL_SUFFIX_RE = re.compile(r"\{#([\w:.-]+)\}$")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
HRULE_RE = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
IMAGE_RE = re.compile(r'^!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)\s*(?:\{([^}]*)\})?\s*$')
CAPTION_RE = re.compile(r"^Table:\s*(.*?)\s*(?:\{#([\w:.-]+)\})?\s*$")
CALLOUT_RE = re.compile(r"^\[!(NOTE|TIP|WARNING|IMPORTANT|CAUTION)\]\s*$", re.I)
XREF_PREFIXES = ("fig", "tbl", "sec", "eq")
CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
HARD_BREAK = "\ue000"
LONG_TABLE_ROWS = 15
IMAGE_EXTS = {"png", "jpg", "jpeg", "pdf"}
LINK_OK_RE = re.compile(r"^[^\s{}\\^|\"<>`]+$")
FN_DEF_RE = re.compile(r"^\[\^([A-Za-z0-9_-]{1,40})\]:[ \t]*(.*)$")
FN_REF_RE = re.compile(r"\[\^([A-Za-z0-9_-]{1,40})\]")
MAX_FOOTNOTES = 500
MAX_SAME_MSG = 20   # identical warnings/errors beyond this are collapsed into one summary line
KEY_RE = r"[A-Za-z0-9_](?:[\w:.-]*\w)?"
BARE_KEY_RE = r"[A-Za-z][\w:.-]*\w"
KEY_FULL_RE = re.compile(KEY_RE)
BRACKET_RE = re.compile(r"[\[\]]")
LOCATOR_RE = re.compile(r"^(?:(?:pp?|ch|chap|sec|fig|tbl|vol|no|para|cap|págs?)\.|§)")
NOTE_MARK_RE = re.compile(r"^(pp?|ch|chap|sec|fig|tbl|vol|no|para|cap|págs?)\.\s+")
MAX_CITE_ITEM = 300
MAX_FN_BODY = 4000
MAX_FN_BYTES = 200_000

# [[Ctrl+Shift+S]] -> keyboard keys, [[File > Save As]] -> menu path (document type manual only)
KBD_RE = re.compile(r"\[\[([^\[\]\n]{1,200})\]\](?!\()")
KBD_MAX_PARTS = 8
KBD_MAX_PART = 40
MAX_KBD_TOKENS = 2000       # [[...]] conversions per document; beyond that the tokens stay text
# {>> note <<} -> \todo{note}, {>>! note <<} -> \todo[inline]{note} (todonotes package only); bounded, linear
TODO_OPEN, TODO_CLOSE, TODO_MAX = "{>>", "<<}", 500   # found with str.find in a bounded window: linear time
MAX_TODOS = 500             # todo notes per document; beyond that the markup stays text
KBD_MENU_SEP_RE = re.compile(r"(?<!\S)>(?!\S)")
CV_ENTRY_FIELDS = 4
_CV_SKIP_RE = re.compile(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)|\$\$.+?\$\$|(?<![\\$\w])\$(?!\s)[^$\n]+?(?<![\s\\])\$(?![\w$])")
_PIPE_RE = re.compile(r"(?<!\\)\|")


def split_pipes(body):
    """Split a cv entry heading on unescaped '|' outside `code` spans and $math$ (a '\\|' stays in its field)."""
    spans = [(m.start(), m.end()) for m in _CV_SKIP_RE.finditer(body)]
    out, last, k = [], 0, 0
    for m in _PIPE_RE.finditer(body):
        while k < len(spans) and spans[k][1] <= m.start():
            k += 1
        if k < len(spans) and spans[k][0] <= m.start():
            continue
        out.append(body[last:m.start()])
        last = m.end()
    out.append(body[last:])
    return out
PARA = ""

# slides mode (document type slides)
DIV_NAME_RE = re.compile(r"[A-Za-z][\w-]*")
MARK_RE = re.compile(r"^\s*<!--\s*(pause|incremental)\s*-->\s*$")
MARK_PAUSE, MARK_INCR = "pause", "incremental"
SLIDE_RULE_RE = re.compile(r"^\s{0,3}-{3,}\s*$")
MAX_SLIDES = 400          # frames per file
MAX_COLUMNS = 4
MIN_COLUMN_WIDTH = 0.05
MAX_LIST_START = 9999
MAX_DIV_DEPTH = 3
SLIDE_TABLE_ROWS = 10     # warn above this many body rows on one slide
SLIDE_IMG_HEIGHT = "0.7\\textheight"
RAW_VERB_RE = re.compile(r"\\verb|\\begin\{(?:verbatim|lstlisting|minted)")


def div_line(l):
    """(name, attrs) of a ':::' fenced-div line ('' name = closing fence), else None. Linear time."""
    if len(l) - len(l.lstrip(" ")) > 3:
        return None
    s = l.strip()
    if not s.startswith(":::"):
        return None
    rest, attrs = s.lstrip(":").strip(), ""
    if "{" in rest:
        rest, _, tail = rest.partition("{")
        rest, attrs = rest.strip(), tail[:-1]
        if not tail.endswith("}") or "{" in attrs or "}" in attrs:
            return None
    if rest and not DIV_NAME_RE.fullmatch(rest):
        return None
    return rest.lower(), attrs


@dataclass
class SlidesOpts:
    engine: str = "ltx-talk"      # ltx-talk | beamer
    handout: bool = False
    section_slides: bool = True
    notes: str = "show"           # none | show | only (slides.notes); with "none" ltx-talk drops notes silently


def slides_opts(cfg):
    """SlidesOpts for a slides project, None for every other document type."""
    if cfg.type != "slides":
        return None
    return SlidesOpts(engine=cfg.engine, handout=cfg.handout, section_slides=cfg.section_slides, notes=cfg.notes)


LISTINGS_LANG = {
    "python": "Python", "py": "Python", "bash": "bash", "sh": "bash", "shell": "bash",
    "c": "C", "cpp": "C++", "c++": "C++", "java": "Java", "sql": "SQL",
    "tex": "TeX", "latex": "TeX", "html": "HTML", "xml": "XML", "r": "R",
    "matlab": "Matlab", "ruby": "Ruby", "perl": "Perl", "javascript": "JavaScript",
    "js": "JavaScript",
}
CALLOUT_ENV = {"NOTE": "btxnote", "TIP": "btxtip", "WARNING": "btxwarning",
               "IMPORTANT": "btximportant", "CAUTION": "btxcaution"}
SECTION_CMDS = {"report": ["chapter", "section", "subsection", "subsubsection"],
                "article": ["section", "subsection", "subsubsection", "paragraph"]}


def _indent(line: str) -> int:
    e = line.expandtabs(4)
    return len(e) - len(e.lstrip())


NUM_RE = r"(?:\d{1,4}(?:\.\d{1,4})?|\.\d{1,4})"   # at most 4 digits per part: no exponent, no huge numbers


def _num(v: float) -> str:
    """Fixed-point number for TeX (never an exponent)."""
    return f"{v:.4f}".rstrip("0").rstrip(".") or "0"


def _lead(tex: str) -> str:
    """Guard a body that starts with '<' (beamer overlay specification) with an empty group."""
    return ("{}" + tex) if tex.startswith("<") else tex


def _width(w: str):
    """Return a LaTeX width or None when invalid."""
    w = w.strip()
    if w.endswith("%") and re.fullmatch(NUM_RE, w[:-1].strip()):
        v = float(w[:-1]) / 100
        return f"{_num(v)}\\linewidth" if 0 < v <= 1.5 else None
    if re.fullmatch(NUM_RE, w):
        v = float(w)
        return f"{_num(v)}\\linewidth" if 0 < v <= 1.5 else None
    return w if re.fullmatch(NUM_RE + r"(cm|mm|in|pt|em)", w) else None


def fence_open(line: str):
    return (re.match(r"^(\s*)(`{3,})([^`]*)$", line)
            or re.match(r"^(\s*)(~{3,})(.*)$", line))


def fence_closes(line: str, ch: str, n: int) -> bool:
    return bool(re.match(r"^\s*" + re.escape(ch) + "{" + str(n) + r",}\s*$", line))


def _strip_inline_comments(l):
    """Remove complete <!-- ... --> spans from one line (linear; an unclosed '<!--' is kept for the caller)."""
    out, pos = [], 0
    while True:
        a = l.find("<!--", pos)
        if a < 0:
            break
        b = l.find("-->", a + 4)
        if b < 0:
            break
        out.append(l[pos:a])
        pos = b + 3
    out.append(l[pos:])
    return "".join(out)


def strip_comments(lines, marks=False):
    """Remove HTML comments outside fenced code, keeping the line count.

    With marks=True (slides) a line holding only <!-- pause --> or <!-- incremental -->
    becomes a private sentinel line instead of being dropped."""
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
        if marks:
            mm = MARK_RE.match(l)
            if mm:
                out.append(MARK_PAUSE if mm.group(1) == "pause" else MARK_INCR)
                continue
        l = _strip_inline_comments(l)
        if "<!--" in l:
            l = l.split("<!--", 1)[0]
            in_comment = True
        out.append(l)
    return out


class Converter:
    def __init__(self, doc_class: str = "report", project: Path | None = None, srs=None, bibkeys=None,
                 slides: SlidesOpts | None = None, cv: bool = False, unnumbered: bool = False,
                 kbd: bool = False, kbd_budget: dict | None = None, todo: bool = False):
        self.todo = todo                   # {>> note <<} markup (build enables it when todonotes is loaded)
        self.todo_count = 0                # \todo notes emitted by this converter
        self.kbd = kbd                     # [[key]] / [[menu > path]] markup (build enables it for manual only)
        self._kbd = (kbd_budget if kbd_budget is not None
                     else {"n": 0, "warned": False, "todos": 0, "todo_warned": False, "todo_cap": False})   # shared per document
        self.raw_latex: list[str] = []     # bodies of the user's {=latex} blocks (exempt from the output lint)
        self.captioned_figs = 0
        self.cmds = SECTION_CMDS.get(doc_class, SECTION_CMDS["report"])
        self.cv = cv                       # curriculum vitae heading mapping (## section, ### entry)
        self.unnumbered = unnumbered       # starred headings; level 1 also goes to the TOC (book preface)
        self.slides = slides
        self._incr_pending = False
        self._frame_verb = False
        self._frame_notes: list[str] = []
        self._divs: list[str] = []         # open ::: blocks (innermost last)
        self._in_frame = False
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
        self.footnote_defs: dict[str, tuple[int, str]] = {}
        self.footnote_uses = 0
        self._in_footnote = False
        self._used_footnotes: set = set()
        self._ctx: list[str] = []
        self._wcount: dict[str, int] = {}
        self._ecount: dict[str, int] = {}
        self._wsum: dict[str, int] = {}
        self._esum: dict[str, int] = {}
        self._fn_cache: dict[str, str] = {}
        self._fn_bytes = 0
        self._fn_over = False

    @contextlib.contextmanager
    def context(self, name):
        """Mark a region where \footnote is not safe (headings, captions, cells, callouts)."""
        self._ctx.append(name)
        try:
            yield
        finally:
            self._ctx.pop()

    def scan(self, ln, where, text):
        """Record dangerous TeX control sequences (file/Lua I/O, catcodes, package loading)."""
        toks = safe.deny_tokens(text)
        if "math" in where:
            toks += [t for t in safe.deny_math_tokens(text) if t not in toks]
        for tok in toks:
            self.denied.append((ln, where, tok))
        if self.slides:
            found = {m.group(1) for m in re.finditer(r"\\end\s*\{\s*(document|frame)", text)}
            for name, tok in (("document", "end{document}"), ("frame", "end{frame")):
                if name in found:
                    self.denied.append((ln, where, tok))

    def warn(self, ln, msg):
        self._report(self.warnings, self._wcount, self._wsum, ln, msg, "warnings")

    def error(self, ln, msg):
        self._report(self.errors, self._ecount, self._esum, ln, msg, "errors")

    @staticmethod
    def _report(lst, counts, summ, ln, msg, kind):
        """Append (ln, msg); after MAX_SAME_MSG of one message template, collapse into one summary entry."""
        key = re.sub(r"\d+|'[^']*'|\[[^\]]*\]|:.*", "#", msg)
        n = counts[key] = counts.get(key, 0) + 1
        if n <= MAX_SAME_MSG:
            lst.append((ln, msg))
            return
        text = f"... {n - MAX_SAME_MSG} more similar {kind} suppressed: {safe_repr(key, 60)}"
        if key in summ:
            lst[summ[key]] = (lst[summ[key]][0], text)
        else:
            summ[key] = len(lst)
            lst.append((ln, text))

    # ------------------------------------------------------------ public
    def convert(self, text: str) -> str:
        text = CTRL_RE.sub("", text.replace("\ufeff", ""))
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        lines = self.extract_footnotes(strip_comments(lines, marks=bool(self.slides)))
        self._used_footnotes = set()
        if self.slides:
            out = self.slide_deck(lines)
        else:
            out = "\n\n".join(self.blocks(lines, 1)) + "\n"
        for fid, (fln, _t) in self.footnote_defs.items():
            if fid not in self._used_footnotes:
                self.warn(fln, f"footnote [^{fid}] is defined but never referenced")
        return out

    def extract_footnotes(self, lines):
        """Collect '[^id]: text' definitions (outside code fences) and blank their lines."""
        out, fence, i = [], None, 0
        while i < len(lines):
            l = lines[i]
            if fence:
                out.append(l)
                if fence_closes(l, *fence):
                    fence = None
                i += 1
                continue
            fm = fence_open(l)
            if fm:
                fence = (fm.group(2)[0], len(fm.group(2)))
                out.append(l)
                i += 1
                continue
            m = FN_DEF_RE.match(l)
            if not m:
                out.append(l)
                i += 1
                continue
            fid, parts, j = m.group(1), [m.group(2).strip()], i + 1
            out.append("")
            while True:
                while j < len(lines) and lines[j].strip() and _indent(lines[j]) >= 2:
                    parts.append(lines[j].strip())
                    out.append("")
                    j += 1
                k = j
                while k < len(lines) and not lines[k].strip():
                    k += 1
                if (k > j and k < len(lines) and _indent(lines[k]) >= 4
                        and not fence_open(lines[k]) and not FN_DEF_RE.match(lines[k])):
                    parts.append(PARA)
                    out.extend([""] * (k - j))
                    j = k
                    continue
                break
            if (j < len(lines) and lines[j].strip() and not FN_DEF_RE.match(lines[j])
                    and not fence_open(lines[j]) and not HEADING_RE.match(lines[j])
                    and not LIST_RE.match(lines[j])):
                self.warn(j + 1, f"line right after footnote [^{fid}] is not indented; "
                                 "indent continuation lines by 2+ spaces (paragraphs after a blank line by 4+)")
            body = " ".join(p for p in parts if p)
            if len(body) > MAX_FN_BODY:
                self.error(i + 1, f"footnote [^{fid}] definition too long "
                                           f"(at most {MAX_FN_BODY} characters)")
                i = j
                continue
            if fid in self.footnote_defs:
                self.error(i + 1, f"duplicate footnote definition [^{fid}]")
            elif len(self.footnote_defs) >= MAX_FOOTNOTES:
                self.error(i + 1, f"too many footnotes (at most {MAX_FOOTNOTES})")
            else:
                self.footnote_defs[fid] = (i + 1, body)
            i = j
        return out

    # ------------------------------------------------------------ blocks
    def blocks(self, lines, ln0):
        out, i, n = [], 0, len(lines)
        pending_caption = None
        incr_at = -1                      # index in out of the last incremental list
        while i < n:
            line, ln = lines[i], ln0 + i
            if not line.strip():
                i += 1
                continue
            m = fence_open(line)
            if m:
                i = self.fence(lines, i, ln, m, out)
                continue
            if self.slides:
                if line == MARK_PAUSE:
                    if incr_at >= 0 and incr_at == len(out) - 1:
                        self.warn(ln, "<!-- pause --> right after an incremental list is ignored "
                                      "(the list already reveals step by step)")
                    elif not self.slides.handout:
                        out.append("\\pause")
                    i += 1
                    continue
                if line == MARK_INCR:
                    j = i + 1
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n and LIST_RE.match(lines[j]):
                        self._incr_pending = True
                    else:
                        self.warn(ln, "<!-- incremental --> must be directly followed by a list; ignored")
                    i += 1
                    continue
                dm = div_line(line)
                if dm:
                    i = self.div(lines, i, ln, dm, out)
                    continue
            m = HEADING_RE.match(line)
            if m and self.slides:
                level, body, label = self.parse_heading(m)
                out.append(self.slide_subhead(level, body, label, ln))
                i += 1
                continue
            if m and self.cv:
                level, body, label = self.parse_heading(m)
                out.append(self.cv_heading(level, body, label, ln))
                i += 1
                continue
            if m:
                level, body, label = self.parse_heading(m)
                with self.context("a heading"):
                    title = self.inline(body, ln)
                    s = f"\\{self.cmds[level - 1]}{{{title}}}"
                    if self.unnumbered:
                        s = f"\\{self.cmds[level - 1]}*{{{title}}}"
                        if level == 1:
                            s += f"\\phantomsection\\addcontentsline{{toc}}{{{self.cmds[0]}}}{{{title}}}"
                            if self.cmds[0] == "chapter":   # starred chapters do not set the running heads
                                s += f"\\markboth{{{title}}}{{{title}}}"
                if label and self.unnumbered:
                    self.warn(ln, f"label '{label}' on an unnumbered heading is not supported; label dropped "
                                  "(references to it will not resolve)")
                elif label:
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
                incr, self._incr_pending = self._incr_pending, False
                tex, i = self.parse_list(lines, i, ln0, incr)
                out.append(tex)
                if incr and not self.slides.handout:
                    incr_at = len(out) - 1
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

    @staticmethod
    def parse_heading(m):
        """(level, text, label) of a HEADING_RE match; strips a {#label} suffix and a closing '#' run."""
        body = m.group(2).strip()
        lm = LABEL_SUFFIX_RE.search(body)
        label = None
        if lm:
            label, body = lm.group(1), body[:lm.start()]
        t = body.rstrip()
        j = len(t)
        while j > 0 and t[j - 1] == "#":
            j -= 1
        if 0 < j < len(t) and t[j - 1].isspace():   # closing '#' run needs leading whitespace
            body = t[:j].rstrip()
        return len(m.group(1)), body.strip(), label

    def cv_heading(self, level, body, label, ln):
        """CV mapping: '##' section, '### Role | Org | dates | place' entry, '###' plain subsection."""
        if level == 1:
            self.warn(ln, "'#' heading in a cv is treated as '##'")
            level = 2
        self.headings.append((ln, level, body))
        with self.context("a heading"):
            fields = split_pipes(body) if level == 3 else []
            if len(fields) > 1:
                fields = [f.strip() for f in fields]
                if len(fields) > CV_ENTRY_FIELDS:
                    self.error(ln, f"cv entry has {len(fields)} fields; at most {CV_ENTRY_FIELDS} "
                                   "(role | organization | dates | location); a literal pipe must be written "
                                   "as \\| (or put inside `code` or $math$)")
                    return ""
                if not any(fields):
                    self.error(ln, "cv entry is empty (all fields are blank)")
                    return ""
                if label:
                    self.warn(ln, f"label '{label}' on a cv entry is not supported; label dropped")
                fields += [""] * (CV_ENTRY_FIELDS - len(fields))
                return "\\btxcventry" + "".join("{" + self.inline(f, ln) + "}" for f in fields)
            cmd = {2: "\\section", 3: "\\subsection*", 4: "\\subsubsection*"}[level]
            s = f"{cmd}{{{self.inline(body, ln)}}}"
        if label:
            self.labels.add(label)
            s += f"\\label{{{label}}}"
        return s

    def _todo_pass(self, text, ln, stash):
        """Replace {>> note <<} / {>>! note <<} by \todo notes (stashed); anything else stays text.

        Scans with str.find inside a window of at most TODO_MAX+8 characters per opener, so the cost is linear."""
        out, pos = [], 0
        while True:
            i = text.find(TODO_OPEN, pos)
            if i < 0:
                break
            j = text.find(TODO_CLOSE, i + 3, i + 3 + 1 + TODO_MAX + 2 + 3)
            if j < 0:
                out.append(text[pos:i + 3])
                pos = i + 3
                continue
            body = text[i + 3:j]
            bang = body.startswith("!")
            if bang:
                body = body[1:]
            if (TODO_OPEN in body or "\n" in body or body[:1] not in (" ", "\t")
                    or body[-1:] not in (" ", "\t")
                    or not body.strip() or len(body.strip()) > TODO_MAX):
                out.append(text[pos:i + 3])    # not a todo (or an inner opener starts one): keep scanning
                pos = i + 3
                continue
            out.append(text[pos:i])
            raw = text[i:j + 3]
            pos = j + 3
            if not self.todo:
                if not self._kbd["todo_warned"]:
                    self._kbd["todo_warned"] = True
                    self.warn(ln, "{>> note <<} needs the todonotes package (packages: [todonotes]); left as text")
                out.append(raw)
                continue
            where = ("a footnote" if self._in_footnote else "slides" if self.slides else "a cv" if self.cv
                     else self._ctx[-1] if self._ctx else None)
            if where is None:
                pre = text[:i]
                if pre.count("\x01") > pre.count("\x03") or re.search(r"[\x01-\x03]", body):
                    where = "a link"
            if where:
                self.warn(ln, f"{{>> note <<}} is not supported inside {where}; left as text")
                out.append(raw)
                continue
            if self._kbd["todos"] >= MAX_TODOS:
                if not self._kbd["todo_cap"]:
                    self._kbd["todo_cap"] = True
                    self.warn(ln, f"more than {MAX_TODOS} {{>> note <<}} todo notes; the rest are left as text")
                out.append(raw)
                continue
            self._kbd["todos"] += 1
            self.todo_count += 1
            out.append(stash("\\todo" + ("[inline]" if bang else "") + "{" + escape(body.strip()) + "}"))
        out.append(text[pos:])
        return "".join(out)

    def kbd_menu(self, m, ln):
        """TeX for a [[...]] token, or None when it must stay ordinary text.

        None means the caller returns the original text UNSTASHED, so the normal escaping applies."""
        g = m.group(1)
        raw = g.strip()
        if not raw or raw[0] == "@" or (raw[0] == "^" and len(raw) > 1):
            return None        # citation/footnote-shaped ([[@key]], [[^note]]): not a key token (no warning)
        if any(c in raw for c in "\x00\x01\x02\x03"):
            self.warn(ln, "[[...]] key/menu markup cannot contain escapes, code, links or other markup; "
                          "left as text")
            return None
        if raw != ">" and KBD_MENU_SEP_RE.search(g):   # tested on the unstripped text: '[[A > ]]' is a menu path
            parts, cmd = [p.strip() for p in KBD_MENU_SEP_RE.split(g)], "menu"
        else:
            cmd = "kbd"
            if raw == "+":
                parts = ["+"]
            elif raw.endswith("++"):
                parts = [p.strip() for p in raw[:-2].split("+")] + ["+"]
            else:
                parts = [p.strip() for p in raw.split("+")]
        if (not 1 <= len(parts) <= KBD_MAX_PARTS or any(not p or len(p) > KBD_MAX_PART for p in parts)
                or (cmd == "menu" and len(parts) < 2)):
            self.warn(ln, f"[[...]] key/menu markup needs 1-{KBD_MAX_PARTS} non-empty parts of at most "
                          f"{KBD_MAX_PART} characters; left as text: {safe_repr(raw, 40)}")
            return None
        if self._kbd["n"] >= MAX_KBD_TOKENS:
            if not self._kbd["warned"]:
                self._kbd["warned"] = True
                self.warn(ln, f"more than {MAX_KBD_TOKENS} [[...]] key/menu tokens; the rest are left as text")
            return None
        self._kbd["n"] += 1
        if cmd == "kbd":
            return "+".join("\\btxkbd{" + escape(p) + "}" for p in parts)
        tex = escape(parts[0])
        for p in parts[1:]:
            tex = "\\btxmenu{" + tex + "}{" + escape(p) + "}"
        return tex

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
            self.raw_latex.append("\n".join(body))
            if RAW_VERB_RE.search("\n".join(body)):
                self._frame_verb = True
            out.append("\n".join(body))
        elif dm and self.directive(dm.group(1), "\n".join(body), ln, out):
            pass
        else:
            if dm is None and re.fullmatch(r"\{=\w+\}", info):
                self.warn(ln, f"unknown directive {safe_repr(info, 24)}, shown as a code block")
            if self.slides and "notes" in self._divs:
                self.warn(ln, "code blocks are not supported in speaker notes; dropped")
                return j + 1
            self._frame_verb = True
            lm = re.match(r"\{?\s*\.?([A-Za-z0-9+#_-]+)", info)
            lang = LISTINGS_LANG.get(lm.group(1).lower()) if lm else None
            opt = f"[language={lang}]" if lang else ""
            safe = []
            warned_frame = warned_lst = False
            for k, b in enumerate(body):
                if self.slides and re.search(r"\\end\s*\{\s*frame", b):
                    if not warned_frame:
                        self.warn(ln + 1 + k, "code line containing \\end{frame} was neutralized")
                        warned_frame = True
                    b = re.sub(r"\\end\s*\{\s*frame", lambda _m: "\\end{ frame", b)
                if "\\end{lstlisting" in b.replace(" ", ""):
                    if not warned_lst:
                        self.warn(ln + 1 + k, "code line containing \\end{lstlisting} was neutralized")
                        warned_lst = True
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
        if self.slides and (l in (MARK_PAUSE, MARK_INCR) or div_line(l)):
            return True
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
            with self.context("a callout"):
                inner = "\n\n".join(self.blocks(quote[1:], ln + 1))
            return f"\\begin{{{env}}}\n{_lead(inner)}\n\\end{{{env}}}"
        inner = "\n\n".join(self.blocks(quote, ln))
        return f"\\begin{{quote}}\n{_lead(inner)}\n\\end{{quote}}"

    # ------------------------------------------------------------ slides
    def slide_deck(self, lines):
        """Slides mode: '#' = section (+ divider), '##' = slide, '---' = untitled slide."""
        parts, nframes = [], 0
        for item in self.split_slides(lines):
            if item["kind"] == "section":
                parts.append(self.section_tex(item))
                continue
            nframes += 1
            if nframes > MAX_SLIDES:
                if nframes == MAX_SLIDES + 1:
                    self.error(item["ln"], f"too many slides in one file (at most {MAX_SLIDES})")
                continue
            parts.append(self.frame_tex(item))
        return "\n\n".join(p for p in parts if p) + "\n"

    def split_slides(self, lines):
        """Split comment-stripped lines into section and frame items (code fences and $$ math are opaque)."""
        items, cur, fence, in_math = [], None, None, False
        opens, closes = self.matched_divs(lines)
        depth = 0

        def new_frame(title, ln, body_ln, label=None):
            return {"kind": "frame", "title": title, "ln": ln, "ln0": body_ln, "label": label, "lines": []}

        def close():
            nonlocal cur
            if cur is not None and (cur["title"] is not None or any(l.strip() for l in cur["lines"])):
                items.append(cur)
            cur = None

        for i, line in enumerate(lines):
            ln = i + 1
            if fence or in_math:
                cur["lines"].append(line)
                if fence and fence_closes(line, *fence):
                    fence = None
                elif in_math and "$$" in line:
                    in_math = False
                continue
            fm = fence_open(line)
            m = HEADING_RE.match(line)
            if i in opens:
                depth += 1
            elif i in closes:
                depth -= 1
            elif depth and not fm and ((m and len(m.group(1)) <= 2) or SLIDE_RULE_RE.match(line)):
                what = "'---'" if not m else f"'{m.group(1)}' heading"
                self.warn(ln, f"{what} inside a ::: block is ignored as a slide break")
            elif not fm and m and len(m.group(1)) <= 2:
                level, body, label = self.parse_heading(m)
                close()
                self.headings.append((ln, level, body))
                if level == 1:
                    items.append({"kind": "section", "title": body, "ln": ln, "label": label})
                else:
                    cur = new_frame(body, ln, ln + 1, label)
                continue
            if not depth and not fm and not (i in opens or i in closes) and SLIDE_RULE_RE.match(line):
                close()
                cur = new_frame(None, ln, ln + 1)
                continue
            if cur is None:
                if not line.strip():
                    continue
                if line not in (MARK_PAUSE, MARK_INCR):
                    where = ("after a '# section' heading and before its first '## slide'"
                             if any(it["kind"] == "section" for it in items) else "before the first '#' or '##' heading")
                    self.warn(ln, f"text {where} goes on an untitled slide; add a '## Title' line")
                cur = new_frame(None, ln, ln)
            if fm:
                fence = (fm.group(2)[0], len(fm.group(2)))
            elif line.strip().startswith("$$") and line.count("$$") % 2 == 1:
                in_math = True
            cur["lines"].append(line)
        close()
        return items

    @staticmethod
    def matched_divs(lines):
        """(opening, closing) line indexes of ::: blocks that are closed; fences are opaque. Linear time."""
        stack, opens, closes, i, n = [], set(), set(), 0, len(lines)
        while i < n:
            fm = fence_open(lines[i])
            if fm:
                ch, num = fm.group(2)[0], len(fm.group(2))
                i += 1
                while i < n and not fence_closes(lines[i], ch, num):
                    i += 1
            else:
                dm = div_line(lines[i])
                if dm and dm[0]:
                    stack.append(i)
                elif dm and stack:
                    opens.add(stack.pop())
                    closes.add(i)
            i += 1
        return opens, closes

    def section_tex(self, item):
        with self.context("a heading"):
            title = self.inline(item["title"], item["ln"])
        s = f"\\section{{{title}}}"
        if item["label"]:
            self.labels.add(item["label"])
            s += f"\\label{{{item['label']}}}"
        if self.slides.section_slides:
            s += f"\n\\btxsectionslide{{{title}}}"
        return s

    def slide_subhead(self, level, body, label, ln):
        with self.context("a heading"):
            s = f"\\btxsubhead{'A' if level <= 3 else 'B'}{{{self.inline(body, ln)}}}"
        if label:
            self.labels.add(label)
            s += f"\\label{{{label}}}"
        self.headings.append((ln, level, body))
        return s

    def frame_tex(self, f):
        """One '\\begin{frame}...' environment; fragile (beamer) / frame* (ltx-talk) when it has code."""
        self._frame_verb, self._frame_notes, self._in_frame = False, [], True
        try:
            blocks = self.blocks(f["lines"], f["ln0"])
        finally:
            self._in_frame = False
        title = ""
        if f["title"] is not None:
            with self.context("a heading"):
                title = self.inline(f["title"], f["ln"])
        if f["label"]:
            self.labels.add(f["label"])
            blocks.insert(0, f"\\label{{{f['label']}}}")
        if self._frame_notes:
            blocks.append("\\note{\n" + "\n\n".join(self._frame_notes) + "\n}")
        body = _lead("\n\n".join(blocks))
        if self.slides.engine == "beamer":
            opts = "t,fragile" if self._frame_verb else "t"
            head = f"\\begin{{frame}}[{opts}]" + (f"{{{title}}}" if f["title"] is not None else "")
            return f"{head}\n{body}\n\\end{{frame}}"
        env = "frame*" if self._frame_verb else "frame"
        return f"\\begin{{{env}}}{{{title}}}\n{body}\n\\end{{{env}}}"

    def find_div_end(self, lines, i):
        """Index of the ':::' line closing the div opened at lines[i], or None."""
        depth, j, n = 1, i + 1, len(lines)
        while j < n:
            fm = fence_open(lines[j])
            if fm:
                ch, num = fm.group(2)[0], len(fm.group(2))
                j += 1
                while j < n and not fence_closes(lines[j], ch, num):
                    j += 1
            else:
                dm = div_line(lines[j])
                if dm:
                    depth += 1 if dm[0] else -1
                    if depth == 0:
                        return j
            j += 1
        return None

    def div(self, lines, i, ln, m, out):
        """A '::: name {attrs}' ... ':::' block (columns, column, notes). Returns the next line index."""
        name, attrs = m
        if not name:
            self.warn(ln, "':::' closes nothing; ignored")
            return i + 1
        end = self.find_div_end(lines, i)
        if end is None:
            self.error(ln, f"unclosed '::: {name}' block (missing a closing ':::' line)")
            end = len(lines)
        inner, nxt = lines[i + 1:end], end + 1
        if len(self._divs) >= MAX_DIV_DEPTH:
            self.error(ln, f"'::: {name}' blocks nested too deeply (at most {MAX_DIV_DEPTH})")
            return nxt
        if name == "columns":
            if self._divs:
                self.error(ln, f"'::: columns' cannot be nested inside '::: {self._divs[-1]}'")
                return nxt
            tex = self.columns(inner, ln + 1, ln, attrs)
        elif name == "column":
            self.error(ln, "'::: column' must be inside a '::: columns' block")
            return nxt
        elif name == "notes":
            tex = self.speaker_notes(inner, ln + 1, ln)
        else:
            self.warn(ln, f"unknown block '::: {safe_repr(name, 20)}' (use columns, column or notes); content kept")
            self._divs.append(name)
            try:
                tex = "\n\n".join(self.blocks(inner, ln + 1))
            finally:
                self._divs.pop()
        if tex:
            out.append(tex)
        return nxt

    def columns(self, inner, ln0, ln, attrs):
        if attrs.strip():
            self.warn(ln, "attributes on '::: columns' are ignored")
        cols, stray, i = [], False, 0
        while i < len(inner):
            line = inner[i]
            if not line.strip():
                i += 1
                continue
            dm = div_line(line)
            if dm and dm[0] == "column":
                end = self.find_div_end(inner, i)
                if end is None:
                    self.error(ln0 + i, "unclosed '::: column' block (missing a closing ':::' line)")
                    end = len(inner)
                cols.append((dm[1], inner[i + 1:end], ln0 + i + 1, ln0 + i))
                i = end + 1
                continue
            if dm and dm[0]:
                self.error(ln0 + i, f"'::: {safe_repr(dm[0], 20)}' is not allowed directly inside '::: columns'")
                end = self.find_div_end(inner, i)
                i = (end if end is not None else len(inner)) + 1
                continue
            stray = True
            i += 1
        if stray:
            self.warn(ln, "text directly inside '::: columns' is ignored (put it in a '::: column' block)")
        if not cols:
            self.error(ln, "'::: columns' needs at least one '::: column' block")
            return ""
        if len(cols) > MAX_COLUMNS:
            self.error(ln, f"too many columns ({len(cols)}; at most {MAX_COLUMNS})")
            return ""
        widths = []
        for attr, _lines, _ln0, cln in cols:
            w = None
            for tok in attr.split():
                if tok.startswith("width="):
                    w = _width(tok[6:])
                    if w is None or not w.endswith("\\linewidth"):
                        self.warn(cln, f"invalid column width '{safe_repr(tok[6:], 20)}' (use 40% or 0.4); sharing the space equally")
                        w = None
                    elif float(w[:-len("\\linewidth")]) < MIN_COLUMN_WIDTH:
                        self.error(cln, f"column width '{safe_repr(tok[6:], 20)}' is too small (at least 5%)")
                        w = None
                else:
                    self.warn(cln, f"unknown column attribute '{safe_repr(tok, 20)}' ignored (only width=...)")
            widths.append(float(w[:-len("\\linewidth")]) if w else None)
        fixed = sum(w for w in widths if w)
        if fixed > 1.0:
            self.warn(ln, "column widths add up to more than 100%; columns will overflow the slide")
        free = [k for k, w in enumerate(widths) if w is None]
        if free:
            share = max(0.96 - fixed, 0.1 * len(free)) / len(free)
            for k in free:
                widths[k] = round(share, 3)
        parts = ["\\begin{columns}"]
        self._divs.append("columns")
        try:
            for (_attr, clines, cln0, _cln), w in zip(cols, widths):
                self._divs.append("column")
                try:
                    with self.context("a column"):
                        inner_tex = "\n\n".join(self.blocks(clines, cln0))
                finally:
                    self._divs.pop()
                parts.append(f"\\begin{{column}}{{{_num(w)}\\linewidth}}\n{_lead(inner_tex)}\n\\end{{column}}")
        finally:
            self._divs.pop()
        parts.append("\\end{columns}")
        return "\n".join(parts)

    def speaker_notes(self, inner, ln0, ln):
        """::: notes -> \\note{...} (beamer); dropped with a warning for ltx-talk."""
        if not self._in_frame:
            self.warn(ln, "speaker notes outside a slide are dropped")
            return ""
        if self.slides.engine != "beamer":
            if self.slides.notes != "none":
                self.warn(ln, "speaker notes are not supported by the ltx-talk engine and were dropped "
                              "(use slides.engine: beamer for notes)")
            return ""
        self._divs.append("notes")
        try:
            with self.context("a speaker note"):
                tex = "\n\n".join(self.blocks(inner, ln0))
        finally:
            self._divs.pop()
        if tex.strip():
            self._frame_notes.append(tex)
        return ""

    # ------------------------------------------------------------ lists
    def parse_list(self, lines, i, ln0, incr=False):
        n = len(lines)
        first = LIST_RE.match(lines[i])
        indent = _indent(lines[i])
        ordered = first.group(2)[0].isdigit()
        start = 1
        if ordered:
            digits = first.group(2)[:-1].lstrip("0") or "0"
            start = int(digits) if len(digits) <= 4 else MAX_LIST_START + 1
            if start > MAX_LIST_START:
                self.warn(ln0 + i, f"list start number above {MAX_LIST_START} limited to {MAX_LIST_START}")
                start = MAX_LIST_START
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
        if self.slides:
            # enumitem is not loaded for slides: overlay spec only, start value through the counter
            opt = "[<+->]" if incr and not self.slides.handout else ""
            if ordered and start != 1:
                opt += f"\\setcounter{{enumi}}{{{start - 1}}}"
        else:
            opt = f"[start={start}]" if ordered and start != 1 else ""
        parts = [f"\\begin{{{env}}}{opt}"]
        for text_lines, subs, ln in items:
            parts.append("\\item " + _lead(_item(self.inline(" ".join(text_lines), ln))))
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
        with self.context("a table cell"):
            head = " & ".join(f"\\btxhead{{{self.inline(h, ln)}}}" for h in header) + ROW_END
            body = [" & ".join(_item(self.inline(c, ln)) if k == 0 else self.inline(c, ln)
                               for k, c in enumerate(r)) + ROW_END for r in rows]
        lab = ""
        if caption and label and not self.slides:
            self.labels.add(label)
            lab = f"\\label{{{label}}}"
        with self.context("a table caption"):
            cap = self.inline(caption, ln) if caption else None
        if self.slides:
            if label:
                self.warn(ln, f"table label #{label} ignored: slides have no numbered tables")
            if len(rows) > SLIDE_TABLE_ROWS:
                self.warn(ln, f"table with {len(rows)} rows may not fit on one slide (more than {SLIDE_TABLE_ROWS})")
            env = "tabularx" if has_x else "tabular"
            begin = f"\\begin{{tabularx}}{{\\linewidth}}{{{spec}}}" if has_x else f"\\begin{{tabular}}{{{spec}}}"
            tab = begin + f"\n\\toprule\n{head}\n\\midrule\n" + "\n".join(body) + f"\n\\bottomrule\n\\end{{{env}}}"
            capline = f"\n\\btxslidecaption{{{cap}}}" if cap else ""
            return f"\\begin{{center}}\n\\btxzebra\n{tab}{capline}\n\\end{{center}}", j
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
            self.error(ln, f"image '{src}' rejected: {problem}")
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
                elif w == "0\\linewidth":
                    self.error(ln, f"image width '{safe_repr(tok[6:], 20)}' is too small")
                else:
                    width = w
        self.images.append((ln, src, bool(alt and alt.strip())))
        opts = f"width={width}"
        if self.slides:
            opts += f",height={SLIDE_IMG_HEIGHT},keepaspectratio"   # always fit inside the slide
        if alt and alt.strip():
            opts += f",alt={{{self.alt_text(alt)}}}"
        if self.slides:
            if label:
                self.warn(ln, f"figure label #{label} ignored: slides have no numbered figures")
            with self.context("a figure caption"):
                cap = f"\\btxslidecaption{{{self.inline(caption, ln)}}}\n" if caption.strip() else ""
            return f"\\begin{{center}}\n\\includegraphics[{opts}]{{{src}}}\n{cap}\\end{{center}}"
        lab = ""
        if label:
            self.labels.add(label)
            lab = f"\\label{{{label}}}"
        if caption.strip():
            self.captioned_figs += 1
        with self.context("a figure caption"):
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
        text = re.sub(r"<(https?://[^>\s<]{1,2000}|mailto:[^>\s<]{1,2000})>",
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
        text = re.sub(r'\[([^\[\]]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)', link, text)
        if re.search(r"\]\(https?://", text):
            self.warn(ln, "markdown link not converted (nested brackets or spaces in the link?); left as text")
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

        # [[Ctrl+C]] / [[File > Open]] (manual only), after links and URLs are protected; an invalid token
        # stays plain text and goes through the normal escaping below (never stashed raw)
        if self.kbd and not self.slides:
            def kbd_sub(m):
                tex = self.kbd_menu(m, ln)
                return m.group(0) if tex is None else stash(tex)
            text = KBD_RE.sub(kbd_sub, text)

        if "{>>" in text:
            text = self._todo_pass(text, ln, stash)

        def fin(t):
            """Expand placeholders inside a citation note (so a ']' can be detected and braced)."""
            for _ in range(4):
                if "\x00" not in t:
                    break
                t = re.sub(r"\x00(\d+)\x00", lambda mm: ph[int(mm.group(1))], t)
            return t

        # footnotes: text[^id] with a '[^id]: text' definition line
        def in_cite_bracket(s, a, b):
            # Heuristic only: nearest '[' within 2000 chars before and ']' within 2000 after, with an '@'
            # in between. It can misjudge nested or unbalanced brackets and very long bracketed spans.
            o = s.rfind("[", max(0, a - 2000), a)
            if o < 0 or "]" in s[o:a]:
                return False
            c = s.find("]", b, b + 2000)
            return c >= 0 and "@" in s[o:c]

        def footnote(m):
            fid = m.group(1)
            if self._in_footnote or fid not in self.footnote_defs:
                self.warn(ln, f"footnote [^{fid}] is "
                              + ("nested inside a footnote" if fid in self.footnote_defs else "not defined")
                              + "; left as text")
                return m.group(0)
            where = self._ctx[-1] if self._ctx else (
                "a citation locator" if in_cite_bracket(m.string, m.start(), m.end()) else None)
            if where:
                self._used_footnotes.add(fid)
                self.warn(ln, f"footnote [^{fid}] inside {where} is not supported (it would break the TeX); "
                              "left as text, move the reference to a normal paragraph")
                return m.group(0)
            self.footnote_uses += 1
            self._used_footnotes.add(fid)
            if self.footnote_uses > MAX_FOOTNOTES:
                if self.footnote_uses == MAX_FOOTNOTES + 1:
                    self.error(ln, f"too many footnotes (at most {MAX_FOOTNOTES})")
                return ""
            body = self._fn_cache.get(fid)
            if body is None:
                self._in_footnote = True
                try:
                    body = self.inline(self.footnote_defs[fid][1], ln).replace(PARA, "\\par ")
                finally:
                    self._in_footnote = False
                self._fn_cache[fid] = body
            self._fn_bytes += len(body)
            if self._fn_bytes > MAX_FN_BYTES:
                if not self._fn_over:
                    self._fn_over = True
                    self.error(ln, f"footnotes expand to more than {MAX_FN_BYTES} bytes in total; "
                                            "reduce repeated references or footnote size")
                return ""
            return stash("\\footnote{" + body + "}")
        text = FN_REF_RE.sub(footnote, text)

        # citations [@a; @b], [see @a, p. 4], [-@a]  (linear scan, no backtracking regex)
        def parse_item(raw):
            raw = raw.strip()
            if len(raw) > MAX_CITE_ITEM:
                return "long"
            head, at, rest = raw.partition("@")
            if not at:
                return None
            sup = head.endswith("-")
            if sup:
                head = head[:-1]
            if head and not head[-1].isspace():
                return None
            keypart, comma, loc = rest.partition(",")
            key, loc = keypart.rstrip(), loc.strip()
            if not KEY_FULL_RE.fullmatch(key) or (comma and not loc):
                return None
            return head.strip(), sup, key, loc

        def xref_prefix(key):
            prefix = key.split(":")[0]
            return prefix if ":" in key and prefix.lower() in XREF_PREFIXES else None

        def cite(group, nxt):
            items = []
            for raw in group.split(";"):
                it = parse_item(raw)
                if it == "long":
                    self.warn(ln, f"citation item longer than {MAX_CITE_ITEM} characters; left as text")
                    return None
                if it is None:
                    if all(i > 0 and (group[i - 1].isalnum() or group[i - 1] == "_")
                           for i, ch in enumerate(group) if ch == "@"):
                        return None   # email shape ([contact: x@y.org]): not a citation attempt
                    self.warn(ln, "bracket contains '@' but is not a valid citation "
                                  f"(use [@key], [@a; @b], [see @key, p. 4]); left as text: {safe_repr(group, 40)}")
                    return None
                items.append(it)
            xr = [xref_prefix(it[2]) for it in items]
            if any(xr):
                if not all(xr):
                    self.warn(ln, "bracket mixes cross-references (@fig:/@tbl:/...) and citations; left as text")
                    return None
                parts = []
                for (pre, _sup, key, loc), prefix in zip(items, xr):
                    label = prefix.lower() + key[len(prefix):]
                    self.refs.append((ln, label))
                    t = ("\\Cref{" if prefix[0].isupper() else "\\cref{") + label + "}"
                    if pre:
                        t = fin(self.note(pre)) + " " + t
                    if loc:
                        t += ", " + fin(self.note(loc))
                    parts.append(t)
                return stash("; ".join(parts))
            bib, reqs = [], []
            for pre, sup, key, loc in items:
                if self.srs is not None and ID_RE.fullmatch(key) and not (pre or loc or sup):
                    reqs.append(self.req_ref(key, ln, paren=True))
                    continue
                self.cites.append((ln, key))
                bib.append((key, fin(self.note(pre)), fin(self.note(loc)), sup))
            if not bib:
                return stash(", ".join(reqs))
            if len(bib) == 1:
                key, pre, loc, sup = bib[0]
                outp = "\\parencite" + ("*" if sup else "") + self.notes(pre, loc) + "{" + key + "}"
            elif not any(pre or loc or sup for _k, pre, loc, sup in bib):
                outp = "\\parencite{" + ",".join(b[0] for b in bib) + "}"
            else:
                if any(b[3] for b in bib):
                    self.warn(ln, "'-@key' (year only) is supported for a single citation only; ignored here")
                outp = "\\parencites" + "".join(self.notes(pre, loc) + "{" + k + "}" for k, pre, loc, _s in bib)
                if nxt in ("[", "{", "("):   # a multicite command would swallow a following argument
                    outp += "{}"
            if reqs:
                outp = ", ".join(reqs) + ", " + outp
            return stash(outp)

        pieces, last, opened = [], 0, -1
        for bm in BRACKET_RE.finditer(text):
            if bm.group() == "[":
                opened = bm.start()
                continue
            if opened >= 0 and "@" in text[opened + 1:bm.start()]:
                pieces.append(text[last:opened])
                r = cite(text[opened + 1:bm.start()], text[bm.end():bm.end() + 1])
                pieces.append(text[opened:bm.end()] if r is None else r)
                last = bm.end()
            opened = -1
        pieces.append(text[last:])
        text = "".join(pieces)

        # bare @key [loc]: cross refs or textcite ('@' after a word char, '/' or ':' is not a citation)
        def bare(m):
            key, locm, loc = m.group(1), m.group(2) or "", m.group(3)
            if self.srs is not None and ID_RE.fullmatch(key):
                return stash(self.req_ref(key, ln)) + locm
            prefix = key.split(":")[0]
            if ":" in key and prefix.lower() in XREF_PREFIXES:
                label = prefix.lower() + key[len(prefix):]
                self.refs.append((ln, label))
                return stash(("\\Cref{" if prefix[0].isupper() else "\\cref{") + label + "}") + locm
            self.cites.append((ln, key))
            if locm and LOCATOR_RE.match(loc.strip()):
                return stash("\\textcite" + self.notes("", fin(self.note(loc))) + "{" + key + "}")
            return stash("\\textcite{" + key + "}") + locm
        text = re.sub(r"(?<![\w@.\\/:])@(" + BARE_KEY_RE + r")(\s*\[([^\[\]@]*)\])?", bare, text)

        text = escape(text)
        text = re.sub(r"\*\*(?=\S)(.{1,500}?)(?<=\S)\*\*", r"\\textbf{\1}", text, flags=re.S)
        text = re.sub(r"(?<![*\w])\*(?=[^\s*])(.{1,500}?)(?<=[^\s*])\*(?!\*)", r"\\emph{\1}", text, flags=re.S)
        text = re.sub(r'(?<![\w\\])"([^"\n]+)"', r"\\enquote{\1}", text)
        text = re.sub(r"\x01(\d+)\x02",
                      lambda m: links[int(m.group(1))] or "{", text)
        text = text.replace("\x03", "}")
        for _ in range(4):
            if "\x00" not in text:
                break
            text = re.sub(r"\x00(\d+)\x00", lambda m: ph[int(m.group(1))], text)
        return text

    @staticmethod
    def note(text):
        """Escaped citation pre/post note: 'p. 4' -> 'p.~4', '3-5' -> '3--5'."""
        if not text:
            return ""
        t = escape(re.sub(r"\s+", " ", text.strip()))
        t = NOTE_MARK_RE.sub(r"\1.~", t)
        t = re.sub(r"§\s+", "§~", t)
        return re.sub(r"(?<=\d)\s*[-–]\s*(?=\d)", "--", t)

    @staticmethod
    def _opt(t):
        """Optional argument; braces protect a ']' inside the note."""
        return "[{" + t + "}]" if "]" in t else "[" + t + "]"

    @classmethod
    def notes(cls, pre, loc):
        if pre:
            return cls._opt(pre) + cls._opt(loc)
        return cls._opt(loc) if loc else ""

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


def todo_warnings(results):
    """Draft warning when {>> note <<} todo notes remain (results is the [(rel, converter, tex)] list)."""
    n = sum(c.todo_count for _r, c, _t in results)
    return [f"{n} todo note{'s' if n != 1 else ''} remain (draft)"] if n else []


def float_list_warnings(lof, lot, results):
    """Warnings for lof/lot set to true while the document has nothing captioned to list.

    results is the [(rel, converter, tex)] list from srs.convert_all."""
    out = []
    figs = sum(c.captioned_figs for _r, c, _t in results) + sum(
        any("\\begin{figure" in b for b in c.raw_latex) for _r, c, _t in results)
    tabs = sum(sum(1 for _ln, cap in c.tables if cap) for _r, c, _t in results) + sum(
        any("\\begin{table" in b or "\\begin{longtable" in b for b in c.raw_latex) for _r, c, _t in results)
    if lof and not figs:
        out.append("lof is true but the document has no captioned figures; the list of figures will be empty")
    if lot and not tabs:
        out.append("lot is true but the document has no captioned tables; the list of tables will be empty")
    return out
