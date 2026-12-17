"""Load and validate the spatial-relations registry.

The registry is data, not code: resources/registries/spatial-relations.json (schema
resources/schemas/spatial-relations-2.0.json) lists every relation, and each entry
has a status query — either a declaration (`declare`: hops plus attribute
filters, compiled by spo.relations.declare) or a hand-written .rq file in
relation-queries/ next to it (`query_file`). Adding a relation that the
graph can already answer is a registry entry, plus a declaration or a .rq
file; a relation that needs a new geometric fact also names a `kernel`,
which makes it a build-time producer (see spo.relations.templates).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

import jsonschema
from rdflib import Graph

from spo.graph.namespaces import PREFIXES
from spo.paths import (RELATION_QUERY_DIR, SPATIAL_RELATIONS,
                       SPATIAL_RELATIONS_SCHEMA, USER_RELATIONS_SCHEMA)
from spo.relations.declare import compile_declaration
from spo.relations.vocab import _vocabulary
from spo.relations.vocab import sources as vocab_sources

DEFAULT_PATH = SPATIAL_RELATIONS
SCHEMA_PATH = SPATIAL_RELATIONS_SCHEMA
USER_SCHEMA_PATH = USER_RELATIONS_SCHEMA
# Status queries (`query_file`) live next to the registry.
QUERY_DIR = RELATION_QUERY_DIR


@dataclass(frozen=True)
class Registry:
    """The validated spatial-relations registry
    (resources/registries/spatial-relations.json): its relation entries, the SHA-256
    of the file, of every query file it names and of every compiled
    declaration (recorded as provenance on derived relations), its path,
    and the status-query texts by name: the .rq file name, or
    "declared/<name>" for a compiled declaration (see `query_name`).
    """
    relations: tuple[dict, ...]
    sha256: str
    path: Path
    queries: dict[str, str]
    # the validated document (built-in merged with user registries), and the
    # ids of the user-defined relations in it (#27)
    document: dict = field(default_factory=dict, compare=False, hash=False)
    user_ids: frozenset = frozenset()

    def text(self, entry: dict) -> str:
        """The status query that answers this entry."""
        return self.queries[query_name(entry)]

    def get(self, relation_id: str) -> dict:
        """The registry entry with this id; KeyError when there is none."""
        for item in self.relations:
            if item["id"] == relation_id:
                return item
        raise KeyError(relation_id)


def query_name(entry: dict) -> str:
    """The key of an entry's status query in `Registry.queries`: its
    `query_file`, or "declared/<name>" for a declaration."""
    return entry.get("query_file") or f"declared/{entry['declare']}"


def load_registry(path: Path | str = DEFAULT_PATH,
                  user: tuple | list | str | Path | None = ()) -> Registry:
    """Load and validate the registry against its schema
    (resources/schemas/spatial-relations-2.0.json) and compile its declarations;
    cached per path and content, the query files included.

    `user`: user registries (#27, written by `spo.define`; schema
    resources/schemas/user-relations-1.0.json) loaded next to the built-in one, which
    is never modified. A user relation never shadows a built-in one: a
    clashing id, declaration or pattern name is a ValueError.
    """
    path = Path(path)
    content = path.read_bytes()
    users = [user] if isinstance(user, (str, Path)) else list(user or ())
    user_ids: frozenset = frozenset()
    if users:
        # a path, or (label, document) for one not written yet (spo.define)
        docs = [u if isinstance(u, tuple) else (Path(u), json.loads(Path(u).read_bytes()))
                for u in users]
        doc, user_ids = merge_user(json.loads(content), docs)
        content = json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()
    names = sorted({e["query_file"] for e in json.loads(content).get("relations", [])
                    if isinstance(e, dict) and "query_file" in e})
    files = tuple((n, (path.parent / QUERY_DIR / n).read_bytes()) for n in names)
    reg = _validated_registry(str(path), content, files, vocab_sources())
    return replace(reg, user_ids=user_ids) if user_ids else reg


def merge_user(builtin: dict, users: list[tuple[Path, dict]]) -> tuple[dict, frozenset]:
    """The built-in registry document with the user registries' relations
    and declarations added (their `source` marker dropped). Raises
    ValueError on any name a user registry shares with the built-in one or
    with another user registry."""
    schema = json.loads(USER_SCHEMA_PATH.read_text())
    doc = json.loads(json.dumps(builtin))
    ids = {e["id"] for e in doc["relations"]}
    pattern_names = {e["pattern"]["as"] for e in doc["relations"] if e.get("pattern")}
    decls = set(doc.get("declarations", {}))
    added = set()
    for path, user in users:
        jsonschema.validate(user, schema)
        for name, decl in user.get("declarations", {}).items():
            if name in decls:
                raise ValueError(f"{path}: declaration {name!r} is already defined "
                                 f"(a user relation never shadows another)")
            doc.setdefault("declarations", {})[name] = decl
            decls.add(name)
        for e in user["relations"]:
            p = (e.get("pattern") or {}).get("as")
            if e["id"] in ids or (p and p in pattern_names):
                raise ValueError(f"{path}: relation {e['id']!r} is already defined "
                                 f"(a user relation never shadows another)")
            ids.add(e["id"])
            if p:
                pattern_names.add(p)
            doc["relations"].append({k: v for k, v in e.items() if k != "source"})
            added.add(e["id"])
    _check_navigation(doc)
    return doc, frozenset(added)


def _check_navigation(doc: dict) -> None:
    """ORM navigation names (#23) stay unique per node type when user
    relations are added: a clash is a ValueError at load, not later."""
    seen: dict[tuple[str, str], str] = {}
    for e in doc["relations"]:
        p = e.get("pattern")
        if not p:
            continue
        to = [p["to"]] if isinstance(p["to"], str) else p["to"]
        names = ([(p["from"], p["orm"])] if p.get("orm") else []) + \
                [(t, p["orm_inverse"]) for t in to if p.get("orm_inverse")]
        for key in names:
            if key in seen and seen[key] != e["id"]:
                raise ValueError(f"navigation {key[1]!r} on {key[0]} names both "
                                 f"{seen[key]} and {e['id']}")
            seen[key] = e["id"]


@lru_cache(maxsize=16)
def _validated_registry(path_string: str, content: bytes,
                        files: tuple[tuple[str, bytes], ...] = (),
                        vocabulary: tuple[bytes, ...] | None = None) -> Registry:
    """Validate a registry document and its query files (passed as bytes so
    that lru_cache keys on their content, like the ontology files the
    vocabulary is generated from): schema, unique ids, property
    CURIEs, every declaration compiled against the generated vocabulary,
    every status query, and each producer's kernel and queries, parsed
    before a long derivation starts."""
    path = Path(path_string)
    document = json.loads(content)
    jsonschema.validate(document, json.loads(SCHEMA_PATH.read_text()))
    queries = {name: text.decode("utf-8") for name, text in files}
    vocab = _vocabulary(*(vocabulary or vocab_sources()))
    for name, decl in sorted(document.get("declarations", {}).items()):
        queries[f"declared/{name}"] = compile_declaration(
            name, decl, document.get("premises", {}), vocab)
    ids = [entry["id"] for entry in document["relations"]]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate spatial relation id")
    for entry in document["relations"]:
        prefix = entry["property"].partition(":")[0]
        if prefix not in PREFIXES or not entry["property"].partition(":")[2]:
            raise ValueError(f"{entry['id']}: invalid property CURIE")
        if "query_file" not in entry and "declare" not in entry:
            raise ValueError(f"{entry['id']}: no query_file or declare — every "
                             f"relation is answered by a status query (graph closure)")
        if query_name(entry) not in queries:
            raise ValueError(f"{entry['id']}: no declaration {entry['declare']!r}")
        _check_status_query(entry, queries[query_name(entry)])
        if "kernel" not in entry:
            continue                # a pure composer: no producer to check
        allowed = {
            "topological": {"graph", "host_wall_normal_distance",
                            "shared_boundary_element"},
            "metric": {"existing_c2", "room_ceiling_bbox"},
            "nearest": {"horizontal_centroid_distance"},
            "farthest": set(),
            "orientation": {"outward_wall_azimuth"},
        }
        if entry["kernel"] not in allowed[entry["category"]]:
            raise ValueError(f"{entry['id']}: unsupported kernel {entry['kernel']}")
        if entry["category"] in {"metric", "nearest"} and not entry["evidence"].startswith("PlacementDistance/"):
            raise ValueError(f"{entry['id']}: metric evidence must name a PlacementDistance type")
        for field in ("premise", "candidates"):
            query = entry[field]
            # Parse at load time, before a long graph derivation starts.
            Graph().query(query, initNs=PREFIXES)
        if entry["category"] == "topological" and entry.get("materialize"):
            if not entry["candidates"].lstrip().upper().startswith("CONSTRUCT"):
                raise ValueError(f"{entry['id']}: materialized rule needs CONSTRUCT")
    digest = hashlib.sha256(content)
    for _, text in files:
        digest.update(text)
    for name in sorted(q for q in queries if q.startswith("declared/")):
        digest.update(queries[name].encode("utf-8"))
    return Registry(tuple(document["relations"]), digest.hexdigest(), path,
                    queries, document)


def _check_status_query(entry: dict, text: str) -> None:
    """A status query parses, projects ?value ?status ?reason, and every
    parameter CURIE expands."""
    result = Graph().query(text)       # an empty graph: parse, no real work
    if [str(v) for v in result.vars] != ["value", "status", "reason"]:
        raise ValueError(f"{entry['id']}: {query_name(entry)} must SELECT "
                         f"?value ?status ?reason")
    curies = list(entry.get("params", {}).values()) + [
        c for m in entry.get("call_params", {}).values() for c in m.values()]
    for curie in curies:
        if curie.partition(":")[0] not in PREFIXES:
            raise ValueError(f"{entry['id']}: unknown prefix in {curie}")
