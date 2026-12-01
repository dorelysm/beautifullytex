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
_TEXT_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")   # same set as md2tex.CTRL_RE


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
    return _TEXT_CTRL.sub("", str(value))


# TeX primitives and macros that read or write files, run Lua, change catcodes or load code.
# This deny-list is a trip-wire, NOT a security barrier: it is easy to bypass (\csname, \expandafter,
# other catcodes), and Lua reads and in-project writes are not restricted by the engine.
# -no-shell-escape / openin_any / openout_any only narrow things. Input is assumed trusted;
# untrusted input must be built inside an OS-level sandbox.
DENY_RE = re.compile(
    r"\\(directlua|luaexec|latelua|luadirect|input|include|InputIfFileExists|openin|openout|"
    r"write|read|immediate|catcode|csname|usepackage|RequirePackage[A-Za-z]*|LoadClass[A-Za-z]*|"
    r"PassOptionsToPackage|PassOptionsToClass|documentclass|usetikzlibrary|usepgflibrary|usepgfmodule|"
    r"saveimageresource|pdfximage|includepdf|newwrite|newread|"
    r"closein|closeout|special|scantokens|lstinputlisting|verbatiminput|VerbatimInput|inputminted|"
    r"makeatletter|ExplSyntaxOn|ExplSyntaxOff|filecontents|pdfshellescape|ShellEscape|everyeof|"
    r"@iinput|@writefile|addtocontents|UseName|ExpandArgs|NewCommandCopy|DeclareCommandCopy|"
    r"RenewCommandCopy|IfFileExists|lstset|lstdefinestyle|lstdefinelanguage|lstnewenvironment|"
    r"pgfkeys|tikzset|pgfset|AtBeginDocument|AtEndDocument|AddToHook)(?![A-Za-z])"
    r"|\\@{1,2}input(?![A-Za-z])")
# Name-forming and file/Lua/primitive-level macros. The cs* family is listed explicitly so that
# \csch, \csc and \csvreader stay allowed. Group 1 of DENY_RE is the name; these use their own groups.
_CS_NAMES = (r"csname|csstring|csuse|csdef|csgdef|csedef|csxdef|csundef|cslet|csletcs|letcs|csshow|"
             r"csmeaning|csappto|csgappto|cseappto|csxappto|cspreto|csgpreto|csepreto|csxpreto|"
             r"ifcsdef|ifcsundef|ifcsmacro|ifcsparam|ifcsprefix|ifcsprotected|ifcsltxprotect|ifcsempty|"
             r"ifcsvoid|ifcsequal|ifcsstring|ifcsstrequal|ifcsname|expandcsonce|expandcs[A-Za-z]*")
DENY2_RE = re.compile(
    r"\\(" + _CS_NAMES + r"|"
    r"readline|pdffiledump|pdfmdfivesum|pdffilesize|pdffilemoddate|luaescapestring|luafunction|"
    r"pdfextension|pdfliteral|pdfobj|pdfxform|lastnamedcs|detokenize|scantextokens|string|"
    r"lowercase|uppercase)(?![A-Za-z])"
    r"|\\(@nameuse|@namedef|@@write|@@openout|protected@write)(?![A-Za-z])")
# \begin{NAME} / \end{NAME} runs \csname NAME\endcsname, so every denied macro name is denied as an environment.
_ENV_RE = re.compile(r"\\(?:begin|end)\s*\{\s*([A-Za-z@]+\*?)\s*\}")
# \begin / \end must be followed by a literal {name}; anything else (\begin\x, \begin{\a\b}) builds names at run time.
_BAD_BEGIN_RE = re.compile(r"\\(?:begin|end)(?![A-Za-z@])(?!\s*\{[A-Za-z@*]+\})")
_LET_BEGIN_RE = re.compile(r"\\let\s*\\[A-Za-z@]+\s*(?:=\s*)?\\(?:begin|end)(?![A-Za-z@])")
_DENY_ANY_RE = re.compile("(?:" + DENY_RE.pattern + ")|(?:" + DENY2_RE.pattern + ")")
# The only environments allowed inside $...$ / $$...$$.
_MATH_ENVS = frozenset(
    "equation equation* align align* aligned alignedat gather gather* gathered multline multline* split "
    "matrix pmatrix bmatrix Bmatrix vmatrix Vmatrix smallmatrix cases dcases array subarray substack "
    "alignat alignat* flalign flalign* xalignat multlined lgathered rgathered matrix* pmatrix* bmatrix* "
    "Bmatrix* vmatrix* Vmatrix* dcases* rcases rcases* numcases".split())
