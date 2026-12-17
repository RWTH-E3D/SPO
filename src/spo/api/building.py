"""The `Building` session — what `spo.load()` returns (plan §3, §5 M1).

A handle over one building's knowledge graph, held in process (R1-Q2): no
server, no port. The graph is an rdflib Dataset with two named graphs —
`asserted` (what the IFC and the installation record state) and `derived`
(what enrich worked out, thrown away and rebuilt on every build) — and every
query reads their union. The graph is built once and cached on disk
(spo.cache), so a notebook reopening the same inputs gets it back in seconds.

    b = spo.load("house.ifc", placements="house-placements.json")
    b.sensors(observes="CO2Concentration", in_room_with="Window")
    b.sensor("37").closest_opening("Window")
    b.sensor("37").readings("2026-08-25T07:00", "2026-08-25T08:00")
    b.validate(requirement, time_window=("2026-08-25T07:00", "2026-08-25T08:00"))
    b.sparql("SELECT ...")          # the long tail
"""

from __future__ import annotations

import json
import logging
import warnings
from pathlib import Path
from typing import Any

import pandas as pd
from rdflib import Dataset as RDFDataset
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF

from spo import cache
from spo.api.entities import Channel, Element, Room, Sensor
from spo.api.names import display_name
from spo.dataset import Dataset
from spo.graph.namespaces import BOT, SOSA, SPO, bind_all
from spo.provenance.run_logger import RunLogger
from spo.relations.results import Undeterminable

LOAD_VERSION = "0.2.0"
_log = logging.getLogger("spo")


class GraphInvalid(ValueError):
    """The built graph violates the SPO SHACL shapes (SHACL rejects)."""


