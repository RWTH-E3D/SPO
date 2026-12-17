"""SPO vocabulary registries — single loader for all ConceptSchemes.

Loads the SKOS ConceptSchemes that spo reads from ``resources/ontology/spo-voc.ttl``
in a single parse.  The TTL is the single source of truth; this module is the
loader and validation API.

Schemes covered:

    ObservableScheme            → OBSERVABLES        / resolve()
    PropertyKindScheme          → FABRIC_PROPERTIES
    BuildingElementTypeScheme   → ELEMENT_TYPES      / resolve_element_type()
    SensorKindScheme            → SENSOR_KINDS       / resolve_sensor_kind()

The observable scheme carries extra logic beyond a plain registry lookup:
the Brick sensor-class mapping and unit checking.  Which units a Brick
class may be given in comes from Brick and QUDT (`allowed_units`, X3);
spo-voc states a unit only where that chain has none.  The other schemes
are plain token → label (+ optional unit) registries.

UNITS ARE NOT CONVERTED (10 Aug 2026).  A wrong conversion factor is a
bigger risk than a rejected file: a unit outside the allowed set is
reported and the file is refused, never silently rescaled (S12).
"""

from __future__ import annotations

import functools
import json
import re
from dataclasses import dataclass

from rdflib import Graph, Literal
from rdflib.namespace import SKOS

from spo.graph.namespaces import QUDT, SPO, SPOV
from spo.paths import BRICK_SENSOR_CLASSES, QUDT_QUANTITY_KINDS, QUDT_UNITS, SPO_VOC

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

BRICK_NS = "https://brickschema.org/schema/Brick#"
QUDT_UNIT_NS = "http://qudt.org/vocab/unit/"
QUDT_UNITS_FILE = QUDT_UNITS


# ---------------------------------------------------------------------------
# Unit aliases: text a provider may write for a QUDT unit (S22).  An alias
# applies only where the class's allowed units contain its QUDT unit, so
# "%" is relative humidity for a humidity sensor and nothing elsewhere.
# ---------------------------------------------------------------------------

_UNIT_ALIASES: dict[str, str] = {
    "PERCENT": "PERCENT_RH",
    "%": "PERCENT_RH",
}


# ---------------------------------------------------------------------------
# Generic scheme loader (PropertyKind, ElementType, SensorKind)
# ---------------------------------------------------------------------------

def _load_scheme(g: Graph, scheme_local: str,
                 with_unit: bool = False) -> dict[str, dict]:
    """Load all concepts of one ConceptScheme from a pre-parsed graph.

    Returns {token: {label, unit_qudt?}} keyed by the concept's local name.
    """
    unit_clause = "OPTIONAL { ?concept qudt:hasUnit ?unit . }" if with_unit else ""
    unit_select = " ?unit" if with_unit else ""

    query = f"""
    PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
    PREFIX spov: <https://w3id.org/spo/voc#>
    PREFIX qudt: <http://qudt.org/schema/qudt/>

    SELECT ?concept ?label{unit_select} WHERE {{
        ?concept skos:inScheme spov:{scheme_local} ;
                 skos:prefLabel ?label .
        {unit_clause}
    }}
    """
    entries: dict[str, dict] = {}
    for row in g.query(query):
        token = str(row.concept).split("#")[-1]
        entry: dict = {"label": str(row.label)}
        if with_unit:
            entry["unit_qudt"] = (str(row.unit).split("/")[-1]
                                  if row.unit else None)
        entries[token] = entry

    if not entries:
        raise RuntimeError(
            f"no {scheme_local} concepts found in {SPO_VOC} — "
            f"check that the file contains spov:{scheme_local} "
            f"with at least one skos:Concept")
    return entries


