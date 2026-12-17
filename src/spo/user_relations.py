"""User-defined relations (#27; design note 20261018 §3.1).

    spo.define("co2_neighbours",
               lambda s: s.room.adjacent_rooms.sensors.where(observes="CO2Concentration"),
               version=1, description="CO2 sensors in adjacent rooms",
               path="my-relations.json")
    b = spo.load(ifc, placements=rec, relations="my-relations.json")
    s.co2_neighbours()                                  # a method
    b.sensors.where(co2_neighbours=Sensor.where(...))   # a building block

`define` runs the chain once on a symbolic start, compiles it into one
declaration (spo.relations.pattern) and writes it, with a registry entry,
into the user's own registry file. The built-in registry is never modified,
and a user relation never shadows a built-in one.
"""

from __future__ import annotations

import json
from pathlib import Path

from spo.relations.pattern import Param, PatternError, _vocab
from spo.relations.registry import load_registry

USER_REGISTRY_VERSION = "1.0"

# keyword arguments of Building.relation / the generated methods themselves
_RESERVED = ("at", "other", "kind", "level", "registry", "subject", "relation_id")
# Query methods and properties a navigation name would be shadowed by (#41)
_QUERY_NAMES = ("to", "path", "candidates", "where", "result", "explain", "help", "node_types")

# the registry subject role of a start node type: what Building.relation and
# the generated methods bind the subject to (?plc, ?room)
_ROLES = {"Sensor": "placement", "Room": "room"}


class _Symbol:
    """The symbolic start a chain is run on: it stands for any node of the
    start type."""

    def __str__(self) -> str:
        return "the start"


def _empty() -> dict:
    return {"version": USER_REGISTRY_VERSION, "relations": [], "declarations": {}}


