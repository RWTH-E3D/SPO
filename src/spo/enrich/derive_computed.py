"""Geometrically derived facts — layer (b) of L3 enrichment.

What cannot be reasoned out of the graph and has to be computed from
coordinates. This is the layer that earns the knowledge graph its place: a
sensor arrives as a bare `POINT Z`, and the algorithms need "which room",
"how high above the floor", "how far from each opening" — meaning that
is derived from geometry plus topology, not present in any input field.

Rules, all dataset-agnostic:
    C1    point inside exactly one bot:Zone bbox        -> spo:inZone
    C2    height of the point above that zone's floor   -> spo:hasPlacementDistance
                                                           (spov:HeightAboveFloor)
    C3    horizontal 2-D Euclidean to every opening     -> spo:hasPlacementDistance
          bounding the zone                               (spov:HorizontalEuclidean)
    C3.5  host-wall inference: the closest wall whose  -> spo:onElement
          face (from the mesh, #29) is ≤ 0.1 m from the
          sensor — one wall, ties to the smaller GlobalId
    C4    along-wall distance to an opening edge on the -> spov:AlongWallToEdge
          host or one adjacent wall (one unfolded fold)
    C5    along-wall distance to each adjacent wall's   -> spov:AlongWallToCorner
          room-side corner line
    C6    normal distance from sensor to openings on    -> spov:NormalDistance
          non-host walls bounding the zone
    C7    wall fabric fallback from the wall's mesh:    -> ssn:hasProperty
          NetArea (mean of its two side faces, net of     spo:ElementProperty
          openings) and Thickness (extrusion profile,     (spov:NetArea, spov:Thickness)
          else mesh extent along the wall normal)
    C8    room fallback from the space's mesh: Volume   -> ssn:hasProperty
          (enclosed mesh volume) and ClearHeight (z       spo:SpaceProperty
          extent, prismatic spaces only)                  (spov:Volume, spov:ClearHeight)
    C10   horizontal distance to the room-side face of  -> spo:hasPlacementDistance
          every wall and opening bounding the zone        (spov:HorizontalToFace)
          (#28, occupancy setbacks)
    C9    room GrossFloorArea fallback: horizontal      -> ssn:hasProperty
          projection of the space's mesh                  spo:SpaceProperty
                                                          (spov:GrossFloorArea)
          NetFloorArea is never derived (E14).

C7/C8/C9 only fill gaps: a kind the asserted graph already carries on that
element is never computed again, so an asserted value and an estimate never
sit side by side. The estimates use the same property/state/QUDT structure as
the asserted ones and differ only in the graph they live in and in their
prov:wasDerivedFrom.

Every derived node (property states, placement distances) carries
prov:wasDerivedFrom + the rule name, so it can be traced back to the
placement and rule that produced it. The plain spatial triples C1
(spo:inZone) and C3.5 (spo:onElement) carry no per-fact provenance; that
they are derived is told by the graph they are in.
Assumptions E1-E4 and E7-E14 in docs/developer-guide.md.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import PROV, RDF, RDFS, XSD

from spo.enrich import geometry as geom
from spo.enrich import room_faces
from spo.graph import naming_convention as nc
from spo.graph.graph_queries import guid_of
from spo.graph.namespaces import BEO, BOT, QUDT, QUDT_UNIT, SPO, SPOV, SSN

HOST_WALL_THRESHOLD = 0.1  # metres — C3.5 normal-distance threshold
FACE_COS_TOL = 0.99        # C7: a face within ~8° of the wall normal is a side face
PRISM_TOL = 0.01           # C8: |V - footprint·h| / V below this = prismatic space

OPENING_CLASSES = (BEO.Window, BEO.Door)

_PLACEMENT_POINTS = """
    PREFIX geo: <http://www.opengis.net/ont/geosparql#>
    PREFIX spo: <https://w3id.org/spo#>
    SELECT ?plc ?wkt WHERE {
        ?plc a spo:SensorPlacement ; geo:hasGeometry ?g .
        ?g geo:asWKT ?wkt .
    }
