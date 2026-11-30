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

# Keep in sync with assets/tex/beautifullytex.sty (hex without '#').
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
TYPES = ["report", "srs"]
KNOWN_KEYS = {"type", "title", "subtitle", "authors", "date", "version", "lang",
              "abstract", "keywords", "subject", "palette", "fonts", "compliance",
              "citations", "toc", "sections",
              "requirements", "doc_status", "revisions", "approvals", "glossary", "id_prefixes"}
SRS_ONLY = ["requirements", "doc_status", "revisions", "approvals", "glossary", "id_prefixes"]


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
    sections: list = field(default_factory=list)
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


def load_config(project: Path) -> Config:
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
    c.title = _str(path, data, "title", required=True)
    c.subtitle = _str(path, data, "subtitle")
    authors = data.get("authors") or []
    if not isinstance(authors, list) or len(authors) > 50:
        _err(path, "authors", "must be a list (at most 50) of {name, affiliation, email}")
    for i, a in enumerate(authors):
        if isinstance(a, str):
            a = {"name": a}
        if not isinstance(a, dict):
            _err(path, f"authors[{i}]", "needs a 'name'")
        entry = {k: _text(path, f"authors[{i}].{k}", a.get(k)) for k in ("name", "affiliation", "email")}
        if not entry["name"].strip():
            _err(path, f"authors[{i}]", "needs a 'name'")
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
    c.compliance = _str(path, data, "compliance", "accessible")
    if c.compliance not in COMPLIANCE:
        _err(path, "compliance", f"'{safe_repr(c.compliance, 30)}' unknown; options: {', '.join(COMPLIANCE)}")
    cit = data.get("citations") or {}
    if not isinstance(cit, dict):
        _err(path, "citations", "must be a mapping {style, bib}")
    c.citation_style = _text(path, "citations.style", cit.get("style", "ieee")) or "ieee"
    if not re.fullmatch(r"[a-z0-9-]+", c.citation_style):
        _err(path, "citations.style",
             f"'{safe_repr(c.citation_style, 30)}' invalid; use lowercase letters, digits and '-'")
    c.citation_sorting = ("none" if c.citation_style == "ieee" or c.citation_style.startswith("numeric")
                          else "nyt")
    c.bib = _text(path, "citations.bib", cit.get("bib", ""))
    if c.bib:
        prob = path_problem(project, c.bib, {"bib"})
        if prob:
            _err(path, "citations.bib", f"'{safe_repr(c.bib, 40)}': {prob}")
        if not (project / c.bib).is_file():
            _err(path, "citations.bib", f"file '{safe_repr(c.bib, 40)}' not found in {project}")
    toc = data.get("toc", True)
    if not isinstance(toc, bool):
        _err(path, "toc", "must be true or false")
    c.toc = toc
    secs = data.get("sections")
    if secs is None:
        secs = sorted(p.relative_to(project).as_posix()
                      for p in (project / "content").glob("*.md") if p.is_file())
    if not isinstance(secs, list) or len(secs) > 200:
        _err(path, "sections", "must be a list (at most 200) of markdown paths")
    for s in secs:
        s = _text(path, "sections", s)
        prob = path_problem(project, s, {"md"})
        if prob:
            _err(path, "sections", f"'{safe_repr(s, 40)}': {prob}")
        if not (project / s).is_file():
            _err(path, "sections", f"file '{safe_repr(s, 40)}' not found")
    c.sections = [str(s) for s in secs]
    if not c.sections:
        _err(path, "sections", "no sections found (add content/*.md)")
    if c.type == "srs":
        _load_srs(c, data, path, project)
    else:
        for key in SRS_ONLY:
            if key in data:
                _err(path, key, "is only valid for type srs")
    return c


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

    revs = data.get("revisions") or []
    if not isinstance(revs, list):
        _err(path, "revisions", "must be a list of {version, date, author, changes}")
    if len(revs) > safe.MAX_REVISIONS:
        _err(path, "revisions", f"at most {safe.MAX_REVISIONS} entries")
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
        c.revisions.append(entry)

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