class Building:
    """One building's knowledge graph plus the files it was built from."""

    def __init__(self, *, dataset: Dataset, graph: RDFDataset,
                 inventory: dict, sensor_doc: dict, cache_dir: Path,
                 manifest: dict, meshes_path: Path | None,
                 timeseries_url: str | None = None,
                 shacl_report: str | None = None,
                 record_source: Path | dict | None = None,
                 relations: tuple[Path, ...] = (), registry=None):
        self.dataset = dataset
        self.graph = graph
        self.inventory = inventory
        self.sensor_doc = sensor_doc
        self.cache_dir = Path(cache_dir)
        self.manifest = manifest
        self.meshes_path = meshes_path
        self.shacl_report = shacl_report
        # the installation record this building was loaded with (path or
        # dict) — what viewer() edits by default
        self.record_source = record_source
        self._timeseries_url = timeseries_url
        self._engine = None
        self._user_relations = tuple(Path(p) for p in relations)
        # read once, at load: the answers match the cache key's bytes (#27)
        self._registry = registry
        base = Namespace(dataset.base)
        self.asserted: Graph = graph.graph(base["asserted"])
        self.derived: Graph = graph.graph(base["derived"])
        self._entities = {e["guid"]: e for e in inventory["entities"]}

    # --- representation ----------------------------------------------------

    def __repr__(self) -> str:
        gaps = len(self.sensor_doc["meta"].get("gaps", []))
        return (f"<spo.Building {self.dataset.label} ({self.dataset.id}): "
                f"{len(self.asserted)} asserted + {len(self.derived)} derived "
                f"triples, {len(self.sensor_doc['placements'])} placed "
                f"sensors" + (f", {gaps} gap(s) — see .gaps()" if gaps else "")
                + ">")

    def gaps(self) -> pd.DataFrame:
        """What the load could not resolve but refused to guess or drop: one
        row per gap with its kind, subject, detail and, where known, how to
        close it (`fix`). A gap never fails the load."""
        return pd.DataFrame(
            [{"kind": g["kind"], "subject": g["subject"],
              "detail": g["detail"], "fix": g.get("fix")}
             for g in self.sensor_doc["meta"].get("gaps", [])],
            columns=["kind", "subject", "detail", "fix"])

    def viewer(self, record: str | Path | dict | None = None):
        """Edit an installation record against this building's IFC inventory.
        Defaults to the record the building was loaded with (R3-Q6); a
        building loaded without one starts from an empty record."""
        from spo.viewer.widget import InstallationForm
        return InstallationForm(self, record=record if record is not None
                                else self.record_source)

    @property
    def union(self) -> Graph:
        """Asserted + derived as one graph (a copy — safe to mutate)."""
        return self.asserted + self.derived

    # --- the long tail -----------------------------------------------------

    def sparql(self, query: str, **bindings: Any) -> pd.DataFrame:
        """Run a SPARQL SELECT/ASK over asserted + derived.

        `bindings` pre-bind variables (strings starting with http become IRIs).
        SELECT returns a DataFrame (one column per variable, Python values);
        ASK returns a bool."""
        init = {k: (URIRef(v) if isinstance(v, str) and v.startswith("http")
                    else v) for k, v in bindings.items()}
        g = self._union_cached()
        res = g.query(query, initBindings=init or None)
        if res.type == "ASK":
            return bool(res.askAnswer)
        cols = [str(v) for v in res.vars]
        rows = [[(t.toPython() if isinstance(t, Literal) else
                  (str(t) if t is not None else None)) for t in row]
                for row in res]
        return pd.DataFrame(rows, columns=cols)

    def _union_cached(self) -> Graph:
        if getattr(self, "_union", None) is None:
            self._union = self.union
            bind_all(self._union, Namespace(self.dataset.base))
        return self._union

    # --- entities ------------------------------------------------------------

    def _element(self, guid: str) -> Element | None:
        e = self._entities.get(guid)
        if e is None or not e.get("iri"):
            return None
        iri = URIRef(e["iri"])
        etype = next((str(o).rsplit("#", 1)[-1] for o in
                      self._union_cached().objects(iri, SPO.hasElementType)),
                     None)
        cls = Room if e.get("kind") == "room" else Element
        return cls(guid=guid, kind=e.get("kind"), name=e.get("name"),
                   iri=iri, element_type=etype, long_name=e.get("long_name"),
                   building=self)

    def element(self, guid: str) -> Element:
        """The element or zone with this IFC GlobalId; a `Room` for a space.

        Raises KeyError when the inventory has no such GlobalId."""
        el = self._element(guid)
        if el is None:
            raise KeyError(f"no element with GlobalId {guid!r}")
        return el

    def element_for(self, iri) -> Element | None:
        """The Element behind a graph IRI (None for non-IFC nodes)."""
        iri = str(iri)
        for guid, e in self._entities.items():
            if e.get("iri") == iri:
                return self._element(guid)
        return None

    def elements(self, kind: str | None = None) -> pd.DataFrame:
        """Building elements and zones from the IFC: guid, kind, name,
        element_type. `kind` filters by inventory kind (wall, win, door,
        slab, roof, room, storey, …) or by spov element type (ExternalWall…)."""
        rows = []
        for guid in self._entities:
            el = self._element(guid)
            if el is None:
                continue
            if kind and kind not in (el.kind, el.element_type):
                continue
            rows.append({"guid": el.guid, "kind": el.kind, "name": el.name,
                         "long_name": el.long_name,
                         "element_type": el.element_type, "iri": str(el.iri)})
        return pd.DataFrame(rows, columns=["guid", "kind", "name",
                                           "element_type", "iri", "long_name"])

    @property
    def rooms(self):
        """Every room, as a whole-building query (#23):
        `b.rooms.where(...)`, `b.rooms.adjacent_rooms`. Called as before,
        `b.rooms()` is the DataFrame of the rooms (IfcSpace):
        `elements("room")`, same columns."""
        from spo.q import from_building
        return from_building(self, "Room", legacy=self._rooms_frame)

    def _rooms_frame(self) -> pd.DataFrame:
        return self.elements("room")

    @property
    def sensors(self):
        """Every sensor placement, as a whole-building query (#23):
        `b.sensors.where(observes="CO2Concentration")`,
        `b.sensors.where(host_wall=Wall.where(type="ExternalWall"))` — one
        row per placement, each with its own status. Called as before,
        `b.sensors(observes=, in_room_with=, match=, kind=, sensor_type=)` is the
        DataFrame (see `_sensors_frame`)."""
        from spo.q import from_building
        return from_building(self, "Sensor", legacy=self._sensors_frame)

    def match(self, pattern: str, **anchors):
        """A Cypher-style pattern query (#24):
        `b.match("(s:Sensor {observes: CO2Concentration}) -[in_room]-> (r:Room)")`,
        anchored with `s=b.sensor("37")`. Returns the same `spo.q.Query` the
        equivalent ORM chain builds; see spo.cypher for the five rules."""
        from spo.cypher import match
        return match(self, pattern, **anchors)

    def query(self, node):
        """Every node of a pattern node type (`"Wall"` or `spo.q.Wall`), as
        a whole-building query: `b.query("Wall").where(type="ExternalWall")`.
        `pattern_vocabulary()` lists the node types."""
        from spo.q import from_building
        return from_building(self, node)

    # --- sensors -------------------------------------------------------------

    def _sensors(self) -> list[Sensor]:
        if getattr(self, "_sensor_cache", None) is not None:
            return self._sensor_cache
        doc = self.sensor_doc
        by_sid: dict[str, list[dict]] = {}
        for c in doc["channels"]:
            by_sid.setdefault(c["sensor_id"], []).append(c)
        # A placed device's source reference ends in its sensor_id, which may
        # never equal an IFC sensor GlobalId (placements_json), so a suffix
        # that is one names an IFC sensor — also when the record measured its
        # position because the IFC gives none (record 2.2).
        ifc_sensor_guids = {c["guid"] for c in self.inventory["sensor_candidates"]
                            if c["ifc_class"] in ("IfcSensor", "IfcFlowInstrument")}
        guid_of = {}
        for p in doc["placements"]:
            suffix = p["source"]["ref"].rsplit("#", 1)[-1]
            guid_of[p["sensor_id"]] = suffix if suffix in ifc_sensor_guids else None
        out = []
        base = self.dataset.base
        from spo.graph import naming_convention as nc
        from spo.vocabulary import channel_key

        # the feature of interest is per deployment (contract 3.3)
        foi_of = {(c["deployment_id"], channel_key(c)):
                  (c["sensor_id"] if c["sensor_type"] == "Occupant" else
                   (c["feature_of_interest"] or {}).get("guid"))
                  for c in doc["collections"]}

        def channels(sid, dep):
            return tuple(Channel(
                sensor_type=c["sensor_type"], observes=c.get("observes"),
                unit=c.get("unit"), series_key=c.get("series_key"),
                feature_of_interest=foi_of.get((dep, channel_key(c))),
                accuracy=c.get("accuracy")) for c in by_sid.get(sid, []))

        for p in doc["placements"]:
            pt = p["position"].get("point")
            out.append(Sensor(
                sensor_id=p["sensor_id"], guid=guid_of[p["sensor_id"]],
                kind="Physical", label=p.get("label"),
                placement=URIRef(f"{base}{nc.slugify(p['placement_id'])}"),
                point=tuple(pt["coordinates"]) if pt else None,
                channels=channels(p["sensor_id"], p["placement_id"]),
                valid_from=p.get("valid_from"), valid_to=p.get("valid_to"),
                deployment_id=p["placement_id"], building=self))
        for d in doc["virtual_deployments"]:
            out.append(Sensor(sensor_id=d["sensor_id"], guid=None,
                              kind="Virtual", label=d["sensor_id"],
                              placement=None,
                              point=None,
                              channels=channels(d["sensor_id"], d["deployment_id"]),
                              valid_from=d.get("valid_from"),
                              valid_to=d.get("valid_to"),
                              deployment_id=d["deployment_id"], building=self))
        self._sensor_cache = out
        return out

    def sensor(self, key: str, at=None) -> Sensor:
        """By sensor_id, IfcSensor GlobalId, or label when that is unique.

        A sensor with several deployments (a virtual sensor reassigned, record
        2.3) needs `at`, a time: the deployment whose half-open validity
        [valid_from, valid_to) contains it. A date alone means that day's
        midnight; an offset is dropped (wall-clock, R4); a missing bound is
        open. `at` given for a single deployment is checked against it too.
        """
        sensors = self._sensors()
        hits = [s for s in sensors if key in (s.sensor_id, s.guid)]
        if not hits:
            labelled = [s for s in sensors if s.label == key]
            if len({s.sensor_id for s in labelled}) > 1:
                raise KeyError(f"label {key!r} names "
                               f"{len({s.sensor_id for s in labelled})} sensors "
                               f"— use the sensor_id or GlobalId")
            hits = labelled
        if not hits:
            raise KeyError(f"no sensor {key!r} (known: "
                           f"{sorted({s.sensor_id for s in sensors})})")
        if at is None:
            if len(hits) == 1:
                return hits[0]
            raise ValueError(
                f"sensor {key!r} has {len(hits)} deployments — pass at= a time "
                f"within one of them: {_periods(hits)}")
        t = _bound(at)
        live = [s for s in hits
                if (s.valid_from is None or _bound(s.valid_from) <= t) and
                (s.valid_to is None or t < _bound(s.valid_to))]
        if len(live) == 1:
            return live[0]
        raise ValueError(
            f"sensor {key!r} has {'no' if not live else len(live)} deployments "
            f"at {t.isoformat()}: {_periods(hits)}")

    def room_of(self, sensor: Sensor | str) -> Room | None:
        """The bot:Space the sensor's placement is in (asserted or C1)."""
        s = sensor if isinstance(sensor, Sensor) else self.sensor(sensor)
        if s.placement is None:
            return None
        rooms = {self.element_for(z) for z in
                 self._union_cached().objects(s.placement, SPO.inZone)}
        rooms = {r for r in rooms if isinstance(r, Room)}
        return rooms.pop() if len(rooms) == 1 else None

    def _sensors_frame(self, observes: str | None = None,
                in_room_with: str | list[str] | None = None,
                kind: str | None = None,
                sensor_type: str | None = None,
                match: str = "any") -> pd.DataFrame:
        """Sensors as a DataFrame, filtered.

        observes      SPO observable token (CO2Concentration, AirTemperature…)
        sensor_type   Brick class local name (CO2_Sensor…)
        in_room_with  'Window', 'Door', or a non-empty list of them. A list
                      matches any type by default; `match="all"` requires
                      every listed type. Strict (decision note 20261012
                      §13.4): when the room of a placed sensor or its openings cannot be
                      decided, the answer is Undeterminable(reason), not a
                      frame missing that sensor. Virtual sensors have no
                      room and are left out (LA22).
        kind          'Physical' or 'Virtual'

        `room` is where the placement is, so a virtual sensor has none;
        `foi` / `foi_name` list what its channels observe (the room chosen
        for a virtual sensor, a window for a contact sensor).
        """
        if match not in ("any", "all"):
            raise ValueError("match must be 'any' or 'all'")
        openings = ([in_room_with] if isinstance(in_room_with, str) else
                    in_room_with if isinstance(in_room_with, list) else None)
        if in_room_with is not None and (not openings or
                any(x not in ("Window", "Door") for x in openings)):
            raise ValueError("in_room_with must be 'Window', 'Door', or a "
                             "non-empty list of them")
        picked = []
        for s in self._sensors():
            if kind and s.kind != kind:
                continue
            if observes and observes not in {c.observes for c in s.channels}:
                continue
            if sensor_type and sensor_type not in {c.sensor_type
                                                   for c in s.channels}:
                continue
            if in_room_with and s.placement is None:
                continue
            picked.append((s, self.room_of(s)))
        if in_room_with:
            # only the candidates' rooms are asked: an unrelated room whose
            # openings are unknown does not make this answer undeterminable
            picked = [(s, room) for s, room in picked
                      if room is not None or not self._outdoors(s)]
            undecided = [f"{s} is not in exactly one room"
                         for s, room in picked if room is None]
            guids = {room.guid for _, room in picked if room}
            answers = [self._rooms_with(opening, guids) for opening in openings]
            undecided.extend(a.reason for a in answers if isinstance(a, Undeterminable))
            if undecided:
                return Undeterminable("; ".join(undecided))
            opening_rooms = (set.union(*answers) if match == "any" else
                             set.intersection(*answers))
            picked = [(s, room) for s, room in picked
                      if room.guid in opening_rooms]
        rows = []
        for s, room in picked:
            fois = self._fois(s)
            rows.append({
                "sensor_id": s.sensor_id, "deployment_id": s.deployment_id,
                "valid_from": s.valid_from, "valid_to": s.valid_to,
                "guid": s.guid, "kind": s.kind,
                "label": s.label,
                "room": room.guid if room else None,
                "room_name": room.name if room else None,
                "room_long_name": room.long_name if room else None,
                "x": s.point[0] if s.point else None,
                "y": s.point[1] if s.point else None,
                "z": s.point[2] if s.point else None,
                "observes": sorted({c.observes for c in s.channels
                                    if c.observes}),
                "foi": [g for g, _ in fois],
                "foi_name": [self._foi_name(g) for g, _ in fois],
                "foi_long_name": [self._foi_name(g, long=True) for g, _ in fois],
                "foi_source": [src for _, src in fois],
            })
        return pd.DataFrame(rows, columns=["sensor_id", "deployment_id",
                                           "valid_from", "valid_to", "guid",
                                           "kind", "label", "room", "room_name",
                                           "x", "y", "z", "observes",
                                           "foi", "foi_name", "foi_source",
                                           "room_long_name", "foi_long_name"])

    def _fois(self, s: Sensor) -> list[tuple[str, str]]:
        """The distinct features of interest of the placement's observation
        collections, read from the graph (#35): `user` when the triple is
        asserted (chosen in the installation record), `default` when L6
        derived it. A feature chosen for one series and derived for another
        shows once, as `user`. Sorted by GlobalId."""
        from spo.graph import naming_convention as nc
        out: dict[str, str] = {}
        for c in s.channels:
            if not (c.observes and c.series_key and s.deployment_id):
                continue
            oc = URIRef(nc.mint_local_iri(self.dataset.id, "ObservationCollection",
                                          f"{s.deployment_id}-{c.observes}"))
            for graph, source in ((self.asserted, "user"), (self.derived, "default")):
                for f in graph.objects(oc, SOSA.hasFeatureOfInterest):
                    guid = self._guid_of_iri().get(str(f))
                    if guid and out.get(guid) != "user":
                        out[guid] = source
        return sorted(out.items())

    def _guid_of_iri(self) -> dict[str, str]:
        if getattr(self, "_guid_of_iri_cache", None) is None:
            self._guid_of_iri_cache = {e["iri"]: e["guid"]
                                       for e in self.inventory["entities"]
                                       if e.get("iri")}
        return self._guid_of_iri_cache

    def _foi_name(self, guid: str, long: bool = False) -> str | None:
        el = self._element(guid)
        if el is None:
            return None
        return el.long_name if long else el.name

    def _outdoors(self, s: Sensor) -> bool:
        """The placement is in a bot:Site and in no bot:Space of a model that
        has rooms: provably in no room, so not undecided (e.g. an outdoor
        sensor). In a model without any bot:Space, "in no room" proves
        nothing (LA48)."""
        g = self._union_cached()
        if next(g.subjects(RDF.type, BOT.Space), None) is None:
            return False
        zones = set(g.objects(s.placement, SPO.inZone))
        return (not any((z, RDF.type, BOT.Space) in g for z in zones)
                and any((z, RDF.type, BOT.Site) in g for z in zones))

    def _rooms_with(self, opening: str, guids=None) -> set[str] | Undeterminable:
        """GlobalIds of the rooms (all, or those in `guids`) for which the
        registry relation `room_has_opening(kind)` finds an element. Strict:
        one room where it is undeterminable makes the answer Undeterminable."""
        if opening not in ("Window", "Door"):
            raise ValueError("in_room_with must be 'Window' or 'Door'")
        out, undecided = set(), []
        for guid in sorted(self._rooms_frame().guid if guids is None else guids):
            v = self.relation("room_has_opening", self.element(guid),
                              kind=opening)
            if isinstance(v, Undeterminable):
                undecided.append(f"room {guid}: {v.reason}")
            elif v:
                out.add(guid)
        return Undeterminable("; ".join(undecided)) if undecided else out

    # --- relations (M2 registry) ----------------------------------------------

    @property
    def registry(self):
        """The relations registry this building answers with: the built-in
        one, plus the user registries given to `spo.load(..., relations=)`
        (#27), read once at load."""
        if self._registry is None:
            from spo.relations import load_registry
            self._registry = load_registry(user=self._user_relations)
        return self._registry

    def relations(self) -> pd.DataFrame:
        """The spatial relations this building can answer — the registry, one
        row per relation: id, category, subject role (placement, device_pair,
        room, opening), api name (the method on Sensor or Element), the
        graph property it concerns, definition and version. Each is answered
        from the graph by its status query; see `relation`."""
        reg = self.registry
        return pd.DataFrame([{
            "id": r["id"], "category": r["category"], "subject": r["subject"],
            "api": r.get("api"), "property": r["property"],
            "definition": r.get("definition"), "version": r["version"],
            "source": "user" if r["id"] in reg.user_ids else "spo"}
            for r in reg.relations])

    # --- occupancy layers (#26) ---------------------------------------------

    def occupancy_profiles(self) -> pd.DataFrame:
        """The registered occupancy-layer profiles
        (resources/registries/occupancy-profiles.json), one row per layer: id, version,
        layer, from, to, unit, source."""
        from spo.enrich.derive_zones import load_profiles
        rows = []
        for p in load_profiles():
            src = p["source"]
            text = src["document"] + (f", {src['clause']}" if src.get("clause") else "") \
                + f". {src['note']}"
            for x in p["layers"]:
                rows.append({"id": p["id"], "version": p["version"], "layer": x["name"],
                             "from": x["from"], "to": x["to"], "unit": x["unit"],
                             "source": text})
        return pd.DataFrame(rows, columns=["id", "version", "layer", "from", "to",
                                           "unit", "source"])

    def occupancy(self, profile: str | None = None, bounds=None, setbacks=None,
                  unit: str = "m") -> pd.DataFrame:
        """Which occupancy layer each placed sensor is in (#26, #28), one row
        per placement: sensor_id, deployment_id, layer, zone, status ("true"
        in a layer | "none" in no layer | "undeterminable"), reason.

        profile   a registered profile (`occupancy_profiles()`; default the
                  first): its vertical layers and applied horizontal
                  setbacks; the zone is read from the zones minted at build
                  time
        bounds    instead, custom layers [(name, from, to), …] in `unit`
                  (metres: heights are stored in metres, and units are
                  checked, never converted)
        setbacks  with `bounds`: custom horizontal setbacks
                  [{"types": ["ExternalWall"], "min": 0.5},
                   {"types": ["Window", "Door"], "on_wall": "ExternalWall",
                    "min": 1.0}, …] in metres, measured to the face (C10)

        Custom bounds and setbacks use the stored facts and mint nothing;
        with a profile's own values they agree with it. Undeterminable: no
        room or two, no single C2 height, an untyped wall a setback could
        apply to, an opening without a typed host wall, or a missing face
        distance. Bounds: from <= h < to, the topmost layer's upper bound
        included (19 Oct 2026)."""
        from spo.enrich.derive_zones import (check_layers, check_setback, load_profiles,
                                             membership, setbacks_of, _spov)
        from spo.graph.namespaces import SPO as _SPO
        from rdflib.namespace import DCTERMS as _DCT
        if profile is not None and bounds is not None:
            raise ValueError("give a profile or bounds, not both")
        if setbacks is not None and bounds is None:
            raise ValueError("setbacks go with custom bounds; a profile has its own")
        g = self._union_cached()
        prefix = None
        if bounds is not None:
            from spo.relations.pattern import _Expander
            if _Expander(self.registry).unit(unit, "occupancy") != "unit:M":
                raise ValueError(f"heights above floor are stored in metres; {unit!r} "
                                 f"is not metres (units are checked, never converted)")
            layers = [(n, float(lo), float(hi)) for n, lo, hi in bounds]
            check_layers("bounds", layers)
            rules = []
            for k, sb in enumerate(setbacks or [], 1):
                if not isinstance(sb, dict) or "types" not in sb or "min" not in sb:
                    raise ValueError(f"setback {k} needs types and min (metres)")
                check_setback(f"setback {k}", sb["types"], sb["min"])
                rules.append({"code": sb.get("code", f"custom{k}"),
                              "types": [_spov(t) for t in sb["types"]],
                              "on_wall": _spov(sb["on_wall"]) if sb.get("on_wall") else None,
                              "min": float(sb["min"])})
        else:
            profiles = load_profiles()
            p = next((x for x in profiles if profile in (None, x["id"])), None)
            if p is None:
                raise KeyError(f"no occupancy profile {profile!r} (registered: "
                               f"{[x['id'] for x in profiles]})")
            layers = [(x["name"], float(x["from"]), float(x["to"])) for x in p["layers"]]
            rules = setbacks_of(p)
            prefix = f"{p['id']}@{p['version']}/"
        rows = []
        for s in self._sensors():
            if s.placement is None:
                continue
            layer, status, why = membership(g, s.placement, layers, rules)
            zone = None
            if prefix and status == "true":
                for z in sorted(g.objects(s.placement, _SPO.inZone), key=str):
                    if str(g.value(z, _DCT.identifier) or "") == prefix + layer:
                        zone = str(z)
            rows.append({"sensor_id": s.sensor_id, "deployment_id": s.deployment_id,
                         "layer": layer, "zone": zone, "status": status, "reason": why})
        return pd.DataFrame(rows, columns=["sensor_id", "deployment_id", "layer", "zone",
                                           "status", "reason"])

    def pattern_vocabulary(self):
        """What a pattern query may name (#22): `nodes` (node types, their
        class, provisional ones flagged), `relations` (name, from → to,
        result) and `attributes` (per node type: concept attributes with
        their allowed values, numeric ones with a required unit) — three
        DataFrames generated from the registry and spo-voc.ttl."""
        from spo.relations.pattern import pattern_vocabulary
        return pattern_vocabulary(self.registry)

    def paths(self, start, target) -> list[tuple[str, ...]]:
        """The candidate paths from node type `start` to `target` for path
        auto-fill (#40): relations the registry marks `autofill`, within the
        diameter of their graph, shortest first, ties in registry order. Each
        path is a tuple of navigation names: `("room", "bounded_by")` is
        `s.room.bounded_by`. Node types as strings or `spo.q` classes."""
        from spo.relations.pattern import candidate_paths
        name = lambda n: getattr(n, "name", n)
        return candidate_paths(name(start), name(target), self.registry)

    def _node(self, x, role: str, at=None):
        """API object -> graph node for a registry subject role. A sensor named
        by string is found as `sensor(x, at=at)`, so one with several
        deployments needs `at`."""
        from spo.relations import Undeterminable
        if isinstance(x, str):
            try:
                x = self.sensor(x, at=at)
            except KeyError:
                x = self.element(x)
        if isinstance(x, Sensor):
            if role not in ("placement", "device_pair"):
                raise TypeError(f"a sensor is not a {role}")
            return x.placement if x.placement is not None else Undeterminable(
                f"{x} is virtual: it has no placement")
        if isinstance(x, Element):
            if role in ("placement", "device_pair"):
                raise TypeError(f"{x} is not a sensor")
            return x.iri
        return URIRef(str(x))

    def _py(self, v):
        """A query result as an API object: an IRI becomes its Element (or
        Room) or the Sensor of that placement, a literal its Python value;
        anything else is returned unchanged."""
        if isinstance(v, URIRef):
            el = self.element_for(v)
            if el is not None:
                return el
            for s in self._sensors():
                if s.placement == v:
                    return s
            return str(v)
        if isinstance(v, Literal):
            return v.toPython()
        return v

    def relation(self, relation_id: str, subject, other=None,
                 kind: str | None = None, at=None, level: str | None = None,
                 **params):
        """Evaluate one registry relation for one subject, from the graph
        alone (decision note 20261012 §14): the entry's status query runs over
        asserted + derived; no mesh or inventory is read. `relations()` lists
        the ids; each is also a method on Sensor or Element.

        subject   a Sensor, an Element / Room, a sensor_id, or a GlobalId —
                  of the role the entry names (a placement for sensor
                  relations, a room or an opening for element relations)
        other     the second sensor of a pair relation (same_room, same_zone,
                  in_adjacent_room)
        kind      "Window" or "Door" where the entry takes it
                  (room_has_opening; omit for both)
        level     same_zone's zone level: "Space", "Storey" or "Building"
        at        picks the deployment of a sensor given by string when it
                  has several (see `sensor`); a Sensor object is already one
        params    the call parameters of a user-defined relation (#27), e.g.
                  observes="CO2Concentration"

        Returns the value (an Element, a Room, a Sensor, or a number in metres
        or degrees at the stored 3-decimal precision), True/False for a pair
        of sensors, a list for a relation whose entry returns one
        (adjacent_rooms, room_has_opening; [] when there are none), None when
        the graph proves a single-valued relation has no value, or
        Undeterminable(reason) when the facts needed to decide are missing —
        including a virtual sensor, which has no placement. A list is strict:
        one undecided candidate makes the whole answer Undeterminable."""
        from spo.relations import Undeterminable, templates
        reg = self.registry
        entry = reg.get(relation_id)
        subj = self._node(subject, entry["subject"], at)
        if isinstance(subj, Undeterminable):
            return subj
        oth = None
        if other is not None:
            oth = self._node(other, "placement", at)
            if isinstance(oth, Undeterminable):
                return oth
        v = templates.query(self._union_cached(), relation_id, subj,
                            other=oth, kind=kind, level=level, registry=reg,
                            **params)
        if isinstance(v, Undeterminable):
            return v
        if entry["subject"] == "device_pair":
            return v is not None
        if isinstance(v, list):
            return [self._py(x) for x in v]
        return self._py(v)

    # --- properties (decision note 20261012 §16) -----------------------------

    def _device_iri(self, sensor: Sensor) -> URIRef:
        from spo.graph import naming_convention as nc
        return URIRef(nc.mint_local_iri(self.dataset.id, "Sensor",
                                        sensor.sensor_id))

    def properties(self, kind: str | None = None,
                   of: str | None = None, subject=None) -> pd.DataFrame:
        """Stored properties as a DataFrame, one row per property state,
        plus the classifications that do not go through ssn:hasProperty
        (`via`: spo:hasElementType, spo:hasSensorKind, sosa:observes).

        kind     a spov:PropertyKindScheme token (ThermalTransmittance,
                 NetFloorArea, Orientation, …): only those property rows
        of       a class CURIE ("beo:Wall", "bot:Space", "beo:Window"): only
                 subjects of that class
        subject  an Element, a Sensor (its device), a GlobalId or a sensor_id

        Columns: subject, guid, via, kind, value, text, unit, graph
        (asserted | derived), label, source, generated_at. Every state is
        listed — use `Element.property(kind)` for the one decided value.
        Answered by resources/registries/property-queries/properties.rq."""
        from spo.properties import property_table
        node = None
        if subject is not None:
            if isinstance(subject, str):
                try:
                    subject = self.sensor(subject)
                except KeyError:
                    subject = self.element(subject)
            node = (self._device_iri(subject) if isinstance(subject, Sensor)
                    else subject.iri)
        return property_table(self.graph, self.dataset.base, subject=node,
                              kind=kind, of=of)

    def property(self, subject, kind: str):
        """One property of an element or space, three-valued (§16.7): a
        `PropertyValue` (value, unit, kind, graph, source), or
        Undeterminable(reason) when the graph holds no usable value or
        several different ones (material layers, conflicting values, undated
        history). The asserted graph wins over the derived one; an asserted
        property without a value lets the derived value through. Units are
        reported, never converted. Answered by
        resources/registries/property-queries/property.rq."""
        from spo.properties import property_value
        el = self.element(subject) if isinstance(subject, str) else subject
        if not isinstance(el, Element):
            raise TypeError(f"property() takes an element or space, "
                            f"not {type(el).__name__}")
        return property_value(self.graph, self.dataset.base, el.iri, kind)

    # --- time series (M3.1) ----------------------------------------------------

    def _store(self):
        if self._engine is None:
            from spo.storage import timeseries as ts_store
            self._engine = ts_store.engine(self._timeseries_url)
        return self._engine

    def readings(self, sensor: Sensor | str, start=None, end=None, *,
                 observes: str | None = None,
                 clip_to_installation: bool = True) -> pd.DataFrame:
        """Readings in [start, end) as a DataFrame (ts, value, unit,
        deployment_id, …).

        A device with several channels needs `observes`. By default the
        interval is also clipped to the installation's validity, so readings
        taken before the device was installed at this position are not
        attributed to it. A sensor named by string that has several
        deployments returns the readings of each within its own validity,
        tagged with its `deployment_id`, never one reading twice (decision
        note 20261012, §12.2); without clipping the series is read once and
        `deployment_id` is None."""
        from spo.storage import timeseries as ts_store
        if isinstance(sensor, Sensor):
            deps = [sensor]
        else:
            try:
                deps = [self.sensor(sensor)]
            except ValueError:          # several deployments
                deps = [d for d in self._sensors()
                        if sensor in (d.sensor_id, d.guid)]
        if len(deps) > 1:
            if not clip_to_installation:
                return self.readings(deps[0], start, end, observes=observes,
                                     clip_to_installation=False
                                     ).assign(deployment_id=None)
            parts = [self.readings(d, start, end, observes=observes)
                     for d in deps]
            return (pd.concat(parts).sort_values("ts", kind="stable")
                    .reset_index(drop=True))
        s = deps[0]
        chans = [c for c in s.channels if c.series_key]
        if observes is not None:
            chans = [c for c in chans if observes in (c.observes, c.sensor_type)]
        if not chans:
            raise KeyError(f"{s}: no channel with readings"
                           + (f" for {observes!r}" if observes else ""))
        if len(chans) > 1:
            raise ValueError(f"{s} has {len(chans)} channels — pass observes= "
                             f"one of {sorted(c.observes for c in chans)}")
        ch = chans[0]
        lo, hi = _bound(start), _bound(end)
        if clip_to_installation:
            vf, vt = _bound(s.valid_from), _bound(s.valid_to)
            lo = max(filter(None, (lo, vf)), default=None)
            hi = min(filter(None, (hi, vt)), default=None)
        df = ts_store.read([ch.series_key], self._store(), start=lo, end=hi)
        df = df.drop(columns=["series"]).assign(
            unit=ch.unit,
            deployment_id=s.deployment_id if clip_to_installation else None)
        return df.reset_index(drop=True)

    def readings_outside_deployments(self) -> pd.DataFrame:
        """Per store series, the readings that fall in no deployment of its
        sensor (half-open validity, wall-clock): readings no deployment can
        account for — taken before installation, after removal, or between
        two periods of a reassigned virtual sensor. They are never attributed
        by `readings()`; this says how many there are (decision note
        20261012, §12). Columns: series, sensor_id, outside, first, last."""
        from spo.storage import timeseries as ts_store
        cols = ["series", "sensor_id", "outside", "first", "last"]
        deps: dict[str, list[Sensor]] = {}
        for s in self._sensors():
            for c in s.channels:
                if c.series_key:
                    deps.setdefault(c.series_key, []).append(s)
        rows = []
        for key, ss in sorted(deps.items()):
            ts = pd.to_datetime(ts_store.read([key], self._store()).ts)
            if ts.empty:
                continue
            inside = pd.Series(False, index=ts.index)
            for s in ss:
                lo, hi = _bound(s.valid_from), _bound(s.valid_to)
                inside |= ((ts >= lo) if lo is not None else True) & \
                          ((ts < hi) if hi is not None else True)
            out = ts[~inside]
            if len(out):
                rows.append({"series": key, "sensor_id": ss[0].sensor_id,
                             "outside": int(len(out)), "first": out.min(),
                             "last": out.max()})
        return pd.DataFrame(rows, columns=cols)

    def series(self, keys, start=None, end=None) -> pd.DataFrame:
        """Readings of the given series keys in [start, end), long format
        (series, ts, value, unit) — what ValidationReport.bindings() names."""
        from spo.storage import timeseries as ts_store
        keys = [keys] if isinstance(keys, str) else list(keys)
        unit_of = {c.series_key: c.unit for s in self._sensors()
                   for c in s.channels if c.series_key}
        df = ts_store.read(keys, self._store(), start=_bound(start),
                           end=_bound(end))
        return df.assign(unit=df["series"].map(unit_of)).reset_index(drop=True)

    def distances(self, sensor: Sensor | str) -> pd.DataFrame:
        """Every PlacementDistance derived for the sensor's placement: type
        (spov token), value, unit, reference element GlobalId (None for
        zone-referenced distances such as HeightAboveFloor)."""
        s = sensor if isinstance(sensor, Sensor) else self.sensor(sensor)
        cols = ["distance_type", "value", "unit", "reference", "reference_name"]
        if s.placement is None:
            return pd.DataFrame(columns=cols)
        q = """
        PREFIX spo: <https://w3id.org/spo#>
        PREFIX qudt: <http://qudt.org/schema/qudt/>
        SELECT DISTINCT ?t ?v ?u ?ref WHERE {
            ?plc spo:hasPlacementDistance ?d .
            ?d spo:hasDistanceType ?t ; qudt:quantityValue ?qv .
            ?qv qudt:numericValue ?v .
            OPTIONAL { ?qv qudt:hasUnit ?u }
            OPTIONAL { ?d spo:referenceElement ?ref }
        }"""
        rows = []
        for t, v, u, ref in self._union_cached().query(
                q, initBindings={"plc": s.placement}):
            el = self.element_for(ref) if ref is not None else None
            rows.append({"distance_type": str(t).rsplit("#", 1)[-1],
                         "value": float(v),
                         "unit": str(u).rsplit("/", 1)[-1] if u else None,
                         "reference": el.guid if el else None,
                         "reference_name": el.name if el else None})
        return (pd.DataFrame(rows, columns=cols)
                .sort_values(["distance_type", "value"])
                .reset_index(drop=True))

    # --- sufficiency (M3.2) ----------------------------------------------------

    def validate(self, requirement, time_window=None):
        """Is the data sufficient for this Requirement? Never runs anything:
        returns a ValidationReport with, per target, each input's status
        (satisfied / missing / undeterminable), evidence and bound series."""
        from spo.api.report import ValidationReport
        from spo.enrich import sufficiency
        from spo.storage import timeseries as ts_store
        from spo.tasks import binding_resolver as br
        window = _window(time_window)
        ranges = ts_store.ranges(self._store())
        raw = sufficiency.check(requirement, self._union_cached(), ranges,
                                asserted=self.asserted, time_window=window)
        raw["binding_roles_sha256"] = cache.file_hash(br.ROLE_REGISTRY)
        raw["timeseries_fingerprint"] = _fingerprint(ranges)
        raw["dataset"] = self.dataset.id
        raw["warnings"] = requirement.warnings() + _mixed_units(raw)
        for msg in raw["warnings"]:
            warnings.warn(msg, UnitWarning, stacklevel=2)
        return ValidationReport(raw)


