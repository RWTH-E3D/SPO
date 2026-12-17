"""Pattern queries over named relations and node attributes (#22; design
note 20261018 §2).

A pattern is a start node type and a chain of steps, each a named relation
of the registry (an entry's `pattern` block: its name, from → to node
types) with filters on the node it reaches. Users never write ontology
hops: `compile_pattern` expands every step into the hop path of the
relation's declaration and hands ONE declaration to the existing compiler
(spo.relations.declare), so three-valued answers, strict lists and graph
closure carry over unchanged. A one-step pattern compiles to exactly the
relation's own status query (the equivalence test).

The vocabulary — node types, relations, attributes — is generated from the
registry and spo-voc.ttl (`pattern_vocabulary`), never maintained in code.

    Pattern("Sensor", (Step("in_room"), Step("has_opening",
            params={"kind": "Window"}, where={"type": "Window"})))

Front ends (ORM #23, Cypher #24) build Pattern objects; this module checks
and compiles them.
"""

from __future__ import annotations

import copy
import difflib
import re
from dataclasses import dataclass, field
from functools import lru_cache

import pandas as pd
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import SKOS

from spo import vocabulary
from spo.graph.namespaces import QUDT, SPOV
from spo.paths import SPO_VOC
from spo.relations.declare import _expand, compile_declaration
from spo.relations.registry import Registry, load_registry
from spo.relations.results import Undeterminable
from spo.relations.vocab import _local, curie, load_vocabulary, snake

_NUMERIC_FORMS = ("between", "at_least", "at_most")


class PatternError(ValueError):
    """A pattern the vocabulary cannot compile; `hint` names the nearest
    valid name ("did you mean …"), or None."""

    def __init__(self, message: str, hint: str | None = None):
        super().__init__(message + (f" — {hint}" if hint else ""))
        self.hint = hint


def _did_you_mean(word: str, options) -> str | None:
    """The nearest valid names, or — when none is near — the valid names
    (#25: every name error points at a fix)."""
    options = sorted(options)
    close = difflib.get_close_matches(word, options, n=3, cutoff=0.6)
    if close:
        return "did you mean " + " or ".join(repr(c) for c in close) + "?"
    if not options:
        return None
    more = f", … ({len(options)} in all)" if len(options) > 12 else ""
    return "valid: " + ", ".join(options[:12]) + more


@dataclass(frozen=True)
class Step:
    """One named relation; `params` its call parameters by API token
    ({"kind": "Window"}), `where` filters on the node it reaches,
    `inverse` walks it backwards (Room -[in_room^]-> Sensor)."""
    relation: str
    inverse: bool = False
    params: dict = field(default_factory=dict)
    where: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Exists:
    """A nested filter (#23): there is a node of type `node`, reached by the
    pattern relation `relation` (backwards when `inverse`), passing
    `where` — three-valued. Used as a value in a `where`."""
    relation: str
    node: str
    where: dict = field(default_factory=dict)
    inverse: bool = False


@dataclass(frozen=True)
class Param:
    """A call parameter in a filter value (#27): `observes=Param("observes",
    "ObservableScheme")` — any concept of that spov scheme, bound when the
    relation is called (`s.co2_like(observes="CO2Concentration")`)."""
    name: str
    scheme: str


@dataclass(frozen=True)
class Pattern:
    """A start node type, the steps from it, and filters on the start node
    (unanchored patterns only: an anchored start is a given node)."""
    start: str
    steps: tuple[Step, ...] = ()
    where: dict = field(default_factory=dict)


@dataclass(frozen=True)
class CompiledPattern:
    """`declaration` compiled to `text`; `params` the bound query variables
    (unbound optional ones omitted); `var` the subject variable; `anchored`
    False: one row per start node (see `evaluate`)."""
    name: str
    declaration: dict
    text: str
    params: dict
    result: str
    start: str
    end: tuple[str, ...]
    var: str
    anchored: bool = True
    # call parameter -> the concept local names it may take: the values the
    # filtered nodes allow (#27 params, narrowed per node type)
    param_values: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Row:
    """One answer row of an unanchored pattern: status "true" (value),
    "none" (provably no value) or "undeterminable" (reason)."""
    subject: URIRef
    value: object
    status: str
    reason: str


@dataclass(frozen=True)
class PatternVocabulary:
    """What a pattern may name: node types, relations (from → to) and node
    attributes, as DataFrames."""
    nodes: pd.DataFrame
    relations: pd.DataFrame
    attributes: pd.DataFrame


# --- the vocabulary, generated ---------------------------------------------

@dataclass(frozen=True)
class _Relation:
    name: str
    entry: dict
    declaration: str
    frm: str
    to: tuple[str, ...]


@dataclass(frozen=True)
class _Vocab:
    nodes: dict            # node type -> registry node_types entry
    relations: dict        # pattern name -> _Relation
    values: dict           # (node type, attribute) -> {local name: concept IRI}
    numeric: dict          # numeric attribute name -> PropertyKind concept IRI
    nav: dict              # node type -> {ORM name: (relation, inverse)}
    distances: dict = field(default_factory=dict)   # node -> {name: distance concept}
    # node -> {numeric attribute name: concept}: its PropertyKind concepts
    # (registry `numeric`) and its zone-referenced distances
    node_numeric: dict = field(default_factory=dict)


