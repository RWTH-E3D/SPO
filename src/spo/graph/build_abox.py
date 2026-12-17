"""Inventory (+ sensor document) -> asserted ABox, in memory. Stage L2.

Takes two dicts (architecture note §2b): the building fabric from
`parse_ifc.parse` (`build`), and the internal sensor document 3.2 that
`placements_json.to_sensor_doc` makes from a JSON record 2.0 or 2.1
(`add_sensor_facts`). Sensors are read from that document only; the
`sensor_candidates` parse_ifc recorded are deliberately ignored here, so
there is exactly one path into the graph for a sensor. `spo.load` puts the
result in the asserted named graph of its cache.

Mapping (SPO ABox naming convention):
    site/bldg/storey/room -> bot:Site/Building/Storey/Space
    wall/win/door/slab/roof -> bot:Element + beo:{Wall,Window,Door,Slab,Roof}
                    + beo:{Class}-{PredefinedType} when BEO has that
                    subclass (e.g. beo:Slab-ROOF), B11
    aggregates   -> bot:hasBuilding / hasStorey / hasSpace (by child kind)
    containedIn  -> bot:containsElement (zone -> element)
    spaceBoundary-> bot:Interface individuals (if_{elem}_{space}); elements
                    with an outdoor side additionally mint if_{elem}_ext
                    (outdoor side = interface to bot:Site, SPO v0.3 normative).
                    Outdoor side = an EXTERNAL / EXTERNAL_EARTH /
                    EXTERNAL_WATER space boundary (B8; EXTERNAL_FIRE = another
                    building on the other side, so no Site interface) OR
                    Pset_WallCommon.IsExternal = true (B7).
    wall type    -> only the INTERNAL evidence is asserted here, as
                    spo:hasElementType spov:InternalWall (B9); ExternalWall
                    is inferred from the Site interface by derive_logical L4,
                    so both evidence sources reach spov through one rule.
    fills        -> bot:hasSubElement (host wall -> window/door)
    wall fabric  -> ssn:hasProperty -> spo:ElementProperty (OPM pattern),
                    spo:hasPropertyState -> spo:PropertyState carrying
                        qudt:quantityValue -> qudt:QuantityValue with
                        numericValue + hasUnit, plus prov:wasDerivedFrom
                        naming the IFC source pset/qto (SHACL rules 8-9).
                    Currently emitted (wall ElementProperty):
                    ThermalTransmittance (W/(m²·K), Pset_WallCommon),
                    Thickness (m, sum of IfcMaterialLayer.LayerThickness),
                    NetArea (m², NetSideArea from Qto_WallBaseQuantities or
                    the generic BaseQuantities — the set that answered is
                    the inventory's *_source and becomes prov:wasDerivedFrom),
                    ConstructionType (string label, Pset_WallCommon.Reference),
                    ThermalConductivity + SpecificHeatCapacity per material
                    layer (Pset_MaterialThermal).
                    Room SpaceProperty: Volume (m³), Height (m),
                    NetFloorArea / GrossFloorArea (m², v0.11) from
                    Qto_SpaceBaseQuantities or BaseQuantities. Inventories
                    older than 1.8 carry no *_source; the standard set name
                    is then assumed, as before.

Sensor mapping (from the placement file):
    sensor_id    -> ssn:System (the DEVICE) + one sosa:Sensor per channel,
                    linked by ssn:hasSubSystem; each channel sensor carries
                    sosa:observes, its Brick class as a second rdf:type and
                    qudt:hasUnit. ssn:deployedSystem targets the DEVICE, not
                    the channels — SPO SHACL rule 1 allows exactly one, and
                    the 10 Jul decision settled that it is the mounted
                    composite (the DHT22 pattern). Consumers reach a channel
                    with ssn:deployedSystem/ssn:hasSubSystem?, the `?` covering
                    a single-channel device that is its own sensor.
    placement    -> spo:SensorPlacement, ssn:deployedSystem, sosa:startTime
    position     -> every group asserted, not just the most precise one:
                    geo:hasGeometry [sf:Point …] and/or spo:inZone. They are
                    not alternatives; enrich cross-checks the coarser against
                    what it derives from the finer (spo:inZone here is always
                    the USER's assertion — the derived one lives in the derived
                    graph). Placement distances (spo:hasPlacementDistance)
                    are computed in the enrich stage from IFC geometry, not
                    asserted here.
    host_element -> spo:onElement (only when asserted, never inferred here)
    collection   -> one sosa:ObservationCollection per (deployment, channel)
                    (contract 3.3), spo:madeInDeployment its deployment, so
                    its time is the deployment's. dcterms:identifier is the
                    store key {dataset}/{sensor_id}/{observable}, shared by
                    every deployment of the sensor: COMPUTED from identity,
                    never transcribed, and NOT unique per collection. The
                    export column rides along as prov:wasDerivedFrom. A stated
                    feature of interest becomes sosa:hasFeatureOfInterest on
                    it; an unstated one for a room quantity is derived from
                    the collection's placement (rule L6).
    sensor_kind  -> spo:hasSensorKind spov:Physical | spov:Virtual on the
                    device. A virtual sensor has no placement; each of its
                    periods is a plain sosa:Deployment (validity only).

Asserted layer ONLY — no M-rule materialisation here (that is spo.enrich).
Deterministic output: same inputs -> same TTL (idempotence test).
"""

from __future__ import annotations

from decimal import Decimal

from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, PROV, RDF, RDFS, XSD

from spo import vocabulary
from spo.graph import naming_convention as nc
from spo.graph.namespaces import (BEO, BOT, GEO, QUDT, QUDT_UNIT, SF, SOSA, SPO,
                                  SPOV, SSN, SSNS, bind_all)
from spo.paths import BEO_ONTOLOGY
from spo.provenance.run_logger import RunLogger

