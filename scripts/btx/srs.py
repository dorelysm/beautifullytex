"""Software Requirements Specification (SRS) support: data model, checks, rendering.

Structure follows ISO/IEC/IEEE 29148. All text from requirements.yaml and
document.yaml is escaped (or run through the Markdown inline converter, which
escapes); identifiers are validated against a strict pattern and enum values
are mapped to fixed labels, so nothing is interpolated raw into LaTeX.
Invalid items are dropped from the model (and reported), so later stages never
see an item with a missing field.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import safe
from .latexesc import escape
from .safe import SafeYamlError, as_text, safe_repr

ID_RE = re.compile(r"[A-Z]{2,5}-\d{3,4}")
PREFIX_RE = re.compile(r"[A-Z]{2,5}")
TYPES = ["functional", "performance", "security", "usability", "reliability",
         "interface", "data", "constraint", "compliance"]
PRIORITIES = ["must", "should", "could", "wont"]
STATUSES = ["proposed", "approved", "implemented", "verified", "deferred"]
VERIFICATIONS = ["test", "inspection", "analysis", "demonstration"]
DEFAULT_PREFIXES = {"functional": "FR", "performance": "NFR", "security": "NFR", "usability": "NFR",
                    "reliability": "NFR", "compliance": "NFR", "interface": "IR", "data": "DR",
                    "constraint": "CR"}
DIRECTIVES = ("requirements", "traceability", "reqsummary", "glossary", "revisions", "approvals",
              "needs", "tests")
MAX_TEXT = 5000
AMBIGUOUS = {
    "en": re.compile(
        r"(?<!\w)(should|may|might|could|etc\.?|and/or|tbd|tbc|as appropriate|if possible|"
        r"where possible|as needed|user-friendly|easy|fast|adequate|sufficient|approximately|"
        r"and so on)(?![\w-])", re.I),
    "es": re.compile(
        r"(?<!\w)((?<!no )(?:puede[n]?|pueda[n]?|podr[aá]n?)|deber[ií]an?|podr[ií]an?|pudiera[n]?|etc\.?|y/o|seg[uú]n corresponda|"
        r"seg[uú]n sea necesario|si es posible|cuando sea posible|tbd|tbc|por determinar|amigable|"
        r"f[aá]cil|r[aá]pid[oa]s?|adecuad[oa]s?|suficientes?|aproximadamente|y as[ií] sucesivamente|"
        r"entre otros)(?![\w-])", re.I),
}

LABELS = {
    "en": {
        "type": "Type", "priority": "Priority", "status": "Status", "verification": "Verification",
        "source": "Source", "stakeholder": "Stakeholder", "acceptance": "Acceptance criteria",
        "rationale": "Rationale", "depends": "Depends on", "control": "Document control",
        "revisions": "Revision history", "approvals": "Approvals", "glossary": "Glossary",
        "term": "Term", "definition": "Definition", "version": "Version", "date": "Date",
        "author": "Author", "changes": "Changes", "name": "Name", "role": "Role",
        "signature": "Signature", "trace": "Traceability matrix", "summary_type":
        "Requirements by type and priority", "summary_status": "Requirements by status",
        "total": "Total", "count": "Count", "needs": "Needs", "tests": "Tests", "id": "ID",
        "title": "Title", "description": "Description", "verifies": "Verifies",
        "requirement": "Requirement", "yes": "Yes",
        "types": {"functional": "Functional", "performance": "Performance", "security": "Security",
                  "usability": "Usability", "reliability": "Reliability", "interface": "Interface",
                  "data": "Data", "constraint": "Constraint", "compliance": "Compliance"},
        "priorities": {"must": "Must", "should": "Should", "could": "Could", "wont": "Won't"},
        "statuses": {"proposed": "Proposed", "approved": "Approved", "implemented": "Implemented",
                     "verified": "Verified", "deferred": "Deferred"},
        "verifications": {"test": "Test", "inspection": "Inspection", "analysis": "Analysis",
                          "demonstration": "Demonstration"},
    },
    "es": {
        "type": "Tipo", "priority": "Prioridad", "status": "Estado", "verification": "Verificación",
        "source": "Origen", "stakeholder": "Interesado", "acceptance": "Criterios de aceptación",
        "rationale": "Justificación", "depends": "Depende de", "control": "Control del documento",
        "revisions": "Historial de revisiones", "approvals": "Aprobaciones", "glossary": "Glosario",
        "term": "Término", "definition": "Definición", "version": "Versión", "date": "Fecha",
        "author": "Autor", "changes": "Cambios", "name": "Nombre", "role": "Rol",
        "signature": "Firma", "trace": "Matriz de trazabilidad", "summary_type":
        "Requisitos por tipo y prioridad", "summary_status": "Requisitos por estado",
        "total": "Total", "count": "Cantidad", "needs": "Necesidades", "tests": "Pruebas", "id": "ID",
        "title": "Título", "description": "Descripción", "verifies": "Verifica",
        "requirement": "Requisito", "yes": "Sí",
        "types": {"functional": "Funcional", "performance": "Rendimiento", "security": "Seguridad",
                  "usability": "Usabilidad", "reliability": "Fiabilidad", "interface": "Interfaz",
                  "data": "Datos", "constraint": "Restricción", "compliance": "Cumplimiento"},
        "priorities": {"must": "Debe", "should": "Debería", "could": "Podría", "wont": "No será"},
        "statuses": {"proposed": "Propuesto", "approved": "Aprobado", "implemented": "Implementado",
                     "verified": "Verificado", "deferred": "Aplazado"},
        "verifications": {"test": "Prueba", "inspection": "Inspección", "analysis": "Análisis",
                          "demonstration": "Demostración"},
    },
}


# --------------------------------------------------------------------- model
@dataclass
class Model:
    needs: list = field(default_factory=list)
    tests: list = field(default_factory=list)
    reqs: list = field(default_factory=list)
    errors: list = field(default_factory=list)    # fatal: build stops; invalid items are dropped
    warnings: list = field(default_factory=list)  # advisory
    invalid_ids: set = field(default_factory=set)  # ids of dropped items (no cascading errors)
    prefixes: dict = field(default_factory=dict)

    def kinds(self) -> dict:
        out = {}
        for kind, items in (("need", self.needs), ("test", self.tests), ("requirement", self.reqs)):
            for it in items:
                out.setdefault(it["id"], kind)
        return out


class _Item:
    """Collects errors for one item so that an invalid item can be dropped as a whole."""

    def __init__(self, model, where):
        self.m, self.where, self.n = model, where, 0

    def err(self, msg):
        self.n += 1
        self.m.errors.append(f"{self.where}: {msg}")

    def text(self, v, key, required=False, limit=MAX_TEXT):
        try:
            s = as_text(v, key).strip()
        except SafeYamlError as e:
            self.err(str(e))
            return ""
        if required and not s:
            self.err(f"{key}: is required")
        if len(s) > limit:
            self.err(f"{key}: longer than {limit} characters")
            return ""
        return s

    def ids(self, v, key):
        if v is None or v == "":
            return []
        if isinstance(v, str):
            v = [v]
        if not isinstance(v, list) or len(v) > 200:
            self.err(f"{key}: must be an id or a list of ids")
            return []
        out = []
        for x in v:
            try:
                x = as_text(x, key).strip()
            except SafeYamlError as e:
                self.err(str(e))
                continue
            if not ID_RE.fullmatch(x):
                self.err(f"{key}: '{safe_repr(x, 30)}' is not a valid id (pattern [A-Z]{{2,5}}-NNN[N])")
            elif x not in out:
                out.append(x)
        return out


def load_model(project: Path, files, id_prefixes=None) -> Model:
    from .config import ConfigError, load_yaml_file

    m = Model(prefixes={**DEFAULT_PREFIXES, **(id_prefixes or {})})
    seen = {}
    for rel in files:
        path = Path(project) / rel
        data = load_yaml_file(path)
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise ConfigError(f"{path}: top level must be a mapping with needs/tests/requirements")
        for key in sorted(safe_repr(k, 30) for k in set(data) - {"needs", "tests", "requirements"}):
            m.warnings.append(f"{rel}: unknown top-level key '{key}'")
        for section, kind in (("needs", "need"), ("tests", "test"), ("requirements", "requirement")):
            items = data.get(section) or []
            if not isinstance(items, list):
                raise ConfigError(f"{path}: key '{section}': must be a list")
            if len(items) + len({"need": m.needs, "test": m.tests, "requirement": m.reqs}[kind]) > safe.MAX_REQUIREMENTS:
                raise ConfigError(f"{path}: key '{section}': more than {safe.MAX_REQUIREMENTS} items")
            for idx, raw in enumerate(items):
                label = f"{rel}: {section}[{idx}]"
                if not isinstance(raw, dict):
                    m.errors.append(f"{label}: must be a mapping")
                    continue
                try:
                    rid = as_text(raw.get("id"), "id").strip()
                except SafeYamlError as e:
                    m.errors.append(f"{label}: {e}")
                    continue
                if not ID_RE.fullmatch(rid):
                    m.errors.append(f"{label}: id '{safe_repr(rid, 30)}' does not match [A-Z]{{2,5}}-NNN[N]")
                    continue
                it = _Item(m, f"{rel}: {rid}")
                if rid in seen:
                    it.err(f"duplicate id (also in {seen[rid]})")
                    continue
                seen[rid] = rel
                item = {"id": rid, "_file": rel}
                known = {"id", "title", "description"}
                item["title"] = it.text(raw.get("title"), "title", required=True, limit=200)
                item["description"] = it.text(raw.get("description"), "description",
                                              required=(kind == "requirement"))
                if kind == "test":
                    known |= {"verifies"}
                    item["verifies"] = it.ids(raw.get("verifies"), "verifies")
                if kind == "requirement":
                    known |= {"type", "priority", "status", "rationale", "acceptance", "verification",
                              "source", "depends_on", "stakeholder"}
                    for key, enum, default in (("type", TYPES, None), ("priority", PRIORITIES, None),
                                               ("status", STATUSES, "proposed"),
                                               ("verification", VERIFICATIONS, "test")):
                        v = raw.get(key, default)
                        try:
                            v = as_text(v, key).strip().lower()
                        except SafeYamlError as e:
                            it.err(str(e))
                            v = ""
                        if v not in enum:
                            it.err(f"{key} '{safe_repr(v, 20)}' must be one of {', '.join(enum)}")
                        item[key] = v
                    item["rationale"] = it.text(raw.get("rationale"), "rationale")
                    item["stakeholder"] = it.text(raw.get("stakeholder"), "stakeholder", limit=200)
                    acc = raw.get("acceptance")
                    if acc is None or acc == "":
                        acc = []
                    if isinstance(acc, str):
                        acc = [acc]
                    if not isinstance(acc, list) or len(acc) > 100:
                        it.err("acceptance must be a list (at most 100) of strings")
                        acc = []
                    texts = [it.text(a, f"acceptance[{i}]") for i, a in enumerate(acc)]
                    item["acceptance"] = [t for t in texts if t]
                    item["source"] = it.ids(raw.get("source"), "source")
                    item["depends_on"] = it.ids(raw.get("depends_on"), "depends_on")
                    want = m.prefixes.get(item["type"]) if item["type"] in TYPES else None
                    if want and not rid.startswith(want + "-"):
                        it.err(f"id prefix must be '{want}-' for type {item['type']}")
                for extra in sorted(safe_repr(k, 30) for k in set(raw) - known):
                    m.warnings.append(f"{it.where}: unknown key '{extra}'")
                if it.n:
                    m.invalid_ids.add(rid)  # dropped: reported, not rendered, not analyzed
                    continue
                {"need": m.needs, "test": m.tests, "requirement": m.reqs}[kind].append(item)
    return m


# ------------------------------------------------------------------- checks
def ambiguous_terms(text: str, lang: str = "en"):
    """Ambiguous words in a requirement text, in order of appearance, without duplicates."""
    found = []
    for mt in AMBIGUOUS.get(lang, AMBIGUOUS["en"]).finditer(text or ""):
        w = mt.group(1).lower()
        if w not in found:
            found.append(w)
    return found


def find_cycles(reqs):
    """Cycles (each a list of ids, first == last) in the depends_on graph; iterative, no recursion."""
    graph = {r["id"]: list(r["depends_on"]) for r in reqs}
    color, cycles = {}, []
    for start in graph:
        if start in color:
            continue
        color[start] = 1
        path = [start]
        stack = [(start, iter(graph[start]))]
        while stack:
            node, it = stack[-1]
            for nxt in it:
                if nxt not in graph:
                    continue
                if color.get(nxt) == 1:
                    cyc = path[path.index(nxt):] + [nxt]
                    if not any(set(cyc) == set(c) for c in cycles):
                        cycles.append(cyc)
                elif nxt not in color:
                    color[nxt] = 1
                    path.append(nxt)
                    stack.append((nxt, iter(graph[nxt])))
                    break
            else:
                color[node] = 2
                path.pop()
                stack.pop()
    return cycles


def analyze(model: Model, rendered: set | None = None, rendered_other: set | None = None, lang: str = "en"):
    """Return [(level, message)] with level 'x' (error) or '!' (warning)."""
    out = []
    kinds = model.kinds()
    known = set(kinds) | model.invalid_ids
    for r in model.reqs:
        for key in ("source", "depends_on"):
            for d in r[key]:
                if d not in known:
                    out.append(("x", f"{r['id']}: {key} '{d}' does not exist"))
        for s in r["source"]:
            if kinds.get(s) == "test":
                out.append(("x", f"{r['id']}: source '{s}' is a test, not a need or requirement"))
    for t in model.tests:
        for d in t["verifies"]:
            if d not in known:
                out.append(("x", f"{t['id']}: verifies '{d}' does not exist"))
    for cyc in find_cycles(model.reqs):
        out.append(("x", "circular depends_on: " + " -> ".join(cyc)))
    verified_by = {}
    for t in model.tests:
        for d in t["verifies"]:
            verified_by.setdefault(d, []).append(t["id"])
    covered = {s for r in model.reqs for s in r["source"]}
    for r in model.reqs:
        if not r["acceptance"]:
            out.append(("!", f"{r['id']}: no acceptance criteria"))
        if r["priority"] == "must" and model.tests and r["id"] not in verified_by:
            out.append(("!", f"{r['id']}: priority must but no test verifies it"))
        if r["status"] == "verified" and r["id"] not in verified_by:
            out.append(("!", f"{r['id']}: status verified but no test verifies it"))
        if r["priority"] == "must":
            amb = ambiguous_terms(r["description"], lang)
            if amb:
                out.append(("!", f"{r['id']}: ambiguous wording in a must requirement: {', '.join(amb)}"))
        if rendered is not None and r["id"] not in rendered:
            out.append(("!", f"{r['id']}: not rendered by any {{=requirements}} directive"))
    for n in model.needs:
        if n["id"] not in covered:
            out.append(("!", f"{n['id']}: need not covered by any requirement (source)"))
    return out


# ---------------------------------------------------------------- rendering
def _cap(s):  # priority name used in color/box macro names
    return {"must": "Must", "should": "Should", "could": "Could", "wont": "Wont"}[s]


def _anchor(rid):
    return f"\\phantomsection\\label{{req:{rid}}}"


def _as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _item(tex: str) -> str:
    """Text for an \\item or table cell that is safe if it starts with '['."""
    return ("{}" + tex) if tex.startswith("[") else tex


ROW_END = " \\\\[0pt]"  # explicit optional argument: a following '[' can never be read as one


def table_tex(header, rows, spec, caption=None, long=False, x=False):
    head = " & ".join(f"\\btxhead{{{h}}}" for h in header) + ROW_END
    body = [" & ".join(_item(c) if i == 0 else c for i, c in enumerate(r)) + ROW_END for r in rows]
    if long:
        env = "xltabular" if x else "longtable"
        begin = f"\\begin{{xltabular}}{{\\linewidth}}{{{spec}}}" if x else f"\\begin{{longtable}}{{{spec}}}"
        cap = f"\\rowcolor{{white}}\\caption{{{caption}}}{ROW_END}\n" if caption else ""
        return ("\\begingroup\\setlength{\\LTcapwidth}{\\linewidth}" + ("\\btxzebraalt" if caption else "\\btxzebra") + "\n" + begin + "\n" + cap
                + f"\\toprule\n{head}\n\\midrule\n\\endfirsthead\n"
                + f"\\toprule\n{head}\n\\midrule\n\\endhead\n\\bottomrule\n\\endlastfoot\n"
                + "\n".join(body) + f"\n\\end{{{env}}}\n\\endgroup")
    env = "tabularx" if x else "tabular"
    begin = f"\\begin{{tabularx}}{{\\linewidth}}{{{spec}}}" if x else f"\\begin{{tabular}}{{{spec}}}"
    tab = begin + f"\n\\toprule\n{head}\n\\midrule\n" + "\n".join(body) + f"\n\\bottomrule\n\\end{{{env}}}"
    if caption:
        return (f"\\begin{{table}}[!htbp]\n\\centering\n\\caption{{{caption}}}\n\\btxzebra\n{tab}\n\\end{{table}}")
    return f"\\begingroup\\btxkeepnext\\begin{{center}}\n\\btxzebra\n{tab}\n\\end{{center}}\\endgroup"


def revisions_table(revisions, L, conv, ln):
    """Revision-history table (srs {=revisions} directive and the manual's front matter)."""
    with conv.context("a table cell"):
        rows = [[escape(r["version"]), escape(r["date"]), escape(r["author"]), conv.inline(r["changes"], ln)]
                for r in revisions]
    header = [escape(L[k]) for k in ("version", "date", "author", "changes")]
    return table_tex(header, rows, "llp{3cm}X", x=True, long=len(rows) > 15)


class SrsContext:
    """Everything the converter needs to render SRS directives and @ID references."""

    def __init__(self, model: Model, lang="en", revisions=None, approvals=None, glossary=None, bibkeys=None):
        self.model = model
        self.lang = lang if lang in LABELS else "en"
        self.L = LABELS[self.lang]
        self.revisions = revisions or []
        self.approvals = approvals or []
        self.glossary = glossary or {}
        self.bibkeys = set(bibkeys or ())
        self.kinds = model.kinds()
        self.linkable = None      # None during the scan pass: every id may be linked
        self.begin_pass(False)

    # ----- passes: the scan pass finds which ids get an anchor; the final pass links only those
    def begin_pass(self, final: bool):
        if final:
            self.linkable = set(self.anchored)
        else:
            self.linkable = None
        self.anchored: set = set()
        self.rendered_reqs: set = set()
        self.rendered_other: set = set()
        self.used: set = set()

    # ----- helpers
    def md(self, conv, text, ln):
        paras = [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]
        return " \\par ".join(conv.inline(p, ln) for p in paras)

    def link(self, rid, bold=False):
        inner = f"\\textbf{{{rid}}}" if bold else rid
        if self.linkable is None or rid in self.linkable:
            return f"\\hyperref[req:{rid}]{{{inner}}}"
        return f"\\textbf{{{rid}}}"

    def links(self, ids):
        return ", ".join(self.link(i) if i in self.kinds else escape(i) for i in ids)

    def ref(self, rid, conv, ln):
        """LaTeX for an @ID reference; None if the id is unknown to the model."""
        if rid not in self.kinds:
            return None
        if self.linkable is not None and rid not in self.linkable:
            conv.warn(ln, f"@{rid} is not rendered by any directive; shown without a link")
        return self.link(rid)

    def anchor_once(self, rid, conv, ln):
        """True if this rendering gets the label/anchor; False (with a warning) for a repeat."""
        if rid in self.anchored:
            conv.warn(ln, f"{rid} is rendered more than once; only the first rendering is a link target")
            return False
        self.anchored.add(rid)
        return True

    table = staticmethod(table_tex)   # alias kept only for external callers/tests; internal code calls table_tex

    # ----- selection (cards and matrix are always in the order declared in requirements.yaml)
    def select(self, opts, conv, ln):
        flt = opts.get("filter") or {}
        if not isinstance(flt, dict):
            conv.warn(ln, "directive option 'filter' must be a mapping")
            flt = {}
        enums = {"type": TYPES, "priority": PRIORITIES, "status": STATUSES, "verification": VERIFICATIONS}
        reqs = list(self.model.reqs)
        req_ids = {r["id"] for r in reqs}
        for key, vals in flt.items():
            key = safe_repr(key, 20)
            raw = _as_list(vals)
            vals = []
            for v in raw:
                if isinstance(v, (dict, list)) or v is None:
                    conv.warn(ln, f"filter {key}: values must be text")
                    continue
                vals.append(str(v).strip() if key == "ids" else str(v).strip().lower())
            if key == "ids":
                bad = [v for v in vals if v not in req_ids]
                if bad:
                    conv.warn(ln, f"filter ids: not requirement ids: {', '.join(safe_repr(b, 12) for b in bad[:5])}")
                reqs = [r for r in reqs if r["id"] in vals]
            elif key in enums:
                bad = [v for v in vals if v not in enums[key]]
                if bad:
                    conv.warn(ln, f"filter {key}: unknown value(s) {', '.join(safe_repr(b, 16) for b in bad[:5])}")
                reqs = [r for r in reqs if r[key] in vals]
            else:
                conv.warn(ln, f"unknown filter key '{key}' (use type, priority, status, verification, ids)")
        return reqs

    # ----- dispatcher
    def render(self, kind, opts, conv, ln):
        if opts is None:
            opts = {}
        if not isinstance(opts, dict):
            conv.warn(ln, f"directive {{={kind}}}: options must be a YAML mapping")
            opts = {}
        allowed = {"requirements": {"filter"}, "traceability": {"columns", "filter"},
                   "reqsummary": set(), "glossary": set(), "revisions": set(), "approvals": set(),
                   "needs": set(), "tests": set()}[kind]
        for k in opts:
            if k not in allowed:
                conv.warn(ln, f"directive {{={kind}}}: unknown option '{safe_repr(k, 20)}'")
        self.used.add(kind)
        conv.used_directives.add(kind)
        return getattr(self, "render_" + kind)(opts, conv, ln)

    # ----- requirement cards
    def render_requirements(self, opts, conv, ln):
        reqs = self.select(opts, conv, ln)
        if not reqs:
            conv.warn(ln, "directive {=requirements} matched no requirements")
            return ""
        return "\n\n".join(self.card(r, conv, ln) for r in reqs)

    def card(self, r, conv, ln):
        L = self.L
        first = self.anchor_once(r["id"], conv, ln)
        self.rendered_reqs.add(r["id"])
        conv.rendered_reqs.add(r["id"])
        pcap = _cap(r["priority"])
        macro = "\\btxreqtitle" if first else "\\btxreqtitlenl"
        parts = [f"\\begin{{btxreq}}{{{pcap}}}",
                 f"{macro}{{{r['id']}}}{{{pcap}}}{{{escape(L['priorities'][r['priority']])}}}{{{escape(r['title'])}}}",
                 self.md(conv, r["description"], ln), ""]
        attrs = [(L["type"], escape(L["types"][r["type"]])),
                 (L["priority"], escape(L["priorities"][r["priority"]])),
                 (L["status"], escape(L["statuses"][r["status"]])),
                 (L["verification"], escape(L["verifications"][r["verification"]]))]
        if r["source"]:
            attrs.append((L["source"], self.links(r["source"])))
        if r["stakeholder"]:
            attrs.append((L["stakeholder"], escape(r["stakeholder"])))
        parts.append("\\btxattrs{" + "".join(f"\\btxattr{{{escape(k)}}}{{{v}}}" for k, v in attrs) + "}")
        if r["acceptance"]:
            parts.append(f"\\btxsubhead{{{escape(L['acceptance'])}}}")
            parts.append("\\begin{enumerate}[leftmargin=2em,itemsep=0.1em,topsep=0.15em]")
            parts += ["\\item " + _item(conv.inline(a, ln)) for a in r["acceptance"]]
            parts.append("\\end{enumerate}")
        if r["rationale"]:
            parts.append(f"\\btxmuted{{{escape(L['rationale'])}}}{{{self.md(conv, r['rationale'], ln)}}}")
        if r["depends_on"]:
            parts.append(f"\\btxmuted{{{escape(L['depends'])}}}{{{self.links(r['depends_on'])}}}")
        parts.append("\\end{btxreq}")
        return "\n".join(p for p in parts if p != "")

    # ----- traceability
    def render_traceability(self, opts, conv, ln):
        L = self.L
        cols = opts.get("columns", ["needs", "tests"])
        cols = [str(c).strip().lower() if isinstance(c, str) else "?" for c in _as_list(cols)]
        for c in cols:
            if c not in ("needs", "tests"):
                conv.warn(ln, f"traceability column '{safe_repr(c, 16)}' unknown (use needs, tests)")
        cols = [c for c in cols if c in ("needs", "tests")] or ["needs", "tests"]
        reqs = self.select(opts, conv, ln)
        heads = []  # (id, kind)
        if "needs" in cols:
            heads += [(n["id"], "need") for n in self.model.needs]
        if "tests" in cols:
            heads += [(t["id"], "test") for t in self.model.tests]
        if len(heads) > safe.MAX_MATRIX_COLUMNS:
            conv.errors.append((ln, f"traceability matrix would have {len(heads)} columns "
                                    f"(limit {safe.MAX_MATRIX_COLUMNS}); filter or split the needs/tests"))
            return ""
        if not reqs or not heads:
            conv.warn(ln, "directive {=traceability}: nothing to show (no requirements, needs or tests)")
            return ""
        verifies = {t["id"]: set(t["verifies"]) for t in self.model.tests}
        landscape = len(heads) > 8
        limit = 14 if landscape else 8
        chunk = -(-len(heads) // -(-len(heads) // limit))  # balanced chunks
        out = []
        for ci, start in enumerate(range(0, len(heads), chunk)):
            part = heads[start:start + chunk]
            header = [escape(L["requirement"])] + [self.link(h) for h, _ in part]
            rows = []
            for r in reqs:
                cells = [f"{self.link(r['id'], bold=True)}\\ {escape(r['title'])}"]
                for hid, hk in part:
                    on = (hid in r["source"]) if hk == "need" else (r["id"] in verifies.get(hid, ()))
                    cells.append("\\btxcheck" if on else "")
                rows.append(cells)
            spec = ">{\\raggedright\\arraybackslash}X" + "c" * len(part)
            cap = escape(L["trace"]) if ci == 0 else None
            out.append("\\begingroup\\footnotesize\\setlength{\\tabcolsep}{4pt}\n"
                       + table_tex(header, rows, spec, caption=cap, long=True, x=True) + "\n\\endgroup")
        body = "\n\n".join(out)
        if landscape:
            body = "\\begin{landscape}\n" + body + "\n\\end{landscape}"
        return body

    # ----- summary
    def render_reqsummary(self, opts, conv, ln):
        L = self.L
        reqs = self.model.reqs
        if not reqs:
            return ""
        types = [t for t in TYPES if any(r["type"] == t for r in reqs)]
        rows = []
        for t in types:
            cnt = [sum(1 for r in reqs if r["type"] == t and r["priority"] == p) for p in PRIORITIES]
            rows.append([escape(L["types"][t])] + [str(c) for c in cnt] + [f"\\textbf{{{sum(cnt)}}}"])
        tot = [sum(1 for r in reqs if r["priority"] == p) for p in PRIORITIES]
        rows.append([f"\\textbf{{{escape(L['total'])}}}"] + [f"\\textbf{{{c}}}" for c in tot]
                    + [f"\\textbf{{{sum(tot)}}}"])
        header = [escape(L["type"])] + [escape(L["priorities"][p]) for p in PRIORITIES] + [escape(L["total"])]
        t1 = table_tex(header, rows, "lrrrrr", caption=escape(L["summary_type"]))
        srows = [[escape(L["statuses"][s]), str(sum(1 for r in reqs if r["status"] == s))] for s in STATUSES]
        t2 = table_tex([escape(L["status"]), escape(L["count"])], srows, "lr", caption=escape(L["summary_status"]))
        return t1 + "\n\n" + t2

    # ----- control tables
    def render_revisions(self, opts, conv, ln):
        L = self.L
        if not self.revisions:
            conv.warn(ln, "directive {=revisions}: no revisions in document.yaml")
            return ""
        return revisions_table(self.revisions, L, conv, ln)

    def render_approvals(self, opts, conv, ln):
        L = self.L
        if not self.approvals:
            conv.warn(ln, "directive {=approvals}: no approvals in document.yaml")
            return ""
        rows = [[escape(a["name"]), escape(a["role"]), "\\rule{0pt}{2.2em}", escape(a.get("date", ""))]
                for a in self.approvals]
        header = [escape(L[k]) for k in ("name", "role", "signature", "date")]
        return table_tex(header, rows, "p{3.8cm}p{3.8cm}p{3cm}p{2.2cm}", long=len(rows) > 12)

    def render_glossary(self, opts, conv, ln):
        L = self.L
        if not self.glossary:
            conv.warn(ln, "directive {=glossary}: no glossary in document.yaml")
            return ""
        items = sorted(self.glossary.items(), key=lambda kv: kv[0].casefold())
        with conv.context("a table cell"):
            rows = [[f"\\textbf{{{escape(k)}}}", conv.inline(v, ln)] for k, v in items]
        return table_tex([escape(L["term"]), escape(L["definition"])], rows, "p{4cm}X", x=True,
                          long=len(rows) > 15)

    def _anchored_cell(self, it, conv, ln):
        a = _anchor(it["id"]) if self.anchor_once(it["id"], conv, ln) else ""
        self.rendered_other.add(it["id"])
        conv.rendered_other.add(it["id"])
        return f"{a}\\textbf{{{it['id']}}}"

    def render_needs(self, opts, conv, ln):
        L = self.L
        if not self.model.needs:
            conv.warn(ln, "directive {=needs}: no needs defined")
            return ""
        with conv.context("a table cell"):
            rows = [[self._anchored_cell(n, conv, ln), escape(n["title"]), self.md(conv, n["description"], ln)]
                    for n in self.model.needs]
        return table_tex([escape(L["id"]), escape(L["title"]), escape(L["description"])], rows,
                          "lp{4cm}X", x=True, long=len(rows) > 15)

    def render_tests(self, opts, conv, ln):
        L = self.L
        if not self.model.tests:
            conv.warn(ln, "directive {=tests}: no tests defined")
            return ""
        rows = [[self._anchored_cell(t, conv, ln), escape(t["title"]), self.links(t["verifies"])]
                for t in self.model.tests]
        return table_tex([escape(L["id"]), escape(L["title"]), escape(L["verifies"])], rows,
                          "lX>{\\raggedright\\arraybackslash}p{4.2cm}", x=True, long=len(rows) > 15)

    # ----- document control block used by the template
    def control_block(self, conv, skip_revisions=False, skip_approvals=False):
        L = self.L
        parts = []
        if self.revisions and not skip_revisions:
            parts.append(f"\\section*{{{escape(L['revisions'])}}}\n" + self.render_revisions({}, conv, 0))
        if self.approvals and not skip_approvals:
            parts.append(f"\\section*{{{escape(L['approvals'])}}}\n" + self.render_approvals({}, conv, 0))
        if not parts:
            return ""
        return f"\\chapter*{{{escape(L['control'])}}}\n" + "\n\n".join(parts)

    def glossary_block(self, conv):
        L = self.L
        if not self.glossary:
            return ""
        return (f"\\chapter*{{{escape(L['glossary'])}}}\n\\addcontentsline{{toc}}{{chapter}}{{{escape(L['glossary'])}}}\n"
                + self.render_glossary({}, conv, 0))


# ------------------------------------------------------------ conversion
def render_front(cfg, ctx, used=(), bibkeys=None, doc_class="report"):
    """LaTeX for the abstract, the document-control block and the glossary block.

    Returns (abstract, control, glossary_block, converter); the converter carries the warnings and
    denied-TeX findings of these fields. Run it after convert_all so links match the final pass."""
    from .md2tex import Converter

    conv = Converter(doc_class, project=cfg.root, srs=ctx, bibkeys=bibkeys, kbd=cfg.type == "manual")
    paras = [p for p in re.split(r"\n\s*\n", cfg.abstract) if p.strip()]
    with conv.context("the abstract"):
        abstract = " \\par ".join(conv.inline(p.strip()) for p in paras)
    control = glossary_block = ""
    if ctx is not None:
        control = ctx.control_block(conv, skip_revisions="revisions" in used,
                                    skip_approvals="approvals" in used)
        if "glossary" not in used:
            glossary_block = ctx.glossary_block(conv)
    elif cfg.type == "manual" and cfg.revisions:
        L = LABELS[cfg.lang]
        title = escape(L["revisions"])
        control = (f"\\chapter*{{{title}}}\\phantomsection\\addcontentsline{{toc}}{{chapter}}{{{title}}}\n"
                   + revisions_table(cfg.revisions, L, conv, 0))
    return abstract, control, glossary_block, conv


class ConvertFailure(Exception):
    """A converter crash for one file (message names the file)."""


def convert_all(ctx, items, project, bibkeys=None, doc_class="report", slides=None, cv=False, unnumbered=(),
                kbd=False, todo=False):
    """Convert [(rel, markdown)] to LaTeX; returns [(rel, converter, tex)].

    For an SRS context two passes run: the first finds which ids get a link target,
    the second renders links only to those. Without a context it is a single pass.
    cv selects the curriculum-vitae heading mapping; unnumbered lists the files (book preface) with starred headings;
    kbd enables the [[key]] / [[menu > path]] markup (manual documents), capped per document;
    todo enables the {>> note <<} todonotes markup (the todonotes package is loaded), capped per document."""
    from .md2tex import Converter

    budget = {}

    def one(rel, text):
        conv = Converter(doc_class, project=project, srs=ctx, bibkeys=bibkeys, slides=slides, cv=cv,
                         unnumbered=rel in unnumbered, kbd=kbd, kbd_budget=budget, todo=todo)
        try:
            return conv, conv.convert(text)
        except RecursionError:
            raise ConvertFailure(f"{rel}: converter error: input nested too deeply")
        except Exception as e:  # noqa: BLE001 - a converter bug must end as a clean failure
            raise ConvertFailure(f"{rel}: converter error: {type(e).__name__}: {safe_repr(e, 120)}")

    budget.update(n=0, warned=False, todos=0, todo_warned=False, todo_cap=False)
    if ctx is None:
        return [(rel,) + one(rel, text) for rel, text in items]
    ctx.begin_pass(False)
    for rel, text in items:
        one(rel, text)
    ctx.begin_pass(True)
    budget.update(n=0, warned=False, todos=0, todo_warned=False, todo_cap=False)
    return [(rel,) + one(rel, text) for rel, text in items]
