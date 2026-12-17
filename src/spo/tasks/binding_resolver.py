"""Task input pattern -> cases, judged along three relation dimensions.

Stage L3c's engine (design note docs/design-note-a2-graph-binding-and-
sufficiency.md §2.1, §5.4, §7, decisions of 24 Sep 2026). `sufficiency`
turns its result into the verdict and gap report; step ④ hands the complete
cases to the view.

A value in the graph is not yet an input: it has to stand in the right
relations. Every input of a task is checked along three dimensions, and every
check ends in one of four states, each with its evidence or its reason:

    ownership  which entity carries the value — a property on the target
               (ssn:hasProperty), a series about something (its feature of
               interest), a series that actually has readings
    spatial    where a series comes from relative to the target — a ROLE from
               resources/registries/binding-roles.json; the feature of interest decides
               whether a series qualifies, its placement only ranks it
    temporal   when the case's series overlap, and whether that covers the
               operator's run window

    satisfied       the relation holds (with evidence)
    missing         the premise exists, the fact does not
    undeterminable  the premise itself is absent, so no verdict is possible
    ambiguous       several equally good candidates for one exactly_one input

Nothing here names a task, a building or a role: the pattern comes from the
task declaration, the roles from the registry file, the concepts from the
vocabulary.

Assumptions (docs/developer-guide.md): R1 ranks are evaluated per device, not per placement;
R2 a series' data interval is [first, last + one sampling step); R3 an
undated placement takes its interval from the data alone; R4 times are
compared as wall-clock times; R5 selects the feasible point with the most
covering required candidates, ties earliest.
"""

from __future__ import annotations

import datetime as _dt
import json
from dataclasses import dataclass, field
from pathlib import Path

from rdflib import Graph, URIRef
from rdflib.namespace import DCTERMS, RDFS

from spo import vocabulary
from spo.graph.graph_queries import property_token
from spo.graph.namespaces import SOSA, SPO, SPOV, SSN
from spo.paths import BINDING_ROLES
from spo.relations.results import Undeterminable

RESOLVER_VERSION = "0.5.0"   # resolve the property per observation collection
                             # v0.3: collections timed by their own deployment;
                             #       one candidate per shared store series
ROLE_REGISTRY = BINDING_ROLES

SATISFIED, MISSING, UNDETERMINABLE, AMBIGUOUS = (
    "satisfied", "missing", "undeterminable", "ambiguous")
EXACTLY_ONE, ONE_OR_MORE = "exactly_one", "one_or_more"
WHOLE_WINDOW, ANY_OVERLAP = "whole_window", "any_overlap"
COORDINATE = "coordinate"


# --- pattern ----------------------------------------------------------------

@dataclass(frozen=True)
class TargetSpec:
    """The entity a requirement's cases are about: its name and an element
    type token (spov:BuildingElementTypeScheme), e.g. Room.
    """
    name: str
    concept: str                       # spov:BuildingElementTypeScheme token


@dataclass(frozen=True)
class InputSpec:
    """One input in the resolver's terms: a concept (observable or property
    token), whose it is (`of` the target, or a `location_role` relative to
    it), cardinality and whether it is required.
    """
    name: str
    concept: str                       # observable or property-kind token
    of: str | None = None              # the target's name: property/series OF it
    location_role: str | None = None   # a role of the registry
    cardinality: str = EXACTLY_ONE
    required: bool = True
    units: frozenset[str] | None = None   # QUDT units accepted; None = any

    @property
    def is_series(self) -> bool:
        """True when the concept is an observable read as a time series."""
        return self.concept in vocabulary.OBSERVABLE_TOKENS


@dataclass(frozen=True)
class Pattern:
    """A requirement compiled for the resolver: inputs, optional target,
    granularity ("zone" or "coordinate") and placement validity
    (None, "whole_window" or "any_overlap").
    """
    inputs: tuple[InputSpec, ...]
    target: TargetSpec | None = None
    granularity: str = "zone"
    placement_validity: str | None = None


