"""Load and validate document.yaml, defaults, palette data."""
from __future__ import annotations

import datetime
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import safe
from .paths import path_problem
from .safe import SafeYamlError, as_text, safe_repr

# Keep in sync with assets/tex/beautifullytex.sty AND assets/tex/beautifullyslides.sty (hex without '#');
# tests/test_slides.py checks both files against this table.
PALETTES = {
    "ocean":  {"primary": "0B3C7A", "secondary": "0F766E", "accent": "B05108",
               "surface": "EAF2FB", "text": "111827", "muted": "4B5563"},
    "ember":  {"primary": "9A3412", "secondary": "B91C1C", "accent": "0F766E",
               "surface": "FFF3EA", "text": "1C1917", "muted": "57534E"},
    "forest": {"primary": "14532D", "secondary": "3F6212", "accent": "9A3412",
               "surface": "EAF6EE", "text": "111827", "muted": "4B5563"},
    "violet": {"primary": "5B21B6", "secondary": "7E22CE", "accent": "BE185D",
               "surface": "F3EFFC", "text": "1F1B2E", "muted": "4B5563"},
    "mono":   {"primary": "1F2937", "secondary": "374151", "accent": "666D7A",
               "surface": "F3F4F6", "text": "111827", "muted": "4B5563"},
}
FONTS = ["plex", "source", "libertinus"]
COMPLIANCE = ["accessible", "archival", "none"]
LANGS = {"en": "en-US", "es": "es-ES"}
TYPES = ["report", "srs", "paper", "slides", "book", "manual", "cv"]
PAPER_FORMATS = ["ieee", "apa"]
APA_VARIANTS = ["professional", "student"]
SLIDES_ENGINES = ["ltx-talk", "beamer"]
SLIDES_ASPECTS = ["16:9", "4:3"]
SLIDES_NOTES = ["none", "show", "only"]
SLIDES_KEYS = {"engine", "aspect", "section_slides", "progress", "handout", "notes", "closing"}
MAX_CLOSING = 120
ORCID_RE = re.compile(r"[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9X]")


def orcid_checksum_ok(orcid: str) -> bool:
    """ISO 7064 mod 11-2 check digit of a (well-formed) ORCID iD."""
    digits = orcid.replace("-", "")
    total = 0
    for ch in digits[:15]:
        total = (total + int(ch)) * 2
    check = (12 - total % 11) % 11
    return digits[15] == ("X" if check == 10 else str(check))
CITE_STYLE_RE = re.compile(r"[a-z0-9-]{1,40}")
PAPER_KEYS = {"format", "columns", "apa_variant", "running_head", "course", "instructor",
              "due_date", "author_note"}
APA_ONLY_KEYS = ["apa_variant", "running_head", "course", "instructor", "due_date", "author_note"]
KNOWN_KEYS = {"type", "title", "subtitle", "authors", "date", "version", "lang",
              "abstract", "keywords", "subject", "palette", "fonts", "compliance",
              "citations", "toc", "sections", "appendices", "paper", "slides", "book", "cv",
              "lof", "lot", "packages", "todos", "requirements", "doc_status", "revisions", "approvals", "glossary", "id_prefixes"}
SRS_ONLY = ["requirements", "doc_status", "revisions", "approvals", "glossary", "id_prefixes"]
LOF_LOT_TYPES = ("report", "srs", "book", "manual")
APPENDIX_TYPES = ("report", "paper", "book", "manual")
BOOK_KEYS = {"twoside", "dedication", "preface"}
# extra LaTeX packages (document.yaml `packages:`): closed allowlist with the option keys each accepts
SIZE_NAMES = ("tiny", "scriptsize", "footnotesize", "small", "normalsize", "large")
COLOR_RE = re.compile(r"[A-Za-z]{1,20}(?:!\d{1,3}(?:!?[A-Za-z]{1,20})?)?")   # name, name!NN, name!NN!name
VERSION_RE = re.compile(r"[0-9]{1,2}")
# option key -> kind: flag (bool only), color, size (a font-size name, rendered as \tiny ...), version
PACKAGE_OPTIONS = {
    "todonotes": {"color": "color", "textcolor": "color", "bordercolor": "color", "linecolor": "color",
                  "textsize": "size", "size": "size", "disable": "flag",
                  "colorinlistoftodos": "flag", "prependcaption": "flag"},
    "cancel": {},
    "lua-ul": {},
    "mhchem": {"version": "version"},
}
_VALUE_PATTERNS = {"color": COLOR_RE.pattern, "size": r"\\(?:" + "|".join(SIZE_NAMES) + ")",
                   "version": VERSION_RE.pattern}
MAX_PKG_INT = 10 ** 6
MAX_PACKAGES = 10
PKG_NAME_RE = re.compile(r"[A-Za-z0-9-]{1,40}")
PKG_VALUE_RE = re.compile(r"[A-Za-z0-9.-]{1,40}")
MAX_PARTS = 50
MAX_PART_TITLE = 200
MAX_DEDICATION = 500
CV_KEYS = {"name", "headline", "contact", "publications"}
CV_CONTACT_KEYS = ["email", "phone", "website", "location", "linkedin", "github", "orcid"]
MAX_CV_NAME = 120
MAX_CV_HEADLINE = 200
# strict e-mail shape (also used by build.py for author e-mails); inputs are length-capped before matching
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"[+0-9 ()./-]{3,30}")
USERNAME_RE = re.compile(r"[A-Za-z0-9-]{1,100}")
WEBSITE_RE = re.compile(r'''https?://[^\s"'{}\\^|<>`]+''')