BUILDER_VERSION = "0.16.0"  # self-reporting occupant as both sensor and feature
                           # v0.15: observable -> spo:hasPropertyKind spov:<token>
                           #        (decision note §16.7)
                           # v0.14: one collection per (deployment, channel),
                           #        spo:madeInDeployment; virtual periods as
                           #        sosa:Deployment (contract 3.3)
                           # v0.13: channel accuracy -> ssn-system:Accuracy (M3.3)
                           # v0.5: sensor-placement-2.0 — devices with
                           #       channel sub-sensors, identity series keys
                           # v0.6: sensor-placement-3.0 — frames carry
                           #       spo:trueNorthRotation, not spo:axisConvention
                           # v0.7: fix room-register wall classification —
                           #       shared walls no longer get ext interface
                           # v0.8: wall fabric properties — thermal
                           #       transmittance + material layers
                           # v0.9: area, construction_type, material thermal
                           #       props on walls; volume, height on rooms
                           #       (ontology v0.6.0 sync)
                           # v0.10: external/internal wall evidence (#20) —
                           #       Pset IsExternal mints if_{wall}_ext on the
                           #       IFC path too; EXTERNAL_* boundaries count;
                           #       InternalWall asserted from positive
                           #       evidence only; BEO predefined-type
                           #       subclass from inventory-1.9
                           # v0.11: NetFloorArea / GrossFloorArea on rooms
                           #       (inventory-1.10)
                           # v0.12: spo:hasSensorKind on devices; virtual
                           #       sensors (no placement); asserted
                           #       sosa:hasFeatureOfInterest on collections
                           #       (sensor-placement-3.1)
# v0.2 (16 Jul 2026, consolidation of build_abox v0.1 + build_ttl designs): interface scope = ALL boundary elements (an interface is any
# face of a room: walls, slabs, windows, doors — faithful to
# IfcRelSpaceBoundary); space boundaries additionally lift to
# bot:adjacentElement (asserted-layer BOT idiom); NO M-rule materialisation
# here (spo:mountedOn etc. stay in stage 3 — asserted/derived discipline).


KIND_TO_CLASSES = {
    "site": [BOT.Site],
    "bldg": [BOT.Building],
    "storey": [BOT.Storey],
    "room": [BOT.Space],
    "wall": [BOT.Element, BEO.Wall],
    "win": [BOT.Element, BEO.Window],
    "door": [BOT.Element, BEO.Door],
    "slab": [BOT.Element, BEO.Slab],
    "roof": [BOT.Element, BEO.Roof],
}

_BEO_CLASSES: set[URIRef] | None = None


def _beo_subclass(beo_cls: URIRef, predefined_type: str | None) -> URIRef | None:
    """beo:{Class}-{PredefinedType}, if BEO declares it (B11).

    BEO names its predefined-type subclasses after the IFC enum
    (beo:Slab-FLOOR, beo:Roof-FLAT_ROOF, beo:Door-DOOR), so the IRI is built
    by that rule and then looked up in the vendored BEO file rather than
    listed here. USERDEFINED has no subclass and simply finds nothing.
    """
    global _BEO_CLASSES
    if not predefined_type:
        return None
    if _BEO_CLASSES is None:
        _BEO_CLASSES = set(Graph().parse(BEO_ONTOLOGY)
                           .subjects(RDF.type, OWL.Class))
    candidate = URIRef(f"{beo_cls}-{predefined_type}")
    return candidate if candidate in _BEO_CLASSES else None


AGG_BY_CHILD_KIND = {
    "bldg": BOT.hasBuilding,
    "storey": BOT.hasStorey,
    "room": BOT.hasSpace,
}


# IfcInternalOrExternalEnum values whose "other side" is outside this
# building on its own site: an external space, earth/terrain, or water (B8).
# EXTERNAL_FIRE is deliberately absent — its other side is ANOTHER BUILDING
# (party/fire wall), which is neither outdoors nor an internal space.
OUTDOOR_BOUNDARY_FLAGS = frozenset({"EXTERNAL", "EXTERNAL_EARTH",
                                    "EXTERNAL_WATER"})
ADJACENT_BUILDING_FLAG = "EXTERNAL_FIRE"


def _is_external_flag(flag: str | None) -> bool:
    """True when the boundary's other side is outdoors on the site (B8)."""
    return flag in OUTDOOR_BOUNDARY_FLAGS


def _internal_wall_evidence(entities: list[dict],
                            boundary_flags: dict[str, set[str]]) -> set[str]:
    """Walls the IFC itself says are internal (B9) — positive evidence only.

    Pset_WallCommon.IsExternal = false decides. Where the Pset is absent, the
    wall's space boundaries decide, and only when there is at least one and
    every one of them is INTERNAL. A wall with neither stays unclassified:
    having no Site interface is not evidence of being internal.
    """
    internal: set[str] = set()
    for e in entities:
        if e["kind"] != "wall":
            continue
        if e.get("is_external") is False:
            internal.add(e["guid"])
        elif e.get("is_external") is None:
            flags = boundary_flags.get(e["guid"])
            if flags and flags == {"INTERNAL"}:
                internal.add(e["guid"])
    return internal