# --- registry -----------------------------------------------------------------

def load_roles(path: Path = ROLE_REGISTRY) -> dict:
    """Load the location-role registry (resources/registries/binding-roles.json) and add
    `_prefix`, the SPARQL PREFIX block its ASK queries share.
    """
    reg = json.loads(path.read_text(encoding="utf-8"))
    prefix = "".join(f"PREFIX {p}: <{ns}>\n" for p, ns in reg["prefixes"].items())
    reg["_prefix"] = prefix
    return reg


# --- graph index ----------------------------------------------------------------

_SERIES = """
    PREFIX dcterms: <http://purl.org/dc/terms/>
    PREFIX sosa: <http://www.w3.org/ns/sosa/>
    PREFIX ssn:  <http://www.w3.org/ns/ssn/>
    PREFIX spo:  <https://w3id.org/spo#>
    PREFIX qudt: <http://qudt.org/schema/qudt/>
    SELECT ?oc ?key ?prop ?dev ?kind ?foi ?dep ?unit WHERE {
        ?oc a sosa:ObservationCollection ;
            sosa:madeBySensor ?sen ;
            dcterms:identifier ?key .
        ?sen sosa:observes ?prop .
        FILTER NOT EXISTS {
            ?oc sosa:observedProperty ?other . FILTER (?other != ?prop)
        }
        OPTIONAL { ?sen qudt:hasUnit ?unit }
        OPTIONAL { ?dev ssn:hasSubSystem? ?sen .
                   FILTER (?dev != ?sen || EXISTS { ?sen spo:hasSensorKind ?k })
                   OPTIONAL { ?dev spo:hasSensorKind ?kind } }
        OPTIONAL { ?oc sosa:hasFeatureOfInterest ?foi }
        OPTIONAL { ?oc spo:madeInDeployment ?dep }
    }
"""

_PLACEMENTS = """
    PREFIX dcterms: <http://purl.org/dc/terms/>
    PREFIX geo:  <http://www.opengis.net/ont/geosparql#>
    PREFIX sosa: <http://www.w3.org/ns/sosa/>
    PREFIX ssn:  <http://www.w3.org/ns/ssn/>
    PREFIX spo:  <https://w3id.org/spo#>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    SELECT ?plc ?pid ?dev ?start ?end ?geom ?label WHERE {
        { ?plc a spo:SensorPlacement } UNION { ?plc a sosa:Deployment }
        ?plc dcterms:identifier ?pid ;
             ssn:deployedSystem ?dev .
        OPTIONAL { ?plc rdfs:label ?label }
        OPTIONAL { ?plc sosa:startTime ?start }
        OPTIONAL { ?plc sosa:endTime ?end }
        OPTIONAL { ?plc geo:hasGeometry ?geom }
    }
"""


@dataclass
class Series:
    """One observation collection as the graph states it: its node, store
    key, observable token, the device, the kind ("Physical" or "Virtual"),
    its features of interest, and its deployment (`placements`: the one it
    was made in — a placement, or a virtual sensor's plain deployment, which
    has no point), and the QUDT unit its readings are stored in (read from
    the sensor's qudt:hasUnit). Since contract 3.3 the store key is shared
    by every deployment of a sensor, so several Series may carry one key.
    """
    oc: URIRef
    key: str
    token: str
    device: URIRef | None
    kind: str | None                   # "Physical" | "Virtual" | None
    unit: str | None = None            # QUDT local name
    # every unit the graph states for the sensor: more than one is a
    # contradiction, and the series then serves no input that names units
    units_stated: set[str] = field(default_factory=set)
    foi: list[URIRef] = field(default_factory=list)
    placements: list[dict] = field(default_factory=list)