def _periods(sensors) -> str:
    """Deployments as `id [from, to)`, for error messages."""
    return "; ".join(f"{s.deployment_id} [{s.valid_from or '…'}, "
                     f"{s.valid_to or '…'})" for s in sensors)


def _bound(v):
    if v is None or v == "":
        return None
    ts = pd.Timestamp(v)
    # wall-clock comparison (R4): an offset is dropped, not converted
    return ts.tz_localize(None) if ts.tzinfo is not None else ts


def _window(tw) -> dict | None:
    if tw is None:
        return None
    if isinstance(tw, dict):
        start, end = tw["start"], tw["end"]
    else:
        start, end = tw
    return {"start": _bound(start).isoformat(), "end": _bound(end).isoformat()}


def _fingerprint(ranges: dict) -> str:
    import hashlib
    items = sorted((k, str(v[0]), str(v[1]), v[2]) for k, v in ranges.items())
    return hashlib.sha256(json.dumps(items).encode()).hexdigest()


# --- building one ---------------------------------------------------------------

def load(ifc: str | Path, placements: str | Path | dict | None = None, *,
         cache_dir: str | Path | None = None,
         frame_anchor: str | None = None,
         timeseries_url: str | None = None,
         rebuild: bool = False, strict: bool = True,
         import_timeseries: bool = True,
         relations: str | Path | list | tuple | None = None,
         log: RunLogger | None = None) -> Building:
    """Parse an IFC and an installation record into a Building.

    ifc               the model; IFC sensors retain their model positions
    placements        JSON installation record 2.0 or 2.1 (path or dict); None loads
                      the building with its IFC sensors described by nothing
    cache_dir         root of the persistent cache (default $SPO_CACHE_DIR,
                      else ~/.cache/spo)
    frame_anchor      WKT fallback anchor, e.g. "POINT (8.4304 49.0915)"
                      (longitude latitude), used only if the IFC states none
    timeseries_url    SQLAlchemy URL of the reading store (default: SQLite in
                      the cache root)
    rebuild           ignore a cache hit
    strict            refuse a graph that violates the SHACL shapes
    import_timeseries read the exports the record names into the store
    relations         user registries written by `spo.define` (#27), a path
                      or a list of paths, loaded next to the built-in
                      registry; their bytes enter the cache key
    log               a RunLogger for the load's events (default: a new one)

    Raises FileNotFoundError for a missing IFC, RecordError for an invalid
    record, and GraphInvalid when `strict` and the graph violates SHACL.
    """
    from spo.enrich import enrich_graph
    from spo.enrich.validate import validate_graph, warning_messages
    from spo.graph import build_abox
    from spo.ingest import parse_ifc, placements_json
    from spo.viewer import extract_meshes

    ifc = Path(ifc)
    if not ifc.exists():
        raise FileNotFoundError(ifc)
    rec_path = None
    if placements is not None and not isinstance(placements, dict):
        rec_path = Path(placements)
        if not rec_path.exists():
            raise FileNotFoundError(rec_path)
    root = Path(cache_dir) if cache_dir else cache.default_root()
    (root / "logs").mkdir(parents=True, exist_ok=True)
    log = log or RunLogger("spo_load", LOAD_VERSION, log_dir=root / "logs")
    user_relations = tuple(Path(p) for p in ([relations] if isinstance(relations, (str, Path))
                                             else (relations or ())))
    for p in user_relations:
        if not p.exists():
            raise FileNotFoundError(p)
    from spo.relations import load_registry
    registry = load_registry(user=user_relations)   # clashes fail before a build
    options = {"frame_anchor": frame_anchor, "include_furniture": False}
    if user_relations:
        # pure composers: they add no fact to the graph, but a changed
        # user registry still gets its own cache entry (#27)
        options["user_relations"] = [registry.sha256]
    m = cache.manifest(ifc, placements if isinstance(placements, dict)
                       else rec_path, options)
    ts_url = timeseries_url or f"sqlite:///{root / 'timeseries.sqlite'}"

    label = ifc.stem.lower()
    folder = cache.folder(root, label, m)
    trig = folder / "graph.trig"
    hit = (not rebuild and trig.exists()
           and (folder / "manifest.json").exists()
           and not cache.diff(cache.read_json(folder / "manifest.json"), m))

    if hit and not (folder / "validation.json").exists():
        hit = False                      # built before validation was cached
    if hit:
        validation = cache.read_json(folder / "validation.json")
        if not validation["conforms"] and strict:
            raise GraphInvalid(f"SHACL: the cached graph for {ifc.name} does "
                               f"not conform (built with strict=False):\n"
                               + validation["report"][:4000])
        _warn_shacl(ifc.name, validation.get("warnings", []))
        inv = cache.read_json(folder / "inventory.json")
        ds = Dataset.from_inventory(inv)
        doc = cache.read_json(folder / "sensors.json")
        g = RDFDataset()
        g.parse(trig, format="trig")
        log.info("cache-hit", folder=str(folder))
        b = Building(dataset=ds, graph=g, inventory=inv, sensor_doc=doc,
                     cache_dir=folder, manifest=m,
                     meshes_path=folder / "meshes.json",
                     timeseries_url=ts_url,
                     shacl_report=(None if validation["conforms"]
                                   and not validation.get("warnings")
                                   else validation["report"]),
                     record_source=rec_path or placements,
                     relations=user_relations, registry=registry)
    else:
        folder.mkdir(parents=True, exist_ok=True)
        inv = parse_ifc.parse(ifc, log=log)
        ds = Dataset.from_inventory(inv)
        cache.write_json(folder / "inventory.json", inv)
        # extract() closes the logger it is given, so it gets its own
        meshes_path, _ = extract_meshes.extract(
            ifc, out=folder / "meshes.json",
            log=RunLogger("extract_meshes", extract_meshes.EXTRACTOR_VERSION,
                          log_dir=root / "logs"))
        record = placements if placements is not None else {
            "schema_version": placements_json.INPUT_SCHEMA_VERSION,
            "ifc_project": ds.id, "devices": []}
        doc = placements_json.to_sensor_doc(
            record, inv, ds, frame_anchor=frame_anchor, log=log,
            base_dir=rec_path.parent if rec_path else None)
        asserted = build_abox.build(inv, log)
        build_abox.add_sensor_facts(asserted, doc, inv, log)
        derived, _ = enrich_graph.enrich(asserted, ds, meshes_path, log,
                                         inventory_path=folder / "inventory.json")
        # plan M1.1: an IFC-container vs C1 disagreement is a gap of the
        # sensor document too (enrich runs after ingest, so it is added here)
        doc["meta"]["gaps"] += _mismatch_gaps(derived)
        doc["meta"]["gaps"] += _survey_container_gaps(doc, inv, ds, derived)
        cache.write_json(folder / "sensors.json", doc)
        conforms, report, report_graph = validate_graph(asserted + derived,
                                                        log=log)
        shacl_warnings = warning_messages(report_graph)
        _warn_shacl(ifc.name, shacl_warnings)
        if not conforms:
            msg = f"SHACL: the graph for {ifc.name} does not conform"
            if strict:
                raise GraphInvalid(msg + ":\n" + report[:4000])
            warnings.warn(msg + " (strict=False)")

        g = RDFDataset()
        base = Namespace(ds.base)
        bind_all(g, base)
        ga, gd = g.graph(base["asserted"]), g.graph(base["derived"])
        for t in asserted:
            ga.add(t)
        for t in derived:
            gd.add(t)
        g.serialize(trig, format="trig")
        cache.write_json(folder / "validation.json",
                         {"conforms": bool(conforms), "report": report,
                          "warnings": shacl_warnings})
        cache.write_json(folder / "manifest.json", m)
        b = Building(dataset=ds, graph=g, inventory=inv, sensor_doc=doc,
                     cache_dir=folder, manifest=m, meshes_path=meshes_path,
                     timeseries_url=ts_url,
                     shacl_report=(None if conforms and not shacl_warnings
                                   else report),
                     record_source=rec_path or placements,
                     relations=user_relations, registry=registry)
        log.info("built", folder=str(folder), asserted=len(asserted),
                 derived=len(derived))

    if import_timeseries and _import_timeseries(b, log):
        outside = b.readings_outside_deployments()
        if not outside.empty:
            log.warning("readings-outside-deployments",
                        series=outside.to_dict("records"))
    return b


