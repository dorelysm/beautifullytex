"""LaTeX escaping helpers."""
import re
import unicodedata

_MAP = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
_RE = re.compile(r"[\\&%$#_{}~^]")


def escape(text) -> str:
    """Escape LaTeX special characters in plain text."""
    return _RE.sub(lambda m: _MAP[m.group(0)], str(text))


def escape_url(url: str) -> str:
    """Escape for use inside \\href{...}/\\url{...} (only % # \\ { } need care)."""
    return re.sub(r"([%#{}\\])", r"\\\1", url)


def slugify(text: str, maxlen: int = 60) -> str:
    """ASCII-safe slug (accents stripped via NFKD)."""
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()[:maxlen].strip("-")
    return s or "document"