_BEGIN_RE = re.compile(r"\\begin\s*\{([^{}]*)\}")
# Only dangerous inside $...$ / $$...$$ (they are legitimate in ordinary generated text).
DENY_MATH_RE = re.compile(
    r"\\(href|url|hyperref|hyperlink|includegraphics|addbibresource|bibliography|attachfile|embedfile)"
    r"(?![A-Za-z])")
_MATH_RE = re.compile(r"\$\$(.+?)\$\$|(?<![\\$\w])\$(?!\s)([^$\n]+?)(?<![\s\\])\$(?![\w$])", re.S)


def deny_tokens(text: str) -> list:
    """Dangerous control sequences (names without the backslash) and '^^' notation, unique, in order."""
    out = []
    for m in DENY_RE.finditer(text or ""):
        name = m.group(1) or "@input"
        if name not in out:
            out.append(name)
    for m in DENY2_RE.finditer(text or ""):
        name = m.group(1) or m.group(2)
        if name not in out:
            out.append(name)
    for m in _ENV_RE.finditer(text or ""):
        name = m.group(1)
        if _DENY_ANY_RE.fullmatch("\\" + name.rstrip("*")):
            tok = "begin{" + name + "}"
            if tok not in out:
                out.append(tok)
    if _BAD_BEGIN_RE.search(text or ""):
        out.append("begin/end")
    if _LET_BEGIN_RE.search(text or ""):
        out.append("let-begin")
    if "^^" in (text or "") and "^^" not in out:
        out.append("^^")
    return out


def math_spans(text: str) -> list:
    """Contents of $...$ and $$...$$ spans in Markdown-ish text (what reaches TeX unescaped)."""
    return [m.group(1) if m.group(1) is not None else m.group(2) for m in _MATH_RE.finditer(text or "")]


def deny_math_tokens(text: str) -> list:
    """Control sequences that are only dangerous inside math (links, graphics, bibliography loading)."""
    out = []
    for m in DENY_MATH_RE.finditer(text or ""):
        if m.group(1) not in out:
            out.append(m.group(1))
    for m in _BEGIN_RE.finditer(text or ""):
        name = m.group(1).strip()
        if name not in _MATH_ENVS:
            tok = "begin{" + name + "}"
            if tok not in out:
                out.append(tok)
    return out


def deny_in_math(text: str) -> list:
    out = []
    for span in math_spans(text):
        for tok in deny_tokens(span) + deny_math_tokens(span):
            if tok not in out:
                out.append(tok)
    return out


_LST_BEGIN = "\\begin{lstlisting}"
_LST_END = "\\end{lstlisting}"


def _strip_listings(text: str) -> str:
    """Replace each lstlisting block with a newline (linear time; an unterminated block stays as is)."""
    out, pos = [], 0
    while True:
        i = text.find(_LST_BEGIN, pos)
        if i < 0:
            break
        j = text.find(_LST_END, i + len(_LST_BEGIN))
        if j < 0:
            break
        out.append(text[pos:i])
        out.append("\n")
        pos = j + len(_LST_END)
    out.append(text[pos:])
    return "".join(out)


def lint_tex(text: str, raw_blocks=()) -> list:
    """Defense in depth: dangerous control sequences left in GENERATED TeX.

    The explicit {=latex} blocks the user wrote (raw_blocks, verbatim) and lstlisting code are removed first;
    anything else that still matches means an escaping bug or an injection. Generated escapes read
    \\textbackslash{}, so ordinary text never matches."""
    for b in raw_blocks:
        if b:
            text = text.replace(b, "\n")
    return deny_tokens(_strip_listings(text))