def _mismatch_gaps(derived: Graph) -> list[dict]:
    from rdflib.namespace import DCTERMS, RDFS
    gaps = []
    for plc, note in derived.subject_objects(RDFS.comment):
        if str(note).startswith("containment-vs-C1-mismatch"):
            pid = next((str(i) for i in derived.objects(plc, DCTERMS.identifier)),
                       str(plc).rsplit("/", 1)[-1])
            gaps.append({"kind": "containment-vs-C1-mismatch",
                         "subject": pid, "detail": str(note)})
    return sorted(gaps, key=lambda g: g["subject"])


class UnitWarning(UserWarning):
    """A Requirement declares units Brick / QUDT do not allow for its
    observable, or one input is bound to series in different units. spo
    never converts; the algorithm's author decides."""


def _mixed_units(raw: dict) -> list[str]:
    """One message per (case, input) whose bound series differ in unit."""
    out = []
    for case in raw.get("cases", []):
        for con in case.get("constraints", []):
            mixed = (con.get("evidence") or {}).get("mixed_units")
            if mixed:
                where = case.get("target_label") or case.get("target_id") or "the building"
                out.append(f"input {con['input']!r} for {where}: the bound "
                           f"series are in different units ({', '.join(mixed)})")
    return out


class ShaclWarning(UserWarning):
    """The graph conforms, but SHACL reported sh:Warning results (rule 9b:
    a property number without a unit, never used)."""


