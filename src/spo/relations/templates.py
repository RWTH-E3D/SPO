"""Spatial relations: build-time producers and query-time status queries.

Every relation in the registry (resources/registries/spatial-relations.json) is answered
in one of two moments, never mixed (decision note 20261012 §14, graph
closure):

* **Build time — `derive()` → `compute()`.** Relations whose registry entry
  has a `kernel` are producers. `compute()` evaluates the entry's premise
  and candidate queries, runs the Python kernel over the mesh side channel
  and wall geometry (`_context`), and `derive()` writes the result into the
  derived graph as a base fact: `spo:nearestWindow`, a `spo:PlacementDistance`,
  an `spov:Orientation` property, `spo:onElement`, `bot:adjacentZone`.
* **Query time — `query()` → `status_query()`.** Every relation has a status
  query — compiled from a declaration (hops plus attribute filters,
  spo.relations.declare) or hand-written (`relation-queries/*.rq`) — that reads the asserted + derived graph
  alone and returns rows of `?value ?status ?reason`. Parameters are
  injected as BINDs at the start of `WHERE` (LA23). No mesh, inventory or
  wall geometry is read.

Three-valued results everywhere: a value (or a list), None when the graph
proves there is none, `Undeterminable(reason)` when the facts to decide are
missing. List answers are strict: one undecided candidate makes the whole
answer undeterminable (§13.4).
"""

from __future__ import annotations

import json
import math
import re
from decimal import Decimal
from pathlib import Path

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, RDF, RDFS

from spo.enrich import derive_computed, geometry
from spo.graph import naming_convention as nc
from spo.graph.graph_queries import guid_of
from spo.graph.namespaces import BEO, BOT, GEO, PREFIXES, QUDT_UNIT, SPO, SPOV
from spo.relations import kernels
from spo.relations.registry import Registry, load_registry
from spo.relations.results import Undeterminable
from spo.relations.sparql_text import IRI_UNSAFE, OPAQUE, VAR_END


def _inventory(path: Path | None) -> dict:
    """The parsed inventory JSON, or an empty one when there is none."""
    return json.loads(Path(path).read_text()) if path else {"meta": {}, "entities": [], "relations": []}


def _context(graph: Graph, meshes_path: Path | None, inventory_path: Path | None) -> dict:
    """The producer's side inputs, read once per derive run: the graph, the
    inventory, element meshes and their bounding boxes, wall axis geometry
    and entities by GlobalId. Build time only; `query()` never builds one.
    """
    inv = _inventory(inventory_path)
    meshes = geometry.load_meshes(Path(meshes_path)) if meshes_path else {}
    return {"graph": graph, "inventory": inv, "meshes": meshes,
            "boxes": {guid: geometry.bbox_of(mesh[0]) for guid, mesh in meshes.items()},
            "wall_geoms": geometry.load_wall_geoms(Path(inventory_path)) if inventory_path else {},
            "wall_extents": {},       # guid -> mesh extent in the wall frame, lazily
            "entities": {e["guid"]: e for e in inv["entities"]}}


def _wall_extent(ctx: dict, guid: str):
    """A wall's faces and ends from its mesh (#29), cached per derive run;
    None without axis or mesh."""
    if guid not in ctx["wall_extents"]:
        wg, mesh = ctx["wall_geoms"].get(guid), ctx["meshes"].get(guid)
        ctx["wall_extents"][guid] = geometry.wall_extent(mesh, wg) if wg and mesh else None
    return ctx["wall_extents"][guid]


def _point(graph: Graph, plc: URIRef) -> list[float] | None:
    """The placement's point [x, y, z] from its GeoSPARQL WKT, or None."""
    for shape in graph.objects(plc, GEO.hasGeometry):
        for wkt in graph.objects(shape, GEO.asWKT):
            return derive_computed._parse_point_z(str(wkt))
    return None


def _rooms(graph: Graph, plc: URIRef) -> list[URIRef]:
    """The bot:Space nodes the placement is spo:inZone of, sorted (direct
    membership only: storeys and the site are not rooms)."""
    return sorted((s for s in graph.objects(plc, SPO.inZone)
                   if (s, RDF.type, BOT.Space) in graph), key=str)


def _boundary_complete(graph: Graph, room: URIRef) -> bool:
    """Does the room have space-boundary records (LA9)? A room with at least
    one bot:Interface counts as complete; without any, "no window" cannot be
    told from "boundaries not exported"."""
    # build_abox mints room interfaces only from IfcRelSpaceBoundary records.
    return any((i, RDF.type, BOT.Interface) in graph
               for i in graph.subjects(BOT.interfaceOf, room))


