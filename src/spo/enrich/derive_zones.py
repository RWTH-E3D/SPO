"""Occupancy layers: the first spo:FunctionalZone rule (#26; design note
20261018 §6).

Layer heights are data (resources/registries/occupancy-profiles.json), never code and
never a parse-time user input. For every registered profile, room and
layer this step mints one zone in the derived graph:

    zone  a spo:FunctionalZone ;
          spo:hasFunctionalZoneType <profile zone_type> ;   # spov:OccupancyZone
          prov:wasDerivedFrom <room> ;
          prov:wasGeneratedBy <activity> ;                   # method + version
          prov:generatedAtTime "<build time>" ;              # SHACL rule 5
          rdfs:label "<profile> <layer> of <room name>" ;
          dcterms:identifier "<profile>@<version>/<layer>" .

and puts each placement into the layer its C2 height falls in
(`spo:inZone <zone>`, derived, so provenance-tagged by its graph). A
placement needs exactly one room and exactly one C2 height in metres;
otherwise it gets no membership, and the query side reports it as
undeterminable. Bounds: `from <= h < to`, except the profile's topmost
layer, which also includes its upper bound (decided 19 Oct 2026;
LA39).

Horizontal setbacks (#28): a profile's `horizontal` entries with
`applies_to` are applied too — every wall or opening of the room they name
must be at least the entry's `default` away, measured by the C10 face
distance (`spov:HorizontalToFace`). A failed setback decides "not in the
zone"; an untyped wall, an opening without a typed host wall, or a missing
distance leaves membership undecided (`check_setbacks`). Entries without
`applies_to` are recorded only (EN 16798-3 D and G, 19 Oct 2026).

Custom bounds and setbacks at query time do not come here: they use the
same `membership` on the stored facts (`Building.occupancy(bounds=...,
setbacks=...)`) and mint nothing.
"""

from __future__ import annotations

import datetime
import json
import math
from pathlib import Path

import jsonschema
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, PROV, RDF, RDFS

from spo.graph import naming_convention as nc
from spo.graph.namespaces import BEO, BOT, QUDT, QUDT_UNIT, SPO, SPOV
from spo.paths import OCCUPANCY_PROFILES, OCCUPANCY_PROFILES_SCHEMA

ZONES_VERSION = "1.1.0"   # 1.1: horizontal setbacks (#28)
SCHEMA = OCCUPANCY_PROFILES_SCHEMA


def load_profiles(path: Path = OCCUPANCY_PROFILES) -> list[dict]:
    """The registered profiles, validated against their schema; each
    profile's layers must not overlap."""
    doc = json.loads(Path(path).read_text())
    jsonschema.validate(doc, json.loads(SCHEMA.read_text()))
    for p in doc["profiles"]:
        check_layers(p["id"], [(x["name"], x["from"], x["to"]) for x in p["layers"]])
        for h in p.get("horizontal", []):
            if "applies_to" in h:
                check_setback(f"{p['id']} {h['code']}", h["applies_to"]["types"], h["default"])
    return doc["profiles"]


def check_setback(what: str, types, minimum) -> None:
    """An applied setback names element types (a list of strings) and a
    finite, non-negative distance in metres."""
    if not isinstance(types, (list, tuple)) or not types or \
            not all(isinstance(t, str) for t in types):
        raise ValueError(f"{what}: types must be a list of element types, not {types!r}")
    if isinstance(minimum, bool) or not isinstance(minimum, (int, float)) or \
            not math.isfinite(minimum) or minimum < 0:
        raise ValueError(f"{what}: the setback must be a finite distance >= 0 m, "
                         f"not {minimum!r}")


def check_layers(what: str, layers: list[tuple[str, float, float]]) -> None:
    """Layers are non-empty, distinctly named, non-overlapping intervals."""
    if not layers:
        raise ValueError(f"{what}: no layers")
    names = [n for n, _, _ in layers]
    if len(set(names)) != len(names):
        raise ValueError(f"{what}: layer names repeat: {names}")
    ordered = sorted(layers, key=lambda x: x[1])
    for name, lo, hi in ordered:
        if hi <= lo:
            raise ValueError(f"{what}: layer {name} is empty ({lo} to {hi})")
    for (a, _, ahi), (b, blo, _) in zip(ordered, ordered[1:]):
        if blo < ahi:
            raise ValueError(f"{what}: layers {a} and {b} overlap")


def layer_of(height: float, layers: list[tuple[str, float, float]]) -> str | None:
    """The layer a height falls in: from <= h < to, the topmost layer's
    upper bound included. None when it falls in no layer."""
    top = max(hi for _, _, hi in layers)
    for name, lo, hi in layers:
        if lo <= height < hi or (hi == top and lo <= height <= hi):
            return name
    return None


def rooms_of(graph: Graph, plc: URIRef) -> set:
    return {z for z in graph.objects(plc, SPO.inZone) if (z, RDF.type, BOT.Space) in graph}