def _warn_shacl(name: str, messages: list[str]) -> None:
    """Raise one ShaclWarning listing the sh:Warning results, on a fresh
    build and on every cache hit alike."""
    if messages:
        warnings.warn(f"SHACL: {len(messages)} warning(s) for {name}:\n"
                      + "\n".join(messages[:20])
                      + ("\n…" if len(messages) > 20 else ""),
                      ShaclWarning, stacklevel=3)


def _survey_container_gaps(doc: dict, inv: dict, ds: Dataset,
                           derived: Graph) -> list[dict]:
    """IFC sensors the record measured because the IFC gives no point (LA16):
    their room comes from the point, and the IFC's container is reported
    when it names another zone, so the model can be corrected."""
    from spo.graph import naming_convention as nc
    container_of = {c["guid"]: c.get("contained_in")
                    for c in inv.get("sensor_candidates", [])}
    name_of = {e["guid"]: display_name(e)
               for e in inv["entities"]}
    guid_of_iri = {e.get("iri"): e["guid"] for e in inv["entities"] if e.get("iri")}
    gaps = []
    for p in doc["placements"]:
        guid = p["source"]["ref"].rsplit("#", 1)[-1]
        container = container_of.get(guid)
        if "measurements" not in p["position"] or not container:
            continue
        plc = URIRef(f"{ds.base}{nc.slugify(p['placement_id'])}")
        derived_zones = {guid_of_iri.get(str(z)) for z in derived.objects(plc, SPO.inZone)}
        if container in derived_zones:
            continue
        found = ", ".join(sorted(name_of.get(z, str(z)) for z in derived_zones if z)) or "no room"
        gaps.append({
            "kind": "ifc-container-differs",
            "subject": p["sensor_id"],
            "detail": f"the IFC puts this sensor in {name_of.get(container, container)} "
                      f"({container}); the point measured on site lies in {found}, "
                      f"which is used — correct the IFC's spatial container",
        })
    return gaps