def _index(graph: Graph) -> dict[URIRef, Series]:
    series: dict[URIRef, Series] = {}
    dep_of: dict[URIRef, set] = {}
    for r in graph.query(_SERIES):
        s = series.get(r.oc)
        if s is None:
            s = series[r.oc] = Series(
                oc=r.oc, key=str(r.key), token=property_token(r.prop),
                device=r.dev,
                kind=str(r.kind).rsplit("#", 1)[-1] if r.kind else None)
        if r.unit is not None:
            s.units_stated.add(str(r.unit).rsplit("/", 1)[-1])
        if r.foi is not None and r.foi not in s.foi:
            s.foi.append(r.foi)
        if r.dep is not None:
            dep_of.setdefault(r.oc, set()).add(r.dep)
    for s in series.values():
        s.unit = next(iter(s.units_stated)) if len(s.units_stated) == 1 else None
    deployments: dict[URIRef, dict] = {}
    for r in graph.query(_PLACEMENTS):
        deployments.setdefault(r.plc, {
            "iri": r.plc, "placement_id": str(r.pid),
            "label": str(r.label) if r.label is not None else None,
            "start": _ts(r.start), "end": _ts(r.end),
            "has_point": False})
        if r.geom is not None:
            deployments[r.plc]["has_point"] = True
    # a collection's time is its own deployment's (spo:madeInDeployment),
    # never another placement of the same device
    for s in series.values():
        s.placements = sorted((deployments[d] for d in dep_of.get(s.oc, ())
                               if d in deployments),
                              key=lambda p: p["placement_id"])
    return series


def _merge_by_key(cands: list[tuple[Series, str, int]]
                  ) -> list[tuple[Series, str, int]]:
    """One candidate per store series. The deployments of one sensor share a
    series (contract 3.3); every qualifying collection of it contributes its
    deployment — so the series serves the target only during those periods —
    and the strongest rank counts. Without this, a reassigned virtual sensor
    or a moved device would compete with itself as 'two equally good
    candidates'."""
    by_key: dict[str, list[tuple[Series, str, int]]] = {}
    for c in cands:
        by_key.setdefault(c[0].key, []).append(c)
    out = []
    for key in sorted(by_key):
        group = sorted(by_key[key], key=lambda c: (c[2], str(c[0].oc)))
        if len(group) == 1:
            out.append(group[0])
            continue
        first, method, rank = group[0]
        # one key is one channel, so its collections share one unit; any
        # disagreement survives as several `units_stated`
        stated = set().union(*(s.units_stated for s, *_ in group))
        merged = Series(oc=first.oc, key=key, token=first.token,
                        device=first.device, kind=first.kind,
                        unit=next(iter(stated)) if len(stated) == 1 else None,
                        units_stated=stated,
                        foi=list(dict.fromkeys(f for s, *_ in group for f in s.foi)),
                        placements=sorted({p["iri"]: p for s, *_ in group
                                           for p in s.placements}.values(),
                                          key=lambda p: p["placement_id"]))
        out.append((merged, method, rank))
    return out


def _ts(lit) -> _dt.datetime | None:
    if lit is None:
        return None
    v = lit.toPython()
    if isinstance(v, str):
        v = _dt.datetime.fromisoformat(v)
    if isinstance(v, _dt.date) and not isinstance(v, _dt.datetime):
        v = _dt.datetime.combine(v, _dt.time())
    # Wall-clock comparison (R4): the store keeps the export's naive local
    # timestamps, so an offset on an installation date is dropped, not
    # converted — converting would shift it against the readings.
    return v.replace(tzinfo=None)


def _ident(graph: Graph, node) -> str:
    return str(graph.value(node, DCTERMS.identifier) or node)


def _label(graph: Graph, node) -> str | None:
    lab = graph.value(node, RDFS.label)
    return str(lab) if lab is not None else None


def _origin(asserted: Graph | None, triple) -> str:
    if asserted is None:
        return "unknown"
    return "asserted" if triple in asserted else "derived"


# --- temporal -------------------------------------------------------------------