@lru_cache(maxsize=1)
def _property_leaves(voc_ttl: bytes) -> dict[str, URIRef]:
    """Numeric attributes: the leaf concepts of spov:PropertyKindScheme
    (no skos:narrower inside the scheme) that state a qudt:hasUnit — a
    categorical kind such as ConstructionType has none — by snake-case
    local name."""
    g = Graph().parse(data=voc_ttl, format="turtle")
    members = {c for c in g.subjects(SKOS.inScheme, SPOV.PropertyKindScheme)
               if (c, QUDT.hasUnit, None) in g}
    parents = {b for c in members for b in g.objects(c, SKOS.broader) if b in members}
    parents |= {c for c in members if any(n in members for n in g.objects(c, SKOS.narrower))}
    return {snake(_local(c)): c for c in sorted(members - parents, key=str)}


_VOCABS: dict[tuple[str, frozenset], _Vocab] = {}


def _vocab(reg: Registry) -> _Vocab:
    """The pattern vocabulary of a registry, cached per its SHA-256 (the
    built-in one, or merged with user registries)."""
    key = (reg.sha256, reg.user_ids)
    if key not in _VOCABS:
        _VOCABS[key] = _build_vocab(reg)
    return _VOCABS[key]


@lru_cache(maxsize=4)
def _narrower(voc_ttl: bytes, parent: str) -> dict[str, URIRef]:
    """Distance attributes (#26): the concepts narrower than `parent`
    (`spov:ZoneReferencedDistance`) that state a unit, by snake-case name."""
    g = Graph().parse(data=voc_ttl, format="turtle")
    top = URIRef(str(SPOV) + parent.removeprefix("spov:"))
    return {snake(_local(c)): c for c in sorted(g.subjects(SKOS.broader, top), key=str)
            if (c, QUDT.hasUnit, None) in g}


def _build_vocab(reg: Registry) -> _Vocab:
    doc_nodes = _node_types(reg)
    voc = load_vocabulary()
    values = {}
    for node, spec in doc_nodes.items():
        for attr, a in spec.get("attributes", {}).items():
            scheme = _expand(a["scheme"])
            allowed = {_local(c): c for c in sorted(voc.concepts, key=str)
                       if scheme in voc.concept_schemes.get(c, ())}
            if a.get("values"):
                # the concepts this node type can carry (Wall: ExternalWall,
                # InternalWall), checked against the scheme
                picked = {}
                for curie_ in a["values"]:
                    local = curie_.removeprefix("spov:")
                    if local not in allowed:
                        raise ValueError(f"node type {node}: {curie_} is not a concept "
                                         f"of {a['scheme']}")
                    picked[local] = allowed[local]
                allowed = picked
            values[(node, attr)] = allowed
    relations = {}
    for e in reg.relations:
        p = e.get("pattern")
        if not p:
            continue
        to = (p["to"],) if isinstance(p["to"], str) else tuple(p["to"])
        for t in (p["from"], *to):
            if t not in doc_nodes:
                raise ValueError(f"{e['id']}: pattern names unknown node type {t!r}")
        if p["as"] in relations:
            raise ValueError(f"pattern relation {p['as']!r} declared twice")
        relations[p["as"]] = _Relation(p["as"], e, p.get("declare") or e["declare"],
                                       p["from"], to)
    nav: dict = {n: {} for n in doc_nodes}

    def add(node: str, name: str, target: tuple[str, bool]):
        if name in nav[node] and nav[node][name] != target:
            raise ValueError(f"ORM name {name!r} on {node} names both "
                             f"{nav[node][name]} and {target}")
        nav[node][name] = target
    for r in relations.values():
        p = r.entry["pattern"]
        if p.get("orm"):
            add(r.frm, p["orm"], (r.name, False))
        if p.get("orm_inverse"):
            for t in r.to:
                add(t, p["orm_inverse"], (r.name, True))
    distances = {n: _narrower(SPO_VOC.read_bytes(), spec["distances"])
                 for n, spec in doc_nodes.items() if spec.get("distances")}
    leaves = _property_leaves(SPO_VOC.read_bytes())
    by_concept = {c: name for name, c in leaves.items()}
    node_numeric = {}
    for n, spec in doc_nodes.items():
        num = spec.get("numeric")
        if num is True:
            mine = dict(leaves)
        elif num:
            mine = {}
            for curie_ in num:
                c = URIRef(str(SPOV) + curie_.removeprefix("spov:"))
                if c not in by_concept:
                    raise ValueError(f"node type {n}: {curie_} is not a numeric "
                                     f"spov:PropertyKindScheme leaf")
                mine[by_concept[c]] = c
        else:
            mine = {}
        node_numeric[n] = {**mine, **distances.get(n, {})}
    return _Vocab(doc_nodes, relations, values, leaves, nav, distances, node_numeric)