def heights_of(graph: Graph, plc: URIRef) -> set[tuple[float, URIRef | None]]:
    """The distinct C2 heights of a placement as (value, unit)."""
    out = set()
    for d in graph.objects(plc, SPO.hasPlacementDistance):
        if (d, SPO.hasDistanceType, SPOV.HeightAboveFloor) not in graph:
            continue
        for q in graph.objects(d, QUDT.quantityValue):
            for v in graph.objects(q, QUDT.numericValue):
                out.add((float(v.toPython()), graph.value(q, QUDT.hasUnit)))
    return out


def decided_height(graph: Graph, plc: URIRef) -> tuple[float | None, str]:
    """(height in metres, "") when the placement has exactly one room and
    exactly one C2 height in metres; (None, reason) otherwise."""
    if len(rooms_of(graph, plc)) != 1:
        return None, "the placement is in no room, or in two (IFC container and C1 disagree)"
    hs = heights_of(graph, plc)
    if not hs:
        return None, "the placement has no C2 height above floor"
    if len(hs) > 1:
        return None, "the placement has several C2 heights above floor"
    (h, unit), = hs
    if unit != QUDT_UNIT["M"]:
        return None, f"the C2 height is stated in {unit}, not metres"
    return h, ""


def setbacks_of(profile: dict) -> list[dict]:
    """The applied horizontal setbacks of a profile (#28): its `horizontal`
    entries with `applies_to`, as {code, types, on_wall, min}. Entries
    without `applies_to` are recorded only (D, G: 19 Oct 2026)."""
    out = []
    for h in profile.get("horizontal", []):
        if "applies_to" in h:
            a = h["applies_to"]
            out.append({"code": h["code"], "types": [_spov(t) for t in a["types"]],
                        "on_wall": _spov(a["on_wall"]) if a.get("on_wall") else None,
                        "min": float(h["default"])})
    return out


def _spov(token: str) -> URIRef:
    """`ExternalWall` or `spov:ExternalWall` as the concept IRI."""
    return URIRef(str(SPOV) + str(token).removeprefix("spov:"))


def _wall_types() -> set[URIRef]:
    """The element types a wall can carry: the registry's Wall node type
    (#22, narrowed per node type) — data, not a list in code."""
    from spo.relations.registry import load_registry
    wall = load_registry().document["node_types"]["Wall"]
    return {_spov(v) for v in wall["attributes"]["type"]["values"]}


def _who(graph: Graph, node: URIRef) -> str:
    """An element as a reader can find it: its name and GlobalId."""
    guid = str(graph.value(node, DCTERMS.identifier) or str(node).rsplit("/", 1)[-1])
    label = graph.value(node, RDFS.label)
    return f"{label} ({guid})" if label else guid


def check_setbacks(graph: Graph, plc: URIRef, room: URIRef,
                   setbacks: list[dict]) -> tuple[str, str]:
    """("true" | "none" | "undeterminable", reason) for the horizontal
    setbacks of one placement in its room (#28). Every wall and opening
    bounding the room that a setback applies to must be at least `min`
    away (C10 face distance). A failed setback decides "none" even when
    another is undecided; otherwise an untyped wall (undecided), an
    opening without a typed host wall, or a missing distance is
    "undeterminable"."""
    if not setbacks:
        return "true", ""
    elements = {e for i in graph.subjects(BOT.interfaceOf, room)
                if (i, RDF.type, BOT.Interface) in graph
                for e in graph.objects(i, BOT.interfaceOf) if e != room}
    dist, units_bad = {}, set()
    for d in graph.objects(plc, SPO.hasPlacementDistance):
        if (d, SPO.hasDistanceType, SPOV.HorizontalToFace) in graph:
            ref = graph.value(d, SPO.referenceElement)
            for q in graph.objects(d, QUDT.quantityValue):
                if graph.value(q, QUDT.hasUnit) != QUDT_UNIT["M"]:
                    units_bad.add(ref)       # checked, never converted
                    continue
                for v in graph.objects(q, QUDT.numericValue):
                    dist.setdefault(ref, set()).add(float(v.toPython()))
    # the room's elements: its interfaces, and anything C10 measured from in
    # it — so a missing interface cannot hide a wall the sensor is close to
    elements |= set(dist) | units_bad
    walls = {e for e in elements if (e, RDF.type, BEO.Wall) in graph}
    openings = {e for e in elements
                if (e, RDF.type, BEO.Window) in graph or (e, RDF.type, BEO.Door) in graph}
    wall_types = _wall_types()
    failed, undecided = [], []
    for sb in setbacks:
        targets = []
        for w in sorted(walls, key=str):
            types = set(graph.objects(w, SPO.hasElementType))
            if not types:
                if wall_types & set(sb["types"]):
                    undecided.append(f"wall {_who(graph, w)} has no element type")
            elif types & set(sb["types"]):
                targets.append(w)
        for o in sorted(openings, key=str):
            if not set(graph.objects(o, SPO.hasElementType)) & set(sb["types"]):
                continue
            if sb["on_wall"] is None:
                targets.append(o)
                continue
            hosts = set(graph.subjects(BOT.hasSubElement, o))
            host_types = {t for h in hosts for t in graph.objects(h, SPO.hasElementType)}
            if not hosts or not host_types:
                undecided.append(f"opening {_who(graph, o)} has no typed host wall")
            elif sb["on_wall"] in host_types:
                targets.append(o)
        for e in targets:
            ds = dist.get(e)
            if e in units_bad:
                undecided.append(f"the face distance to {_who(graph, e)} is not in metres")
            elif not ds or len(ds) > 1:
                undecided.append(f"no single face distance to {_who(graph, e)}")
            elif next(iter(ds)) < sb["min"]:
                failed.append(f"{next(iter(ds)):.3f} m from {_who(graph, e)} "
                              f"(setback {sb['code']}: {sb['min']} m)")
    if failed:
        return "none", "; ".join(failed)
    if undecided:
        return "undeterminable", "; ".join(sorted(set(undecided)))
    return "true", ""