def define(name: str, chain, *, version: int | str, description: str,
           path: str | Path, start: str | None = None,
           params: dict[str, str] | None = None, autofill: bool = False) -> dict:
    """Define a named relation from a query chain and write it into the
    user registry at `path` (created when missing). Returns its entry.

    chain        a function of the start (and of the `params` as keyword
                 arguments) returning a query built by navigation and
                 `.where`: `lambda s: s.room.adjacent_rooms.sensors`
    version      id@version; a new version replaces the old entry, the same
                 version with another chain is a ValueError
    start        the start node type, inferred when the chain is valid on
                 exactly one (Sensor or Room)
    params       {name: spov scheme}, e.g. {"observes": "ObservableScheme"}:
                 the chain takes them as keyword arguments, callers pass a
                 concept of the scheme (`s.co2_like(observes="CO2Concentration")`)
    autofill     take part in path auto-fill (#40, `b.paths`); only for a
                 relation whose meaning does not depend on a rank

    Raises PatternError when the chain is valid on no start (or on several:
    pass `start=`), ValueError when `name` is a built-in relation, pattern
    or navigation name."""
    from spo.q import Query
    path = Path(path)
    version = str(version)
    if name in _QUERY_NAMES:
        raise ValueError(f"{name!r} is a name of the query itself (Query.{name}); "
                         f"a user relation cannot take it")
    user = json.loads(path.read_text()) if path.exists() else _empty()
    others = {**user, "relations": [e for e in user["relations"] if e["id"] != name],
              "declarations": {k: v for k, v in user.get("declarations", {}).items()
                               if k != name}}
    reg = load_registry(user=[(path, others)])
    v = _vocab(reg)
    params = dict(params or {})
    reserved = set(_RESERVED) & set(params)
    if reserved:
        raise ValueError(f"{name}: parameter name(s) {sorted(reserved)} are taken by "
                         f"the call itself; choose others")
    placeholders = {p: Param(p, scheme.removeprefix("spov:")) for p, scheme in params.items()}

    starts = [start] if start else sorted(_ROLES)
    valid, errors = [], []
    for node in starts:
        if node not in v.nodes:
            raise PatternError(f"unknown node type {node!r}")
        try:
            q = chain(Query(None, node, anchor=_Symbol(), registry=reg), **placeholders)
        except (AttributeError, PatternError, TypeError, KeyError) as err:
            errors.append(f"{node}: {err}")
            continue
        if isinstance(q, Query) and q._steps:
            valid.append((node, q))
        else:
            errors.append(f"{node}: the chain must navigate at least one relation")
    if len(valid) != 1:
        found = " and ".join(n for n, _ in valid) or "no start node type"
        raise PatternError(f"{name}: the chain is valid on {found}; pass start= "
                           f"(Sensor or Room)", "; ".join(errors) or None)
    node, q = valid[0]
    if any(len(st) > 3 and st[3] for st in q._steps):
        raise PatternError(f"{name}: the chain narrows a step to one node type "
                           f"(.to() through openings or bounded_by); a defined "
                           f"relation cannot keep that yet — write the hops by hand")
    if node not in _ROLES:
        raise PatternError(f"{name}: a defined relation starts at Sensor or Room, "
                           f"not {node}")

    builtin = load_registry()
    taken = ({e["id"] for e in builtin.relations}
             | {e["pattern"]["as"] for e in builtin.relations if e.get("pattern")}
             | set(builtin.document.get("declarations", {}))
             | set(_vocab(builtin).nav.get(node, {})))
    if name in taken or name in v.nav.get(node, {}):
        raise ValueError(f"{name!r} is already a relation or navigation name; a "
                         f"user relation never shadows another")

    c = q._compiled()
    used = _parameters(c.declaration)
    if used != set(params):
        raise ValueError(f"{name}: the chain uses parameter(s) {sorted(used)} but "
                         f"declares {sorted(params)}")
    first = v.relations[q._steps[0][0]].entry
    end = list(c.end) if len(c.end) > 1 else c.end[0]
    entry = {"id": name, "version": version, "category": "topological",
             "subject": _ROLES[node],
             "api": name + (f"({', '.join(params)})" if params else ""),
             "property": first["property"], "definition": description,
             "declare": name,
             "pattern": {"as": name, "from": node, "to": end, "orm": name,
                         **({"autofill": True} if autofill else {})},
             "source": "user"}
    if c.result == "list":
        entry["returns"] = "list"
    if params:
        entry["call_params"] = {}
        for p, scheme in params.items():
            iri = f"spov:{scheme.removeprefix('spov:')}"
            concepts = {local: f"spov:{local}" for local in _scheme_concepts(iri)
                        if p not in c.param_values or local in c.param_values[p]}
            if not concepts:
                raise PatternError(f"{name}: {scheme!r} is not a concept scheme of "
                                   f"spo-voc.ttl")
            entry["call_params"][p] = concepts

    old = next((e for e in user["relations"] if e["id"] == name), None)
    if old is not None and old["version"] == version:
        if (user["declarations"].get(name) == c.declaration
                and old.get("call_params") == entry.get("call_params")
                and old["pattern"].get("autofill") == entry["pattern"].get("autofill")):
            return old                     # the same definition again
        raise ValueError(f"{name}@{version} is already defined with another "
                         f"chain; raise the version to replace it")
    doc = {**others, "relations": others["relations"] + [entry],
           "declarations": {**others.get("declarations", {}), name: c.declaration}}
    load_registry(user=[(path, doc)])      # compiles and validates before writing
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    return entry


def _scheme_concepts(scheme_curie: str) -> list[str]:
    from spo.relations.declare import _expand
    from spo.relations.vocab import _local, load_vocabulary
    voc = load_vocabulary()
    scheme = _expand(scheme_curie)
    return sorted(_local(c) for c in voc.concepts
                  if scheme in voc.concept_schemes.get(c, ()))


def _parameters(obj) -> set[str]:
    """The call-parameter variables (`?name` attribute values) a compiled
    declaration uses, nested filters included."""
    out = set()
    if isinstance(obj, dict):
        if set(obj) >= {"key", "value"} and str(obj["value"]).startswith("?"):
            out.add(obj["value"][1:])
        for v in obj.values():
            out |= _parameters(v)
    elif isinstance(obj, list):
        for v in obj:
            out |= _parameters(v)
    return out