# --- path auto-fill (#40) -----------------------------------------------------

def _autofill_edges(reg: Registry) -> dict[str, list]:
    """Per node type, the navigation steps of relations marked `autofill`, as
    (registry order, inverse, navigation name, node type reached), sorted so
    that an earlier-declared relation, and its forward step, come first."""
    v = _vocab(reg)
    order = {name: i for i, name in enumerate(v.relations)}
    edges: dict[str, list] = {n: [] for n in v.nodes}
    for node, names in v.nav.items():
        for name, (rel, inverse) in names.items():
            r = v.relations[rel]
            if not r.entry["pattern"].get("autofill"):
                continue
            for reached in ((r.frm,) if inverse else r.to):
                edges[node].append((order[rel], inverse, name, reached))
        edges[node].sort()
    return edges


_HOP_LIMITS: dict[tuple[str, frozenset], int] = {}


def hop_limit(registry: Registry | None = None) -> int:
    """The diameter of the auto-fill graph (inverse steps included): the
    longest shortest path between two node types that reach each other.
    Every connected pair is reachable within it; computed from the registry,
    so it follows the relations a contributor adds; cached per registry."""
    reg = registry or load_registry()
    key = (reg.sha256, reg.user_ids)
    if key not in _HOP_LIMITS:
        _HOP_LIMITS[key] = _diameter(_autofill_edges(reg))
    return _HOP_LIMITS[key]


def _diameter(edges: dict[str, list]) -> int:
    longest = 0
    for start in edges:
        seen, frontier, hops = {start}, [start], 0
        while frontier:
            hops += 1
            reached = []
            for node in frontier:
                for *_, t in edges[node]:
                    if t not in seen:
                        seen.add(t)
                        reached.append(t)
            if reached:
                longest = hops
            frontier = reached
    return longest


def candidate_paths(start: str, target: str,
                    registry: Registry | None = None) -> list[tuple[str, ...]]:
    """Every path of auto-fill relations from node type `start` to `target`
    within the hop limit, as navigation names (`("room", "bounded_by")`, the
    same steps as `s.room.bounded_by`); no node type twice, except a target
    equal to the start. Shortest first, ties in registry order."""
    return [names for names, _ in candidate_routes(start, target, registry)]


def candidate_routes(start: str, target: str, registry: Registry | None = None
                     ) -> list[tuple[tuple[str, ...], tuple[frozenset, ...]]]:
    """`candidate_paths` with, per step, the node types it passes through on
    the way to `target` (a step reaching Wall | Slab, of which only a wall
    leads on, passes through {Wall}); `.to()` narrows a step to one of them."""
    reg = registry or load_registry()
    edges = _autofill_edges(reg)
    for n in (start, target):
        if n not in edges:
            raise ValueError(f"unknown node type {n!r}; node types: {', '.join(edges)}")
    limit, found = hop_limit(reg), []

    def walk(node, visited, names, keys, nodes):
        for order, inverse, name, reached in edges[node]:
            step = (names + (name,), keys + ((order, inverse),), nodes + (reached,))
            if reached == target:
                found.append(step)
            elif reached not in visited and len(step[0]) < limit:
                walk(reached, visited | {reached}, *step)
    walk(start, {start}, (), (), ())
    found.sort(key=lambda f: (len(f[0]), f[1]))
    # a step reaching two node types (Window | Door) can give one chain twice
    routes: dict[tuple[str, ...], list[set]] = {}
    for names, _, nodes in found:
        through = routes.setdefault(names, [set() for _ in names])
        for k, n in enumerate(nodes):
            through[k].add(n)
    return [(names, tuple(frozenset(t) for t in through))
            for names, through in routes.items()]


def _node_types(reg: Registry) -> dict:
    return reg.document.get("node_types", {})


def pattern_vocabulary(registry: Registry | None = None) -> PatternVocabulary:
    """The node types, relations (from → to, result) and node attributes a
    pattern may name — generated from the registry and spo-voc.ttl. Node
    types still pending a decision would be flagged `provisional` (none
    since 19 Oct 2026)."""
    reg = registry or load_registry()
    v = _vocab(reg)
    decls = _declarations(reg)
    nodes = pd.DataFrame([{"node": n, "class": s["class"],
                           "provisional": "provisional" in s}
                          for n, s in v.nodes.items()])
    rels = pd.DataFrame([{"relation": r.name, "from": r.frm, "to": " | ".join(r.to),
                          "result": decls[r.declaration]["result"],
                          "orm": r.entry["pattern"].get("orm"),
                          "orm_inverse": r.entry["pattern"].get("orm_inverse"),
                          "definition": r.entry.get("definition")}
                         for r in v.relations.values()])
    attrs = []
    for node, spec in v.nodes.items():
        for attr in spec.get("attributes", {}):
            attrs.append({"node": node, "attribute": attr, "kind": "concept",
                          "values": tuple(v.values[(node, attr)]), "unit_required": False})
        attrs += [{"node": node, "attribute": a, "kind": "numeric",
                   "values": (), "unit_required": True}
                  for a in sorted(v.node_numeric.get(node, {}))]
    return PatternVocabulary(nodes, rels, pd.DataFrame(attrs))


