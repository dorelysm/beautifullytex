"""Helpers for handling untrusted input: YAML loading, scalar checks, diagnostics, deny-list.

Nothing here is a sandbox. It narrows what untrusted YAML/Markdown can do and keeps
error messages from echoing control characters or huge strings.
"""
from __future__ import annotations

import re

import yaml

MAX_FILE_BYTES = 1_000_000
MAX_REQUIREMENTS = 2000
MAX_MATRIX_COLUMNS = 200
MAX_GLOSSARY = 500
MAX_REVISIONS = 200
MAX_APPROVALS = 200
MAX_DIRECTIVE_BYTES = 4000

_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f  ]")


def safe_repr(value, limit: int = 80) -> str:
    """Printable, single-line, truncated text for diagnostics about untrusted values."""
    if isinstance(value, (dict, list, tuple, set)):
        return f"<{type(value).__name__}>"
    text = _CTRL.sub(" ", str(value))
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 3] + "..."


class SafeYamlError(ValueError):
    pass


class NoAliasLoader(yaml.SafeLoader):
    """SafeLoader that rejects anchors, aliases and merge keys (no alias bombs)."""

    def flatten_mapping(self, node):
        for key_node, _value in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                raise yaml.constructor.ConstructorError(
                    None, None, "YAML merge keys (<<) are not allowed", key_node.start_mark)
        return super().flatten_mapping(node)

    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise yaml.constructor.ConstructorError(
                None, None, "YAML aliases are not allowed", self.peek_event().start_mark)
        event = self.peek_event()
        if getattr(event, "anchor", None) is not None:
            raise yaml.constructor.ConstructorError(
                None, None, "YAML anchors are not allowed", event.start_mark)
        return super().compose_node(parent, index)


def load_yaml(text: str):
    """Parse YAML with NoAliasLoader; raise SafeYamlError with a short reason."""
    try:
        return yaml.load(text, Loader=NoAliasLoader)  # noqa: S506 - SafeLoader subclass
    except yaml.YAMLError as e:
        first = (str(e).splitlines() or ["error"])[0]
        problem = getattr(e, "problem", None) or first
        raise SafeYamlError(f"invalid YAML: {safe_repr(problem, 120)}")
    except RecursionError:
        raise SafeYamlError("invalid YAML: nesting too deep")
    except ValueError as e:  # e.g. an impossible date such as 2026-13-45
        raise SafeYamlError(f"invalid YAML value: {safe_repr(e, 120)}")


def as_text(value, where: str = "value") -> str:
    """Return text for a YAML scalar; reject containers, booleans and other objects.

    None becomes ''. Numbers are converted (quote a value such as 1.10 to keep it exact)."""
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise SafeYamlError(f"{where}: must be text, not {type(value).__name__}")
    return str(value)


# TeX primitives and macros that read or write files, run Lua, change catcodes or load code.
# This is a tripwire that is easy to bypass (e.g. with \csname, \expandafter, other catcodes);
# real protection is -no-shell-escape and openin_any/openout_any=p, and never building untrusted input.
DENY_RE = re.compile(
    r"\\(directlua|luaexec|latelua|luadirect|input|include|InputIfFileExists|openin|openout|"
    r"write|read|immediate|catcode|csname|usepackage|RequirePackage|newwrite|newread|"
    r"closein|closeout|special|scantokens|lstinputlisting|verbatiminput|VerbatimInput|inputminted|"
    r"makeatletter|ExplSyntaxOn|pdfshellescape|ShellEscape|everyeof)(?![A-Za-z])"
    r"|\\@{1,2}input(?![A-Za-z])")
_MATH_RE = re.compile(r"\$\$(.+?)\$\$|(?<![\\$\w])\$(?!\s)([^$\n]+?)(?<![\s\\])\$(?![\w$])", re.S)


def deny_tokens(text: str) -> list:
    """Dangerous control sequences (names without the backslash) and '^^' notation, unique, in order."""
    out = []
    for m in DENY_RE.finditer(text or ""):
        name = m.group(1) or "@input"
        if name not in out:
            out.append(name)
    if "^^" in (text or "") and "^^" not in out:
        out.append("^^")
    return out


def math_spans(text: str) -> list:
    """Contents of $...$ and $$...$$ spans in Markdown-ish text (what reaches TeX unescaped)."""
    return [m.group(1) if m.group(1) is not None else m.group(2) for m in _MATH_RE.finditer(text or "")]


def deny_in_math(text: str) -> list:
    out = []
    for span in math_spans(text):
        for tok in deny_tokens(span):
            if tok not in out:
                out.append(tok)
    return out