"""


def _parse_point_z(wkt: str) -> list[float] | None:
    """'POINT Z (x y z)' -> [x, y, z]. Anything else is not our business."""
    text = str(wkt).strip()
    if "(" not in text or ")" not in text:
        return None
    inner = text[text.index("(") + 1:text.rindex(")")]
    parts = inner.replace(",", " ").split()
    if len(parts) < 3:
        return None
    try:
        return [float(p) for p in parts[:3]]
    except ValueError:
        return None


def _emit_spatial_measure(target: Graph, plc: URIRef, dsm_iri: URIRef,
                          dsm_type: URIRef, value: float,
                          ref_element: URIRef | None,
                          prov_source: URIRef, rule_comment: str) -> None:
    """Emit a PlacementDistance node with the QUDT two-tier pattern.

    Graph pattern:
        plc  spo:hasPlacementDistance  dsm .
        dsm  a                      spo:PlacementDistance .
        dsm  spo:hasDistanceType <dsm_type> .  # e.g. spov:HeightAboveFloor
        dsm  spo:referenceElement   <ref_element> .  # absent on HeightAboveFloor
        dsm  qudt:quantityValue     [ a qudt:QuantityValue ;
                                      qudt:numericValue  value ;
                                      qudt:hasUnit       unit:M ] .
        dsm  prov:wasDerivedFrom    <prov_source> .
        dsm  rdfs:comment           <rule_comment> .
    """
    target.add((plc, SPO.hasPlacementDistance, dsm_iri))
    target.add((dsm_iri, RDF.type, SPO.PlacementDistance))
    target.add((dsm_iri, SPO.hasDistanceType, dsm_type))
    if ref_element is not None:
        target.add((dsm_iri, SPO.referenceElement, ref_element))
    qv = BNode()
    target.add((dsm_iri, QUDT.quantityValue, qv))
    target.add((qv, RDF.type, QUDT.QuantityValue))
    target.add((qv, QUDT.numericValue, Literal(value, datatype=XSD.decimal)))
    target.add((qv, QUDT.hasUnit, QUDT_UNIT["M"]))
    target.add((dsm_iri, PROV.wasDerivedFrom, prov_source))
    target.add((dsm_iri, RDFS.comment, Literal(rule_comment)))


def _has_kind(graph: Graph, elem: URIRef, kind: URIRef) -> bool:
    return any((prop, SPO.hasPropertyKind, kind) in graph
               for prop in graph.objects(elem, SSN.hasProperty))


def _emit_property(target: Graph, dataset: str, elem: URIRef, guid: str,
                   prop_class: URIRef, kind: URIRef, value: float,
                   unit: URIRef, rule: str, source: str,
                   comment: str) -> None:
    """Emit a derived fabric property with the asserted graph's structure.

    Graph pattern (build_abox writes the same, with blank nodes):
        elem  ssn:hasProperty     prop .
        prop  a                   <prop_class> ;     # Element/SpaceProperty
              spo:hasPropertyKind <kind> ;
              spo:hasPropertyState state .
        state a                   spo:PropertyState ;
              prov:wasDerivedFrom <source> ;         # rule + input, literal
              rdfs:comment        <comment> ;        # trigger + assumption
              qudt:quantityValue  [ qudt:numericValue value ; qudt:hasUnit unit ] .
    """
    local = nc.guid_to_iri_form(guid)
    kind_name = str(kind).rsplit("#", 1)[-1]
    prop = URIRef(nc.mint_derived_iri(dataset, "prop", elem=local,
                                      pkind=kind_name))
    state = URIRef(nc.mint_derived_iri(dataset, "pstate", elem=local,
                                       pkind=kind_name, rule=rule))
    target.add((elem, SSN.hasProperty, prop))
    target.add((prop, RDF.type, prop_class))
    target.add((prop, SPO.hasPropertyKind, kind))
    target.add((prop, RDFS.label, Literal(kind_name)))
    target.add((prop, SPO.hasPropertyState, state))
    target.add((state, RDF.type, SPO.PropertyState))
    target.add((state, PROV.wasDerivedFrom, Literal(source)))
    target.add((state, RDFS.comment, Literal(comment)))
    qv = BNode()
    target.add((state, QUDT.quantityValue, qv))
    target.add((qv, RDF.type, QUDT.QuantityValue))
    target.add((qv, QUDT.numericValue, Literal(value, datatype=XSD.decimal)))
    target.add((qv, QUDT.hasUnit, unit))


def _typed_elements(graph: Graph, cls: URIRef) -> list[tuple[URIRef, str]]:
    """(iri, GlobalId) of every node of `cls`, sorted for deterministic output."""
    out = []
    for node in set(graph.subjects(RDF.type, cls)):
        guid = guid_of(graph, node)
        if guid is not None:
            out.append((node, guid))
    return sorted(out, key=lambda t: t[1])


def derive_fabric(asserted: Graph, target: Graph,
                  meshes: dict[str, geom.Mesh],
                  wall_geoms: dict[str, geom.WallGeom], dataset: str,
                  log=None) -> dict[str, int]:
    """C7 (walls), C8 and C9 (rooms): fill fabric properties the IFC did not
    state, from the element's own mesh. Never overrides an asserted value."""
    stats = {"C7-area": 0, "C7-thickness": 0, "C8-volume": 0,
             "C8-clear-height": 0, "C9-gross-floor-area": 0,
             "C7/C8-skipped": 0}

    # --- C7: walls ---
    for wall, guid in _typed_elements(asserted, BEO.Wall):
        need_area = not _has_kind(asserted, wall, SPOV.NetArea)
        need_thk = not _has_kind(asserted, wall, SPOV.Thickness)
        if not (need_area or need_thk):
            continue
        mesh, wg = meshes.get(guid), wall_geoms.get(guid)
        if mesh is None or wg is None:
            stats["C7/C8-skipped"] += 1
            if log:
                log.warning("fabric-fallback-skipped", rule="C7", element=guid,
                            missing="mesh" if mesh is None else "wall normal",
                            assumption="E7")
            continue
        if need_area:
            front, back = geom.mesh_area_facing(mesh, wg.normal, FACE_COS_TOL)
            if front > 0 and back > 0:
                _emit_property(
                    target, dataset, wall, guid, SPO.ElementProperty,
                    SPOV.NetArea, round((front + back) / 2, 3), QUDT_UNIT["M2"],
                    rule="C7",
                    source="rule C7: IfcWall body mesh — mean area of the "
                           "two side faces (normal within acos "
                           f"{FACE_COS_TOL} of the wall normal); openings "
                           "are already cut, so a net side area",
                    comment="DERIVED (rule C7): no asserted spov:NetArea on this "
                            "wall (NetSideArea absent from every quantity "
                            "set parse_ifc accepts). Estimate, not a file "
                            "value; assumption E7")
                stats["C7-area"] += 1
        if need_thk:
            if wg.thickness:
                thk = float(wg.thickness)
                src = ("rule C7: swept-area profile of the wall's "
                       "IfcExtrudedAreaSolid (inventory wall_thickness)")
            else:
                thk = geom.mesh_extent_along(mesh, wg.normal)
                src = ("rule C7: IfcWall body mesh — vertex extent along "
                       "the wall normal")
            if thk > 0:
                _emit_property(
                    target, dataset, wall, guid, SPO.ElementProperty,
                    SPOV.Thickness, round(thk, 4), QUDT_UNIT["M"],
                    rule="C7", source=src,
                    comment="DERIVED (rule C7): no asserted spov:Thickness on "
                            "this wall (no IfcMaterialLayerSet). Estimate, "
                            "not a file value; assumption E8")
                stats["C7-thickness"] += 1

    # --- C8: rooms ---
    for room, guid in _typed_elements(asserted, BOT.Space):
        need_vol = not _has_kind(asserted, room, SPOV.Volume)
        need_ch = not (_has_kind(asserted, room, SPOV.Height)
                       or _has_kind(asserted, room, SPOV.ClearHeight))
        if not (need_vol or need_ch):
            continue
        mesh = meshes.get(guid)
        if mesh is None:
            stats["C7/C8-skipped"] += 1
            if log:
                log.warning("fabric-fallback-skipped", rule="C8", element=guid,
                            missing="mesh", assumption="E9")
            continue
        vol = geom.mesh_volume(mesh)
        if vol <= 0:
            continue
        if need_vol:
            _emit_property(
                target, dataset, room, guid, SPO.SpaceProperty,
                SPOV.Volume, round(vol, 3), QUDT_UNIT["M3"], rule="C8",
                source="rule C8: IfcSpace body mesh — enclosed volume "
                       "(divergence theorem)",
                comment="DERIVED (rule C8): no asserted spov:Volume on this "
                        "space (NetVolume absent from every quantity set "
                        "parse_ifc accepts). Estimate, not a file value; "
                        "assumption E9")
            stats["C8-volume"] += 1
        if need_ch:
            h = geom.mesh_z_extent(mesh)
            footprint = geom.mesh_footprint_area(mesh)
            if abs(vol - footprint * h) <= PRISM_TOL * vol:
                _emit_property(
                    target, dataset, room, guid, SPO.SpaceProperty,
                    SPOV.ClearHeight, round(h, 3), QUDT_UNIT["M"], rule="C8",
                    source="rule C8: IfcSpace body mesh — vertical (z) extent",
                    comment="DERIVED (rule C8): no asserted spov:Height on "
                            "this space; mesh volume equals footprint × z "
                            f"extent within {PRISM_TOL:.0%}, so the space is "
                            "prismatic and has one clear height; assumption E10")
                stats["C8-clear-height"] += 1
            elif log:
                log.warning("clear-height-undefined", element=guid,
                            volume=round(vol, 3),
                            footprint_x_height=round(footprint * h, 3),
                            assumption="E10",
                            action="no spov:ClearHeight — not a prism")

    # --- C9: room gross floor area ---
    # Separate from C8: C8 skips a space whose mesh volume is not positive,
    # and the footprint does not depend on the volume.
    for room, guid in _typed_elements(asserted, BOT.Space):
        if _has_kind(asserted, room, SPOV.GrossFloorArea):
            continue
        mesh = meshes.get(guid)
        if mesh is None:
            stats["C7/C8-skipped"] += 1
            if log:
                log.warning("fabric-fallback-skipped", rule="C9", element=guid,
                            missing="mesh", assumption="E13")
            continue
        area = geom.mesh_footprint_area(mesh)
        if area > 0:
            _emit_property(
                target, dataset, room, guid, SPO.SpaceProperty,
                SPOV.GrossFloorArea, round(area, 3), QUDT_UNIT["M2"],
                rule="C9",
                source="rule C9: IfcSpace body mesh — horizontal (xy) "
                       "projection",
                comment="DERIVED (rule C9): no asserted spov:GrossFloorArea "
                        "on this space (GrossFloorArea absent from every "
                        "quantity set parse_ifc accepts). Estimate, not a "
                        "file value; assumption E13")
            stats["C9-gross-floor-area"] += 1
    return stats