def _declarations(reg: Registry) -> dict:
    return reg.document.get("declarations", {})


def _premises(reg: Registry) -> dict:
    return reg.document.get("premises", {})


# --- expansion ----------------------------------------------------------------

def _invert_hop(hop: str | list[list[str]]) -> str | list[list[str]]:
    if isinstance(hop, list):
        return [[_invert_hop(part) for part in reversed(branch)] for branch in hop]
    return hop[1:] if hop.startswith("^") else "^" + hop


def _reverse(decl: dict, rel: _Relation, from_class: str) -> list[dict]:
    """The declaration's path walked backwards: hops inverted, each node's
    class and attribute filters moved onto the step that now reaches it;
    the far end (the relation's from-node) gets its node type's class."""
    steps = decl["path"]
    if decl["result"] == "rank":
        raise PatternError(f"{rel.name} is a ranking; it cannot be walked backwards")
    if decl.get("node_requires") or any(s.get("filter") for s in steps):
        raise PatternError(f"{rel.name} filters or checks nodes on its way; it "
                           f"cannot be walked backwards")
    if any(s.get("value") for s in steps) or steps[-1].get("where"):
        raise PatternError(f"{rel.name} filters the node it reaches; it cannot "
                           f"be walked backwards")
    out = []
    for k in range(len(steps), 0, -1):
        step = {"hop": _invert_hop(steps[k - 1]["hop"])}
        before = steps[k - 2] if k >= 2 else None
        if before is None:
            step["is"] = from_class
        else:
            for key in ("is", "where"):
                if key in before:
                    step[key] = copy.deepcopy(before[key])
            if before.get("param"):
                raise PatternError(f"{rel.name} takes a parameter inside its "
                                   f"path; it cannot be walked backwards")
        out.append(step)
    return out


def _rename_param(step: dict, old: str, new: str) -> None:
    if step.get("param") == old:
        step["param"] = new
    if step.get("is") == f"?{old}":
        step["is"] = f"?{new}"
    _rename_in_filter(step.get("filter"), old, new)


def _rename_in_filter(flt: dict | None, old: str, new: str) -> None:
    """A parameter variable inside a three-valued filter (attribute values
    `?old`), nested filters included."""
    if not flt:
        return
    for a in flt.get("attrs", []):
        if a["value"] == f"?{old}":
            a["value"] = f"?{new}"
    for e in flt.get("exists", []):
        _rename_in_filter(e.get("filter"), old, new)
        for st in e.get("path", []):
            _rename_param(st, old, new)


def _merge_filters(a: dict | None, b: dict | None) -> dict | None:
    """Two filters on one node, AND-ed."""
    if not a or not b:
        return copy.deepcopy(a or b) or None
    out = copy.deepcopy(a)
    for k, v in b.items():
        out[k] = out.get(k, []) + copy.deepcopy(v)
    return out