_IRI_UNSAFE, _OPAQUE, _VAR_END = IRI_UNSAFE, OPAQUE, VAR_END


def _inline(expression: str, var: str, iri: str) -> str:
    """Replace ?var / $var by <iri> in query code only — never inside IRIs,
    strings or comments — matching whole variable names."""
    pattern = re.compile(rf"[?$]{re.escape(var)}{_VAR_END}")
    parts = _OPAQUE.split(expression)          # odd indices: opaque tokens
    for k in range(0, len(parts), 2):
        parts[k] = pattern.sub(lambda _m: f"<{iri}>", parts[k])
    return "".join(parts)


def _run(graph: Graph, expression: str, bindings: dict):
    """Run a registry query. Bound IRIs are written into the query text:
    rdflib applies initBindings late for some patterns (in_adjacent_room's
    premise: 4 s with initBindings, 0.01 s inlined, same answer). An IRI with
    characters an IRIREF cannot contain is never inlined — it stays an
    initBinding — so a crafted subject cannot change the query."""
    rest = {}
    for var, value in bindings.items():
        if isinstance(value, URIRef) and not _IRI_UNSAFE.search(str(value)):
            expression = _inline(expression, var, str(value))
        else:
            rest[var] = value
    return graph.query(expression, initNs=PREFIXES, initBindings=rest or None)


def _bindings(entry: dict, subject: URIRef, other: URIRef | None) -> dict:
    """Query variables for the subject role: ?plc for a placement or a pair
    (plus ?other), ?room for a room, ?opening for a window or door."""
    key = {"placement": "plc", "device_pair": "plc", "room": "room",
           "opening": "opening"}[entry["subject"]]
    out = {key: subject}
    if other is not None:
        out["other"] = other
    return out


def _nearest(entry: dict, subject: URIRef, ctx: dict, bindings: dict):
    """Producer for nearest_*: (chosen opening, distance), (None, None) when
    the room has no candidate, or (Undeterminable, None) when the point or a
    candidate's mesh is missing. Distances are horizontal, to the mesh
    bounding-box centroid, ranked on the stored 3-decimal precision with the
    smaller GlobalId winning a tie — the same order nearest_opening.rq reads
    back from the stored C3 distances (LA25)."""
    graph = ctx["graph"]
    point = _point(graph, subject)
    if point is None:
        return Undeterminable("placement has no point geometry"), None
    candidates = {row.c for row in _run(graph, entry["candidates"], bindings)}
    if not candidates:
        return None, None
    measured = []
    for elem in candidates:
        guid = guid_of(graph, elem)
        box = ctx["boxes"].get(guid)
        if box is None:
            return Undeterminable(f"candidate {guid or elem} has no mesh"), None
        measured.append((kernels.horizontal_centroid_distance(point, box), guid, elem))
    # rank on the stored precision (3 decimals, as C3 writes it), so the
    # producer and the status query over stored distances agree on ties
    distance, _, chosen = min(measured, key=lambda item: (round(item[0], 3),
                                                          item[1] or ""))
    return chosen, distance