def derive(asserted: Graph, target: Graph, meshes_path: Path, dataset: str,
           log=None, *, inventory_path: Path | None = None) -> dict[str, int]:
    """Compute the geometric derivations (C1 room containment, C2 height, C3
    opening distances, C3.5 host wall, C4 along-edge distances, …) from the
    sensor points and the mesh side-channel, and add them to `target`.
    Returns counts per derivation for the run log.
    """
    meshes = geom.load_meshes(meshes_path)
    boxes = {g: geom.bbox_of(v) for g, (v, _) in meshes.items()}
    zone_boxes = {g: b for g, b in boxes.items()
                  if _is_zone(asserted, g, dataset)}
    stats = {"points": 0, "C1-inZone": 0, "C1-outside": 0, "C1-ambiguous": 0,
             "C1-containment-mismatch": 0,
             "C2-height": 0, "C3-opening-distances": 0,
             "C3.5-host-wall": 0, "C4-along-edge": 0,
             "C5-along-corner": 0, "C5-undecided-ends": 0,
             "C6-normal-dist": 0, "no-mesh": 0,
             "C10-face-distances": 0, "C10-no-wall-geometry": 0,
             "C10-face-undecidable": 0,
             "C3.5-no-wall-mesh": 0, "C3.5-host-undecidable": 0,
             "faces-space-boundary": 0, "faces-room-mesh": 0,
             "faces-undecidable": 0, "faces-conflict": 0}

    # Wall geometry and inventory relations for C3.5–C6
    wall_geoms: dict[str, geom.WallGeom] = {}
    entity_kinds: dict[str, str] = {}      # guid -> kind
    zone_wall_guids: dict[str, list[str]] = {}   # space_guid -> [wall_guids]
    fills_map: dict[str, dict] = {}        # opening_guid -> fills record
    # (space_guid, element_guid) -> its space-boundary surfaces (#51)
    patches: dict[tuple[str, str], list[room_faces.Patch]] = {}
    if inventory_path is not None:
        wall_geoms = geom.load_wall_geoms(inventory_path)
        inv_data = json.loads(inventory_path.read_text(encoding="utf-8"))
        for ent in inv_data.get("entities", []):
            entity_kinds[ent["guid"]] = ent.get("kind", "")
        for rel in inv_data.get("relations", []):
            if rel["type"] == "fills":
                fills_map[rel["from_guid"]] = rel
            elif rel["type"] == "spaceBoundary":
                elem_guid = rel["to_guid"]
                if entity_kinds.get(elem_guid) == "wall":
                    zone_wall_guids.setdefault(
                        rel["from_guid"], []).append(elem_guid)
                if rel.get("surface"):
                    patches.setdefault((rel["from_guid"], elem_guid), []).append(
                        room_faces.Patch(rel["surface"], rel.get("surface_holes") or []))
        if wall_geoms and log:
            log.info("wall-geometry-loaded", walls=len(wall_geoms),
                     fills=len(fills_map),
                     zones_with_walls=len(zone_wall_guids))

    extents: dict[str, tuple | None] = {}

    def _extent(wguid: str):
        """The wall's mesh extent in its local frame (C10), cached."""
        if wguid not in extents:
            wg, mesh = wall_geoms.get(wguid), meshes.get(wguid)
            extents[wguid] = geom.wall_extent(mesh, wg) if wg and mesh else None
        return extents[wguid]

    faces: dict[tuple[str, str], room_faces.FaceDecision] = {}

    def _face(zone_guid: str, wguid: str) -> room_faces.FaceDecision:
        """The room-side face of a wall bounding a zone (#51): from the
        room's boundary, never from a point. Cached; counted once per pair."""
        key = (zone_guid, wguid)
        if key not in faces:
            wg = wall_geoms.get(wguid)
            d = (room_faces.room_side_face(wg, meshes.get(wguid), meshes.get(zone_guid),
                                           patches.get(key, ()))
                 if wg else room_faces.FaceDecision(None, None, "no wall geometry", False))
            faces[key] = d
            if d.source == "space-boundary":
                stats["faces-space-boundary"] += 1
            elif d.source == "room-mesh":
                stats["faces-room-mesh"] += 1
            else:
                stats["faces-undecidable"] += 1
                stats["faces-conflict"] += int(d.conflict)
                if log:
                    log.warning("room-side-face-undecidable", zone=zone_guid,
                                wall=wguid, reason=d.reason, conflict=d.conflict)
        return faces[key]

    # --- C7/C8: fabric properties the IFC did not state ---
    stats.update(derive_fabric(asserted, target, meshes, wall_geoms,
                               dataset, log))

    for row in asserted.query(_PLACEMENT_POINTS):
        plc, wkt = row.plc, row.wkt
        point = _parse_point_z(wkt)
        if point is None:
            continue
        stats["points"] += 1
        pid = guid_of(asserted, plc) or str(plc).rsplit("/", 1)[-1]

        # --- C1: which zone contains the point ---
        hits = geom.zone_of_point(point, zone_boxes)
        if not hits:
            stats["C1-outside"] += 1
            if log:
                log.warning("placement-outside-all-zones", placement=pid,
                            point=point, assumption="E1")
            continue
        if len(hits) > 1:
            stats["C1-ambiguous"] += 1
            if log:
                log.warning("placement-in-several-zone-bboxes", placement=pid,
                            point=point, zones=hits, assumption="E1",
                            action="no spo:inZone derived — bbox cannot decide")
            continue
        zone_guid = hits[0]
        zone_iri = URIRef(nc.mint_ifc_iri(dataset, "IfcSpace", zone_guid))
        target.add((plc, SPO.inZone, zone_iri))
        stats["C1-inZone"] += 1
        # plan M1.1: the IFC's direct IfcSpace container is asserted too. A
        # disagreement is reported, not resolved — rule L6 already refuses
        # to derive a feature of interest from two zones.
        stated = {z for z in asserted.objects(plc, SPO.inZone)
                  if (z, RDF.type, BOT.Space) in asserted}
        if stated and zone_iri not in stated:
            stats["C1-containment-mismatch"] += 1
            # persisted, not only logged: the sensor document is written
            # before enrich runs, so the derived graph is where it can live
            target.add((plc, RDFS.comment, Literal(
                "containment-vs-C1-mismatch: the IFC container ("
                + ", ".join(sorted(str(z) for z in stated))
                + f") differs from the room C1 derives ({zone_iri}); both "
                  "kept, no feature of interest derived by L6")))
            if log:
                log.warning("containment-vs-C1-mismatch", placement=pid,
                            c1_zone=zone_guid,
                            ifc_container=sorted(str(z) for z in stated),
                            action="both kept; no feature of interest "
                                   "derived by L6")

        # --- C2: height above that zone's floor -> HeightAboveFloor ---
        floor_z = zone_boxes[zone_guid][2]
        height = round(point[2] - floor_z, 3)
        dsm_iri = URIRef(nc.mint_derived_iri(
            dataset, "dsm", plc=nc.slugify(pid), tag="height"))
        _emit_spatial_measure(
            target, plc, dsm_iri,
            dsm_type=SPOV.HeightAboveFloor,
            value=height,
            ref_element=None,  # reference plane is zone floor (implicit)
            prov_source=plc,
            rule_comment="DERIVED (rule C2): point z minus the floor level "
                         "of the containing zone's bounding box")
        stats["C2-height"] += 1

        # --- C3: every opening bounding that zone -> HorizontalEuclidean ---
        for opening in sorted(_openings_of_zone(asserted, zone_iri), key=str):
            guid = guid_of(asserted, opening)
            box = boxes.get(guid) if guid else None
            if box is None:
                stats["no-mesh"] += 1
                continue
            c = geom.centroid(box)
            # Horizontal 2-D distance (drop Z) — this is
            # spov:HorizontalEuclidean, not a 3-D measure.
            d = math.hypot(point[0] - c[0], point[1] - c[1])
            ref_guid = guid
            dsm_iri2 = URIRef(nc.mint_derived_iri(
                dataset, "dsm", plc=nc.slugify(pid),
                tag=f"heuclid_{nc.guid_to_iri_form(ref_guid)}"))
            _emit_spatial_measure(
                target, plc, dsm_iri2,
                dsm_type=SPOV.HorizontalEuclidean,
                value=round(d, 3),
                ref_element=opening,
                prov_source=plc,
                rule_comment="DERIVED (rule C3): horizontal 2-D Euclidean "
                             "distance to the centroid of an "
                             "opening bounding the containing zone")
            stats["C3-opening-distances"] += 1

        # --- C10: distance to the room-side face of every wall and every
        # opening bounding the zone -> HorizontalToFace (#28, occupancy
        # setbacks), faces from the wall's mesh; which face bounds the room
        # comes from the room's boundary (#51). No fact without the wall's
        # axis or mesh, or when the face is undecidable.
        sensor_xy = (point[0], point[1])
        # a wall can bound a room through several boundaries: once per wall
        for wguid in sorted(set(zone_wall_guids.get(zone_guid, []))):
            wg, ext = wall_geoms.get(wguid), _extent(wguid)
            face = _face(zone_guid, wguid)   # counted, geometry or not
            if wg is None or ext is None:
                stats["C10-no-wall-geometry"] += 1
                continue
            if face.v is None:
                stats["C10-face-undecidable"] += 1
                continue
            d10 = geom.point_to_face_dist(sensor_xy, wg, ext, face.v)
            _emit_spatial_measure(
                target, plc, URIRef(nc.mint_derived_iri(
                    dataset, "dsm", plc=nc.slugify(pid),
                    tag=f"hface_{nc.guid_to_iri_form(wguid)}")),
                dsm_type=SPOV.HorizontalToFace, value=round(d10, 3),
                ref_element=URIRef(nc.mint_ifc_iri(dataset, "IfcWall", wguid)),
                prov_source=plc,
                rule_comment="DERIVED (rule C10): horizontal distance to the "
                             "room-side face of a wall bounding the zone")
            stats["C10-face-distances"] += 1
        for opening in sorted(_openings_of_zone(asserted, zone_iri), key=str):
            oguid = guid_of(asserted, opening)
            fill = fills_map.get(oguid) if oguid else None
            wg = wall_geoms.get(fill.get("to_guid")) if fill else None
            edges = fill.get("opening_edge_positions") if fill else None
            ext = _extent(fill["to_guid"]) if wg else None
            if not (wg and ext and edges and len(edges) == 2):
                stats["C10-no-wall-geometry"] += 1
                continue
            face = _face(zone_guid, fill["to_guid"])
            if face.v is None:
                stats["C10-face-undecidable"] += 1
                continue
            d10 = geom.point_to_face_dist(sensor_xy, wg, ext, face.v, tuple(edges))
            if d10 is None:
                stats["C10-no-wall-geometry"] += 1
                continue
            _emit_spatial_measure(
                target, plc, URIRef(nc.mint_derived_iri(
                    dataset, "dsm", plc=nc.slugify(pid),
                    tag=f"hface_{nc.guid_to_iri_form(oguid)}")),
                dsm_type=SPOV.HorizontalToFace, value=round(d10, 3),
                ref_element=opening, prov_source=plc,
                rule_comment="DERIVED (rule C10): horizontal distance to the "
                             "host-wall face an opening bounding the zone spans")
            stats["C10-face-distances"] += 1

        # --- C3.5–C6: wall-relationship metrics (require wall geometry) ---
        if not wall_geoms:
            continue  # no wall geometry available — skip C3.5–C6

        sensor_2d = (point[0], point[1])
        candidate_walls = zone_wall_guids.get(zone_guid, [])

        # C3.5: host-wall inference — walls whose FACE is within
        # HOST_WALL_THRESHOLD of the sensor (#29: faces and ends from the
        # mesh; the IFC axis lies on one face, so a distance to the axis
        # missed sensors on the other face). Closest first, ties by GlobalId.
        # A decided wall is scored on its room-side face (#51); a wall whose
        # face is undecidable on its nearer face, so that it can still make
        # the host undecidable rather than silently lose to a farther wall.
        scored = []
        for wguid in sorted(set(candidate_walls)):
            wg, ext = wall_geoms.get(wguid), _extent(wguid)
            if wg is None or ext is None:
                stats["C3.5-no-wall-mesh"] += 1
                continue
            face = _face(zone_guid, wguid)
            d35 = (geom.point_to_face_dist(sensor_2d, wg, ext, face.v)
                   if face.v is not None else
                   min(geom.point_to_face_dist(sensor_2d, wg, ext, ext[2]),
                       geom.point_to_face_dist(sensor_2d, wg, ext, ext[3])))
            if d35 <= HOST_WALL_THRESHOLD:
                scored.append((d35, wguid, wg, face))
        scored.sort(key=lambda item: (item[0], item[1]))

        if scored and scored[0][3].v is None:
            _, wguid, _, face = scored[0]
            stats["C3.5-host-undecidable"] += 1
            target.add((plc, RDFS.comment, Literal(
                f"host-wall-undecidable: {nc.mint_ifc_iri(dataset, 'IfcWall', wguid)}"
                f", {face.reason}")))
            if log:
                log.warning("host-wall-undecidable", placement=pid, wall=wguid,
                            reason=face.reason,
                            action="no spo:onElement; C4/C5/C6 skipped")
            continue  # C4/C5/C6 need a host wall

        # A sensor is mounted on ONE wall: only the closest qualifying wall
        # is written (19 Oct 2026), so host_wall, on_external_wall and
        # C4/C5 all use the same wall. C10 keeps every wall's face distance.
        host_walls = [(wguid, wg) for _, wguid, wg, _ in scored[:1]]
        for wguid, wg in host_walls:
            wall_iri = URIRef(nc.mint_ifc_iri(dataset, "IfcWall", wguid))
            target.add((plc, SPO.onElement, wall_iri))
            stats["C3.5-host-wall"] += 1

        if not host_walls:
            if log:
                log.warning("no-host-wall", placement=pid,
                            point=point[:2],
                            candidate_walls=len(candidate_walls),
                            threshold=HOST_WALL_THRESHOLD)
            continue  # C4/C5/C6 need a host wall

        # The closest host wall for C4 and C5.
        hw_guid, hw = host_walls[0]
        u_sensor, _ = geom.project_to_wall_local(sensor_2d, hw)
        hw_extent = _extent(hw_guid)

        # C5: room-side face intersections with walls bounding this room.
        # A unique corner on each side bounds the host's usable face. Each
        # wall's room-side face comes from the room's boundary (#51); an
        # adjacent wall with an undecidable face gives no corner.
        corners: dict[str, tuple[float, float]] = {}
        hw_face = _face(zone_guid, hw_guid).v
        if hw_extent is not None and hw_face is not None:
            intersections: list[tuple[str, float, float]] = []
            for adjacent_guid in sorted(set(candidate_walls) - {hw_guid}):
                adjacent = wall_geoms.get(adjacent_guid)
                adjacent_extent = _extent(adjacent_guid)
                if adjacent is None or adjacent_extent is None:
                    continue
                adjacent_face = _face(zone_guid, adjacent_guid).v
                if adjacent_face is None:
                    continue
                intersection = geom.face_line_intersection(
                    hw, hw_extent, hw_face, adjacent, adjacent_extent,
                    adjacent_face)
                if intersection is None:
                    continue
                u_host, u_adjacent = intersection
                intersections.append((adjacent_guid, u_host, u_adjacent))
            intersections.sort(key=lambda item: item[1])
            if len(intersections) > 2 or (len(intersections) == 2 and
                                          abs(intersections[0][1] - intersections[1][1]) < 1e-6):
                stats["C5-undecided-ends"] += 2
                intersections = []
            else:
                stats["C5-undecided-ends"] += 2 - len(intersections)
            for index, (adjacent_guid, u_corner, u_adjacent) in enumerate(intersections):
                corners[adjacent_guid] = (u_corner, u_adjacent)
                d5 = abs(u_sensor - u_corner)
                # Beyond the corner line, the distance for that end is zero.
                # A single corner bounds the end of the host face it is
                # nearer to.
                is_start = (index == 0 if len(intersections) == 2
                            else abs(u_corner - hw_extent[0])
                            <= abs(u_corner - hw_extent[1]))
                if ((is_start and u_sensor < u_corner) or
                        (not is_start and u_sensor > u_corner)):
                    d5 = 0.0
                _emit_spatial_measure(
                    target, plc, URIRef(nc.mint_derived_iri(
                        dataset, "dsm", plc=nc.slugify(pid),
                        tag=f"awtcorner_{nc.guid_to_iri_form(adjacent_guid)}")),
                    dsm_type=SPOV.AlongWallToCorner, value=round(d5, 3),
                    ref_element=URIRef(nc.mint_ifc_iri(
                        dataset, "IfcWall", adjacent_guid)), prov_source=plc,
                    rule_comment="DERIVED (rule C5): along host room-side face "
                                 "to its corner line with the adjacent wall")
                stats["C5-along-corner"] += 1
        else:
            stats["C5-undecided-ends"] += 2

        # C4: direct on the host, or unfolded across one decided corner.
        for opening in _openings_of_zone(asserted, zone_iri):
            oguid = guid_of(asserted, opening)
            if oguid is None:
                continue
            fill = fills_map.get(oguid)
            if fill is None:
                continue
            opening_wall = fill.get("to_guid")
            edges = fill.get("opening_edge_positions")
            if edges is None or len(edges) != 2:
                continue
            if opening_wall == hw_guid:
                d4 = geom.along_wall_to_edge(u_sensor, tuple(edges))
            elif opening_wall in corners:
                u_corner, u_on_adjacent = corners[opening_wall]
                d4 = (abs(u_sensor - u_corner)
                      + geom.along_wall_to_edge(u_on_adjacent, tuple(edges)))
            else:
                continue
            dsm_c4 = URIRef(nc.mint_derived_iri(
                dataset, "dsm", plc=nc.slugify(pid),
                tag=f"awtedge_{nc.guid_to_iri_form(oguid)}"))
            _emit_spatial_measure(
                target, plc, dsm_c4,
                dsm_type=SPOV.AlongWallToEdge,
                value=round(d4, 3),
                ref_element=opening,
                prov_source=plc,
                rule_comment="DERIVED (rule C4): along-wall distance to "
                             "opening edge on host or one adjacent wall")
            stats["C4-along-edge"] += 1

        # C6: NormalDistance — perpendicular distance from sensor to
        # openings on NON-host walls that bound the same zone.
        hw_guids = {g for g, _ in host_walls}
        for opening in _openings_of_zone(asserted, zone_iri):
            oguid = guid_of(asserted, opening)
            if oguid is None:
                continue
            fill = fills_map.get(oguid)
            if fill is None:
                continue
            owall_guid = fill.get("to_guid")
            if owall_guid is None or owall_guid in hw_guids:
                continue  # skip openings on the host wall(s)
            owall = wall_geoms.get(owall_guid)
            if owall is None or _extent(owall_guid) is None:
                continue
            # the normal component to the wall's room-side face (#29, #51)
            face = _face(zone_guid, owall_guid)
            if face.v is None:
                continue
            d6 = abs(geom.project_to_wall_local(sensor_2d, owall)[1] - face.v)
            dsm_c6 = URIRef(nc.mint_derived_iri(
                dataset, "dsm", plc=nc.slugify(pid),
                tag=f"normaldist_{nc.guid_to_iri_form(oguid)}"))
            _emit_spatial_measure(
                target, plc, dsm_c6,
                dsm_type=SPOV.NormalDistance,
                value=round(d6, 3),
                ref_element=opening,
                prov_source=plc,
                rule_comment="DERIVED (rule C6): perpendicular distance "
                             "from sensor to non-host-wall opening")
            stats["C6-normal-dist"] += 1

    if log:
        log.info("computed-derivations", **stats)
    return stats


def _is_zone(graph: Graph, guid: str, dataset: str) -> bool:
    iri = URIRef(nc.mint_ifc_iri(dataset, "IfcSpace", guid))
    return (iri, RDF.type, BOT.Space) in graph


def _openings_of_zone(graph: Graph, zone: URIRef) -> list[URIRef]:
    """Windows and doors that bound a zone, via the asserted interfaces."""
    out: list[URIRef] = []
    for elem in graph.objects(zone, BOT.adjacentElement):
        if any((elem, RDF.type, c) in graph for c in OPENING_CLASSES):
            out.append(elem)
    for iface in graph.subjects(BOT.interfaceOf, zone):
        for elem in graph.objects(iface, BOT.interfaceOf):
            if elem != zone and any((elem, RDF.type, c) in graph
                                    for c in OPENING_CLASSES):
                if elem not in out:
                    out.append(elem)
    return out