class _Expander:
    def __init__(self, reg: Registry):
        self.reg = reg
        self.v = _vocab(reg)
        self.decls = _declarations(reg)
        self.param_values: dict[str, set[str]] = {}

    def node(self, name: str) -> dict:
        if name not in self.v.nodes:
            raise PatternError(f"unknown node type {name!r}",
                               _did_you_mean(name, self.v.nodes))
        return self.v.nodes[name]

    def relation(self, name: str) -> _Relation:
        if name not in self.v.relations:
            raise PatternError(f"unknown relation {name!r}",
                               _did_you_mean(name, self.v.relations))
        return self.v.relations[name]

    def var(self, node: str) -> str:
        return self.node(node).get("var", "node")

    def params(self, rel: _Relation, given: dict, suffix: str,
               steps: list[dict]) -> tuple[dict, tuple[str, ...] | None]:
        """Bound query variables of one step (renamed with `suffix` beyond
        the first step) and the node types its call parameters narrow the
        end to."""
        e = rel.entry
        out = {k: _expand(c) for k, c in e.get("params", {}).items()}
        narrowed = None
        for name, token in given.items():
            tokens = e.get("call_params", {}).get(name)
            if tokens is None:
                raise PatternError(f"{rel.name} takes no parameter {name!r}",
                                   _did_you_mean(name, e.get("call_params", {})))
            if token not in tokens:
                raise PatternError(f"{rel.name}: {name} must be one of "
                                   f"{sorted(tokens)}, not {token!r}",
                                   _did_you_mean(str(token), tokens))
            out[name] = _expand(tokens[token])
            if token in rel.to:
                narrowed = (token,)
        for name in e.get("call_params", {}):
            if name not in given and name not in e.get("optional_params", ()):
                raise PatternError(f"{rel.name} needs {name}, one of "
                                   f"{sorted(e['call_params'][name])}")
        for name, c in e.get("params", {}).items():
            # a fixed parameter that picks one end class narrows the end too
            for t in rel.to:
                if self.v.nodes[t]["class"] == c:
                    narrowed = (t,)
        if suffix:
            # every parameter the path names, bound or not: an unbound one
            # left as ?kind would pick up an earlier step's binding
            for name in {*e.get("params", {}), *e.get("call_params", {})}:
                for s in steps:
                    _rename_param(s, name, name + suffix)
                if name in out:
                    out[name + suffix] = out.pop(name)
        return out, narrowed

    def unit(self, token: str, what: str) -> str:
        """A unit as given — QUDT local name (`DEG`, `unit:DEG`), UCUM
        (`deg`) or symbol (`°`, `W/(m²·K)`, also written `W/(m2.K)`) — as
        its QUDT CURIE. Only the name is resolved: units are checked,
        never converted."""
        units = vocabulary.qudt()["units"]
        t = str(token).strip()
        local = t[5:] if t.startswith("unit:") else t
        if local in units:
            return f"unit:{local}"

        def plain(x: str) -> str:
            return (x.replace("²", "2").replace("³", "3").replace("·", ".")
                    .replace(" ", ""))
        hits = sorted({k for k, u in units.items()
                       if not u.get("deprecated") and t in (u.get("ucum"), u.get("symbol"))}
                      or {k for k, u in units.items() if not u.get("deprecated")
                          and plain(t) in (plain(u.get("ucum") or "\0"),
                                           plain(u.get("symbol") or "\0"))})
        if len(hits) == 1:
            return f"unit:{hits[0]}"
        if len(hits) > 1:
            raise PatternError(f"{what}: unit {token!r} names {len(hits)} QUDT "
                               f"units", "write one of " + ", ".join(hits[:5]))
        names = {k.lower(): k for k in units} | {
            (u.get("ucum") or "").lower(): u["ucum"] for u in units.values() if u.get("ucum")} | {
            plain(u["symbol"]).lower(): plain(u["symbol"])
            for u in units.values() if u.get("symbol") and not u.get("deprecated")}
        close = difflib.get_close_matches(local.lower(), sorted(names), n=3, cutoff=0.6)
        raise PatternError(f"{what}: unknown unit {token!r} (a QUDT name, UCUM "
                           f"code or symbol)", "did you mean " + " or ".join(
                               repr(names[c]) for c in close) + "?" if close else None)

    def filters(self, nodes: tuple[str, ...], where: dict, what: str) -> dict | None:
        """`where` on a node of one of `nodes` types as a three-valued
        declaration `filter` (spo.relations.declare): categorical
        attributes, numeric conditions and nested `Exists` filters."""
        flt = {"attrs": [], "value": [], "exists": []}
        for attr, value in sorted(where.items()):
            if isinstance(value, Exists):
                rel = self.relation(value.relation)
                names = {rel.name, rel.entry["pattern"].get(
                    "orm_inverse" if value.inverse else "orm")} - {None}
                if attr not in names:
                    raise PatternError(f"{what}: the nested filter {attr!r} walks "
                                       f"{rel.name}", "name it " + " or ".join(
                                           repr(n) for n in sorted(names)))
                flt["exists"].append(self.exists(nodes, value, f"{what}.{attr}"))
                continue
            specs = [self.node(n).get("attributes", {}).get(attr) for n in nodes]
            if all(specs) and isinstance(value, Param):
                schemes = {s["scheme"] for s in specs}
                if schemes != {f"spov:{value.scheme.removeprefix('spov:')}"}:
                    raise PatternError(f"{what}: parameter {value.name!r} is a "
                                       f"{value.scheme} concept, but {attr} takes "
                                       f"{' | '.join(sorted(schemes))}")
                allowed = set()
                for n in nodes:
                    allowed |= set(self.v.values[(n, attr)])
                prior = self.param_values.get(value.name)
                self.param_values[value.name] = allowed if prior is None else prior & allowed
                for key in sorted({s["where"] for s in specs}):
                    flt["attrs"].append({"key": key, "value": f"?{value.name}",
                                         "label": attr})
                continue
            if all(specs):
                keys = {s["where"] for s in specs}
                allowed = {}
                for n in nodes:
                    allowed.update(self.v.values[(n, attr)])
                if not isinstance(value, (str, list)) or (isinstance(value, list)
                                                          and not value):
                    raise PatternError(f"{what}: {attr} takes a concept name, not "
                                       f"{value!r}", "one of " + ", ".join(sorted(allowed)))
                concepts = []
                for item in value if isinstance(value, list) else [value]:
                    if not isinstance(item, str):
                        raise PatternError(f"{what}: {attr} cannot be {item!r}; one of "
                                           f"{sorted(allowed)}")
                    local = item.partition(":")[2] if ":" in item else item
                    try:
                        exact = ":" not in item or _expand(item) == allowed.get(local)
                    except ValueError:             # an unknown prefix
                        exact = False
                    if local not in allowed or not exact:
                        raise PatternError(f"{what}: {attr} cannot be {item!r}; one of "
                                           f"{sorted(allowed)}",
                                           _did_you_mean(local, allowed))
                    concepts.append(curie(allowed[local]))
                for key in sorted(keys):
                    flt["attrs"].append({"key": key,
                                         "value": concepts if isinstance(value, list)
                                         else concepts[0],
                                         "label": attr})
            elif all(attr in self.v.node_numeric.get(n, {}) for n in nodes):
                if not isinstance(value, dict) or "unit" not in value:
                    raise PatternError(f"{what}: {attr} takes {{unit, between | "
                                       f"at_least | at_most}}, not {value!r}",
                                       "use between(lo, hi, unit), at_least(x, unit) "
                                       "or at_most(x, unit)")
                kind = self.v.node_numeric[nodes[0]][attr]
                cond = {"property": curie(kind), "unit": self.unit(value["unit"], what)}
                cond.update({k: value[k] for k in _NUMERIC_FORMS if k in value})
                flt["value"].append(cond)
            else:
                known = None
                for n in nodes:      # valid only if every node type takes it
                    mine = set(self.node(n).get("attributes", {})) | set(
                        self.v.node_numeric.get(n, {}))
                    known = mine if known is None else known & mine
                known = known or set()
                raise PatternError(f"{what}: {' | '.join(nodes)} has no attribute "
                                   f"{attr!r}", _did_you_mean(attr, known)
                                   or "attributes: " + ", ".join(sorted(known)))
        return {k: v for k, v in flt.items() if v} or None

    def exists(self, nodes: tuple[str, ...], e: "Exists", what: str) -> dict:
        """A nested filter: there is a node reached by `e.relation` (walked
        backwards when `e.inverse`) of type `e.node` passing `e.where`. The
        relation's premises are on its from-node: the filtered node for a
        forward relation, the reached node for an inverse one."""
        rel = self.relation(e.relation)
        base = self.decls[rel.declaration]
        frm, to = (rel.to, (rel.frm,)) if e.inverse else ((rel.frm,), rel.to)
        if not set(nodes) <= set(frm):
            raise PatternError(f"{what}: {rel.name} starts at {' | '.join(frm)}, "
                               f"not at {' | '.join(nodes)}")
        self.node(e.node)
        if e.node not in to:
            raise PatternError(f"{what}: {rel.name} reaches {' | '.join(to)}, "
                               f"not {e.node}", "use " + " or ".join(
                                   f"{t}.where(...)" for t in to))
        if base["result"] == "rank":
            raise PatternError(f"{what}: {rel.name} is a ranking; it cannot be a "
                               f"nested filter")
        required = set(rel.entry.get("call_params", {})) - set(
            rel.entry.get("optional_params", ()))
        if required:
            raise PatternError(f"{what}: {rel.name} needs {', '.join(sorted(required))}; "
                               f"it cannot be a nested filter yet")
        if e.inverse:
            path = _reverse(base, rel, self.v.nodes[rel.frm]["class"])
        else:
            path = copy.deepcopy(base["path"])
            last = path[-1]
            if len(to) > 1 or last.get("param"):
                last.pop("param", None)
                last["is"] = self.v.nodes[e.node]["class"]
        calls = []
        for item in base.get("requires", []):
            call, why = ((item["premise"], item.get("reason"))
                         if isinstance(item, dict) else (item, None))
            call = re.sub(rf"\(\s*{base['from']}\s*\)", "(.)", call)
            why = why or base.get("reason")
            calls.append({"premise": call, **({"reason": why} if why else {})})
        out = {"path": path}
        if calls:
            out["target_requires" if e.inverse else "requires"] = calls
        if base.get("node_requires"):          # a composed (user) relation
            out["node_requires"] = copy.deepcopy(base["node_requires"])
        # the relation's own filter on the node it reaches joins the nested one
        sub = _merge_filters(path[-1].pop("filter", None),
                             self.filters((e.node,), e.where, what))
        if sub:
            out["filter"] = sub
        return out

    def expand(self, p: Pattern, anchored: bool) -> tuple[dict, dict, str, tuple[str, ...], str]:
        """(declaration, params, result, end node types, name)."""
        self.node(p.start)
        if p.where and anchored:
            raise PatternError("an anchored pattern starts at a given node; filter "
                               "the start node only in an unanchored pattern",
                               "compile with anchored=False to filter every "
                               f"{p.start}, or move the filter onto a step")
        var = self.var(p.start)
        start_filter = self.filters((p.start,), p.where, p.start)
        if not p.steps:
            if anchored:
                raise PatternError("a pattern needs at least one relation",
                                   "add a step, or compile with anchored=False to "
                                   f"list every {p.start}")
            decl = {"from": var, "path": [], "result": "self"}
            if start_filter:
                decl["subject_filter"] = start_filter
            return decl, {}, "self", (p.start,), "pattern"
        decl = {"from": var, "path": []}
        requires, node_requires, params, results = [], [], {}, []
        here: tuple[str, ...] = (p.start,)
        for j, step in enumerate(p.steps):
            rel = self.relation(step.relation)
            base = self.decls[rel.declaration]
            frm, to = (rel.to, (rel.frm,)) if step.inverse else ((rel.frm,), rel.to)
            if not set(here) <= set(frm):
                raise PatternError(
                    f"{step.relation}{'^' if step.inverse else ''} starts at "
                    f"{' | '.join(frm)}, but the pattern is at {' | '.join(here)}",
                    _did_you_mean(step.relation, [r.name for r in self.v.relations.values()
                                                  if set(here) <= {r.frm}])
                    or "relations from " + " | ".join(here) + ": " + ", ".join(
                        sorted(r.name for r in self.v.relations.values()
                               if set(here) <= {r.frm})))
            if base["result"] == "rank" and len(p.steps) > 1:
                raise PatternError(f"{rel.name} is a ranking; it must be the "
                                   f"pattern's only step",
                                   f"query Pattern({rel.frm!r}, (Step({rel.name!r}),)) "
                                   f"on its own and continue from its answer")
            if step.inverse:
                path = _reverse(base, rel, self.v.nodes[rel.frm]["class"])
                if step.params:
                    raise PatternError(f"{rel.name} walked backwards takes no parameters")
                p_out, narrowed = {}, None
            else:
                path = copy.deepcopy(base["path"])
                p_out, narrowed = self.params(rel, step.params, f"_{j + 1}" if j else "", path)
            if not step.inverse and j == 0 and base["from"] != var:
                raise ValueError(f"{rel.declaration}: starts at ?{base['from']}, "
                                 f"node type {p.start} at ?{var}")
            to = narrowed or to
            flt = self.filters(to, step.where, step.relation)
            if flt:
                path[-1]["filter"] = _merge_filters(path[-1].get("filter"), flt)
            # the relation's premises are on its from-node: the subject for a
            # first forward step, otherwise a node of the path
            at = len(decl["path"]) + (len(path) if step.inverse else 0)
            own = base.get("requires", [])
            if at == 0:
                requires = copy.deepcopy(own)
                if base.get("reason"):
                    decl["reason"] = base["reason"]
            else:
                for item in own:
                    call, why = ((item["premise"], item.get("reason"))
                                 if isinstance(item, dict) else (item, None))
                    call = re.sub(rf"\(\s*{base['from']}\s*\)", "(.)", call)
                    nr = {"node": at, "premise": call}
                    if why or base.get("reason"):
                        nr["reason"] = why or base["reason"]
                    node_requires.append(nr)
            for nr in base.get("node_requires", []):
                node_requires.append({**nr, "node": nr["node"] + len(decl["path"])})
            decl["path"] += path
            params.update(p_out)
            results.append("list" if step.inverse else base["result"])
            if base["result"] == "rank":
                decl["rank"] = copy.deepcopy(base["rank"])
            here = to
        if len(p.steps) == 1 and not p.steps[0].inverse:
            # one forward step: the relation's own declaration, untouched but
            # for the step's filters — compiles to its own status query
            name = self.relation(p.steps[0].relation).declaration
            out = copy.deepcopy(self.decls[name])
            out["path"] = decl["path"]
            if start_filter:
                out["subject_filter"] = start_filter
            return out, params, results[0], here, name
        if requires:
            decl["requires"] = requires
        if node_requires:
            decl["node_requires"] = node_requires
        if start_filter:
            decl["subject_filter"] = start_filter
        decl["result"] = "one" if all(r == "one" for r in results) else "list"
        return decl, params, decl["result"], here, "pattern"


