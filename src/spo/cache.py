"""Persistent per-dataset cache for `spo.load()` (plan §5 M1.3).

One folder per (dataset label, cache key). The key is the hash of a
dependency MANIFEST — every input that can change the graph — so a cache hit
is checked, not assumed: on load the manifest is recomputed and compared entry
by entry, and any difference rebuilds.

    <cache root>/<label>-<key12>/
        manifest.json        what the graph was built from (hashes, versions)
        inventory.json       parse_ifc output
        meshes.json          extract_meshes output
        sensors.json         the internal sensor document (3.2)
        graph.trig           asserted + derived, two named graphs
        timeseries.json      hashes of the exports last imported (M3.1)

The cache root defaults to ~/.cache/spo (override: SPO_CACHE_DIR or the
`cache_dir` argument). It is deliberately NOT inside the project folder,
which is cloud-synced: SQLite written into a synced folder has silently
ended up as a 0-byte file before.

What is NOT in the key (assumption L-A4): the time-series files (they only
decide whether SQLite is re-imported) and anything validate() reads
(binding-roles.json, the resolver version, the store state) — a validation
report records those itself and is never cached.
"""

from __future__ import annotations

import hashlib
import json
from importlib import metadata
from pathlib import Path

from spo.graph import naming_convention as nc
from spo.paths import (BEO_ONTOLOGY, BRICK_SENSOR_CLASSES, OCCUPANCY_PROFILES,
                       OCCUPANCY_PROFILES_SCHEMA, PLACEMENT_INPUT_SCHEMAS,
                       QUDT_QUANTITY_KINDS, QUDT_UNITS, RELATION_QUERIES,
                       RELATION_QUERY_DIR, SENSOR_PLACEMENT_SCHEMA, SPATIAL_RELATIONS,
                       SPATIAL_RELATIONS_SCHEMA, SPO_ONTOLOGY, SPO_SHACL,
                       SPO_VOC, user_root)

CACHE_FORMAT = "1"

# Committed inputs that change the graph without being named by the caller.
# Keyed by file name, not path: the key hashes names and bytes, so moving a
# resource does not invalidate existing caches.
STATIC_INPUTS = {
    **{p.name: p for p in (
        SPO_ONTOLOGY, SPO_SHACL, SPO_VOC, BEO_ONTOLOGY,
        *PLACEMENT_INPUT_SCHEMAS.values(), SENSOR_PLACEMENT_SCHEMA,
        BRICK_SENSOR_CLASSES, QUDT_UNITS, QUDT_QUANTITY_KINDS,
        SPATIAL_RELATIONS, OCCUPANCY_PROFILES,
        OCCUPANCY_PROFILES_SCHEMA, SPATIAL_RELATIONS_SCHEMA)},
    # the registry's status queries: its recorded SHA-256 covers them
    **{f"{RELATION_QUERY_DIR}/{q.name}": q
       for q in sorted(RELATION_QUERIES.glob("*.rq"))},
}


def default_root() -> Path:
    """The cache root: $SPO_CACHE_DIR if set, else ~/.cache/spo."""
    return user_root()


def file_hash(path: Path | None) -> str | None:
    """SHA-256 of a file's bytes; None when there is no such file."""
    if path is None or not Path(path).exists():
        return None
    return nc.file_hash(path)


def code_versions() -> dict[str, str]:
    """Every stage's version constant. A rule change that forgets to bump
    its constant is the one way a stale cache can survive (L-A4)."""
    from spo.enrich import enrich_graph, validate
    from spo.graph import build_abox
    from spo.ingest import ingest_sensors, parse_ifc, placements_json
    from spo.viewer import extract_meshes
    versions = {
        "parse_ifc": parse_ifc.PARSER_VERSION,
        "placements_json": placements_json.PLACEMENTS_JSON_VERSION,
        "ingest_sensors": ingest_sensors.INGEST_VERSION,
        "build_abox": build_abox.BUILDER_VERSION,
        "extract_meshes": extract_meshes.EXTRACTOR_VERSION,
        "enrich_graph": enrich_graph.ENRICH_VERSION,
        "validate": validate.VALIDATE_VERSION,
    }
    try:
        from spo import relations
        versions["relations"] = getattr(relations, "RELATIONS_VERSION", "?")
    except ImportError:
        pass
    try:
        versions["spo"] = metadata.version("spo-framework")
    except metadata.PackageNotFoundError:
        versions["spo"] = "unknown"
    return versions


def manifest(ifc: Path, placements: Path | dict | None,
             options: dict) -> dict:
    """What the graph depends on. `placements` may be a dict (a record built
    in memory, e.g. by the viewer); its canonical JSON is hashed then."""
    if isinstance(placements, dict):
        rec_hash = hashlib.sha256(json.dumps(
            placements, sort_keys=True).encode()).hexdigest()
    else:
        rec_hash = file_hash(placements)
    return {
        "cache_format": CACHE_FORMAT,
        "ifc": {"name": Path(ifc).name, "sha256": file_hash(ifc)},
        "placements": rec_hash,
        "static": {k: file_hash(p) for k, p in sorted(STATIC_INPUTS.items())},
        "options": options,
        "code": code_versions(),
    }


def key(m: dict) -> str:
    """The cache key: SHA-256 of the manifest as sorted JSON."""
    return hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()


def folder(root: Path, label: str, m: dict) -> Path:
    """<root>/<dataset label>-<first 12 hex of the key>: one folder per
    distinct input, so a changed input never overwrites an older build."""
    return Path(root) / f"{label}-{key(m)[:12]}"


def diff(old: dict, new: dict, prefix: str = "") -> list[str]:
    """Which manifest entries differ — what a rebuild log should name."""
    out = []
    for k in sorted(set(old) | set(new)):
        a, b = old.get(k), new.get(k)
        if isinstance(a, dict) and isinstance(b, dict):
            out += diff(a, b, f"{prefix}{k}.")
        elif a != b:
            out.append(f"{prefix}{k}")
    return out


def read_json(path: Path) -> dict:
    """A UTF-8 JSON file as a dict."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, doc: dict) -> None:
    """Write `doc` as indented UTF-8 JSON (non-JSON values via str())."""
    Path(path).write_text(json.dumps(doc, indent=2, ensure_ascii=False,
                                     default=str), encoding="utf-8")