def build(inv: dict, log: RunLogger | None = None) -> Graph:
    """Inventory (from parse_ifc) -> asserted ABox: site, building, storeys,
    spaces, elements and their bot:Interfaces, with IRIs from the naming
    convention. Sensor facts are added separately by `add_sensor_facts`.
    """
    log = log or RunLogger("build_abox", BUILDER_VERSION)
    ds = inv["meta"]["dataset"]
    label = inv["meta"].get("label", ds)
    log.info("input", dataset=ds, label=label,
             source_sha256=inv["meta"]["sha256"],
             parser_run_id=inv["meta"].get("run_id"))
    base = Namespace(nc.dataset_base(ds))
    g = Graph()
    bind_all(g, base)
    g.bind("dcterms", DCTERMS)
    g.bind("prov", PROV)

    by_guid = {e["guid"]: e for e in inv["entities"]}

    def iri(guid: str) -> URIRef:
        return URIRef(by_guid[guid]["iri"])

    def local_id(guid: str) -> str:
        return nc.guid_to_iri_form(guid)

    # --- dataset provenance node -------------------------------------------
    dsnode = base["dataset"]
    g.add((dsnode, RDF.type, PROV.Entity))
    # The label, not the identity: an IfcProject GlobalId tells a human
    # nothing, and the graph should still say which building this is.
    g.add((dsnode, RDFS.label, Literal(f"{label} asserted ABox")))
    g.add((dsnode, DCTERMS.source, Literal(inv["meta"]["source_file"])))
    g.add((dsnode, DCTERMS.identifier, Literal(inv["meta"]["sha256"])))
    # Where the identity came from, so it can be audited rather than trusted.
    if inv["meta"].get("identity_source"):
        g.add((dsnode, RDFS.comment, Literal(
            f"dataset identity {ds} taken from "
            f"{inv['meta']['identity_source']} of "
            f"{inv['meta']['source_file']} (sha256 "
            f"{inv['meta']['sha256'][:12]}…)")))
    g.add((dsnode, PROV.wasDerivedFrom,
           Literal(f"parse_ifc {inv['meta']['parser_version']} / "
                   f"build_abox {BUILDER_VERSION} / "
                   f"{inv['meta']['ifc_schema']}")))
    g.add((dsnode, PROV.generatedAtTime,
           Literal(inv["meta"]["parsed_at"], datatype=XSD.dateTime)))

    # --- entities ------------------------------------------------------------
    for e in inv["entities"]:
        s = URIRef(e["iri"])
        for cls in KIND_TO_CLASSES[e["kind"]]:
            g.add((s, RDF.type, cls))
            if cls.startswith(str(BEO)):
                sub = _beo_subclass(cls, e.get("predefined_type"))
                if sub is not None:
                    g.add((s, RDF.type, sub))
        g.add((s, DCTERMS.identifier, Literal(e["guid"])))
        if e["label"]:
            g.add((s, RDFS.label, Literal(e["label"])))

        # v0.8: building fabric properties on walls -------------------------
        # Thermal transmittance and wall thickness are native IFC properties
        # (Pset_WallCommon / IfcMaterialLayerSet) extracted by parse_ifc
        # v0.8. Each becomes a reified spo:ElementProperty linked via
        # ssn:hasProperty; the value itself lives one level further down, on
        # a spo:PropertyState reached via spo:hasPropertyState (OPM pattern,
        # SHACL rules 8-9) — the QUDT two-tier pattern (qudt:quantityValue ->
        # qudt:QuantityValue) and prov:wasDerivedFrom both attach to the
        # PropertyState, not to the ElementProperty itself.
        # Material layers are parsed but not yet emitted — the structural
        # representation awaits TBox stabilisation.
        if e["kind"] == "wall":
            if e.get("thermal_transmittance") is not None:
                prop = BNode()
                g.add((s, SSN.hasProperty, prop))
                g.add((prop, RDF.type, SPO.ElementProperty))
                g.add((prop, SPO.hasPropertyKind,
                       SPOV.ThermalTransmittance))
                g.add((prop, RDFS.label,
                       Literal("ThermalTransmittance")))
                state = BNode()
                g.add((prop, SPO.hasPropertyState, state))
                g.add((state, RDF.type, SPO.PropertyState))
                g.add((state, PROV.wasDerivedFrom,
                       Literal("Pset_WallCommon.ThermalTransmittance")))
                g.add((state, PROV.generatedAtTime,
                       Literal(inv["meta"]["parsed_at"], datatype=XSD.dateTime)))
                qv = BNode()
                g.add((state, QUDT.quantityValue, qv))
                g.add((qv, RDF.type, QUDT.QuantityValue))
                g.add((qv, QUDT.numericValue,
                       Literal(Decimal(str(e["thermal_transmittance"])))))
                g.add((qv, QUDT.hasUnit, QUDT_UNIT["W-PER-M2-K"]))
            if e.get("material_layers"):
                total = sum(l["thickness_m"] for l in e["material_layers"])
                prop = BNode()
                g.add((s, SSN.hasProperty, prop))
                g.add((prop, RDF.type, SPO.ElementProperty))
                g.add((prop, SPO.hasPropertyKind, SPOV.Thickness))
                g.add((prop, RDFS.label, Literal("Thickness")))
                state = BNode()
                g.add((prop, SPO.hasPropertyState, state))
                g.add((state, RDF.type, SPO.PropertyState))
                g.add((state, PROV.wasDerivedFrom,
                       Literal("IfcMaterialLayerSet (sum of "
                               "IfcMaterialLayer.LayerThickness)")))
                g.add((state, PROV.generatedAtTime,
                       Literal(inv["meta"]["parsed_at"], datatype=XSD.dateTime)))
                qv = BNode()
                g.add((state, QUDT.quantityValue, qv))
                g.add((qv, RDF.type, QUDT.QuantityValue))
                g.add((qv, QUDT.numericValue,
                       Literal(Decimal(str(round(total, 6))))))
                g.add((qv, QUDT.hasUnit, QUDT_UNIT["M"]))

            # v0.9: NetArea (m², from NetSideArea; spov:NetArea since voc 0.9)
            if e.get("area") is not None:
                prop = BNode()
                g.add((s, SSN.hasProperty, prop))
                g.add((prop, RDF.type, SPO.ElementProperty))
                g.add((prop, SPO.hasPropertyKind, SPOV.NetArea))
                g.add((prop, RDFS.label, Literal("NetArea")))
                state = BNode()
                g.add((prop, SPO.hasPropertyState, state))
                g.add((state, RDF.type, SPO.PropertyState))
                g.add((state, PROV.wasDerivedFrom,
                       Literal(e.get("area_source")
                               or "Qto_WallBaseQuantities.NetSideArea")))
                g.add((state, PROV.generatedAtTime,
                       Literal(inv["meta"]["parsed_at"], datatype=XSD.dateTime)))
                qv = BNode()
                g.add((state, QUDT.quantityValue, qv))
                g.add((qv, RDF.type, QUDT.QuantityValue))
                g.add((qv, QUDT.numericValue,
                       Literal(Decimal(str(e["area"])))))
                g.add((qv, QUDT.hasUnit, QUDT_UNIT["M2"]))

            # v0.9: ConstructionType (string label, no QUDT — rdfs:label
            # on the PropertyState carries the value, per ontology design:
            # classification properties are terminal labels, not quantities)
            if e.get("construction_type"):
                prop = BNode()
                g.add((s, SSN.hasProperty, prop))
                g.add((prop, RDF.type, SPO.ElementProperty))
                g.add((prop, SPO.hasPropertyKind, SPOV.ConstructionType))
                g.add((prop, RDFS.label, Literal("ConstructionType")))
                state = BNode()
                g.add((prop, SPO.hasPropertyState, state))
                g.add((state, RDF.type, SPO.PropertyState))
                g.add((state, RDFS.label,
                       Literal(e["construction_type"])))
                g.add((state, PROV.wasDerivedFrom,
                       Literal("Pset_WallCommon.Reference")))
                g.add((state, PROV.generatedAtTime,
                       Literal(inv["meta"]["parsed_at"], datatype=XSD.dateTime)))

            # v0.9: per-layer material thermal properties. Each layer with
            # a ThermalConductivity or SpecificHeatCapacity becomes its own
            # ElementProperty. The property label carries the layer name so
            # downstream can distinguish layers.
            if e.get("material_layers"):
                for li, lyr in enumerate(e["material_layers"]):
                    lyr_label = lyr.get("name") or lyr.get("material") or f"layer-{li}"
                    if lyr.get("thermal_conductivity") is not None:
                        prop = BNode()
                        g.add((s, SSN.hasProperty, prop))
                        g.add((prop, RDF.type, SPO.ElementProperty))
                        g.add((prop, SPO.hasPropertyKind,
                               SPOV.ThermalConductivity))
                        g.add((prop, RDFS.label,
                               Literal(f"ThermalConductivity ({lyr_label})")))
                        state = BNode()
                        g.add((prop, SPO.hasPropertyState, state))
                        g.add((state, RDF.type, SPO.PropertyState))
                        g.add((state, PROV.wasDerivedFrom,
                               Literal(f"Pset_MaterialThermal.ThermalConductivity"
                                       f" [{lyr_label}]")))
                        g.add((state, PROV.generatedAtTime,
                               Literal(inv["meta"]["parsed_at"],
                                       datatype=XSD.dateTime)))
                        qv = BNode()
                        g.add((state, QUDT.quantityValue, qv))
                        g.add((qv, RDF.type, QUDT.QuantityValue))
                        g.add((qv, QUDT.numericValue,
                               Literal(Decimal(str(lyr["thermal_conductivity"])))))
                        g.add((qv, QUDT.hasUnit, QUDT_UNIT["W-PER-M-K"]))

                    if lyr.get("specific_heat_capacity") is not None:
                        prop = BNode()
                        g.add((s, SSN.hasProperty, prop))
                        g.add((prop, RDF.type, SPO.ElementProperty))
                        g.add((prop, SPO.hasPropertyKind,
                               SPOV.SpecificHeatCapacity))
                        g.add((prop, RDFS.label,
                               Literal(f"SpecificHeatCapacity ({lyr_label})")))
                        state = BNode()
                        g.add((prop, SPO.hasPropertyState, state))
                        g.add((state, RDF.type, SPO.PropertyState))
                        g.add((state, PROV.wasDerivedFrom,
                               Literal(f"Pset_MaterialThermal.SpecificHeatCapacity"
                                       f" [{lyr_label}]")))
                        g.add((state, PROV.generatedAtTime,
                               Literal(inv["meta"]["parsed_at"],
                                       datatype=XSD.dateTime)))
                        qv = BNode()
                        g.add((state, QUDT.quantityValue, qv))
                        g.add((qv, RDF.type, QUDT.QuantityValue))
                        g.add((qv, QUDT.numericValue,
                               Literal(Decimal(str(
                                   lyr["specific_heat_capacity"])))))
                        g.add((qv, QUDT.hasUnit, QUDT_UNIT["J-PER-KG-K"]))

        # v0.9: SpaceProperty on rooms (spo:SpaceProperty, parallel to
        # spo:ElementProperty; both rdfs:subClassOf ssn:Property).
        # hasPropertyKind and hasPropertyState domains were generalised to
        # ssn:Property in ontology v0.6.0, so SpaceProperty uses the same
        # predicates.
        if e["kind"] == "room":
            if e.get("volume") is not None:
                prop = BNode()
                g.add((s, SSN.hasProperty, prop))
                g.add((prop, RDF.type, SPO.SpaceProperty))
                g.add((prop, SPO.hasPropertyKind, SPOV.Volume))
                g.add((prop, RDFS.label, Literal("Volume")))
                state = BNode()
                g.add((prop, SPO.hasPropertyState, state))
                g.add((state, RDF.type, SPO.PropertyState))
                g.add((state, PROV.wasDerivedFrom,
                       Literal(e.get("volume_source")
                               or "Qto_SpaceBaseQuantities.NetVolume")))
                g.add((state, PROV.generatedAtTime,
                       Literal(inv["meta"]["parsed_at"], datatype=XSD.dateTime)))
                qv = BNode()
                g.add((state, QUDT.quantityValue, qv))
                g.add((qv, RDF.type, QUDT.QuantityValue))
                g.add((qv, QUDT.numericValue,
                       Literal(Decimal(str(e["volume"])))))
                g.add((qv, QUDT.hasUnit, QUDT_UNIT["M3"]))

            if e.get("height") is not None:
                prop = BNode()
                g.add((s, SSN.hasProperty, prop))
                g.add((prop, RDF.type, SPO.SpaceProperty))
                g.add((prop, SPO.hasPropertyKind, SPOV.Height))
                g.add((prop, RDFS.label, Literal("Height")))
                state = BNode()
                g.add((prop, SPO.hasPropertyState, state))
                g.add((state, RDF.type, SPO.PropertyState))
                g.add((state, PROV.wasDerivedFrom,
                       Literal(e.get("height_source")
                               or "Qto_SpaceBaseQuantities.Height")))
                g.add((state, PROV.generatedAtTime,
                       Literal(inv["meta"]["parsed_at"], datatype=XSD.dateTime)))
                qv = BNode()
                g.add((state, QUDT.quantityValue, qv))
                g.add((qv, RDF.type, QUDT.QuantityValue))
                g.add((qv, QUDT.numericValue,
                       Literal(Decimal(str(e["height"])))))
                g.add((qv, QUDT.hasUnit, QUDT_UNIT["M"]))

            # v0.11: floor areas (m²), exactly as the file states them (P11)
            for field, kind, default_src in (
                    ("net_floor_area", SPOV.NetFloorArea,
                     "Qto_SpaceBaseQuantities.NetFloorArea"),
                    ("gross_floor_area", SPOV.GrossFloorArea,
                     "Qto_SpaceBaseQuantities.GrossFloorArea")):
                if e.get(field) is None:
                    continue
                prop = BNode()
                g.add((s, SSN.hasProperty, prop))
                g.add((prop, RDF.type, SPO.SpaceProperty))
                g.add((prop, SPO.hasPropertyKind, kind))
                g.add((prop, RDFS.label, Literal(kind.split("#")[-1])))
                state = BNode()
                g.add((prop, SPO.hasPropertyState, state))
                g.add((state, RDF.type, SPO.PropertyState))
                g.add((state, PROV.wasDerivedFrom,
                       Literal(e.get(f"{field}_source") or default_src)))
                g.add((state, PROV.generatedAtTime,
                       Literal(inv["meta"]["parsed_at"], datatype=XSD.dateTime)))
                qv = BNode()
                g.add((state, QUDT.quantityValue, qv))
                g.add((qv, RDF.type, QUDT.QuantityValue))
                g.add((qv, QUDT.numericValue,
                       Literal(Decimal(str(e[field])))))
                g.add((qv, QUDT.hasUnit, QUDT_UNIT["M2"]))

    # --- relations -------------------------------------------------------------
    sites = [e["guid"] for e in inv["entities"] if e["kind"] == "site"]
    site_guid = sites[0] if sites else None
    if len(sites) > 1:
        log.warning("multiple-sites", assumption="B3", count=len(sites),
                    anchored_to=site_guid)
    stats = {"aggregates": 0, "containedIn": 0, "interface": 0,
             "interface_ext": 0, "fills": 0,
             "skipped_virtual_boundary": 0,      # element is None (virtual)
             "skipped_unresolved_boundary": 0,   # space/element not captured
             "skipped_unknown_guid": 0}

    interfaces: dict[str, tuple] = {}   # local name -> (elem_guid, zone_guid|None)
    ext_elements: set[str] = set()      # elements with an outdoor side
    boundary_flags: dict[str, set[str]] = {}   # elem guid -> its boundary flags

    for r in inv["relations"]:
        t = r["type"]
        if t == "aggregates":
            child = by_guid.get(r["to_guid"])
            parent = by_guid.get(r["from_guid"])
            if not child or not parent:
                stats["skipped_unknown_guid"] += 1
                continue
            pred = AGG_BY_CHILD_KIND.get(child["kind"])
            if pred is not None:
                g.add((iri(r["from_guid"]), pred, iri(r["to_guid"])))
                stats["aggregates"] += 1
        elif t == "containedIn":
            if r["from_guid"] in by_guid and r["to_guid"] in by_guid:
                g.add((iri(r["to_guid"]), BOT.containsElement,
                       iri(r["from_guid"])))
                stats["containedIn"] += 1
            else:
                stats["skipped_unknown_guid"] += 1
        elif t == "spaceBoundary":
            space, elem = r["from_guid"], r["to_guid"]
            if elem is None:                       # virtual boundary
                stats["skipped_virtual_boundary"] += 1
                continue
            if elem not in by_guid or space not in by_guid:
                # uncaptured participant (e.g. IfcExternalSpatialElement,
                # uncovered element class) — P6 counter split
                stats["skipped_unresolved_boundary"] += 1
                continue
            name = f"if_{local_id(elem)}_{local_id(space)}"
            interfaces[name] = (elem, space)          # dedupe multi-polygons
            g.add((iri(space), BOT.adjacentElement, iri(elem)))
            flag = r.get("internal_or_external")
            if flag:
                boundary_flags.setdefault(elem, set()).add(flag)
            if _is_external_flag(flag):
                ext_elements.add(elem)
        elif t == "fills":
            if r["from_guid"] in by_guid and r["to_guid"] in by_guid:
                g.add((iri(r["to_guid"]), BOT.hasSubElement,
                       iri(r["from_guid"])))
                stats["fills"] += 1

    # --- wall evidence from Pset_WallCommon.IsExternal (B7, B9) ---------------
    # The Pset is read whether or not the file has space boundaries or an
    # IfcSite: Ifc4_SampleHouse has neither boundaries nor any other signal,
    # and its three IsExternal=true walls used to end up as InternalWall.
    for e in inv["entities"]:
        if e["kind"] == "wall" and e.get("is_external") is True:
            ext_elements.add(e["guid"])
    adjacent_building = sorted(elem for elem, fl in boundary_flags.items()
                               if ADJACENT_BUILDING_FLAG in fl
                               and elem not in ext_elements)
    if adjacent_building:
        # No Site interface, no type: the other side is another building (B8)
        log.info("adjacent-building-boundary", assumption="B8",
                 count=len(adjacent_building), guids=adjacent_building)
    internal_walls = _internal_wall_evidence(inv["entities"], boundary_flags)
    for wg in sorted(internal_walls):
        g.add((iri(wg), SPO.hasElementType, SPOV.InternalWall))
    conflicts = sorted(internal_walls & ext_elements)
    if conflicts:
        # Left in the graph on purpose: SHACL rule 10 rejects it (B10).
        log.warning("wall-evidence-conflict", assumption="B10",
                    count=len(conflicts), guids=conflicts)

    # --- synthetic site fallback (BOT completeness) --------------------------
    # When the IFC has no IfcSite but some element has an outdoor side
    # (outdoor boundary flag or IsExternal=true), synthesise a bot:Site so the
    # Interface->Site pattern for external elements is intact.
    if not site_guid and ext_elements:
        synth_guid = '__synthetic_site__'
        synth_iri = str(base['site_synthetic'])
        by_guid[synth_guid] = {'guid': synth_guid, 'iri': synth_iri,
                               'kind': 'site', 'label': None}
        site_guid = synth_guid
        s = URIRef(synth_iri)
        g.add((s, RDF.type, BOT.Site))
        g.add((s, RDFS.label,
               Literal('Synthetic site (no IfcSite in source)')))
        g.add((s, RDFS.comment, Literal(
            'Auto-generated: source IFC has no IfcSite but some element has '
            'an outdoor side (EXTERNAL / EXTERNAL_EARTH / EXTERNAL_WATER '
            'space boundary or '
            'Pset_WallCommon.IsExternal = true) — this node completes the '
            'BOT Interface→Site pattern that rule L4 classifies external '
            'walls from.')))
        log.info('synthetic-site',
                 reason='no IfcSite, has elements with an outdoor side',
                 ext_element_count=len(ext_elements))

    # element x space interfaces
    for name, (elem, space) in sorted(interfaces.items()):
        n = base[name]
        g.add((n, RDF.type, BOT.Interface))
        g.add((n, BOT.interfaceOf, iri(elem)))
        g.add((n, BOT.interfaceOf, iri(space)))
        lbl_e = by_guid[elem].get("label") or elem
        lbl_s = by_guid[space].get("label") or space
        g.add((n, RDFS.label, Literal(f"Interface: {lbl_e} × {lbl_s}")))
        stats["interface"] += 1

    # outdoor side: one if_{elem}_ext per EXTERNAL element (v0.3 normative)
    if site_guid:
        for elem in sorted(ext_elements):
            n = base[f"if_{local_id(elem)}_ext"]
            g.add((n, RDF.type, BOT.Interface))
            g.add((n, BOT.interfaceOf, iri(elem)))
            g.add((n, BOT.interfaceOf, iri(site_guid)))
            lbl_e = by_guid[elem].get("label") or elem
            g.add((n, RDFS.label,
                   Literal(f"Interface: {lbl_e} × exterior (site)")))
            stats["interface_ext"] += 1

    if stats["skipped_unresolved_boundary"]:
        log.warning("boundary-participants-uncaptured", assumption="P6",
                    count=stats["skipped_unresolved_boundary"])
    log.info("built", triples=len(g), **stats)
    g.stats = stats  # type: ignore[attr-defined]
    return g