def _orientation(entry: dict, opening: URIRef, ctx: dict):
    """Producer for opening_orientation: the compass azimuth (degrees from
    true north) of the outward normal of the opening's host wall, or
    Undeterminable naming the missing fact. The host is the unique element
    with `<host> bot:hasSubElement <opening>` (LA17); the indoor side is the
    room the opening itself bounds (LA20)."""
    graph, inv = ctx["graph"], ctx["inventory"]
    # Host topology is read from the graph (graph-first rule): build_abox
    # turns every resolved IfcRelVoids+IfcRelFills pair into
    # <host> bot:hasSubElement <opening>. Hosts of any class count towards
    # uniqueness; a host that is not a beo:Wall is a missing host wall (LA17).
    hosts = set(graph.subjects(BOT.hasSubElement, opening))
    if len(hosts) != 1:
        return Undeterminable("opening has no unique host wall")
    wall = next(iter(hosts))
    wall_guid = guid_of(graph, wall)
    if ((wall, RDF.type, BEO.Wall) not in graph or wall_guid is None or
            wall_guid not in ctx["wall_geoms"] or wall_guid not in ctx["boxes"]):
        return Undeterminable("host wall or its geometry is missing")
    site_sides, room_sides = set(), set()
    for iface in graph.subjects(BOT.interfaceOf, wall):
        if (iface, RDF.type, BOT.Interface) not in graph:
            continue
        for side in graph.objects(iface, BOT.interfaceOf):
            if (side, RDF.type, BOT.Site) in graph:
                site_sides.add(side)
            if (side, RDF.type, BOT.Space) in graph:
                room_sides.add(side)
    if not site_sides or not room_sides:
        return Undeterminable("host wall needs a Site interface and a Space interface")
    # The indoor side is the room the opening itself bounds: an external wall
    # often bounds several rooms, all on its indoor side, so the wall's rooms
    # need not be unique. The wall's own room is the fallback for an opening
    # with no interfaces of its own.
    opening_rooms = {side for iface in graph.subjects(BOT.interfaceOf, opening)
                     if (iface, RDF.type, BOT.Interface) in graph
                     for side in graph.objects(iface, BOT.interfaceOf)
                     if (side, RDF.type, BOT.Space) in graph} & room_sides
    if len(opening_rooms) == 1:
        room = next(iter(opening_rooms))
    elif not opening_rooms and len(room_sides) == 1:
        room = next(iter(room_sides))
    else:
        return Undeterminable("opening bounds no unique room on its host wall")
    room_box = ctx["boxes"].get(guid_of(graph, room))
    rotation = inv["meta"].get("georeference", {}).get("true_north_rotation_deg")
    if room_box is None or rotation is None:
        return Undeterminable("room mesh or true north rotation is missing")
    return kernels.outward_wall_azimuth(ctx["wall_geoms"][wall_guid].normal,
                                        ctx["boxes"][wall_guid], room_box, float(rotation))


def _metric(entry: dict, subject: URIRef, ctx: dict, bindings: dict):
    """Producer for the metric relations, in metres: height_above_floor reads
    the C2 distance back; distance_to_ceiling is the room bounding-box top
    minus the point, for a prismatic room only."""
    graph = ctx["graph"]
    if entry["kernel"] == "existing_c2":
        values = [float(row.value) for row in _run(graph, entry["candidates"], bindings)]
        return values[0] if len(values) == 1 else Undeterminable("C2 height is absent or ambiguous")
    rooms = _rooms(graph, subject)
    if len(rooms) != 1:
        return Undeterminable("placement does not have exactly one room")
    point = _point(graph, subject)
    mesh = ctx["meshes"].get(guid_of(graph, rooms[0]))
    if point is None or mesh is None:
        return Undeterminable("placement point or room mesh is missing")
    value = kernels.room_ceiling_bbox(point, mesh)
    return value if value is not None else Undeterminable("room is not prismatic")


def _host_wall(entry: dict, plc: URIRef, ctx: dict, bindings: dict):
    """Producer for host_wall: a C3.5 `spo:onElement` wall when there is one;
    None for a placement in a room (C3.5 searched its walls); otherwise the
    envelope-wide search — the closest wall whose face (from its mesh, #29) is
    within 0.1 m (LA11); walls without geometry are untested, and only when
    no tested wall qualifies do they make the answer undeterminable. Graph-only, the last two cannot be told apart (LA24)."""
    graph = ctx["graph"]
    existing = sorted((w for w in graph.objects(plc, SPO.onElement)
                       if (w, RDF.type, BEO.Wall) in graph), key=str)
    if existing:
        return existing[0]
    # C3.5 found its nearest candidate wall but could not decide the wall's
    # room-side face (#51): the host is unknown, not absent.
    for note in graph.objects(plc, RDFS.comment):
        if str(note).startswith("host-wall-undecidable:"):
            return Undeterminable(str(note))
    # C3.5 already searched room boundary walls. Its empty result is complete
    # only when a room is available. Envelope-only models need a global search.
    if _rooms(graph, plc):
        return None
    point = _point(graph, plc)
    if point is None:
        return Undeterminable("placement point is missing")
    matches, untested = [], []
    for row in _run(graph, entry["candidates"], bindings):
        wall = row.value
        guid = guid_of(graph, wall)
        extent = _wall_extent(ctx, guid) if guid else None
        if extent is None:
            untested.append(guid or str(wall))    # its faces are unknown
            continue
        d = geometry.point_to_wall_face_dist((point[0], point[1]),
                                             ctx["wall_geoms"][guid], extent)
        if d is not None and d <= derive_computed.HOST_WALL_THRESHOLD:
            matches.append((d, guid, wall))
    if matches:
        return min(matches, key=lambda item: (item[0], item[1]))[2]
    if untested:
        return Undeterminable(f"no wall within 0.1 m among those with geometry; "
                              f"{len(untested)} wall(s) lack axis or mesh geometry")
    return None