def membership(graph: Graph, plc: URIRef, layers: list[tuple[str, float, float]],
               setbacks: list[dict]) -> tuple[str | None, str, str]:
    """(layer, status, reason) of one placement: the vertical rule (#26)
    and the horizontal setbacks (#28), three-valued."""
    h, why = decided_height(graph, plc)
    if h is None:
        return None, "undeterminable", why
    layer = layer_of(h, layers)
    if layer is None:
        return None, "none", ""
    (room,) = rooms_of(graph, plc)
    status, why = check_setbacks(graph, plc, room, setbacks)
    return (layer if status == "true" else None), status, why


def zone_iri(dataset: str, profile: dict, room: URIRef, layer: str, base: str) -> URIRef:
    room_local = str(room)[len(base):] if str(room).startswith(base) else nc.slugify(str(room))
    return URIRef(nc.mint_derived_iri(dataset, "fz", profile=profile["id"],
                                      version=profile["version"], room=room_local,
                                      layer=layer))


def derive(graph: Graph, target: Graph, dataset: str, base: str,
           profiles: list[dict] | None = None) -> dict:
    """Mint the occupancy zones and memberships of every registered profile
    into `target` (the derived graph), reading rooms and C2 heights from
    `graph` (asserted + derived). Returns counts."""
    profiles = load_profiles() if profiles is None else profiles
    now = Literal(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  datatype=None)
    rooms = sorted(set(graph.subjects(RDF.type, BOT.Space)), key=str)
    placements = sorted(set(graph.subjects(RDF.type, SPO.SensorPlacement)), key=str)
    stats = {"zones": 0, "zone-members": 0, "zone-undecided": 0}
    for p in profiles:
        act = URIRef(nc.mint_derived_iri(dataset, "act", method="occupancy",
                                         profile=p["id"], version=p["version"]))
        target.add((act, RDF.type, PROV.Activity))
        target.add((act, DCTERMS.identifier,
                    Literal(f"occupancy-layers/{p['id']}@{p['version']}")))
        src = p["source"]
        target.add((act, RDFS.comment, Literal(
            f"derive_zones {ZONES_VERSION}: occupancy layers of profile {p['id']}@"
            f"{p['version']} — {src['document']}"
            + (f", {src['clause']}" if src.get("clause") else "")
            + f". {src['note']}")))
        zone_type = URIRef(str(SPOV) + p["zone_type"].removeprefix("spov:"))
        layers = [(x["name"], float(x["from"]), float(x["to"])) for x in p["layers"]]
        for room in rooms:
            name = graph.value(room, RDFS.label) or str(room)[len(base):]
            for layer, _, _ in layers:
                z = zone_iri(dataset, p, room, layer, base)
                target.add((z, RDF.type, SPO.FunctionalZone))
                target.add((z, SPO.hasFunctionalZoneType, zone_type))
                target.add((z, PROV.wasDerivedFrom, room))
                target.add((z, PROV.wasGeneratedBy, act))
                target.add((z, PROV.generatedAtTime, now))
                target.add((z, RDFS.label, Literal(f"{p['id']} {layer} of {name}")))
                target.add((z, DCTERMS.identifier,
                            Literal(f"{p['id']}@{p['version']}/{layer}")))
                stats["zones"] += 1
        setbacks = setbacks_of(p)
        for plc in placements:
            layer, status, _ = membership(graph, plc, layers, setbacks)
            if status == "undeterminable":
                stats["zone-undecided"] += 1
                continue
            if layer is None:
                continue
            (room,) = rooms_of(graph, plc)
            target.add((plc, SPO.inZone, zone_iri(dataset, p, room, layer, base)))
            stats["zone-members"] += 1
    return stats