def doc_class_for(cfg) -> str:
    """LaTeX document class of a project: article (paper, cv), book, else report."""
    if cfg.type in ("paper", "cv"):
        return "article"
    return "book" if cfg.type == "book" else "report"


class ConfigError(Exception):
    pass


def read_source(path: Path) -> str:
    """Read a UTF-8 text file (BOM tolerated, at most 1 MB); raise ConfigError with file and reason."""
    path = Path(path)
    try:
        if os.stat(path).st_size > safe.MAX_FILE_BYTES:
            raise ConfigError(f"{path}: larger than {safe.MAX_FILE_BYTES // 1_000_000} MB, refusing to read")
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as e:
        raise ConfigError(f"{path}: not valid UTF-8 ({e.reason} at byte {e.start})")
    except OSError as e:
        raise ConfigError(f"{path}: cannot read ({e.strerror or e})")


def load_yaml_file(path: Path):
    """Read and parse a YAML file with the restricted loader; raise ConfigError."""
    text = read_source(path)
    try:
        return safe.load_yaml(text)
    except SafeYamlError as e:
        raise ConfigError(f"{path}: {e}")


def contrast(hex_a: str, hex_b: str) -> float:
    a, b = sorted((luminance(hex_a), luminance(hex_b)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def luminance(hex6: str) -> float:
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex6[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast_white(hex6: str) -> float:
    return 1.05 / (luminance(hex6) + 0.05)


@dataclass
class Config:
    root: Path
    type: str = "report"
    title: str = ""
    subtitle: str = ""
    authors: list = field(default_factory=list)
    date: str = ""
    version: str = ""
    lang: str = "en"
    abstract: str = ""
    keywords: list = field(default_factory=list)
    subject: str = ""
    palette: str = "ocean"
    fonts: str = "plex"
    compliance: str = "accessible"
    citation_style: str = "ieee"
    citation_sorting: str = "none"
    bib: str = ""
    toc: bool = True
    lof: bool = False
    lot: bool = False
    sections: list = field(default_factory=list)
    parts: list = field(default_factory=list)       # book: (index of the section it precedes, title)
    appendices: list = field(default_factory=list)
    # book only
    twoside: bool = False
    dedication: str = ""
    preface: str = ""
    preface_file: str = ""         # set by the build: converted preface (build/content/...)
    # cv only
    cv_name: str = ""
    cv_headline: str = ""
    cv_contact: dict = field(default_factory=dict)
    publications: bool = False
    # extra packages: [(name, [(option, True | value)])]; todos prints \listoftodos (needs todonotes)
    packages: list = field(default_factory=list)
    todos: bool = False
    # slides only
    engine: str = "ltx-talk"
    aspect: str = "16:9"
    section_slides: bool = True
    progress: bool = True
    handout: bool = False
    notes: str = "none"
    closing: str | None = None     # None: default text for the language; "": no closing slide
    cites_used: bool = False       # set by the build/check after converting (slides: References slide)
    # paper only
    paper_format: str = "ieee"
    columns: int = 2
    apa_variant: str = "professional"
    running_head: str = ""
    course: str = ""
    instructor: str = ""
    due_date: str = ""
    author_note: str = ""
    # srs only
    requirements: list = field(default_factory=list)
    doc_status: str = ""
    revisions: list = field(default_factory=list)
    approvals: list = field(default_factory=list)
    glossary: dict = field(default_factory=dict)
    id_prefixes: dict = field(default_factory=dict)
    # diagnostics
    warnings: list = field(default_factory=list)

    @property
    def lang_tag(self):
        return LANGS[self.lang]


def _err(path, key, msg):
    raise ConfigError(f"{path}: key '{key}': {msg}")


def _text(path, key, v):
    try:
        return as_text(v, key)
    except SafeYamlError as e:
        raise ConfigError(f"{path}: key '{key}': {e}")


def _str(path, data, key, default="", required=False):
    v = data.get(key, default)
    if v is None:
        v = default
    s = _text(path, key, v)
    if required and not s.strip():
        _err(path, key, "is required")
    return s


def _date_text(path, key, v):
    """Text for a date field; YAML dates (2026-01-31) become ISO strings."""
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.strftime("%Y-%m-%d")
    return _text(path, key, v)


def _md_list(path, project, key, items):
    if not isinstance(items, list) or len(items) > 200:
        _err(path, key, "must be a list (at most 200) of markdown paths")
    out = []
    for s in items:
        s = _text(path, key, s)
        prob = path_problem(project, s, {"md"})
        if prob:
            _err(path, key, f"'{safe_repr(s, 40)}': {prob}")
        if not (project / s).is_file():
            _err(path, key, f"file '{safe_repr(s, 40)}' not found")
        out.append(s)
    return out


def _md_one(path, project, key, s):
    """One markdown path inside the project (validated like a section); returns the text."""
    s = _text(path, key, s).strip()
    prob = path_problem(project, s, {"md"})
    if prob:
        _err(path, key, f"'{safe_repr(s, 40)}': {prob}")
    if not (project / s).is_file():
        _err(path, key, f"file '{safe_repr(s, 40)}' not found")
    return s


def _same_file(project, a, b):
    """True when two project-relative paths name the same file (resolved, case-folded for Windows)."""
    def norm(p):
        s = os.path.normcase(str((project / p).resolve()))
        return s.casefold() if os.name == "nt" else s
    return norm(a) == norm(b)


def _split_parts(path, items):
    """book: sections entries are paths or {part: "Title"}; returns (paths, [(index, title)])."""
    if not isinstance(items, list) or len(items) > 200 + MAX_PARTS:
        _err(path, "sections", "must be a list (at most 200 paths and 50 parts) of markdown paths or {part: Title}")
    files, parts = [], []
    for it in items:
        if not isinstance(it, dict):
            files.append(it)
            continue
        if set(it) != {"part"}:
            _err(path, "sections", "a mapping entry must be exactly {part: \"Title\"}")
        if len(parts) >= MAX_PARTS:
            _err(path, "sections", f"at most {MAX_PARTS} parts")
        title = _text(path, "sections.part", it["part"]).strip()
        if not title or len(title) > MAX_PART_TITLE:
            _err(path, "sections.part", f"title must be 1-{MAX_PART_TITLE} characters")
        parts.append((len(files), title))
    for k, (idx, title) in enumerate(parts):   # adjacent or trailing part: it is empty
        if (parts[k + 1][0] if k + 1 < len(parts) else len(files)) == idx:
            _err(path, "sections", f"part '{safe_repr(title, 40)}' has no section after it; "
                                   "each {part: Title} must be followed by at least one section")
    return files, parts


def _load_book(c, data, path, project):
    b = data.get("book") or {}
    if not isinstance(b, dict):
        _err(path, "book", "must be a mapping {twoside, dedication, preface}")
    unknown = sorted(safe_repr(k, 30) for k in set(b) - BOOK_KEYS)
    if unknown:
        _err(path, "book", f"unknown key(s): {', '.join(unknown)}. Valid: {', '.join(sorted(BOOK_KEYS))}")
    tw = b.get("twoside")
    if tw is not None and not isinstance(tw, bool):
        _err(path, "book.twoside", "must be true or false")
    c.twoside = bool(tw)
    c.dedication = _text(path, "book.dedication", b.get("dedication")).strip()
    if len(c.dedication) > MAX_DEDICATION:
        _err(path, "book.dedication", f"must be at most {MAX_DEDICATION} characters")
    if b.get("preface") not in (None, ""):
        c.preface = _md_one(path, project, "book.preface", b["preface"])


def _cv_contact(path, ct):
    if not isinstance(ct, dict):
        _err(path, "cv.contact", f"must be a mapping with keys {', '.join(CV_CONTACT_KEYS)}")
    unknown = sorted(safe_repr(k, 30) for k in set(ct) - set(CV_CONTACT_KEYS))
    if unknown:
        _err(path, "cv.contact", f"unknown key(s): {', '.join(unknown)}. Valid: {', '.join(CV_CONTACT_KEYS)}")
    out = {}
    for key in CV_CONTACT_KEYS:
        v = _text(path, f"cv.contact.{key}", ct.get(key)).strip()
        if not v:
            continue
        k = f"cv.contact.{key}"
        if key == "email":
            ok = len(v) <= 120 and EMAIL_RE.fullmatch(v)
            hint = "must be a valid e-mail address (at most 120 characters)"
        elif key == "phone":
            ok = PHONE_RE.fullmatch(v)
            hint = "must be 3-30 characters of digits, spaces and + ( ) . / -"
        elif key == "website":
            ok = len(v) <= 200 and WEBSITE_RE.fullmatch(v)
            hint = "must be an http(s):// URL of at most 200 characters without spaces, quotes, braces or backslashes"
        elif key == "location":
            ok = len(v) <= 100
            hint = "must be at most 100 characters"
        elif key in ("linkedin", "github"):
            ok = USERNAME_RE.fullmatch(v)
            hint = "must be a user name (letters, digits and '-', at most 100), not a URL"
        else:   # orcid
            ok = ORCID_RE.fullmatch(v) and orcid_checksum_ok(v)
            hint = "must be a valid ORCID iD (0000-0000-0000-000X)"
        if not ok:
            _err(path, k, f"'{safe_repr(v, 40)}' invalid; {hint}")
        out[key] = v
    return out


def _load_cv(c, data, path):
    cv = data.get("cv")
    if not isinstance(cv, dict):
        _err(path, "cv", "is required for type cv: a mapping {name, headline, contact, publications}")
    if "photo" in cv:
        _err(path, "cv.photo", "photos are not supported")
    unknown = sorted(safe_repr(k, 30) for k in set(cv) - CV_KEYS)
    if unknown:
        _err(path, "cv", f"unknown key(s): {', '.join(unknown)}. Valid: {', '.join(sorted(CV_KEYS))}")
    c.cv_name = _text(path, "cv.name", cv.get("name")).strip()
    if not c.cv_name:
        _err(path, "cv.name", "is required")
    if len(c.cv_name) > MAX_CV_NAME:
        _err(path, "cv.name", f"must be at most {MAX_CV_NAME} characters")
    c.cv_headline = _text(path, "cv.headline", cv.get("headline")).strip()
    if len(c.cv_headline) > MAX_CV_HEADLINE:
        _err(path, "cv.headline", f"must be at most {MAX_CV_HEADLINE} characters")
    c.cv_contact = _cv_contact(path, cv.get("contact") or {})
    pub = cv.get("publications")
    if pub is not None and not isinstance(pub, bool):
        _err(path, "cv.publications", "must be true or false")
    c.publications = bool(pub)
    if data.get("authors"):
        c.warnings.append("authors is ignored for type cv; the PDF author is cv.name")
    if c.title and c.title != c.cv_name:
        c.warnings.append("title is ignored for type cv; the PDF title is cv.name")
    for key in ("abstract", "subtitle", "version"):
        if data.get(key):
            c.warnings.append(f"{key} is not used in a cv")
    # pdftitle / pdfauthor / output file name all come from the name
    c.title = c.cv_name
    c.authors = [{"name": c.cv_name, "email": "", "affiliations": [], "affiliation": "",
                  "orcid": "", "corresponding": False}]


def _load_paper(c, data, path):
    p = data.get("paper") or {}
    if not isinstance(p, dict):
        _err(path, "paper", "must be a mapping {format, columns, apa_variant, ...}")
    unknown = sorted(safe_repr(k, 30) for k in set(p) - PAPER_KEYS)
    if unknown:
        _err(path, "paper", f"unknown key(s): {', '.join(unknown)}. Valid: {', '.join(sorted(PAPER_KEYS))}")
    fmt = _text(path, "paper.format", p.get("format")) or "ieee"
    if fmt not in PAPER_FORMATS:
        _err(path, "paper.format", f"'{safe_repr(fmt, 30)}' invalid; options: {', '.join(PAPER_FORMATS)}")
    c.paper_format = fmt
    cols = p.get("columns")
    if cols is None:
        cols = 2 if fmt == "ieee" else 1
    if isinstance(cols, str) and cols.strip() in ("1", "2"):
        cols = int(cols)
    if isinstance(cols, bool) or not isinstance(cols, int) or cols not in (1, 2):
        _err(path, "paper.columns", f"'{safe_repr(cols, 30)}' invalid; options: 1, 2")
    c.columns = cols
    variant = _text(path, "paper.apa_variant", p.get("apa_variant")) or "professional"
    if variant not in APA_VARIANTS:
        _err(path, "paper.apa_variant", f"'{safe_repr(variant, 30)}' invalid; options: {', '.join(APA_VARIANTS)}")
    c.apa_variant = variant
    if fmt != "apa":
        for k in APA_ONLY_KEYS:
            if p.get(k) not in (None, ""):
                _err(path, f"paper.{k}", "is only valid with paper.format apa")
    c.running_head = _text(path, "paper.running_head", p.get("running_head")).strip()
    if len(c.running_head) > 50:
        _err(path, "paper.running_head", "must be at most 50 characters")
    c.course = _text(path, "paper.course", p.get("course")).strip()
    c.instructor = _text(path, "paper.instructor", p.get("instructor")).strip()
    due = p.get("due_date")
    if due is not None:
        due = _date_text(path, "paper.due_date", due).strip()
        if due.lower() == "today":
            due = datetime.date.today().isoformat()
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", due):
            try:
                datetime.date.fromisoformat(due)
            except ValueError:
                _err(path, "paper.due_date", f"'{safe_repr(due, 30)}' is not a valid date")
        elif due:
            _err(path, "paper.due_date", f"'{safe_repr(due, 30)}' invalid; use today or YYYY-MM-DD")
        c.due_date = due
    c.author_note = _text(path, "paper.author_note", p.get("author_note")).strip()
    if fmt == "apa":
        if variant == "student" and c.running_head:
            c.warnings.append("paper.running_head is ignored for the student variant")
        if variant == "professional" and (c.course or c.instructor or c.due_date):
            c.warnings.append("paper.course/instructor/due_date are only used by the student variant")
        if variant == "student" and c.author_note:
            c.warnings.append("paper.author_note is only used by the professional variant")
        if variant == "student" and any(a["orcid"] or a["email"] or a["corresponding"] for a in c.authors):
            c.warnings.append("authors' orcid/email/corresponding are ignored for the APA student variant")
        if sum(1 for a in c.authors if a["corresponding"]) > 1:
            c.warnings.append("more than one corresponding author in an APA paper; only the first is used")


def package_pattern(name) -> str:
    """Regex source matching exactly the preamble lines package_line can produce for an allowlisted package."""
    alts = [re.escape(k) if kind == "flag" else re.escape(k) + "=" + _VALUE_PATTERNS[kind]
            for k, kind in PACKAGE_OPTIONS[name].items()]
    opt = "(?:" + "|".join(alts) + ")"
    body = r"(?:\[" + opt + "(?:," + opt + r")*\])?" if alts else ""
    return r"usepackage" + body + r"\{" + re.escape(name) + r"\}"


def package_line(name, opts) -> str:
    """The preamble line for one validated package: usepackage[key=value,flag]{name} (false options omitted)."""
    kinds = PACKAGE_OPTIONS.get(name, {})
    parts = []
    for k, v in opts:
        if v is False:
            continue
        if v is True:
            parts.append(k)
        else:
            parts.append(f"{k}=" + ("\\" if kinds.get(k) == "size" else "") + str(v))
    return "\\usepackage" + (f"[{','.join(parts)}]" if parts else "") + "{" + name + "}"


def _pk_text(path, key, v):
    """Text for a package name/option: control characters are rejected, not stripped."""
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in v):
        _err(path, key, "contains control characters")
    return v.strip()


def _load_packages(c, data, path, allow_unsafe):
    """Validate packages: (closed allowlist, per-package option keys) and todos: into c.packages / c.todos."""
    pk = data.get("packages")
    if pk is None:
        pk = []
    if not isinstance(pk, list) or len(pk) > MAX_PACKAGES:
        _err(path, "packages", f"must be a list (at most {MAX_PACKAGES}) of package names or "
                               "{name: {option: value}}; allowed: " + ", ".join(PACKAGE_OPTIONS))
    seen = set()
    for item in pk:
        if isinstance(item, dict):
            if len(item) != 1:
                _err(path, "packages", "a mapping entry must have exactly one key: {name: {option: value}}")
            (name, opts), = item.items()
        else:
            name, opts = item, None
        if not isinstance(name, str):
            _err(path, "packages", "each entry must be a package name or {name: {option: value}}")
        name = _pk_text(path, "packages", name)
        if not PKG_NAME_RE.fullmatch(name):
            _err(path, "packages", f"'{safe_repr(name, 40)}' is not a valid package name (1-40 letters, digits, '-')")
        if name in seen:
            _err(path, "packages", f"'{name}' is listed twice")
        seen.add(name)
        known = name in PACKAGE_OPTIONS
        if not known:
            if not allow_unsafe:
                _err(path, "packages", f"'{name}' is not allowed; options: {', '.join(PACKAGE_OPTIONS)} "
                                       "(or build with --allow-unsafe-tex for a project you trust)")
            c.warnings.append(f"package '{name}' is not on the allowlist; loaded because of --allow-unsafe-tex")
        if opts is None:
            opts = {}
        if not isinstance(opts, dict) or len(opts) > 20:
            _err(path, f"packages.{name}", "options must be a mapping {option: value} (at most 20)")
        out = []
        for k, v in opts.items():
            if not isinstance(k, str):
                _err(path, f"packages.{name}", "option names must be text")
            k = _pk_text(path, f"packages.{name}", k)
            where = f"packages.{name}.{safe_repr(k, 30)}"
            kind = PACKAGE_OPTIONS[name].get(k) if known else None
            if known and kind is None:
                valid = ", ".join(sorted(PACKAGE_OPTIONS[name])) or "none"
                _err(path, f"packages.{name}", f"unknown option '{safe_repr(k, 30)}'; valid: {valid}")
            if not known and not PKG_VALUE_RE.fullmatch(k):
                _err(path, f"packages.{name}", f"option name '{safe_repr(k, 30)}' invalid")
            if isinstance(v, bool):
                pass
            elif isinstance(v, int) and abs(v) <= MAX_PKG_INT:
                v = str(v)
            elif isinstance(v, str):
                v = _pk_text(path, where, v)
            else:
                _err(path, where, "must be true, false, a short text or a small integer")
            if kind == "flag" and not isinstance(v, bool):
                _err(path, where, "must be true or false")
            if kind != "flag" and isinstance(v, bool) and known:
                _err(path, where, "needs a value, not true/false")
            if not isinstance(v, bool):
                if kind == "color":
                    ok, hint = COLOR_RE.fullmatch(v), "a color name, optionally mixed: red, red!20, red!20!blue"
                elif kind == "size":
                    ok, hint = v in SIZE_NAMES, "one of " + ", ".join(SIZE_NAMES)
                elif kind == "version":
                    ok, hint = VERSION_RE.fullmatch(v), "a version number such as 4"
                else:
                    ok, hint = PKG_VALUE_RE.fullmatch(v), "1-40 letters, digits, '.' and '-'"
                if not ok:
                    _err(path, where, f"'{safe_repr(v, 40)}' invalid; use {hint}")
            out.append((k, v))
        c.packages.append((name, out))
    todos = data.get("todos")
    if todos is not None and not isinstance(todos, bool):
        _err(path, "todos", "must be true or false")
    c.todos = bool(todos)
    if c.todos and "todonotes" not in seen:
        _err(path, "todos", "needs the todonotes package: add it to packages")
    if c.todos and c.type in ("slides", "cv"):
        c.todos = False
        c.warnings.append(f"todos is ignored for type {c.type} (no list of todos)")
    if "todonotes" in seen and c.compliance == "accessible":
        c.warnings.append("todonotes output (TikZ) may not be fully tagged for PDF/UA; use it for drafts "
                          "and remove it before the final accessible build")


def _slides_bool(path, s, key, default):
    v = s.get(key)
    if v is None:
        return default
    if not isinstance(v, bool):
        _err(path, f"slides.{key}", "must be true or false")
    return v


def _load_slides(c, data, path):
    """Parse the slides: mapping (type slides only); sets engine/aspect/... on c."""
    s = data.get("slides") or {}
    if not isinstance(s, dict):
        _err(path, "slides", "must be a mapping {engine, aspect, section_slides, progress, handout, notes, closing}")
    unknown = sorted(safe_repr(k, 30) for k in set(s) - SLIDES_KEYS)
    if unknown:
        _err(path, "slides", f"unknown key(s): {', '.join(unknown)}. Valid: {', '.join(sorted(SLIDES_KEYS))}")
    for key, options, attr in (("engine", SLIDES_ENGINES, "engine"), ("aspect", SLIDES_ASPECTS, "aspect"),
                               ("notes", SLIDES_NOTES, "notes")):
        v = s.get(key)
        if key == "aspect" and isinstance(v, int) and not isinstance(v, bool):
            # YAML 1.1 reads an unquoted 16:9 / 4:3 as base-60 ints
            if v not in (969, 243):
                _err(path, "slides.aspect", f"{v} is not a valid aspect ratio; quote the value "
                                            f"(aspect: \"16:9\"); options: {', '.join(options)}")
            v = {969: "16:9", 243: "4:3"}[v]
        v = _text(path, f"slides.{key}", v).strip() if v is not None else getattr(c, attr)
        if v not in options:
            _err(path, f"slides.{key}", f"'{safe_repr(v, 30)}' invalid; options: {', '.join(options)}")
        setattr(c, attr, v)
    c.section_slides = _slides_bool(path, s, "section_slides", True)
    c.progress = _slides_bool(path, s, "progress", True)
    c.handout = _slides_bool(path, s, "handout", False)
    if "closing" in s and s["closing"] is not None:
        c.closing = _text(path, "slides.closing", s["closing"]).strip()
        if len(c.closing) > MAX_CLOSING:
            _err(path, "slides.closing", f"must be at most {MAX_CLOSING} characters")
    if c.notes != "none" and c.engine != "beamer":
        c.warnings.append("slides.notes is only supported by engine beamer; speaker notes are dropped with ltx-talk")


def load_config(project: Path, allow_unsafe_tex: bool = False) -> Config:
    project = Path(project).resolve()
    path = project / "document.yaml"
    if not path.is_file():
        raise ConfigError(f"{path}: file not found (run scripts/new.py first?)")
    data = load_yaml_file(path)
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be a mapping")
    unknown = sorted(safe_repr(k, 30) for k in set(data) - KNOWN_KEYS)
    if unknown:
        raise ConfigError(f"{path}: unknown key(s): {', '.join(unknown)}. "
                          f"Valid: {', '.join(sorted(KNOWN_KEYS))}")
    c = Config(root=project)
    c.type = _str(path, data, "type", "report")
    if c.type not in TYPES:
        _err(path, "type", f"'{safe_repr(c.type, 30)}' not supported yet; options: {', '.join(TYPES)}")
    c.title = _str(path, data, "title", required=c.type != "cv")
    c.subtitle = _str(path, data, "subtitle")
    authors = data.get("authors") or []
    if not isinstance(authors, list) or len(authors) > 50:
        _err(path, "authors", "must be a list (at most 50) of {name, affiliation, email, orcid, corresponding}")
    for i, a in enumerate(authors):
        if isinstance(a, str):
            a = {"name": a}
        if not isinstance(a, dict):
            _err(path, f"authors[{i}]", "needs a 'name'")
        entry = {k: _text(path, f"authors[{i}].{k}", a.get(k)) for k in ("name", "email")}
        if not entry["name"].strip():
            _err(path, f"authors[{i}]", "needs a 'name'")
        aff = a.get("affiliation")
        if isinstance(aff, list):
            if len(aff) > 10:
                _err(path, f"authors[{i}].affiliation", "at most 10 affiliations per author")
            affs = [_text(path, f"authors[{i}].affiliation", x).strip() for x in aff]
        else:
            affs = [_text(path, f"authors[{i}].affiliation", aff).strip()]
        affs = list(dict.fromkeys(x for x in affs if x))
        entry["affiliations"] = affs
        entry["affiliation"] = "; ".join(affs)
        orcid = _text(path, f"authors[{i}].orcid", a.get("orcid")).strip()
        if orcid and not ORCID_RE.fullmatch(orcid):
            _err(path, f"authors[{i}].orcid", f"'{safe_repr(orcid, 30)}' invalid; expected 0000-0000-0000-000X")
        if orcid and not orcid_checksum_ok(orcid):
            _err(path, f"authors[{i}].orcid", f"'{safe_repr(orcid, 30)}' has an invalid checksum (check for a typo)")
        entry["orcid"] = orcid
        corr = a.get("corresponding", False)
        if corr is None:
            corr = False
        if not isinstance(corr, bool):
            _err(path, f"authors[{i}].corresponding", "must be true or false")
        entry["corresponding"] = corr
        c.authors.append(entry)
    d = data.get("date")
    if d is None:
        d = "today"
    if isinstance(d, (datetime.date, datetime.datetime)):
        d = d.strftime("%Y-%m-%d")
    d = _text(path, "date", d)
    c.date = datetime.date.today().isoformat() if d.strip().lower() == "today" else d
    c.version = _str(path, data, "version")
    c.lang = _str(path, data, "lang", "en")
    if c.lang not in LANGS:
        _err(path, "lang", f"'{safe_repr(c.lang, 30)}' invalid; options: {', '.join(LANGS)}")
    c.abstract = _str(path, data, "abstract").strip()
    kw = data.get("keywords") or []
    if isinstance(kw, str):
        kw = [k.strip() for k in kw.split(",") if k.strip()]
    if not isinstance(kw, list) or len(kw) > 100:
        _err(path, "keywords", "must be a list (at most 100)")
    c.keywords = [_text(path, "keywords", k) for k in kw]
    c.subject = _str(path, data, "subject")
    c.palette = _str(path, data, "palette", "ocean")
    if c.palette not in PALETTES:
        _err(path, "palette", f"'{safe_repr(c.palette, 30)}' unknown; options: {', '.join(PALETTES)}")
    c.fonts = _str(path, data, "fonts", "plex")
    if c.fonts not in FONTS:
        _err(path, "fonts", f"'{safe_repr(c.fonts, 30)}' unknown; options: {', '.join(FONTS)}")
    if c.type == "slides":
        _load_slides(c, data, path)
    elif "slides" in data:
        _err(path, "slides", "is only valid for type slides")
    if c.type == "book":
        _load_book(c, data, path, project)
    elif "book" in data:
        _err(path, "book", "is only valid for type book")
    if c.type == "cv":
        _load_cv(c, data, path)
    elif "cv" in data:
        _err(path, "cv", "is only valid for type cv")
    for key in ("lof", "lot"):
        if key not in data:
            continue
        if c.type not in LOF_LOT_TYPES:
            _err(path, key, f"is only valid for types {', '.join(LOF_LOT_TYPES[:-1])} and {LOF_LOT_TYPES[-1]}")
        v = data[key]
        if v is not None and not isinstance(v, bool):
            _err(path, key, "must be true or false")
        setattr(c, key, bool(v))
    default_compliance = "archival" if c.type == "slides" and c.engine == "beamer" else "accessible"
    c.compliance = _str(path, data, "compliance", default_compliance)
    if c.compliance not in COMPLIANCE:
        _err(path, "compliance", f"'{safe_repr(c.compliance, 30)}' unknown; options: {', '.join(COMPLIANCE)}")
    if c.type == "slides" and c.engine == "beamer" and c.compliance == "accessible":
        _err(path, "compliance", "'accessible' (tagged PDF) is not possible with slides.engine beamer, "
                                 "because the beamer class is not compatible with tagging; "
                                 "set slides.engine: ltx-talk (accessible) or compliance: archival")
    _load_packages(c, data, path, allow_unsafe_tex)
    cit = data.get("citations") or {}
    if not isinstance(cit, dict):
        _err(path, "citations", "must be a mapping {style, bib}")
    if c.type == "paper":
        _load_paper(c, data, path)
    elif "paper" in data:
        _err(path, "paper", "is only valid for type paper")
    default_style = c.paper_format if c.type == "paper" else "ieee"
    c.citation_style = _text(path, "citations.style", cit.get("style", default_style)) or default_style
    if not CITE_STYLE_RE.fullmatch(c.citation_style):
        _err(path, "citations.style",
             f"'{safe_repr(c.citation_style, 30)}' invalid; use 1-40 lowercase letters, digits and '-'")
    if c.type == "paper" and {c.paper_format, c.citation_style} == {"ieee", "apa"}:
        c.warnings.append(f"paper.format '{c.paper_format}' with citations.style '{c.citation_style}': "
                          "the citation style does not match the paper format")
    c.citation_sorting = ("none" if c.citation_style == "ieee" or c.citation_style.startswith("numeric")
                          else "nyt")
    if c.type == "cv" and c.publications:
        c.citation_sorting = "ydnt"   # publication list: newest first
    c.bib = _text(path, "citations.bib", cit.get("bib", ""))
    if c.bib:
        prob = path_problem(project, c.bib, {"bib"})
        if prob:
            _err(path, "citations.bib", f"'{safe_repr(c.bib, 40)}': {prob}")
        if not (project / c.bib).is_file():
            _err(path, "citations.bib", f"file '{safe_repr(c.bib, 40)}' not found in {project}")
    toc = data.get("toc", c.type not in ("paper", "slides", "cv"))
    if not isinstance(toc, bool):
        _err(path, "toc", "must be true or false")
    c.toc = toc
    secs = data.get("sections")
    if secs is None:
        secs = sorted(p.relative_to(project).as_posix()
                      for p in (project / "content").glob("*.md") if p.is_file())
        if c.preface:
            secs = [x for x in secs if not _same_file(project, x, c.preface)]
    elif c.type == "book":
        secs, c.parts = _split_parts(path, secs)
    elif isinstance(secs, list) and any(isinstance(x, dict) for x in secs):
        _err(path, "sections", "{part: Title} entries are only valid for type book")
    c.sections = _md_list(path, project, "sections", secs)
    if not c.sections:
        _err(path, "sections", "no sections found (add content/*.md)")
    if c.preface and any(_same_file(project, x, c.preface) for x in c.sections):
        _err(path, "book.preface", "is also listed in sections; the preface is added automatically, remove it there")
    apps = data.get("appendices")
    if apps is not None:
        if c.type not in APPENDIX_TYPES:
            _err(path, "appendices", "is only valid for types report, paper, book and manual")
        c.appendices = _md_list(path, project, "appendices", apps)
        if c.preface and any(_same_file(project, x, c.preface) for x in c.appendices):
            _err(path, "book.preface", "is also listed in appendices; the preface is added automatically, "
                                       "remove it there")
    if c.type == "slides" and c.abstract:
        c.warnings.append("abstract is not used in slides")
    if c.type == "srs":
        _load_srs(c, data, path, project)
    else:
        for key in SRS_ONLY:
            if key == "revisions" and c.type == "manual":
                continue
            if key in data:
                _err(path, key, "is only valid for types srs and manual" if key == "revisions"
                     else "is only valid for type srs")
        if c.type == "manual":
            c.revisions = _parse_revisions(path, data)
    if c.type == "cv" and c.publications and not c.bib:
        c.warnings.append("cv.publications needs citations.bib; the publication list is skipped")
    return c


def _parse_revisions(path, data):
    """Validated revisions list [{version, date, author, changes}] (srs and manual)."""
    revs = data.get("revisions") or []
    if not isinstance(revs, list):
        _err(path, "revisions", "must be a list of {version, date, author, changes}")
    if len(revs) > safe.MAX_REVISIONS:
        _err(path, "revisions", f"at most {safe.MAX_REVISIONS} entries")
    out = []
    for i, r in enumerate(revs):
        if not isinstance(r, dict):
            _err(path, f"revisions[{i}]", "needs a 'version'")
        entry = {k: (_date_text if k == "date" else _text)(path, f"revisions[{i}].{k}", r.get(k))
                 for k in ("version", "date", "author", "changes")}
        if not entry["version"].strip():
            _err(path, f"revisions[{i}]", "needs a 'version'")
        unknown = sorted(safe_repr(k, 20) for k in set(r) - {"version", "date", "author", "changes"})
        if unknown:
            _err(path, f"revisions[{i}]", f"unknown key(s): {', '.join(unknown)}")
        out.append(entry)
    return out


def _load_srs(c, data, path, project):
    from .srs import PREFIX_RE, TYPES as REQ_TYPES

    files = data.get("requirements")
    if files is None:
        files = ["requirements.yaml"]
    if isinstance(files, str):
        files = [files]
    if not isinstance(files, list) or not files or len(files) > 20:
        _err(path, "requirements", "must be a path or a list (at most 20) of paths")
    clean = []
    for f in files:
        f = _text(path, "requirements", f)
        prob = path_problem(project, f, {"yaml", "yml"})
        if prob:
            _err(path, "requirements", f"'{safe_repr(f, 40)}': {prob}")
        if not (project / f).is_file():
            _err(path, "requirements", f"file '{safe_repr(f, 40)}' not found")
        clean.append(f)
    c.requirements = clean
    c.doc_status = _str(path, data, "doc_status")
    if len(c.doc_status) > 24:
        _err(path, "doc_status", "must be at most 24 characters")

    c.revisions = _parse_revisions(path, data)

    apps = data.get("approvals") or []
    if not isinstance(apps, list):
        _err(path, "approvals", "must be a list of {name, role}")
    if len(apps) > safe.MAX_APPROVALS:
        _err(path, "approvals", f"at most {safe.MAX_APPROVALS} entries")
    for i, a in enumerate(apps):
        if not isinstance(a, dict):
            _err(path, f"approvals[{i}]", "needs a 'name'")
        entry = {k: (_date_text if k == "date" else _text)(path, f"approvals[{i}].{k}", a.get(k))
                 for k in ("name", "role", "date")}
        if not entry["name"].strip():
            _err(path, f"approvals[{i}]", "needs a 'name'")
        unknown = sorted(safe_repr(k, 20) for k in set(a) - {"name", "role", "date"})
        if unknown:
            _err(path, f"approvals[{i}]", f"unknown key(s): {', '.join(unknown)}")
        c.approvals.append(entry)

    gl = data.get("glossary") or {}
    if not isinstance(gl, dict):
        _err(path, "glossary", "must be a mapping term -> definition")
    if len(gl) > safe.MAX_GLOSSARY:
        _err(path, "glossary", f"at most {safe.MAX_GLOSSARY} terms")
    for k, v in gl.items():
        if isinstance(k, bool):
            c.warnings.append(f"glossary: key {k} is a YAML boolean (yes/no/on/off); quote the term, e.g. 'No'")
        if isinstance(k, (dict, list)) or k is None:
            _err(path, "glossary", "terms must be text")
        term = str(k)
        definition = _text(path, f"glossary[{safe_repr(term, 30)}]", v)
        c.glossary[term] = definition

    ip = data.get("id_prefixes") or {}
    if not isinstance(ip, dict):
        _err(path, "id_prefixes", "must be a mapping type -> prefix")
    for k, v in ip.items():
        k, v = _text(path, "id_prefixes", k), _text(path, "id_prefixes", v)
        if k not in REQ_TYPES:
            _err(path, "id_prefixes", f"unknown type '{safe_repr(k, 30)}'; options: {', '.join(REQ_TYPES)}")
        if not PREFIX_RE.fullmatch(v):
            _err(path, "id_prefixes", f"prefix '{safe_repr(v, 20)}' for {k} must match [A-Z]{{2,5}}")
        c.id_prefixes[k] = v
