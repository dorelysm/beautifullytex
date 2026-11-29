"""Load and validate document.yaml, defaults, palette data."""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .paths import path_problem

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
TYPES = ["report"]
KNOWN_KEYS = {"type", "title", "subtitle", "authors", "date", "version", "lang",
              "abstract", "keywords", "subject", "palette", "fonts", "compliance",
              "citations", "toc", "sections"}


class ConfigError(Exception):
    pass


def read_source(path: Path) -> str:
    """Read a UTF-8 text file (BOM tolerated); raise ConfigError with file and reason."""
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as e:
        raise ConfigError(f"{path}: not valid UTF-8 ({e.reason} at byte {e.start})")
    except OSError as e:
        raise ConfigError(f"{path}: cannot read ({e.strerror or e})")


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

    @property
    def lang_tag(self):
        return LANGS[self.lang]


def _err(path, key, msg):
    raise ConfigError(f"{path}: key '{key}': {msg}")


def _str(path, data, key, default="", required=False):
    v = data.get(key, default)
    if v is None:
        v = default
    if required and not str(v).strip():
        _err(path, key, "is required")
    if isinstance(v, (dict, list)):
        _err(path, key, "must be text")
    return str(v)


def load_config(project: Path) -> Config:
    project = Path(project).resolve()
    path = project / "document.yaml"
    if not path.is_file():
        raise ConfigError(f"{path}: file not found (run scripts/new.py first?)")
    try:
        data = yaml.safe_load(read_source(path))
    except yaml.YAMLError as e:
        raise ConfigError(f"{path}: invalid YAML: {e}")
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be a mapping")
    unknown = sorted(set(data) - KNOWN_KEYS)
    if unknown:
        raise ConfigError(f"{path}: unknown key(s): {', '.join(unknown)}. "
                          f"Valid: {', '.join(sorted(KNOWN_KEYS))}")
    c = Config(root=project)
    c.type = _str(path, data, "type", "report")
    if c.type not in TYPES:
        _err(path, "type", f"'{c.type}' not supported yet; options: {', '.join(TYPES)}")
    c.title = _str(path, data, "title", required=True)
    c.subtitle = _str(path, data, "subtitle")
    authors = data.get("authors") or []
    if not isinstance(authors, list):
        _err(path, "authors", "must be a list of {name, affiliation, email}")
    for i, a in enumerate(authors):
        if isinstance(a, str):
            a = {"name": a}
        if not isinstance(a, dict) or not str(a.get("name", "")).strip():
            _err(path, f"authors[{i}]", "needs a 'name'")
        c.authors.append({k: str(a.get(k, "") or "") for k in ("name", "affiliation", "email")})
    d = data.get("date")
    if d is None:
        d = "today"
    if isinstance(d, (datetime.date, datetime.datetime)):
        d = d.strftime("%Y-%m-%d")
    d = str(d)
    c.date = datetime.date.today().isoformat() if d.strip().lower() == "today" else d
    c.version = _str(path, data, "version")
    c.lang = _str(path, data, "lang", "en")
    if c.lang not in LANGS:
        _err(path, "lang", f"'{c.lang}' invalid; options: {', '.join(LANGS)}")
    c.abstract = _str(path, data, "abstract").strip()
    kw = data.get("keywords") or []
    if isinstance(kw, str):
        kw = [k.strip() for k in kw.split(",") if k.strip()]
    if not isinstance(kw, list):
        _err(path, "keywords", "must be a list")
    c.keywords = [str(k) for k in kw]
    c.subject = _str(path, data, "subject")
    c.palette = _str(path, data, "palette", "ocean")
    if c.palette not in PALETTES:
        _err(path, "palette", f"'{c.palette}' unknown; options: {', '.join(PALETTES)}")
    c.fonts = _str(path, data, "fonts", "plex")
    if c.fonts not in FONTS:
        _err(path, "fonts", f"'{c.fonts}' unknown; options: {', '.join(FONTS)}")
    c.compliance = _str(path, data, "compliance", "accessible")
    if c.compliance not in COMPLIANCE:
        _err(path, "compliance", f"'{c.compliance}' unknown; options: {', '.join(COMPLIANCE)}")
    cit = data.get("citations") or {}
    if not isinstance(cit, dict):
        _err(path, "citations", "must be a mapping {style, bib}")
    c.citation_style = str(cit.get("style", "ieee") or "ieee")
    if not re.fullmatch(r"[a-z0-9-]+", c.citation_style):
        _err(path, "citations.style", f"'{c.citation_style}' invalid; use lowercase letters, digits and '-'")
    c.citation_sorting = ("none" if c.citation_style == "ieee" or c.citation_style.startswith("numeric")
                          else "nyt")
    c.bib = str(cit.get("bib", "") or "")
    if c.bib:
        prob = path_problem(project, c.bib, {"bib"})
        if prob:
            _err(path, "citations.bib", f"'{c.bib}': {prob}")
        if not (project / c.bib).is_file():
            _err(path, "citations.bib", f"file '{c.bib}' not found in {project}")
    toc = data.get("toc", True)
    if not isinstance(toc, bool):
        _err(path, "toc", "must be true or false")
    c.toc = toc
    secs = data.get("sections")
    if secs is None:
        secs = sorted(p.relative_to(project).as_posix()
                      for p in (project / "content").glob("*.md") if p.is_file())
    if not isinstance(secs, list):
        _err(path, "sections", "must be a list of markdown paths")
    for s in secs:
        prob = path_problem(project, str(s), {"md"})
        if prob:
            _err(path, "sections", f"'{s}': {prob}")
        if not (project / str(s)).is_file():
            _err(path, "sections", f"file '{s}' not found")
    c.sections = [str(s) for s in secs]
    if not c.sections:
        _err(path, "sections", "no sections found (add content/*.md)")
    return c