def compile_pattern(p: Pattern, registry: Registry | None = None,
                    anchored: bool = True) -> CompiledPattern:
    """Check a pattern against the vocabulary and compile it into one
    status query. PatternError (with a "did you mean" hint) for an unknown
    name, a pattern that does not connect, or a filter the node does not
    take. Every filter is three-valued (#23): a node missing the fact is
    undecided, never silently dropped. `anchored=False`: the query answers
    every node of the start type — one row each: per-row status for
    whole-building matches, an exception to the strict-list rule (19
    Oct 2026; see `evaluate`)."""
    reg = registry or load_registry()
    ex = _Expander(reg)
    decl, params, result, end, name = ex.expand(p, anchored)
    try:
        text = compile_declaration(name, decl, _premises(reg), load_vocabulary())
    except ValueError as err:
        raise PatternError(str(err)) from err
    var = decl["from"]
    if not anchored:
        text = _unanchor(text, var, ex.node(p.start)["class"])
    return CompiledPattern(name, decl, text, params, result, p.start, end, var,
                           anchored, {k: sorted(v) for k, v in ex.param_values.items()})


def compile_disjunction(parts: tuple[CompiledPattern, ...],
                        registry: Registry | None = None) -> CompiledPattern:
    """Combine status rows in SPARQL, grouped by subject and answer value.

    An unbound value is a separate unknown candidate for traversed paths;
    for a start-node filter it is the start node itself. This lets a passing
    start-node condition settle an undecided one, while an undecided path
    candidate still makes an anchored list strict.
    """
    from spo.relations.templates import _bind_block, _inject

    if not parts or any(p is None for p in parts):
        raise PatternError("OR operands must be compiled queries")
    first = parts[0]
    if any((p.start, p.end, p.var, p.anchored) !=
           (first.start, first.end, first.var, first.anchored) for p in parts[1:]):
        raise PatternError("OR operands need the same start and end node types "
                           "and anchor mode")
    var = first.var
    head = f"SELECT DISTINCT ?{var} ?value ?status ?reason WHERE {{"
    branches = []
    for p in parts:
        text = p.text if not p.anchored else _unanchor(
            p.text, var, _vocab(registry or load_registry()).nodes[p.start]["class"])
        if p.params:
            text = _inject(text, _bind_block(p.params), p.name)
        if head not in text:
            raise PatternError("OR operand has an unexpected status-query head")
        body = text.split(head, 1)[1].rsplit("}", 1)[0]
        # Subquery scope keeps each declaration's private variables apart.
        branches.append(
            "{ SELECT DISTINCT ?" + var + " ?value ?status ?reason WHERE {" + body + "} }\n"
            + f"BIND(IF(BOUND(?value), ?value, "
            + (f"?{var}" if p.result == "self" else "?_missing")
            + ") AS ?candidate)\n"
            + "FILTER(?status != \"skip\")")
    prefixes = ("# pattern_or — compiled Kleene OR of pattern status queries\n"
                + first.text.split("\n", 1)[1].split("SELECT DISTINCT", 1)[0])
    union = " UNION ".join("{ " + b + " }" for b in branches)
    projection = (f"?{var} ?value ?status ?reason " if not first.anchored
                  else "?value ?status ?reason ")
    text = (prefixes + f"SELECT DISTINCT {projection}WHERE {{\n"
            + "  { SELECT ?" + var + " ?candidate "
            + "(MAX(IF(?status = \"true\", 1, 0)) AS ?_passes) "
            + "(MAX(IF(?status = \"undeterminable\", 1, 0)) AS ?_unknowns) "
            + "(MIN(IF(?status = \"undeterminable\", STR(?reason), \"~~~\")) AS ?_why) "
            + "WHERE { " + union + " } GROUP BY ?" + var + " ?candidate }\n"
            + '  BIND(IF(?_passes > 0, "true", IF(?_unknowns > 0, '
            + '"undeterminable", "none")) AS ?status)\n'
            + '  BIND(IF(?status = "undeterminable", ?_why, "") AS ?reason)\n'
            + '  BIND(IF(?status = "true", ?candidate, ?_missing) AS ?value)\n}\n')
    result = "one" if all(p.result == "self" for p in parts) else "list"
    return CompiledPattern("pattern_or", {}, text, {}, result, first.start,
                           first.end, var, first.anchored)