@functools.lru_cache(maxsize=1)
def brick() -> dict:
    """The committed Brick extract (sensor classes + quantities)."""
    return json.loads(BRICK_SENSOR_CLASSES.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Observable scheme loader
# ---------------------------------------------------------------------------

_ASSUMPTION = re.compile(r"assumption (S\d+)")


def _load_observables(g: Graph) -> dict[str, dict]:
    """Load ObservableScheme concepts from a pre-parsed graph.

    Each entry: {label, brick, brick_classes, excluded_brick_classes,
    quantity, voc_units, foi_default}. ``brick_classes`` are the Brick
    sensor classes the concept accepts (its plain skos:notation values),
    all measuring one Brick quantity (``quantity``); ``brick`` is the root
    of them, the class the form suggests. ``excluded_brick_classes``
    (spov:excludedBrickClass) measure the same quantity but something else,
    e.g. duct air. ``voc_units`` are the units spo-voc states — exceptions
    only, where Brick and QUDT state none (X3). ``foi_default`` is the IRI
    of the class a physical sensor's feature of interest defaults to
    (bot:Zone), or None when it must always be stated.
    """
    # property by property, not one SPARQL join: optional notations,
    # exclusions, units and notes would multiply into a row per combination
    rows: dict[str, dict] = {}
    for concept in g.subjects(SKOS.inScheme, SPOV.ObservableScheme):
        if (SPOV.OccupantReports, SKOS.member, concept) in g:
            continue  # These properties have no Brick class or inferred quantity.
        label = g.value(concept, SKOS.prefLabel)
        if label is None:
            continue
        foi = g.value(concept, SPO.defaultFeatureOfInterest)
        rows[str(concept).split("#")[-1]] = {
            "label": str(label),
            "classes": {str(n) for n in g.objects(concept, SKOS.notation)
                        if isinstance(n, Literal) and n.datatype != SPOV.IfcSensorTypeEnum},
            "excluded": {str(x) for x in g.objects(concept, SPOV.excludedBrickClass)},
            "units": {str(u).split("/")[-1] for u in g.objects(concept, QUDT.hasUnit)},
            "assumptions": {i for n in g.objects(concept, SKOS.editorialNote)
                            for i in _ASSUMPTION.findall(str(n))},
            "foi": str(foi) if foi is not None else None,
        }

    classes = brick()["classes"]
    observables: dict[str, dict] = {}
    for token, r in rows.items():
        where = f"spov:{token} in {SPO_VOC.name}"
        unknown = sorted((r["classes"] | r["excluded"]) - set(classes))
        if unknown:
            raise RuntimeError(f"{where} names {unknown}, not Brick sensor "
                               f"classes in the {brick()['meta']['version']} extract")
        quantities = {classes[c]["quantity"] for c in r["classes"]}
        if len(quantities) != 1:
            raise RuntimeError(f"{where} accepts classes measuring different "
                               f"quantities: {sorted(map(str, quantities))}")
        roots = sorted(c for c in r["classes"]
                       if (classes[c]["parent"] or "").removeprefix("brick:")
                       not in r["classes"])
        observables[token] = {
            "label": r["label"],
            "brick": roots[0],
            "brick_classes": sorted(r["classes"]),
            "excluded_brick_classes": sorted(r["excluded"]),
            "quantity": quantities.pop(),
            "voc_units": sorted(r["units"]),
            # the IDs an exception's editorialNote names ("assumption S24")
            "unit_assumptions": sorted(r["assumptions"]) if r["units"] else [],
            "foi_default": r["foi"],
        }
    if not observables:
        raise RuntimeError(
            f"no ObservableScheme concepts found in {SPO_VOC} — "
            f"check that the file contains spov:ObservableScheme "
            f"with at least one skos:Concept")
    return observables


# ---------------------------------------------------------------------------
# One-time TTL parse, all scheme loads
# ---------------------------------------------------------------------------

_g = Graph()
_g.parse(SPO_VOC, format="turtle")

OCCUPANT_IRI = "https://brickschema.org/schema/Brick/extension/occupancy#Occupant"
OCCUPANT_REPORTS = {
    str(c).split("#")[-1]: str(_g.value(c, SKOS.prefLabel))
    for c in sorted(_g.objects(SPOV.OccupantReports, SKOS.member))
}


def channel_key(row: dict) -> tuple[str, str]:
    """Distinguish multiple self-reports by the same person."""
    cls = row["sensor_type"]
    return cls, row["observes"] if cls == "Occupant" else ""


OBSERVABLES: dict[str, dict] = _load_observables(_g)
OBSERVABLE_TOKENS = frozenset(OBSERVABLES) | frozenset(OCCUPANT_REPORTS)
FABRIC_PROPERTIES: dict[str, dict] = _load_scheme(
    _g, "PropertyKindScheme", with_unit=True)
ELEMENT_TYPES: dict[str, dict] = _load_scheme(
    _g, "BuildingElementTypeScheme")
SENSOR_KINDS: dict[str, dict] = _load_scheme(
    _g, "SensorKindScheme")

# Brick class -> observable token (each concept lists the classes it accepts).
_BRICK_TO_TOKEN: dict[str, str] = {}
for _token, _entry in sorted(OBSERVABLES.items()):
    for _cls in _entry["brick_classes"]:
        if _cls in _BRICK_TO_TOKEN:
            raise RuntimeError(f"brick:{_cls} is accepted by both spov:"
                               f"{_BRICK_TO_TOKEN[_cls]} and spov:{_token}")
        _BRICK_TO_TOKEN[_cls] = _token


def from_brick_class(brick_class: str) -> str | None:
    """The observable token a Brick sensor class measures, or None."""
    return _BRICK_TO_TOKEN.get(brick_class)

# IFC4 IfcSensorTypeEnum notations are typed so they cannot be confused with
# the plain Brick class notation on the same observable concept.
IFC_PREDEFINED_TYPE: dict[str, str] = {
    str(n): str(concept).split("#")[-1]
    for concept in _g.subjects(SKOS.inScheme, SPOV.ObservableScheme)
    for n in _g.objects(concept, SKOS.notation)
    if isinstance(n, Literal) and n.datatype == SPOV.IfcSensorTypeEnum
}

del _g  # free the in-memory graph after loading


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class UnknownObservable(KeyError):
    """Raised when a token is not in the ObservableScheme."""

class UnknownElementType(KeyError):
    """Raised when a token is not in the BuildingElementTypeScheme."""


class UnknownSensorKind(KeyError):
    """Raised when a value is not in the SensorKindScheme."""


# ---------------------------------------------------------------------------
# Public API — observable
# ---------------------------------------------------------------------------

def resolve(token: str) -> dict:
    """Registry lookup for an observable token."""
    if token in OCCUPANT_REPORTS:
        return {"label": OCCUPANT_REPORTS[token], "voc_units": ["UNITLESS"],
                "foi_default": None, "brick_classes": [], "brick": None}
    try:
        return OBSERVABLES[token]
    except KeyError:
        raise UnknownObservable(
            f"unknown observable {token!r} — add it to "
            f"resources/ontology/spo-voc.ttl under ObservableScheme (registry rule). "
            f"Known: {sorted(OBSERVABLE_TOKENS)}"
        ) from None


def from_ifc_predefined_type(predefined_type: str | None) -> str | None:
    """IfcSensor.PredefinedType → observable token, or None if unmapped."""
    if not predefined_type:
        return None
    return IFC_PREDEFINED_TYPE.get(predefined_type.upper())


# --- QUDT extract ------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def qudt() -> dict:
    """The committed QUDT units extract.  Loaded once, never fetched."""
    return json.loads(QUDT_UNITS_FILE.read_text(encoding="utf-8"))


def qudt_unit_exists(local_name: str) -> bool:
    """True when a QUDT unit local name exists in the committed extract."""
    return local_name in qudt()["units"]


# --- allowed units: Brick -> QUDT chain -------------------------------------

@functools.lru_cache(maxsize=1)
def qudt_quantity_kinds() -> dict:
    """The committed QUDT quantity-kind extract.  Loaded once, never fetched."""
    return json.loads(QUDT_QUANTITY_KINDS.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class AllowedUnits:
    """Which units a Brick sensor class may be given in, and why.

    `units` (QUDT local names) are accepted; `aliases` map text a provider
    may write to one of them; `inferred` are one hop up a broader link —
    shown as a hint, never accepted, because a broader kind admits units the
    narrower one does not (Occupancy_Count -> Dimensionless -> HeartBeat).
    """
    brick_class: str
    quantity: str | None
    units: frozenset[str]
    source: str                  # "brick" | "qudt" | "spo-voc" | "none"
    aliases: tuple[tuple[str, str], ...] = ()     # (text, QUDT unit)
    inferred: frozenset[str] = frozenset()
    inferred_via: tuple[str, ...] = ()


def _kind_units(kind: str) -> set[str]:
    """QUDT's units for a quantity kind: those it declares itself plus those
    naming it as their kind — neither list is complete on its own
    (Illuminance has only the first, many kinds only the second)."""
    own = qudt_quantity_kinds()["quantity_kinds"].get(kind, {})
    return (set(own.get("applicable_units", []))
            | set(qudt()["by_quantity_kind"].get(kind, [])))


def _quantity_units(quantity: str) -> tuple[set[str], str]:
    """Units stated for a quantity itself, without walking any link."""
    if quantity.startswith("brick:"):
        q = brick()["quantities"].get(quantity, {})
        return set(q.get("applicable_units", [])), "brick"
    if quantity.startswith("qudtqk:"):
        return _kind_units(quantity.removeprefix("qudtqk:")), "qudt"
    return set(), "none"


def _one_hop(quantity: str) -> dict[str, set[str]]:
    """Units of the quantities one link up: exact matches, the replacement of
    a deprecated kind, and broader kinds of a QUDT kind; broader quantities
    of a Brick quantity. A replacement is a hint too: Brick 1.4.4 points at
    the deprecated qudtqk:Capacity, which QUDT replaced by DataCapacity."""
    if quantity.startswith("brick:"):
        ups = brick()["quantities"].get(quantity, {}).get("broader", [])
    else:
        k = qudt_quantity_kinds()["quantity_kinds"].get(
            quantity.removeprefix("qudtqk:"), {})
        ups = [f"qudtqk:{u}" for u in (k.get("exact_match", [])
                                       + [k["replaced_by"]] * bool(k.get("replaced_by"))
                                       + k.get("broader", [])
                                       + k.get("specialization_of", []))]
    return {up: _quantity_units(up)[0] for up in dict.fromkeys(ups)}


def allowed_units(brick_class: str) -> AllowedUnits:
    """The units a Brick sensor class may be given in.

    (a) the Brick quantity's own qudt:applicableUnit, else (b) the QUDT
    kind's units; a registered observable adds the units spo-voc states
    (exceptions with an assumption ID, e.g. S20/S21). Aliases are those whose
    unit is allowed. A class with no units gets `source="none"` and, as a
    hint only, the units one link up.
    """
    entry = brick()["classes"].get(brick_class)
    if entry is None:
        raise KeyError(f"{brick_class!r} is not a Brick sensor class "
                       f"(Brick {brick()['meta']['version']} extract)")
    quantity = entry.get("quantity")
    units, source = _quantity_units(quantity) if quantity else (set(), "none")
    if not units:
        source = "none"

    token = _BRICK_TO_TOKEN.get(brick_class)
    voc = set(OBSERVABLES[token]["voc_units"]) if token is not None else set()
    if voc - units:
        units |= voc
        source = source if source != "none" else "spo-voc"
    aliases = tuple(sorted((text, u) for text, u in _UNIT_ALIASES.items()
                           if u in units and text not in units))

    if units or not quantity or token is not None:
        return AllowedUnits(brick_class, quantity, frozenset(units), source,
                            aliases=aliases)
    hops = {up: us for up, us in _one_hop(quantity).items() if us}
    return AllowedUnits(brick_class, quantity, frozenset(), "none",
                        inferred=frozenset().union(*hops.values()),
                        inferred_via=tuple(hops))


def check_unit(brick_class: str, given: str) -> tuple[str | None, str]:
    """(QUDT unit to store, verdict) for the unit a provider gave a class.

    Verdicts: ``applicable`` (one of the allowed units) · ``alias`` (text
    standing for an allowed unit, stored as that unit) · ``unchecked`` (no
    allowed units are known; a real QUDT unit is accepted, the caller
    records a gap) · ``wrong-unit`` / ``unknown-unit`` (refused upstream).
    Nothing is rescaled: the stored unit is the one the values are in.
    """
    local = given.strip()
    # a full IRI names exactly one QUDT unit, so it is never read as an alias
    is_iri = local.startswith(QUDT_UNIT_NS)
    if is_iri:
        local = local[len(QUDT_UNIT_NS):]
    allowed = allowed_units(brick_class)
    if allowed.units:
        if local in allowed.units:
            return local, "applicable"
        if not is_iri and local in dict(allowed.aliases):
            return dict(allowed.aliases)[local], "alias"
        return None, "wrong-unit" if qudt_unit_exists(local) else "unknown-unit"
    if qudt_unit_exists(local):
        return local, "unchecked"
    return None, "unknown-unit"


def observable_table():
    """Every Brick-backed observable with what the library makes of it, as one
    DataFrame: the Brick classes it accepts and excludes, their Brick
    quantity, each allowed unit with its source (Brick, QUDT, or a spo-voc
    exception with its assumption ID), aliases, and the IFC enumeration
    values. Computed from spo-voc, Brick and QUDT each call — the same
    derivation ingest and the form use, so never out of date.
    docs/observable-units.md is this table, generated and tested."""
    import pandas as pd
    ifc_of: dict[str, list[str]] = {}
    for value, token in IFC_PREDEFINED_TYPE.items():
        ifc_of.setdefault(token, []).append(value)
    rows = []
    for token, e in OBSERVABLES.items():
        chain, chain_source = _quantity_units(e["quantity"])
        exception = ("spo-voc (" + ", ".join(e["unit_assumptions"]) + ")"
                     if e["unit_assumptions"] else "spo-voc")
        allowed = allowed_units(e["brick"])
        rows.append({
            "observable": token,
            "label": e["label"],
            "quantity": e["quantity"],
            "brick_classes": e["brick_classes"],
            "excluded_brick_classes": e["excluded_brick_classes"],
            "units": {u: ({"brick": "Brick", "qudt": "QUDT"}[chain_source]
                          if u in chain else exception)
                      for u in sorted(allowed.units)},
            "aliases": dict(allowed.aliases),
            "ifc": sorted(ifc_of.get(token, [])),
            "feature_of_interest_default": e["foi_default"],
        })
    return pd.DataFrame(rows).sort_values("observable", ignore_index=True)


# ---------------------------------------------------------------------------
# Public API — element type / sensor kind
# ---------------------------------------------------------------------------

def resolve_element_type(token: str) -> dict:
    """Registry lookup for a building-element-type token."""
    try:
        return ELEMENT_TYPES[token]
    except KeyError:
        raise UnknownElementType(
            f"unknown element type {token!r} — add it to "
            f"resources/ontology/spo-voc.ttl under BuildingElementTypeScheme "
            f"(registry rule). Known: {sorted(ELEMENT_TYPES)}") from None


def resolve_sensor_kind(value: str) -> str:
    """Sensor-kind value -> SensorKindScheme token, case-insensitively.

    `physical` / `virtual` (as the internal sensor document states them for
    record `devices`/`placed_devices` and `virtual_sensors`) map to
    `spov:Physical` / `spov:Virtual`.
    """
    for token in SENSOR_KINDS:
        if token.lower() == str(value).strip().lower():
            return token
    raise UnknownSensorKind(
        f"unknown sensor kind {value!r} — expected one of "
        f"{sorted(t.lower() for t in SENSOR_KINDS)} "
        f"(resources/ontology/spo-voc.ttl, SensorKindScheme)") from None