def _curie(curie: str) -> URIRef:
    """Expand a registry CURIE (`beo:Window`) with the shared PREFIXES."""
    prefix, _, local = curie.partition(":")
    return URIRef(str(PREFIXES[prefix]) + local)


def _bind_block(bindings: dict) -> str:
    """One BIND per parameter; None leaves the variable unbound. Not a
    VALUES block: rdflib 7.6 drops the row when a VALUES-bound subject has
    no match in an OPTIONAL that matches other subjects (LA23)."""
    lines = []
    for name in sorted(bindings):
        value = bindings[name]
        if value is None:
            continue
        if _IRI_UNSAFE.search(str(value)):
            raise ValueError(f"unsafe IRI for ?{name}: {value!r}")
        lines.append(f"BIND(<{value}> AS ?{name})")
    return "\n  ".join(lines)


def _inject(text: str, block: str, relation_id: str) -> str:
    """`block` placed right after the first `WHERE {` that is query code —
    not inside an IRI, a string or a comment."""
    parts = _OPAQUE.split(text)                # odd indices: opaque tokens
    for k in range(0, len(parts), 2):
        m = re.search(r"\bWHERE\s*\{", parts[k], re.IGNORECASE)
        if m:
            parts[k] = (parts[k][:m.end()] + "\n  " + block
                        + parts[k][m.end():])
            return "".join(parts)
    raise ValueError(f"{relation_id}: query has no 'WHERE {{'")


def status_query(graph: Graph, entry: dict, bindings: dict, text: str):
    """Run a registry status query (decision note 20261012 §14): the
    parameters are BINDs placed first in WHERE — not rdflib initBindings,
    which it evaluates late — and the rows of ?value ?status
    ?reason become value / None / Undeterminable. A list is strict: one
    undeterminable row makes the whole answer undeterminable."""
    rows = list(graph.query(_inject(text, _bind_block(bindings), entry["id"])))
    # statuses: "true"/"false" carry ?value, "none" is a decided absence,
    # "undeterminable" carries ?reason, "skip" marks a row that is not the
    # answer (e.g. a candidate that lost a ranking)
    rows = [r for r in rows if str(r.status) != "skip"]
    undecided = sorted({str(r.reason) for r in rows
                        if str(r.status) == "undeterminable"})
    if undecided:
        return Undeterminable("; ".join(undecided))
    if entry.get("returns") == "list":
        return sorted({r.value for r in rows
                       if str(r.status) == "true" and r.value is not None},
                      key=str)
    if len(rows) != 1:
        raise ValueError(f"{entry['id']}: expected one row, got {len(rows)}")
    if str(rows[0].status) == "none":
        return None
    value = rows[0].value
    if isinstance(value, Literal):
        value = value.toPython()
        # stored measures are xsd:decimal; the API answers float
        return float(value) if isinstance(value, Decimal) else value
    return value


def _status_bindings(entry: dict, subject: URIRef, other: URIRef | None,
                     call: dict) -> dict:
    """All parameters of one status-query call: the entry's fixed `params`,
    the caller's `call_params` mapped from API tokens to IRIs ("Window" ->
    beo:Window; omitted ones only when listed in `optional_params`), and the
    subject variables. A token outside the entry's list is a ValueError; a
    parameter the entry does not take is a TypeError."""
    out = {k: _curie(v) for k, v in entry.get("params", {}).items()}
    for name, tokens in entry.get("call_params", {}).items():
        token = call.get(name)
        if token is None and name not in entry.get("optional_params", ()):
            raise ValueError(f"{entry['id']} needs {name}, one of "
                             f"{sorted(tokens)}")
        if token is not None and token not in tokens:
            raise ValueError(f"{entry['id']}: {name} must be one of "
                             f"{sorted(tokens)}, not {token!r}")
        out[name] = _curie(tokens[token]) if token is not None else None
    for name, token in call.items():
        if token is not None and name not in entry.get("call_params", {}):
            raise TypeError(f"{entry['id']} takes no {name}")
    out.update(_bindings(entry, subject, other))
    return out