def series_interval(s: Series, ranges: dict) -> tuple[list[tuple], str]:
    """Union of half-open intervals the series can serve, and their source.

    Data interval = [first, last + one sampling step) (R2), so a series that
    ends at 23:59 on a minute grid covers a window ending at midnight. Dated
    placements narrow it to [start, end); an undated one does not (R3).
    """
    first, last, n = ranges[s.key]
    if n < 2 or last <= first:
        return [], "sampling step unknown"
    data_hi = last + (last - first) / (n - 1)
    # One undated placement keeps R3's data-only meaning for the device.
    if not s.placements or any(p["start"] is None and p["end"] is None
                               for p in s.placements):
        return [(first, data_hi)], "data"
    intervals = []
    for p in s.placements:
        lo = max(first, p["start"] or first)
        hi = min(data_hi, p["end"] or data_hi)
        if lo < hi:
            intervals.append((lo, hi))
    merged = []
    for lo, hi in sorted(intervals):
        if merged and lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(hi, merged[-1][1]))
        else:
            merged.append((lo, hi))
    return merged, "install dates ∩ data"


def _iso(t: _dt.datetime | None) -> str | None:
    return t.isoformat(timespec="seconds") if t else None


# --- resolver -------------------------------------------------------------------

class Resolver:
    """Binds a Pattern to one building graph. `targets()` lists the cases,
    `resolve()` judges each input of each case along the ownership, spatial
    and temporal dimensions and returns the sufficiency report dict.
    `series_ranges` gives each series' time span from the store.
    """
    def __init__(self, graph: Graph, *, asserted: Graph | None = None,
                 series_ranges: dict | None = None,
                 roles: dict | None = None):
        self.g = graph
        self.asserted = asserted
        self.ranges = series_ranges or {}
        self.roles = roles or load_roles()
        self.series = _index(graph)

    # -- targets --
    def targets(self, spec: TargetSpec) -> list[tuple[URIRef, dict]]:
        """Every entity typed as the target's concept, each with the ownership
        constraint that justified it (typed in the graph, or by a class the
        role registry maps to the concept).
        """
        concept = SPOV[spec.concept]
        out = []
        for t in sorted(set(self.g.subjects(SPO.hasElementType, concept))):
            out.append((t, {"dimension": "ownership", "input": spec.name,
                            "status": SATISFIED,
                            "evidence": {"type": spec.concept,
                                         "graph": _origin(self.asserted,
                                                          (t, SPO.hasElementType, concept))}}))
        classes = self.roles["targets"].get(spec.concept, [])
        for cls in classes:
            for t in sorted(set(self.g.subjects(None, URIRef(cls)))):
                if (t, SPO.hasElementType, None) in self.g:
                    continue
                if any(t == x for x, _ in out):
                    continue
                out.append((t, {"dimension": "ownership", "input": spec.name,
                                "status": UNDETERMINABLE,
                                "reason": f"no element-type evidence at all, so "
                                          f"whether it is a {spec.concept} cannot "
                                          f"be told"}))
        return out

    # -- inputs --
    def _property(self, target: URIRef, inp: InputSpec) -> dict:
        """Ownership of a property input, read through the property API
        (spo.properties, decision note §16.7): one decided value →
        satisfied; no usable value → missing; several different values
        (layers, conflicts, undated history) → undeterminable."""
        from spo.properties import property_answer, split_graphs
        if getattr(self, "_split", None) is None:
            self._split = split_graphs(self.g, self.asserted)
        answer, count, unitless = property_answer(*self._split, target,
                                                  inp.concept)
        out = {"dimension": "ownership", "input": inp.name}
        if isinstance(answer, Undeterminable):
            if count:
                return {**out, "status": UNDETERMINABLE, "reason": answer.reason}
            has_node = any((p, SPO.hasPropertyKind, SPOV[inp.concept]) in self.g
                           for p in self.g.objects(target, SSN.hasProperty))
            reason = (f"the target has a {inp.concept} property but no value"
                      if has_node else f"the target carries no {inp.concept}")
            if unitless:
                reason += f" (numbers without a unit are not usable: {unitless})"
            return {**out, "status": MISSING, "reason": reason}
        numeric = isinstance(answer.value, float)
        ev = {"graph": answer.graph if self.asserted is not None else "unknown",
              "value": answer.value if numeric else None,
              "unit": answer.unit,
              "string_value": None if numeric else answer.value,
              "source": answer.source}
        return {**out, "status": SATISFIED, "evidence": ev}

    def _series_checks(self, s: Series, inp: InputSpec,
                       granularity: str) -> list[str]:
        """Why this series cannot serve the input (empty = it can)."""
        why = []
        if s.key not in self.ranges:
            why.append(f"time series {s.key!r} absent from the store "
                       f"(no readings)")
        if inp.units is not None and len(s.units_stated) > 1:
            why.append(f"the graph states several units for it "
                       f"({', '.join(sorted(s.units_stated))})")
        elif inp.units is not None and s.unit not in inp.units:
            why.append(f"stored in {s.unit or 'no stated unit'}, not in a unit "
                       f"this input accepts ({', '.join(sorted(inp.units))}); "
                       f"values are never converted")
        if granularity == COORDINATE and inp.required:
            if not any(p["has_point"] for p in s.placements):
                why.append("geo:hasGeometry (a point; task granularity is "
                           "'coordinate' and this sensor has none"
                           + (" — virtual sensor" if s.kind == "Virtual"
                              else "") + ")")
        return why

    def _rank(self, role: dict, s: Series, target: URIRef) -> tuple[int, str]:
        pre = self.roles["_prefix"]
        for i, r in enumerate(role["ranks"]):
            if self.g.query(pre + r["ask"],
                            initBindings={"oc": s.oc, "target": target}).askAnswer:
                return i, r["method"]
        return len(role["ranks"]), "feature_only"

    def _candidates(self, inp: InputSpec, target: URIRef | None
                    ) -> tuple[list[tuple[Series, str, int]], dict | None]:
        """Qualifying series with their binding method and rank, or the
        undeterminable premise that stopped the search."""
        pool = [s for s in self.series.values() if s.token == inp.concept]
        if inp.location_role:
            role = self.roles["roles"][inp.location_role]
            pre = self.roles["_prefix"]
            if not self.g.query(pre + role["premise"]["ask"],
                                initBindings={"target": target}).askAnswer:
                return [], {"status": UNDETERMINABLE,
                            "reason": role["premise"]["if_false"]}
            ok = {r.oc for r in self.g.query(pre + role["qualifies"],
                                             initBindings={"target": target})}
            out = []
            for s in pool:
                if s.oc in ok:
                    rank, method = self._rank(role, s, target)
                    out.append((s, method, rank))
            return _merge_by_key(out), None
        if inp.of is not None:
            return _merge_by_key([(s, "feature_is_target", 0) for s in pool
                                  if target in s.foi]), None
        return _merge_by_key([(s, "any", 0) for s in pool]), None

    def _series_input(self, inp: InputSpec, target: URIRef | None,
                      granularity: str, window: dict | None
                      ) -> tuple[list[tuple], list[dict], dict | None]:
        """Eligible (series, method, rank, intervals, source), rejected, stop."""
        dim = "spatial" if inp.location_role else "ownership"
        cands, stop = self._candidates(inp, target)
        if stop is not None:
            return [], [], {"dimension": dim, "input": inp.name, **stop}
        usable, rejected = [], []
        for s, method, rank in cands:
            why = self._series_checks(s, inp, granularity)
            ivs, source = (series_interval(s, self.ranges)
                           if s.key in self.ranges else ([], "no readings"))
            if s.key in self.ranges and not ivs:
                first, last, n = self.ranges[s.key]
                why.append("only one reading — its sampling step, and so the "
                           "period it covers, cannot be told"
                           if n < 2 or last <= first else
                           "no valid installation interval overlaps the data")
            if ivs and window and inp.required and self._validity:
                a, b = (_dt.datetime.fromisoformat(window[k]).replace(tzinfo=None)
                        for k in ("start", "end"))
                ok = (any(lo <= a and hi >= b for lo, hi in ivs)
                      if self._validity == WHOLE_WINDOW else
                      any(lo < b and hi > a for lo, hi in ivs))
                if not ok:
                    verb = "cover" if self._validity == WHOLE_WINDOW else "meet"
                    why.append(f"series interval does not {verb} the run window "
                               f"[{window['start']}, {window['end']})")
            if why:
                plc = s.placements[0] if s.placements else {}
                rejected.append({"series": s.key, "missing": why,
                                 "input": inp.name, "observes": s.token,
                                 "placement_id": plc.get("placement_id"),
                                 "label": plc.get("label"),
                                 "timeseries_ref": s.key})
            else:
                usable.append((s, method, rank, ivs, source))
        if usable:
            return usable, rejected, None
        what = (f"no {inp.concept} series in role {inp.location_role}"
                if inp.location_role else
                f"no usable {inp.concept} series"
                + (" about the target" if inp.of else ""))
        # say why the candidates failed, so the verdict names the run window
        # or the missing geometry instead of just "no usable series"
        reasons = sorted({m for r in rejected for m in r["missing"]})
        if reasons:
            what += f" ({len(rejected)} rejected: {'; '.join(reasons)})"
        return [], rejected, {"dimension": dim, "input": inp.name,
                              "status": MISSING, "reason": what,
                              **({"rejected": rejected} if rejected else {})}

    def _selected(self, inp: InputSpec, usable: list[tuple]
                  ) -> tuple[dict, list[Series]]:
        dim = "spatial" if inp.location_role else "ownership"
        if inp.cardinality == ONE_OR_MORE:
            chosen = [s for s, *_ in usable]
            units = {s.key: s.unit for s in chosen}
            ev = {"series": sorted(s.key for s in chosen),
                  "count": len(chosen),
                  "methods": {s.key: m for s, m, *_ in usable},
                  "units": units}
            # an algorithm may average these series: say when they differ
            if len(set(units.values())) > 1:
                ev["mixed_units"] = sorted({u or "none" for u in units.values()})
            con = {"dimension": dim, "input": inp.name, "status": SATISFIED,
                   "evidence": ev}
            return con, chosen
        best = min(r for _, _, r, *_ in usable)
        top = [(s, m) for s, m, r, *_ in usable if r == best]
        if len(top) > 1:
            return {"dimension": dim, "input": inp.name, "status": AMBIGUOUS,
                    "reason": f"{len(top)} equally good candidates "
                              f"({top[0][1]})",
                    "candidates": sorted(s.key for s, _ in top)}, []
        s, method = top[0]
        ev = {"series": s.key, "method": method, "unit": s.unit,
              "sensor_kind": s.kind,
              "placement_id": (s.placements[0]["placement_id"]
                               if s.placements else None)}
        if s.foi:
            ev["feature_of_interest"] = _ident(self.g, s.foi[0])
            ev["graph"] = _origin(self.asserted,
                                  (s.oc, SOSA.hasFeatureOfInterest, s.foi[0]))
        return {"dimension": dim, "input": inp.name, "status": SATISFIED,
                "evidence": ev}, [s]

    def _temporal(self, chosen: list[Series], pattern: Pattern,
                  window: dict | None, point: _dt.datetime | None = None,
                  candidates: list[tuple] | None = None) -> dict:
        per, lo, hi = [], None, None
        if candidates is not None and point is None:
            for s, _, _, ivs, source in candidates:
                per.append({"series": s.key, "source": source,
                            "from": _iso(ivs[0][0]) if len(ivs) == 1 else None,
                            "to": _iso(ivs[0][1]) if len(ivs) == 1 else None,
                            "intervals": [{"from": _iso(a), "to": _iso(b)}
                                          for a, b in ivs]})
            return {"dimension": "temporal", "input": "*", "intervals": per,
                    "status": MISSING, "overlap": None,
                    "reason": "the case's series have no common period"}
        for s in chosen:
            ivs, source = series_interval(s, self.ranges)
            iv = next((pair for pair in ivs if pair[0] <= point < pair[1]), None) \
                if point is not None else (ivs[0] if ivs else None)
            per.append({"series": s.key, "source": source,
                        "from": _iso(iv[0]) if iv else None,
                        "to": _iso(iv[1]) if iv else None,
                        "intervals": [{"from": _iso(a), "to": _iso(b)}
                                      for a, b in ivs]})
            if iv is None:
                lo = hi = None
                break
            lo = iv[0] if lo is None else max(lo, iv[0])
            hi = iv[1] if hi is None else min(hi, iv[1])
        con = {"dimension": "temporal", "input": "*", "intervals": per}
        if not chosen:
            return {**con, "status": SATISFIED, "overlap": None,
                    "reason": "no series in this case"}
        if lo is None or hi is None or lo >= hi:
            return {**con, "status": MISSING, "overlap": None,
                    "reason": "the case's series have no common period"}
        con["overlap"] = {"from": _iso(lo), "to": _iso(hi)}
        if window and pattern.placement_validity:
            a = _dt.datetime.fromisoformat(window["start"]).replace(tzinfo=None)
            b = _dt.datetime.fromisoformat(window["end"]).replace(tzinfo=None)
            ok = (lo <= a and hi >= b) if pattern.placement_validity == WHOLE_WINDOW \
                else (lo < b and hi > a)
            if not ok:
                return {**con, "status": MISSING,
                        "reason": f"the common period does not "
                                  f"{'cover' if pattern.placement_validity == WHOLE_WINDOW else 'meet'} "
                                  f"the run window [{window['start']}, {window['end']})"}
        return {**con, "status": SATISFIED}

    # -- cases --
    def resolve(self, pattern: Pattern, time_window: dict | None = None) -> dict:
        """Judge the pattern for every target and return the report: one case
        per target with its constraints (status, reason, evidence), which
        cases are complete, and a verdict. `time_window` ({"start", "end"},
        half-open) is checked against the placement validity.
        """
        cases = []
        self._validity = pattern.placement_validity
        if pattern.target is None:
            targets = [(None, None)]
        else:
            targets = self.targets(pattern.target)
        for target, typing in targets:
            constraints = [typing] if typing else []
            chosen: list[Series] = []
            required_chosen: list[Series] = []
            rejected: list[dict] = []
            series_inputs = {}
            for inp in pattern.inputs:
                if inp.is_series:
                    usable, rej, stop = self._series_input(
                        inp, target, pattern.granularity, time_window)
                    series_inputs[inp.name] = (inp, usable, stop)
                    rejected += rej
                else:
                    con = self._property(target, inp)
                    constraints.append({**con, "optional": True}
                                       if not inp.required and con["status"] != SATISFIED
                                       else con)

            required_declared = [inp for inp in pattern.inputs
                                 if inp.is_series and inp.required]
            required = [(inp, usable) for inp, usable, _ in series_inputs.values()
                        if inp.required and usable]
            point = None
            if required and all(usable for _, usable in required):
                a = (_dt.datetime.fromisoformat(time_window["start"]).replace(tzinfo=None)
                     if time_window and pattern.placement_validity else None)
                b = (_dt.datetime.fromisoformat(time_window["end"]).replace(tzinfo=None)
                     if time_window and pattern.placement_validity else None)
                points = {max(lo, a) if a else lo
                          for _, usable in required for _, _, _, ivs, _ in usable
                          for lo, hi in ivs if (not a or hi > a) and (not b or lo < b)}
                feasible = []
                for p in points:
                    counts = [sum(any(lo <= p < hi for lo, hi in ivs)
                                  for _, _, _, ivs, _ in usable)
                              for _, usable in required]
                    if all(counts):
                        feasible.append((sum(counts), p))
                if feasible:
                    point = sorted(feasible, key=lambda x: (-x[0], x[1]))[0][1]

            for inp in sorted((i for i in pattern.inputs if i.is_series),
                              key=lambda i: not i.required):
                _, usable, stop = series_inputs[inp.name]
                if stop:
                    constraints.append({**stop, "optional": True}
                                       if not inp.required else stop)
                    continue
                if inp.required and point is not None:
                    eligible = [c for c in usable if any(lo <= point < hi
                                for lo, hi in c[3])]
                    why = "no common period with the case's other series"
                elif not inp.required and point is not None:
                    period = self._temporal(required_chosen, pattern,
                                            time_window, point).get("overlap")
                    if period:
                        a, b = (_dt.datetime.fromisoformat(period[k])
                                for k in ("from", "to"))
                        eligible = [c for c in usable
                                    if any(lo < b and hi > a for lo, hi in c[3])]
                        why = (f"no overlap with the case's common period "
                               f"[{period['from']}, {period['to']})")
                    else:
                        eligible = []
                        why = "no overlap with the case's common period"
                else:
                    eligible = usable
                    why = "no common period with the case's other series"
                for s, *_ in usable:
                    if s not in [c[0] for c in eligible]:
                        plc = s.placements[0] if s.placements else {}
                        rejected.append({"series": s.key, "input": inp.name,
                                         "observes": s.token, "missing": [why],
                                         "placement_id": plc.get("placement_id"),
                                         "label": plc.get("label"),
                                         "timeseries_ref": s.key})
                if not eligible:
                    con = {"dimension": "spatial" if inp.location_role else "ownership",
                           "input": inp.name, "status": MISSING, "reason": why}
                    constraints.append({**con, "optional": True}
                                       if not inp.required else con)
                    continue
                con, ch = self._selected(inp, eligible)
                constraints.append({**con, "optional": True}
                                   if not inp.required and con["status"] != SATISFIED
                                   else con)
                chosen += ch
                if inp.required:
                    required_chosen += ch
            if required and point is None:
                temporal = self._temporal([], pattern, time_window, candidates=[
                    c for _, usable in required for c in usable])
            elif required_declared:
                # every required input that found candidates is in
                # required_chosen; one that found none already blocks the
                # case through its own constraint, not a temporal one
                temporal = self._temporal(required_chosen, pattern,
                                          time_window, point)
            else:
                if not required_declared and chosen:
                    a = (_dt.datetime.fromisoformat(time_window["start"]).replace(tzinfo=None)
                         if time_window and pattern.placement_validity else None)
                    b = (_dt.datetime.fromisoformat(time_window["end"]).replace(tzinfo=None)
                         if time_window and pattern.placement_validity else None)
                    starts = {max(lo, a) if a else lo for s in chosen
                              for lo, hi in series_interval(s, self.ranges)[0]
                              if (not a or hi > a) and (not b or lo < b)}
                    point = next((p for p in sorted(starts)
                                  if all(any(lo <= p < hi for lo, hi in
                                             series_interval(s, self.ranges)[0])
                                         for s in chosen)), None)
                temporal = self._temporal(chosen, pattern, time_window, point)
            if not required_declared and temporal["status"] != SATISFIED:
                temporal["optional"] = True
            constraints.append(temporal)
            blocking = [c for c in constraints
                        if c["status"] != SATISFIED and not c.get("optional")]
            case = {"target_id": _ident(self.g, target) if target is not None else None,
                    "target_label": _label(self.g, target) if target is not None else None,
                    "complete": not blocking,
                    "status": _worst(blocking),
                    "constraints": constraints,
                    "series": sorted(s.key for s in chosen),
                    "placements": sorted({p["placement_id"] for s in chosen
                                          for p in s.placements}),
                    "rejected": rejected}
            cases.append(case)
        return {"resolver_version": RESOLVER_VERSION,
                "runnable": any(c["complete"] for c in cases),
                "time_window": time_window,
                "placement_validity": pattern.placement_validity,
                "cases": cases}


def _worst(blocking: list[dict]) -> str:
    """undeterminable first: it says even the premise is missing."""
    order = [UNDETERMINABLE, MISSING, AMBIGUOUS]
    states = {c["status"] for c in blocking}
    return next((s for s in order if s in states), SATISFIED)