def add_sensor_facts(g: Graph, doc: dict, inv: dict,
                     log: RunLogger | None = None) -> dict:
    """Sensor placement facts -> asserted graph (architecture note §2b).

    Only what the sensor document asserts lands here. spo:inZone appears
    when a placement has `position.zone`: the IFC's direct spatial container
    of the sensor when that is an IfcSpace or the IfcSite (placements_json).
    The geometrically derived form of the same predicate (C1) is produced
    by spo.enrich into the derived graph, which is how the two stay
    distinguishable.
    """
    ds = inv["meta"]["dataset"]
    if doc["meta"]["dataset"] != ds:
        raise ValueError(f"sensor placements are for dataset "
                         f"{doc['meta']['dataset']!r}, inventory is {ds!r}")
    by_guid = {e["guid"]: e for e in inv["entities"]}
    stats = {"frames": 0, "devices": 0, "sensors": 0, "properties": 0,
             "accuracies": 0,
             "placements": 0, "geometry": 0,
             "zone_asserted": 0, "on_element": 0, "obs_collections": 0,
             "unresolved_guid": 0, "devices_without_channels": 0,
             "virtual_channels": 0, "virtual_deployments": 0,
             "feature_of_interest_asserted": 0,
             "multi_group_positions": 0}

    def entity_iri(guid: str, placement_id: str, field: str):
        e = by_guid.get(guid)
        if e is None or not e.get("iri"):
            stats["unresolved_guid"] += 1
            if log:
                log.error("placement-reference-unresolved",
                          placement=placement_id, field=field, guid=guid,
                          hint="GUID is not an entity captured by parse_ifc")
            return None
        return URIRef(e["iri"])

    # --- reference frames (one node per declared frame) ---
    for fid, fr in sorted(doc["meta"]["frames"].items()):
        n = URIRef(nc.mint_local_iri(ds, "LocalReferenceFrame", fid))
        g.add((n, RDF.type, SPO.LocalReferenceFrame))
        g.add((n, RDFS.label, Literal(f"reference frame {fid}")))
        # Orientation as a number, not as prose (schema 3.0 / SPO 0.3.4).
        # Emitted only when the run knew it: a frame with no IFC behind it
        # cannot state which way it faces, and 0.0 would be a claim, not a
        # default — SHACL rule 3b is what says so out loud.
        if fr.get("true_north_rotation_deg") is not None:
            # Decimal, not float: `Literal(50.0, datatype=XSD.decimal)`
            # serialises identically but keeps a float inside, and SHACL's
            # sh:datatype rejects it. The two literals are indistinguishable
            # in the TTL — the difference only shows up when something
            # finally checks the type, which rule 3b now does.
            g.add((n, SPO.trueNorthRotation,
                   Literal(Decimal(str(fr["true_north_rotation_deg"])))))
        g.add((n, SPO.frameLengthUnit, Literal(fr["length_unit"])))
        if fr.get("anchor_wkt"):
            a = URIRef(nc.mint_local_iri(ds, "FrameAnchor", fid))
            g.add((n, SPO.frameAnchor, a))
            g.add((a, RDF.type, GEO.Geometry))
            g.add((a, GEO.asWKT,
                   Literal(fr["anchor_wkt"], datatype=GEO.wktLiteral)))
            g.add((a, RDFS.comment,
                   Literal(f"anchor status: {fr['anchor_status']}"
                           f" (source: {fr.get('anchor_source') or 'unknown'})")))
        stats["frames"] += 1

    # --- devices, their channels, and the series anchors -------------------
    #
    # The 2.0 contract splits what 1.0 conflated: a placement now installs a
    # DEVICE, and what that device measures lives in `channels`. The graph does
    # NOT split the same way, deliberately. `ssn:deployedSystem` keeps pointing
    # at channel-level sosa:Sensors, because that is what sufficiency queries
    # and because SOSA's own DHT22 example models a
    # multi-quantity device exactly so: one ssn:System with sub-systems, each
    # observing one property. The device is added on top via
    # ssn:hasSubSystem — additive, so no downstream query changes.
    channels_by_device: dict[str, list[dict]] = {}
    for c in doc.get("channels", []):
        channels_by_device.setdefault(c["sensor_id"], []).append(c)
    # contract 3.3: one collection per (deployment, channel); it carries the
    # feature of interest and points at its deployment (spo:madeInDeployment)
    collections_of: dict[str, list[dict]] = {}
    for c in doc.get("collections", []):
        collections_of.setdefault(c["deployment_id"], []).append(c)

    seen_devices: set[str] = set()
    seen_sensors: set[str] = set()
    seen_props: set[str] = set()

    def channel_sensor(sid: str, ch: dict, label: str | None) -> URIRef:
        """One sosa:Sensor per (device, quantity), sub-system of the device."""
        token = ch["observes"]
        sensor = URIRef(nc.mint_local_iri(ds, "Sensor", f"{sid}-{token}"))
        prop = URIRef(nc.mint_local_iri(ds, "ObservableProperty", token))
        device = URIRef(nc.mint_local_iri(ds, "Sensor", sid))

        person = ch["sensor_type"] == "Occupant"
        if person:
            sensor = device
            g.add((sensor, RDF.type, URIRef(vocabulary.OCCUPANT_IRI)))
            g.add((sensor, RDF.type, SOSA.FeatureOfInterest))

        if token not in seen_props:
            meta = vocabulary.resolve(token)
            g.add((prop, RDF.type, SOSA.ObservableProperty))
            g.add((prop, RDFS.label, Literal(meta["label"])))
            # the observable's spov concept (ObservableScheme), so a filter
            # or a property read can name the quantity, not a token string
            g.add((prop, SPO.hasPropertyKind, SPOV[token]))
            seen_props.add(token)
            stats["properties"] += 1

        if sid not in seen_devices:
            g.add((device, RDF.type, SSN.System))
            g.add((device, DCTERMS.identifier, Literal(sid)))
            g.add((device, SPO.hasSensorKind,
                   SPOV[ch.get("sensor_kind") or "Physical"]))
            if label:
                g.add((device, RDFS.label, Literal(label)))
            seen_devices.add(sid)
            stats["devices"] += 1

        key = f"{sid}-{token}"
        if key not in seen_sensors:
            g.add((sensor, RDF.type, SOSA.Sensor))
            if not person:
                g.add((sensor, DCTERMS.identifier, Literal(key)))
                g.add((device, SSN.hasSubSystem, sensor))
            g.add((sensor, SOSA.observes, prop))
            # the Brick class the provider chose, kept as a type so the rest
            # of Brick's metadata stays reachable from the graph
            if ch.get("brick_iri"):
                g.add((sensor, RDF.type, URIRef(ch["brick_iri"])))
            if ch.get("unit_iri"):
                g.add((sensor, QUDT.hasUnit, URIRef(ch["unit_iri"])))
            if label:
                g.add((sensor, RDFS.label,
                       Literal(f"{label} — {ch['sensor_type']}")))
            acc = ch.get("accuracy")
            if acc:
                # SSN System Capabilities pattern (plan M3.3): the channel
                # sensor has a capability whose system property is its
                # stated Accuracy. No operating Condition is modelled
                # (assumption L-A5). The value is a QUDT QuantityValue, the
                # same shape the framework uses for every stated number.
                cap = URIRef(nc.mint_local_iri(ds, "SystemCapability", key))
                accn = URIRef(nc.mint_local_iri(ds, "Accuracy", key))
                qv = URIRef(nc.mint_local_iri(ds, "QuantityValue",
                                              f"{key}-accuracy"))
                g.add((sensor, SSNS.hasSystemCapability, cap))
                g.add((cap, RDF.type, SSNS.SystemCapability))
                g.add((cap, SSNS.hasSystemProperty, accn))
                g.add((accn, RDF.type, SSNS.Accuracy))
                g.add((accn, QUDT.quantityValue, qv))
                g.add((qv, RDF.type, QUDT.QuantityValue))
                g.add((qv, QUDT.numericValue,
                       Literal(str(acc["value"]), datatype=XSD.decimal)))
                g.add((qv, QUDT.hasUnit, URIRef(acc["unit_iri"])))
                stats["accuracies"] += 1
            seen_sensors.add(key)
            stats["sensors"] += 1

        return sensor

    def collections(dep: URIRef, dep_id: str, sid: str) -> None:
        """The series anchors of one deployment: one sosa:ObservationCollection
        per channel, minted from the deployment so that its time is the
        deployment's (ontology 0.8.0, spo:madeInDeployment). The store key is
        the channel's, shared by every deployment of the sensor."""
        chans = {vocabulary.channel_key(c): c for c in channels_by_device.get(sid, [])}
        for col in collections_of.get(dep_id, []):
            ch = chans.get(vocabulary.channel_key(col))
            if not ch or not ch.get("observes") or not ch.get("series_key"):
                continue
            token = ch["observes"]
            key = sid if ch["sensor_type"] == "Occupant" else f"{sid}-{token}"
            sensor = URIRef(nc.mint_local_iri(ds, "Sensor", key))
            prop = URIRef(nc.mint_local_iri(ds, "ObservableProperty", token))
            # hybrid-storage anchor: the graph holds the join key, the dense
            # values stay in the relational store (architecture note §3).
            oc = URIRef(nc.mint_local_iri(ds, "ObservationCollection",
                                          f"{dep_id}-{token}"))
            g.add((oc, RDF.type, SOSA.ObservationCollection))
            g.add((oc, SOSA.madeBySensor, sensor))
            g.add((oc, SOSA.observedProperty, prop))
            g.add((oc, SPO.madeInDeployment, dep))
            g.add((oc, DCTERMS.identifier, Literal(ch["series_key"])))
            foi = (col["feature_of_interest"] or {}).get("guid")
            if ch["sensor_type"] == "Occupant":
                g.add((oc, SOSA.hasFeatureOfInterest, sensor))
                stats["feature_of_interest_asserted"] += 1
            elif foi:
                if foi in by_guid and by_guid[foi].get("iri"):
                    g.add((oc, SOSA.hasFeatureOfInterest,
                           URIRef(by_guid[foi]["iri"])))
                    stats["feature_of_interest_asserted"] += 1
                else:
                    stats["unresolved_guid"] += 1
                    if log:
                        log.error("feature-of-interest-unresolved",
                                  channel=key, guid=foi,
                                  hint="GUID is not an entity captured by "
                                       "parse_ifc")
            g.add((oc, RDFS.comment,
                   Literal("RDF anchor; values live in the time-series store, "
                           "join on dcterms:identifier, within the deployment's "
                           "sosa:startTime/endTime")))
            if ch.get("source_column"):
                g.add((oc, PROV.wasDerivedFrom,
                       Literal(f"{ch.get('source_sheet') or ''}"
                               f"/{ch['source_column']}".lstrip("/"))))
            stats["obs_collections"] += 1

    for p in doc["placements"]:
        pid, sid = p["placement_id"], p["sensor_id"]
        # placement_id already IS a convention-conforming local name
        # (`plc_{sensor}_{date}`, minted by ingest_sensors), so passing it
        # through mint_local_iri would prefix it a second time — the graph
        # said `plc_plc_03_20211208` until a viewer test noticed.
        plc = URIRef(f"{nc.dataset_base(ds)}{nc.slugify(pid)}")
        label = p.get("label")

        channels = channels_by_device.get(sid, [])
        for ch in channels:
            if ch.get("observes"):
                channel_sensor(sid, ch, label)
        # SPO SHACL rule 1: a placement deploys EXACTLY ONE system. The 10 Jul
        # decision settled which one — the mounted composite, the DHT22
        # pattern — so the deployment points at the device and the channels
        # hang off it by ssn:hasSubSystem. My first attempt pointed it at all
        # three channels to spare downstream a hop; SHACL rejected it, and it
        # was right: the ontology had already answered the question.
        deployed = ([URIRef(nc.mint_local_iri(ds, "Sensor", sid))]
                    if any(ch.get("observes") for ch in channels) else [])
        if not deployed:
            # a device nobody said anything about still gets a graph presence:
            # ingest_sensors already reported it, and dropping it here would
            # lose the position that WAS asserted
            device = URIRef(nc.mint_local_iri(ds, "Sensor", sid))
            if sid not in seen_devices:
                g.add((device, RDF.type, SSN.System))
                g.add((device, DCTERMS.identifier, Literal(sid)))
                g.add((device, SPO.hasSensorKind, SPOV.Physical))
                seen_devices.add(sid)
                stats["devices"] += 1
            deployed = [device]
            stats["devices_without_channels"] += 1

        g.add((plc, RDF.type, SPO.SensorPlacement))
        g.add((plc, DCTERMS.identifier, Literal(pid)))
        for sensor in deployed:
            g.add((plc, SSN.deployedSystem, sensor))
        if p.get("placement_id_disambiguated"):
            g.add((plc, RDFS.comment,
                   Literal("id disambiguated by sheet-row order: this device "
                           "was installed twice on the same day (N6)")))
        if p.get("label"):
            g.add((plc, RDFS.label, Literal(f"Placement of {p['label']}")))
        if p.get("valid_from"):
            g.add((plc, SOSA.startTime,
                   Literal(p["valid_from"], datatype=XSD.dateTime)))
        if p.get("valid_to"):
            g.add((plc, SOSA.endTime,
                   Literal(p["valid_to"], datatype=XSD.dateTime)))
        stats["placements"] += 1
        collections(plc, pid, sid)

        # Position groups are no longer alternatives — a provider may assert
        # several, and every one of them is an assertion. They all go in; the
        # cross-check between them is enrich's job, and it needs both sides.
        pos = p["position"]
        if pos.get("point"):
            x, y, z = pos["point"]["coordinates"]
            geom = URIRef(nc.mint_local_iri(ds, "Geometry", pid))
            frame = URIRef(nc.mint_local_iri(ds, "LocalReferenceFrame",
                                             pos["point"]["frame"]))
            g.add((plc, GEO.hasGeometry, geom))
            g.add((geom, RDF.type, SF.Point))
            g.add((geom, GEO.asWKT, Literal(f"POINT Z ({x} {y} {z})",
                                            datatype=GEO.wktLiteral)))
            g.add((geom, SPO.hasReferenceFrame, frame))
            stats["geometry"] += 1
        # NOTE: spo:RelativePosition removed in v0.5 — sensor-to-envelope
        # distances are now spo:PlacementDistance, computed in spo.enrich
        # from IFC geometry (not user-supplied). The old "offset" block that
        # emitted hasRelativePosition / hasDirection / hasDistanceType is gone.
        if pos.get("zone"):
            zone = entity_iri(pos["zone"], pid, "position.zone")
            if zone is not None:
                g.add((plc, SPO.inZone, zone))
                stats["zone_asserted"] += 1

        if len(pos.get("asserted", [])) > 1:
            stats["multi_group_positions"] += 1

        if p.get("host_element"):
            host = entity_iri(p["host_element"], pid, "host_element")
            if host is not None:
                g.add((plc, SPO.onElement, host))
                stats["on_element"] += 1

    # --- virtual sensors: no placement. Each period is a plain sosa:Deployment
    # carrying only its validity (ontology 0.8.0); the series is reached
    # through the collection's feature of interest. ingest_sensors has
    # already checked that none of them is placed, that periods do not
    # overlap, and that each collection states what its series is about.
    for sid, channels in sorted(channels_by_device.items()):
        if not any(c.get("sensor_kind") == "Virtual" for c in channels):
            continue
        for ch in channels:
            if ch.get("observes"):
                channel_sensor(sid, ch, None)
                stats["virtual_channels"] += 1
    for d in doc.get("virtual_deployments", []):
        sid = d["sensor_id"]
        if not any(c.get("observes") for c in channels_by_device.get(sid, [])):
            continue
        dep = URIRef(f"{nc.dataset_base(ds)}{nc.slugify(d['deployment_id'])}")
        g.add((dep, RDF.type, SOSA.Deployment))
        g.add((dep, DCTERMS.identifier, Literal(d["deployment_id"])))
        g.add((dep, SSN.deployedSystem,
               URIRef(nc.mint_local_iri(ds, "Sensor", sid))))
        if d.get("valid_from"):
            g.add((dep, SOSA.startTime,
                   Literal(d["valid_from"], datatype=XSD.dateTime)))
        if d.get("valid_to"):
            g.add((dep, SOSA.endTime,
                   Literal(d["valid_to"], datatype=XSD.dateTime)))
        stats["virtual_deployments"] += 1
        collections(dep, d["deployment_id"], sid)

    if log:
        log.info("sensor-facts-added", **stats)
    return stats