def query(graph: Graph, relation_id: str, subject: URIRef, *,
          other: URIRef | None = None, kind: str | None = None,
          level: str | None = None, registry: Registry | None = None,
          **params):
    """Answer one relation from the graph alone, through its status query
    (decision note 20261012 §14, graph closure). Returns one value (or a
    list, for a registry entry with `returns: "list"`; [] when there are
    none), None when a single-valued relation provably has no value, or
    Undeterminable(reason). A pair relation answers with `other` when it
    holds and None when it does not. Meshes and wall geometry are read only
    at build time, by `compute()`."""
    reg = registry or load_registry()
    entry = reg.get(relation_id)
    if entry["subject"] == "device_pair" and other is None:
        raise ValueError(f"{relation_id} needs other placement")
    bindings = _status_bindings(entry, subject, other,
                                {"kind": kind, "level": level, **params})
    v = status_query(graph, entry, bindings, reg.text(entry))
    if entry["subject"] == "device_pair" and isinstance(v, bool):
        return other if v else None
    return v


def compute(graph: Graph, relation_id: str, subject: URIRef, *,
            other: URIRef | None = None, kind: str | None = None,
            meshes_path: Path | None = None, inventory_path: Path | None = None,
            registry: Registry | None = None, _ctx: dict | None = None):
    """The producer path: evaluate a relation from its premise, candidates
    and Python kernel, reading meshes and wall geometry. `derive()` uses it
    to write base facts at build time; queries never reach it. Same result
    contract as `query()`."""
    reg = registry or load_registry()
    entry = reg.get(relation_id)
    if entry["subject"] == "device_pair" and other is None:
        raise ValueError(f"{relation_id} needs other placement")
    ctx = _ctx or _context(graph, meshes_path, inventory_path)
    bindings = _bindings(entry, subject, other)
    # exactly one room — checked here, not in SPARQL: a FILTER NOT EXISTS
    # under pre-bound variables is evaluated over the whole graph by rdflib
    for var in entry.get("single_room", []):
        if len(_rooms(graph, bindings[var])) != 1:
            return Undeterminable(entry.get("premise_reason",
                                            "not exactly one room"))
    if not bool(_run(graph, entry["premise"], bindings).askAnswer):
        return Undeterminable(entry.get("premise_reason",
                                        "relation premise is false"))
    if entry.get("boundary_complete"):
        room = subject if entry["subject"] == "room" else next(iter(_rooms(graph, subject)), None)
        if room is None or not _boundary_complete(graph, room):
            return Undeterminable("room has no space boundaries")
    category = entry["category"]
    if category == "nearest":
        return _nearest(entry, subject, ctx, bindings)[0]
    if category == "metric":
        return _metric(entry, subject, ctx, bindings)
    if category == "orientation":
        return _orientation(entry, subject, ctx)
    if entry["kernel"] == "host_wall_normal_distance":
        return _host_wall(entry, subject, ctx, bindings)
    if entry.get("materialize"):
        # a materialised rule is read back through its property
        prefix, _, local = entry["property"].partition(":")
        values = list(graph.objects(subject, URIRef(str(PREFIXES[prefix]) + local)))
    else:
        values = [row.value for row in _run(graph, entry["candidates"], bindings)]
    if kind:
        class_iri = {"Window": BEO.Window, "Door": BEO.Door}[kind]
        values = [v for v in values if (v, RDF.type, class_iri) in graph]
    values = sorted(set(values), key=str)
    if entry.get("returns") == "list":
        return values
    return values[0] if values else None


def _distance_node(target: Graph, plc: URIRef, elem: URIRef | None,
                   value: float, entry: dict, dataset: str):
    """Write one spo:PlacementDistance for a producer (type from the entry's
    `evidence`), rounded to 3 decimals, with a deterministic IRI and the
    relation id@version in its comment."""
    pid = guid_of(target, plc) or str(plc).rsplit("/", 1)[-1]
    tag = entry["id"] if elem is None else f"{entry['id']}_{nc.slugify(guid_of(target, elem) or str(elem).rsplit('/', 1)[-1])}"
    iri = URIRef(nc.mint_derived_iri(dataset, "dsm", plc=nc.slugify(pid), tag=tag))
    measure_type = SPOV[entry["evidence"].split("/", 1)[1]]
    derive_computed._emit_spatial_measure(target, plc, iri, measure_type,
                                          round(value, 3), elem, plc,
                                          f"DERIVED (rule {entry['id']}@{entry['version']}): {entry['definition']}")