def _import_timeseries(b: Building, log: RunLogger) -> bool:
    """Keep the store in step with the exports the record names.

    Re-imports when a file's hash changed, when the store lost any expected
    series, or on first load. A series whose export is missing, or which the
    export no longer fills, is DELETED from the store — stale readings must
    not outlive their source (review finding, 25 Sep 2026)."""
    from spo.ingest import ingest_timeseries
    from spo.storage import timeseries as ts_store
    doc = b.sensor_doc
    chans = [c for c in doc["channels"]
             if c.get("source_path") and c.get("series_key")]
    if not chans:
        return False
    files = sorted({c["source_path"] for c in chans})
    hashes = {f: cache.file_hash(Path(f)) for f in files}
    missing = sorted(f for f, h in hashes.items() if h is None)
    live = [c for c in chans if c["source_path"] not in missing]
    gone = sorted({c["series_key"] for c in chans} -
                  {c["series_key"] for c in live})
    eng = b._store()
    if gone:
        warnings.warn(f"time-series exports not found: {missing}; their "
                      f"series were removed from the store. If the tables moved, "
                      f"remap the affected sensor channels by updating Readings file "
                      f"(timeseries.path) in the installation record, then reload.")
        ts_store.delete_series(gone, eng)
    want = {"store": b._timeseries_url, "files": hashes,
            "series": sorted(c["series_key"] for c in live)}
    state_file = b.cache_dir / "timeseries.json"
    have = ts_store.available(eng)
    if state_file.exists():
        state = cache.read_json(state_file)
        known_empty = set(state.get("empty", []))
        if ({k: state.get(k) for k in want} == want
                and set(want["series"]) - known_empty <= have):
            return False
    result = {"counts": {}}
    if live:
        result = ingest_timeseries.ingest_declared(
            dict(doc, channels=live), engine=eng, log=log)
    empty = sorted(set(want["series"]) - set(result["counts"]))
    if empty:
        ts_store.delete_series(empty, eng)
        log.warning("series-without-readings", series=empty)
    cache.write_json(state_file, dict(want, empty=empty))
    return True