def _unanchor(text: str, var: str, cls: str) -> str:
    """The status query over every ?var of class `cls` (its filter, if any,
    is the declaration's `subject_filter`): the subject comes from a graph
    pattern instead of a BIND, and the projection carries it."""
    head = "SELECT DISTINCT ?value ?status ?reason WHERE {"
    if head not in text:
        raise ValueError("compiled status query has an unexpected head")
    return text.replace(head, f"SELECT DISTINCT ?{var} ?value ?status ?reason WHERE {{\n  "
                        f"?{var} a {cls} .", 1)


def evaluate(graph: Graph, compiled: CompiledPattern, subject: URIRef | None = None):
    """Run a compiled pattern.

    Anchored (`subject` the start node's IRI — a placement for Sensor):
    the value, a list (sorted, strict: one undecided candidate makes it
    Undeterminable), None when provably none, or Undeterminable(reason) —
    the rules of `templates.status_query`.

    Unanchored: a list of Row, one per start node and value; an undecided
    start node never hides the others (19 Oct 2026)."""
    from spo.relations.templates import _bind_block, _inject, status_query
    if compiled.anchored:
        if subject is None:
            raise ValueError("an anchored pattern needs its subject")
        entry = {"id": compiled.name,
                 "returns": "list" if compiled.result == "list" else "one"}
        return status_query(graph, entry, {**compiled.params,
                                           compiled.var: URIRef(subject)},
                            compiled.text)
    if subject is not None:
        raise ValueError("an unanchored pattern takes no subject")
    text = compiled.text
    if compiled.params:
        text = _inject(text, _bind_block(compiled.params), compiled.name)
    rows = {}
    for r in graph.query(text):
        st = str(r.status)
        if st == "skip":
            continue
        subj = r[compiled.var]
        value = r.value
        if isinstance(value, Literal):
            value = value.toPython()
        if st == "true" and value is None:
            st = "none"        # an empty list
        rows[(subj, value, st, str(r.reason or ""))] = None
    out = [Row(*k) for k in rows]
    # a subject with a value never also reports "none"
    valued = {r.subject for r in out if r.status == "true"}
    out = [r for r in out if not (r.status == "none" and r.subject in valued)]
    return sorted(out, key=lambda r: (str(r.subject), str(r.value), r.status))