def derive(asserted: Graph, derived_target: Graph, meshes_path: Path | None,
           inventory_path: Path | None, registry: Registry | None = None) -> dict[str, int]:
    """Build time: run every producer entry (one with a `kernel`) through
    `compute()` and write its base facts into `derived_target`; pure
    composers (a status query and no kernel) are skipped — they are answered
    at query time and never stored. Materialising rules (`materialize`) add
    their CONSTRUCT or kernel pairs (bot:adjacentZone). Undeterminable
    results are not written; their reasons stay out of the graph (§14.5a).
    Records the registry SHA-256 and each id@version on the derived graph.
    Returns the number of triples added per relation."""
    reg = registry or load_registry()
    inv = _inventory(inventory_path)
    dataset = inv["meta"].get("dataset")
    source = asserted + derived_target
    ctx = _context(source, meshes_path, inventory_path)
    stats = {}
    for entry in reg.relations:
        key = entry["id"]
        before = len(derived_target)
        if "kernel" not in entry:
            pass                    # a pure composer: answered by its query, never stored
        elif entry.get("materialize"):
            if entry["kernel"] == "shared_boundary_element":
                prefix, _, local = entry["property"].partition(":")
                prop = URIRef(str(PREFIXES[prefix]) + local)
                classes = [URIRef(str(PREFIXES[c.split(":")[0]]) + c.split(":")[1])
                           for c in entry.get("element_classes", [])]
                for s1, s2 in kernels.shared_boundary_pairs(source, classes):
                    derived_target.add((s1, prop, s2))
            else:
                for triple in _run(source, entry["candidates"], {}):
                    derived_target.add(triple)
            source = asserted + derived_target
            ctx["graph"] = source
        elif entry["subject"] == "device_pair" or entry.get("reuse"):
            pass
        else:
            subjects = (set(source.subjects(RDF.type, SPO.SensorPlacement))
                        if entry["subject"] == "placement" else
                        set(source.subjects(RDF.type, BOT.Space))
                        if entry["subject"] == "room" else
                        set(source.subjects(RDF.type, BEO.Window)) | set(source.subjects(RDF.type, BEO.Door)))
            for subject in sorted(subjects, key=str):
                value = compute(source, key, subject, registry=reg, _ctx=ctx)
                if value is None or isinstance(value, Undeterminable):
                    continue
                if entry["category"] == "nearest":
                    bindings = _bindings(entry, subject, None)
                    _, distance = _nearest(entry, subject, ctx, bindings)
                    target_prop = URIRef(str(PREFIXES[entry["property"].split(":")[0]]) + entry["property"].split(":")[1])
                    derived_target.add((subject, target_prop, value))
                    # C3 supplies this evidence for every mesh-backed room opening.
                    c3_evidence = any((d, SPO.hasDistanceType, SPOV.HorizontalEuclidean) in derived_target and
                                      (d, SPO.referenceElement, value) in derived_target
                                      for d in derived_target.objects(subject, SPO.hasPlacementDistance))
                    if not c3_evidence:
                        _distance_node(derived_target, subject, value, distance, entry, dataset)
                elif entry["category"] == "metric":
                    _distance_node(derived_target, subject, None, value, entry, dataset)
                elif entry["category"] == "orientation":
                    guid = guid_of(source, subject)
                    derive_computed._emit_property(
                        derived_target, dataset, subject, guid, SPO.ElementProperty,
                        SPOV.Orientation, round(value, 3), QUDT_UNIT["DEG"],
                        rule=key, source=f"relation {key}@{entry['version']}: host wall normal and true north",
                        comment=f"DERIVED (relation {key}@{entry['version']}): {entry['definition']}")
                elif entry["kernel"] == "host_wall_normal_distance":
                    derived_target.add((subject, SPO.onElement, value))
        if key == "host_wall":
            source = asserted + derived_target
            ctx["graph"] = source
        stats[f"relation-{key}"] = len(derived_target) - before
    if dataset:
        node = URIRef(nc.dataset_base(dataset) + "derived")
        derived_target.add((node, DCTERMS.description,
                            Literal(f"spatial-relations.json sha256:{reg.sha256}")))
        for entry in reg.relations:
            derived_target.add((node, DCTERMS.hasVersion,
                                Literal(f"{entry['id']}@{entry['version']}")))
    return stats
