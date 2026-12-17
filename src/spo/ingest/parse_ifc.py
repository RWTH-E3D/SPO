"""IFC -> intermediate JSON inventory. Stage 1 of the SPO ABox pipeline.

`spo.load` calls `parse()` and caches the result as inventory.json; there is
no command line.

This stage is where a dataset's IDENTITY enters the framework, and it is the
only stage that can supply it: the identity is `IfcProject.GlobalId`, read
from the file. Nobody types it, no registry lists it, and it survives a
re-export of the same model — which a file hash does not (a hash changes with
every export, so the same wall would end up with two IRIs). The human-readable
LABEL, used for filenames only, is derived from the filename stem.

Versioned output schema:
    meta      — dataset (= IfcProject.GlobalId), label, ifc_project_guid,
                source file, sha256, IFC schema, length unit,
                parser version, timestamp, skipped-class census,
                georeference (v1.3): what the FILE says about where the world
                origin sits and which way it is turned. Read here and decided
                nowhere — `ingest_sensors` is what turns it into a frame
    entities  — flat list: guid, ifc_class, kind, iri, name, object_type,
                label, placement_point (local-frame origin, metres),
                area (wall, m²), construction_type (wall, string label),
                volume (room, m³), height (room, m), net_floor_area /
                gross_floor_area (room, m², v1.10), each quantity with a
                *_source naming the set that answered (v1.8),
                material_layers[].thermal_conductivity / specific_heat_capacity
    relations — flat list of typed edges (guid -> guid):
                aggregates | containedIn | spaceBoundary | fills
    sensor_candidates — control elements found in the file, RECORDED BUT NOT
                INTERPRETED (schema v1.1). They are deliberately kept out of
                `entities`: this stage owns coordinate normalisation and
                placement-chain resolution, `placements_json` (with the
                helpers in `ingest_sensors`) owns the interpretation into
                placement facts (architecture note §2b).

Design rules honoured:
    - naming_convention.py is the single source of IRI/label logic
    - labels are convenience only (fallback chain, may be null)
    - no mesh geometry here (asset store is a separate stage);
      placement_point is the cheap local-frame anchor for QA
    - uncovered IfcProduct classes are counted, not silently dropped
"""

from __future__ import annotations

import datetime
import math
from pathlib import Path

import ifcopenshell
import ifcopenshell.util.element as ifc_element
import ifcopenshell.util.placement as ifc_placement
import ifcopenshell.util.unit as ifc_unit

from spo.dataset import Dataset, check_identity, label_from
from spo.graph import naming_convention as nc
from spo.provenance.run_logger import RunLogger

PARSER_VERSION = "1.4.0"  # v0.2: unit normalisation; v0.3: run logging;
                          # v0.4: sensor_candidates (recorded, not interpreted);
                          # v0.5: identity from IfcProject.GlobalId + label;
                          # v0.6: georeference block (anchor + true north)
                          # v0.7: is_external from Pset_WallCommon.IsExternal
                          # v0.8: thermal_transmittance + material_layers
                          # v0.9: area, construction_type, material thermal
                          #       props, volume, height (ontology v0.6.0 sync)
                          # v1.0: wall geometry (axis, normal, endpoints,
                          #       thickness) + opening position on host wall
                          # v1.1: quantity sets matched against a candidate
                          #       list (Qto_* or generic BaseQuantities);
                          #       area/volume scaled by the file's own
                          #       AREAUNIT/VOLUMEUNIT; *_source fields
                          # v1.2: predefined_type (+ _source) on every
                          #       element, type object first (#20, P10)
                          # v1.3: net_floor_area / gross_floor_area on rooms
                          #       (P11)
                          # v1.4: space-boundary name, description and
                          #       connection surface in world metres (#51)
SCHEMA_VERSION = "inventory-1.11"

# Quantity-set names tried in order. The IFC4 standard names come first;
# `BaseQuantities` is the generic name several exporters write instead
# (ArchiCAD for FZK-Haus, Revit for Ifc4_SampleHouse). The values inside are
# the same measured quantities, so a hit under either name is asserted data.
# Assumption P6 in docs/developer-guide.md.
WALL_QTO_SETS = ("Qto_WallBaseQuantities", "BaseQuantities")
SPACE_QTO_SETS = ("Qto_SpaceBaseQuantities", "BaseQuantities")

# IFC classes captured as entities (by_type includes subclasses; dedupe by guid)
CAPTURED = [
    "IfcSite", "IfcBuilding", "IfcBuildingStorey", "IfcSpace",
    "IfcWall", "IfcWindow", "IfcDoor", "IfcSlab", "IfcRoof",
]

# Control elements recorded for ingest_sensors. by_type returns subclasses,
# so this one root covers IfcSensor, IfcFlowInstrument, IfcActuator,
# IfcAlarm, IfcController, IfcUnitaryControlElement. Which of them actually
# count as sensors is ingest_sensors' call, not ours.
SENSOR_CANDIDATE_ROOT = "IfcDistributionControlElement"


def project_identity(f, ifc_path: Path) -> str:
    """IfcProject.GlobalId — the dataset identity.

    IFC requires exactly one IfcProject per file and requires its GlobalId to
    be present and unique, which is why this is the field chosen. Both checks
    are made here rather than assumed: a file with no project, or with several,
    is refused with the reason rather than parsed into an invented namespace.
    """
    projects = f.by_type("IfcProject")
    if not projects:
        raise ValueError(
            f"{ifc_path.name} has no IfcProject, so it carries no identity — "
            f"the dataset id is read from IfcProject.GlobalId and is never "
            f"invented here")
    if len(projects) > 1:
        raise ValueError(
            f"{ifc_path.name} has {len(projects)} IfcProject entities "
            f"({', '.join(p.GlobalId for p in projects[:4])}…) — which one "
            f"names the dataset is not something this stage may guess")
    guid = projects[0].GlobalId
    if not guid or not str(guid).strip():
        raise ValueError(f"{ifc_path.name}: IfcProject has an empty GlobalId")
    return str(guid).strip()


def length_unit(f) -> str | None:
    """The project's declared SI length unit, prefix included (e.g.
    "MILLIMETRE"); None when there is none. `parse` scales coordinates to
    metres from it (assumption P5)."""
    for ua in f.by_type("IfcUnitAssignment"):
        for u in ua.Units:
            if u.is_a("IfcSIUnit") and u.UnitType == "LENGTHUNIT":
                prefix = u.Prefix or ""
                return f"{prefix}{u.Name}"
    return None


# --- georeference ------------------------------------------------------------
#
# Two facts, read from the file and nothing else: WHERE the world origin sits
# on the globe, and WHICH WAY the model is turned relative to true north. They
# are extracted together because an anchor without an orientation is an
# incomplete georeference — a translation with the rotation left to be guessed
# at — so this stage derives both or neither (17 Aug 2026).
#
# What this stage may NOT do: invent either of them. Every branch that cannot
# read a value leaves it null and records WHY in `notes`, so a run can always
# be asked what it looked at.

ANCHOR_CRS = "OGC:CRS84"   # longitude first — the order geo:wktLiteral defaults
                           # to, and the order the anchor WKT is written in


def decimal_degrees(compound) -> float | None:
    """IfcCompoundPlaneAngleMeasure -> decimal degrees.

    The measure is a list of three or four integers: degrees, minutes, seconds
    and (IFC4) millionths of a second. IFC requires EVERY component of a
    negative angle to carry the minus sign, so the sign is taken from the
    components rather than from the first one: reading (-8, 26, 11) as
    -8 + 26/60 + 11/3600 would land the point most of a degree away, on the
    wrong side of its own meridian.
    """
    if not compound:
        return None
    parts = [int(v) for v in compound]
    if len(parts) < 3:
        return None
    sign = -1.0 if any(p < 0 for p in parts) else 1.0
    millionths = abs(parts[3]) if len(parts) > 3 else 0
    return sign * (abs(parts[0])
                   + abs(parts[1]) / 60.0
                   + (abs(parts[2]) + millionths / 1e6) / 3600.0)


def true_north_rotation(context) -> tuple[float, str]:
    """Clockwise degrees from the frame's +Y axis to true north, in [0, 360).

    IFC states true north as a 2D direction IN the model's XY plane and says
    that when it is absent, +Y IS north. Both are read here; neither is
    guessed. `atan2(dx, dy)` is exactly the clockwise angle from +Y to that
    direction, so the default direction (0, 1) yields 0.0 and FZK-Haus's
    (0.766044, 0.642788) yields 50.0 — the model axes are 50 degrees off true
    north, which is why no "measure from the north-east corner" site
    convention can be made honest for this building.
    """
    d = getattr(context, "TrueNorth", None)
    if d is None or not getattr(d, "DirectionRatios", None):
        return 0.0, "ifc-default (+Y is north when TrueNorth is absent)"
    ratios = list(d.DirectionRatios)
    if len(ratios) < 2:
        return 0.0, "ifc-default (+Y is north when TrueNorth is absent)"
    dx, dy = float(ratios[0]), float(ratios[1])
    return (round(math.degrees(math.atan2(dx, dy)) % 360.0, 6),
            "IfcGeometricRepresentationContext.TrueNorth")


def _is_identity(matrix, tol: float = 1e-9) -> bool:
    """True when a 4x4 placement matrix is the identity."""
    try:
        for i in range(4):
            for j in range(4):
                if abs(float(matrix[i][j]) - (1.0 if i == j else 0.0)) > tol:
                    return False
    except (TypeError, IndexError, ValueError):
        return False
    return True


def _model_contexts(f) -> list:
    """The project's own 3D model context(s), subcontexts excluded.

    `by_type` returns IfcGeometricRepresentationSubContext too ('Body',
    'Axis', …), and those inherit the parent's ContextType, so filtering on
    the string alone would hand back four candidates for one question.
    """
    return [c for c in f.by_type("IfcGeometricRepresentationContext")
            if not c.is_a("IfcGeometricRepresentationSubContext")
            and (c.ContextType or "").strip().lower() == "model"]


def georeference(f, log: RunLogger | None = None) -> dict:
    """What the file says about where and which way round its origin is.

    Priority of anchor sources, highest first:

        1. IfcMapConversion + IfcProjectedCRS — the real thing: an affine
           transform into a named projected CRS. DETECTED AND REPORTED, not
           yet read (assumption P3): none of the current datasets carries one,
           so the code would have no file to prove itself against, and the
           "is this a surveyed value or a template's zero?" rule it needs is
           still an open decision.
        2. IfcSite.RefLatitude/RefLongitude — a bare lat/lon with no
           projection and no rotation, which is why it is second. Usable only
           when the site's placement and the world coordinate system are both
           the identity; otherwise those coordinates georeference something
           other than the world origin and applying them here would be a
           quiet lie.
        3. Nothing. The caller may fall back to a value a human supplies.
    """
    notes: list[str] = []

    rotation: float | None = None
    rotation_source: str | None = None
    world_cs_identity: bool | None = None

    contexts = _model_contexts(f)
    if not contexts:
        notes.append("no IfcGeometricRepresentationContext of type 'Model', "
                     "so the model's orientation cannot be read")
    elif len(contexts) > 1:
        notes.append(f"{len(contexts)} 'Model' representation contexts — "
                     f"which one orients the project is not something this "
                     f"stage may guess")
    else:
        ctx = contexts[0]
        rotation, rotation_source = true_north_rotation(ctx)
        wcs = getattr(ctx, "WorldCoordinateSystem", None)
        world_cs_identity = wcs is not None and _is_identity(
            ifc_placement.get_axis2placement(wcs))
        if not world_cs_identity:
            notes.append("the context's WorldCoordinateSystem is not the "
                         "identity, so world coordinates are offset from the "
                         "coordinates every other stage reads")

    anchor_wkt: str | None = None
    anchor_source: str | None = None
    anchor_elevation: float | None = None
    site_placement_identity: bool | None = None

    try:
        map_conversions = f.by_type("IfcMapConversion")
    except Exception:          # IFC2x3 has no such entity
        map_conversions = []

    sites = f.by_type("IfcSite")
    if map_conversions:
        notes.append(f"IfcMapConversion present ({len(map_conversions)}) and "
                     f"NOT applied (assumption P3): it outranks "
                     f"IfcSite.RefLatitude/RefLongitude, so no anchor is "
                     f"derived from the site while it is unread")
    elif not sites:
        notes.append("no IfcSite, so the file states no geodetic position")
    elif len(sites) > 1:
        notes.append(f"{len(sites)} IfcSite entities — which one anchors the "
                     f"world origin is not something this stage may guess")
    else:
        site = sites[0]
        lat = decimal_degrees(getattr(site, "RefLatitude", None))
        lon = decimal_degrees(getattr(site, "RefLongitude", None))
        placement = getattr(site, "ObjectPlacement", None)
        site_placement_identity = placement is None or _is_identity(
            ifc_placement.get_local_placement(placement))
        if lat is None or lon is None:
            notes.append("IfcSite carries no RefLatitude/RefLongitude")
        elif rotation is None:
            notes.append("the site is georeferenced but the model's "
                         "orientation could not be read; an anchor without an "
                         "orientation is half a georeference, so neither is "
                         "derived")
        elif not site_placement_identity:
            notes.append("IfcSite's placement is not the identity, so its "
                         "RefLatitude/RefLongitude georeference the site, not "
                         "the world origin the coordinates are in")
        elif not world_cs_identity:
            pass               # already noted above; anchor stays underived
        else:
            anchor_wkt = f"POINT ({round(lon, 7)} {round(lat, 7)})"
            anchor_source = "ifc-site-ref-lat-long"
            elev = getattr(site, "RefElevation", None)
            anchor_elevation = float(elev) if elev is not None else None

    georef = {
        "anchor_wkt": anchor_wkt,
        "anchor_source": anchor_source,
        "anchor_crs": ANCHOR_CRS if anchor_wkt else None,
        # recorded because the file states it, not because anything consumes
        # it yet: the anchor itself stays 2D, so no CRS claim is made about a
        # height nobody asked for
        "anchor_elevation_m": anchor_elevation,
        "true_north_rotation_deg": rotation,
        "true_north_source": rotation_source,
        "world_cs_identity": world_cs_identity,
        "site_placement_identity": site_placement_identity,
        "map_conversion_present": bool(map_conversions),
        "notes": notes,
    }
    if log:
        if anchor_wkt:
            log.info("georeference-derived", anchor=anchor_wkt,
                     anchor_source=anchor_source,
                     true_north_rotation_deg=rotation)
        else:
            log.warning("georeference-not-derived", assumption="P3",
                        true_north_rotation_deg=rotation, notes=notes)
    return georef


def _pset_bool(element, pset_name: str, prop_name: str) -> bool | None:
    """Read a single IfcBoolean / IfcLogical from a named property set.

    Returns True/False when the property exists and carries a value,
    None otherwise (missing pset, missing property, or null value).
    """
    for rel in getattr(element, "IsDefinedBy", []):
        if rel.is_a("IfcRelDefinesByProperties"):
            pset = rel.RelatingPropertyDefinition
            if (pset.is_a("IfcPropertySet")
                    and getattr(pset, "Name", None) == pset_name):
                for prop in pset.HasProperties:
                    if prop.Name == prop_name:
                        val = getattr(prop, "NominalValue", None)
                        return bool(val.wrappedValue) if val is not None else None
    return None


def _pset_float(element, pset_name: str, prop_name: str) -> float | None:
    """Read a single numeric value from a named property set.

    Works for IfcThermalTransmittanceMeasure, IfcReal, IfcLengthMeasure,
    and any other IFC measure type whose wrappedValue is a float.
    Returns None when the pset, the property, or its value is absent.
    """
    for rel in getattr(element, "IsDefinedBy", []):
        if rel.is_a("IfcRelDefinesByProperties"):
            pset = rel.RelatingPropertyDefinition
            if (pset.is_a("IfcPropertySet")
                    and getattr(pset, "Name", None) == pset_name):
                for prop in pset.HasProperties:
                    if prop.Name == prop_name:
                        val = getattr(prop, "NominalValue", None)
                        if val is not None:
                            try:
                                return float(val.wrappedValue)
                            except (TypeError, ValueError):
                                return None
    return None


def _pset_string(element, pset_name: str, prop_name: str) -> str | None:
    """Read a single string value from a named property set.

    Works for IfcLabel, IfcIdentifier, IfcText, and any other IFC type
    whose wrappedValue is a string. Returns None when the pset, the
    property, or its value is absent; returns None for empty strings.
    """
    for rel in getattr(element, "IsDefinedBy", []):
        if rel.is_a("IfcRelDefinesByProperties"):
            pset = rel.RelatingPropertyDefinition
            if (pset.is_a("IfcPropertySet")
                    and getattr(pset, "Name", None) == pset_name):
                for prop in pset.HasProperties:
                    if prop.Name == prop_name:
                        val = getattr(prop, "NominalValue", None)
                        if val is not None:
                            s = str(val.wrappedValue).strip()
                            return s if s else None
    return None


def _qto_float(element, qto_names: tuple[str, ...], quantity_name: str,
               scale: float = 1.0) -> tuple[float | None, str | None]:
    """Read a single numeric quantity from an IfcElementQuantity.

    IfcElementQuantity sets (Qto_*) are accessed through the same
    IfcRelDefinesByProperties relation as IfcPropertySet, but the entity
    type on the definition side is IfcElementQuantity (not IfcPropertySet),
    and individual values are IfcQuantity* entities with typed accessors
    (LengthValue, AreaValue, VolumeValue, WeightValue, CountValue).

    ``qto_names`` is tried in order; the first set that carries
    ``quantity_name`` with a value wins. ``scale`` converts the value to SI
    and must match the quantity's dimension — the file declares LENGTHUNIT,
    AREAUNIT and VOLUMEUNIT separately (Ifc4_SampleHouse: mm, m², m³), so
    an area is NOT scaled by the length factor squared.

    Returns ``(value, "SetName.QuantityName")`` or ``(None, None)``.
    """
    sets: dict[str, object] = {}
    for rel in getattr(element, "IsDefinedBy", []):
        if rel.is_a("IfcRelDefinesByProperties"):
            qto = rel.RelatingPropertyDefinition
            if qto.is_a("IfcElementQuantity"):
                sets.setdefault(getattr(qto, "Name", None), qto)
    for name in qto_names:
        qto = sets.get(name)
        if qto is None:
            continue
        for q in qto.Quantities:
            if q.Name != quantity_name:
                continue
            # try every typed accessor IFC defines
            for attr in ("LengthValue", "AreaValue", "VolumeValue",
                         "WeightValue", "CountValue", "TimeValue"):
                raw = getattr(q, attr, None)
                if raw is None:
                    continue
                try:
                    return (round(float(raw) * scale, 6),
                            f"{name}.{quantity_name}")
                except (TypeError, ValueError):
                    return None, None
    return None, None


def _material_thermal_props(mat_obj) -> dict:
    """Read thermal properties from an IfcMaterial's HasProperties sets.

    IFC attaches material-level properties through IfcMaterialProperties
    sets, which hang off IfcMaterial.HasProperties (IFC4) or
    IfcMaterial.HasRepresentation (IFC2x3 — not handled here).

    We look for the standard ``Pset_MaterialThermal`` property set and
    extract ThermalConductivity (W/(m·K)) and SpecificHeatCapacity
    (J/(kg·K)). Both are stored as IfcThermalConductivityMeasure /
    IfcSpecificHeatCapacityMeasure (dimensionless floats in SI).
    """
    result: dict = {
        "thermal_conductivity": None,       # W/(m·K)
        "specific_heat_capacity": None,     # J/(kg·K)
    }
    if mat_obj is None:
        return result
    # IFC4: IfcMaterial.HasProperties -> [IfcMaterialProperties]
    for mp_set in getattr(mat_obj, "HasProperties", []):
        if getattr(mp_set, "Name", None) != "Pset_MaterialThermal":
            continue
        for prop in getattr(mp_set, "Properties", []):
            val = getattr(prop, "NominalValue", None)
            if val is None:
                continue
            try:
                v = float(val.wrappedValue)
            except (TypeError, ValueError):
                continue
            if prop.Name == "ThermalConductivity":
                result["thermal_conductivity"] = round(v, 6)
            elif prop.Name == "SpecificHeatCapacity":
                result["specific_heat_capacity"] = round(v, 6)
    return result


def _material_layers(element, scale: float = 1.0) -> list[dict] | None:
    """Extract material layer information from an element.

    Walks IfcRelAssociatesMaterial -> IfcMaterialLayerSetUsage (or
    IfcMaterialLayerSet directly) -> IfcMaterialLayer list.

    Returns a list of dicts per layer, or None when no material layer set
    is associated. Each dict carries:
        name, material, thickness_m,
        thermal_conductivity (W/(m·K)), specific_heat_capacity (J/(kg·K))
    Thickness is scaled to metres using the same factor applied to
    coordinates. Thermal properties are read from Pset_MaterialThermal on
    each layer's IfcMaterial (v0.9).
    """
    for rel in getattr(element, "HasAssociations", []):
        if not rel.is_a("IfcRelAssociatesMaterial"):
            continue
        mat = rel.RelatingMaterial
        layer_set = None
        if mat.is_a("IfcMaterialLayerSetUsage"):
            layer_set = mat.ForLayerSet
        elif mat.is_a("IfcMaterialLayerSet"):
            layer_set = mat
        if layer_set is None:
            continue
        layers = []
        for lyr in layer_set.MaterialLayers:
            mat_obj = lyr.Material
            thermal = _material_thermal_props(mat_obj)
            layers.append({
                "name": getattr(lyr, "Name", None)
                        or (mat_obj.Name if mat_obj else None),
                "material": mat_obj.Name if mat_obj else None,
                "thickness_m": round(float(lyr.LayerThickness) * scale, 6),
                "thermal_conductivity": thermal["thermal_conductivity"],
                "specific_heat_capacity": thermal["specific_heat_capacity"],
            })
        return layers
    return None


def placement_point(e, scale: float = 1.0, log: RunLogger | None = None):
    """World coordinates [x, y, z] of an IFC product's ObjectPlacement,
    scaled to metres by `scale` and rounded to 0.1 mm; None when it has
    no placement or the placement cannot be resolved (logged, P4).
    """
    try:
        if getattr(e, "ObjectPlacement", None) is None:
            return None
        m = ifc_placement.get_local_placement(e.ObjectPlacement)
        return [round(float(v) * scale, 4)
                for v in (m[0][3], m[1][3], m[2][3])]
    except Exception as ex:
        if log:
            log.warning("placement-unresolved", assumption="P4",
                        guid=e.GlobalId, ifc_class=e.is_a(),
                        error=type(ex).__name__)
        return None


def _wall_geometry(e, scale: float = 1.0,
                   log: RunLogger | None = None) -> dict | None:
    """Extract wall axis, normal, endpoints and thickness from an IfcWall.

    Axis and normal always come from the placement matrix (local x = wall
    axis, local y = wall normal). Length and thickness are read in order:

        A. IfcExtrudedAreaSolid in the Body representation — a rectangle
           profile gives length (XDim) and thickness (YDim); otherwise the
           bounding box of a polyline profile. All FZK-Haus walls are this.
        B. The 'Axis' representation (IfcWallStandardCase) — the distance
           between its two points gives the length, when A gave none.
        C. Material layers — their summed thickness, when neither gave a
           thickness.

    Returns a dict with wall_axis, wall_normal, wall_endpoints,
    wall_thickness (all in metres, world coordinates) or None on failure.
    """
    try:
        placement = getattr(e, "ObjectPlacement", None)
        if placement is None:
            return None
        m = ifc_placement.get_local_placement(placement)
        # m is a 4×4 matrix: columns 0-2 are the rotated local axes,
        # column 3 is the translation (origin in world coords).
        # Local X = wall axis direction, Local Y = wall normal direction.
        ax_x = float(m[0][0]); ax_y = float(m[1][0])  # local X in world
        nx   = float(m[0][1]); ny   = float(m[1][1])   # local Y in world
        ox   = float(m[0][3]) * scale; oy = float(m[1][3]) * scale  # origin

        # Normalise to unit vectors (they should already be, but be safe)
        ax_len = math.hypot(ax_x, ax_y)
        n_len = math.hypot(nx, ny)
        if ax_len < 1e-12 or n_len < 1e-12:
            return None
        axis_2d = [round(ax_x / ax_len, 6), round(ax_y / ax_len, 6)]
        normal_2d = [round(nx / n_len, 6), round(ny / n_len, 6)]

        # --- Strategy A: IfcExtrudedAreaSolid in Body representation ---
        wall_length = None
        wall_thickness = None
        for rep in getattr(getattr(e, "Representation", None),
                           "Representations", []):
            if getattr(rep, "RepresentationIdentifier", None) == "Body":
                for item in getattr(rep, "Items", []):
                    if item.is_a("IfcExtrudedAreaSolid"):
                        profile = item.SweptArea
                        if profile.is_a("IfcRectangleProfileDef"):
                            # XDim = along wall axis, YDim = wall thickness
                            wall_length = round(
                                float(profile.XDim) * scale, 4)
                            wall_thickness = round(
                                float(profile.YDim) * scale, 4)
                            break
                        elif profile.is_a("IfcArbitraryClosedProfileDef"):
                            # Fallback: try to get length from outer curve
                            # bbox if it is a polyline
                            outer = getattr(profile, "OuterCurve", None)
                            if outer and outer.is_a("IfcPolyline"):
                                pts = outer.Points
                                xs = [float(p.Coordinates[0]) * scale
                                      for p in pts]
                                ys = [float(p.Coordinates[1]) * scale
                                      for p in pts]
                                wall_length = round(max(xs) - min(xs), 4)
                                wall_thickness = round(max(ys) - min(ys), 4)
                            break

        # --- Strategy B: Axis representation (IfcWallStandardCase) ---
        if wall_length is None:
            for rep in getattr(getattr(e, "Representation", None),
                               "Representations", []):
                if getattr(rep, "RepresentationIdentifier", None) == "Axis":
                    for item in getattr(rep, "Items", []):
                        if item.is_a("IfcPolyline") and len(item.Points) >= 2:
                            p0 = item.Points[0].Coordinates
                            p1 = item.Points[-1].Coordinates
                            dx = (float(p1[0]) - float(p0[0])) * scale
                            dy = (float(p1[1]) - float(p0[1])) * scale
                            wall_length = round(math.hypot(dx, dy), 4)
                            break

        # --- Strategy C: fallback from material layers total thickness ---
        if wall_thickness is None:
            layers = _material_layers(e, scale)
            if layers:
                wall_thickness = round(
                    sum(l["thickness_m"] for l in layers), 4)

        if wall_length is None:
            if log:
                log.warning("wall-geom-no-length", guid=e.GlobalId,
                            note="could not determine wall length")
            return None

        # Compute endpoints: origin + axis * [0, length]
        ep_a = [round(ox, 4), round(oy, 4)]
        ep_b = [round(ox + axis_2d[0] * wall_length, 4),
                round(oy + axis_2d[1] * wall_length, 4)]

        return {
            "wall_axis": axis_2d,
            "wall_normal": normal_2d,
            "wall_endpoints": [ep_a, ep_b],
            "wall_thickness": wall_thickness,
        }
    except Exception as ex:
        if log:
            log.warning("wall-geom-extraction-failed", guid=e.GlobalId,
                        error=type(ex).__name__, detail=str(ex))
        return None


def _curve_points(curve) -> list[tuple] | None:
    """The 2D/3D points of a polyline, or of a composite curve made of
    polylines, in the curve's own frame; None for any other curve."""
    if curve.is_a("IfcPolyline"):
        return [tuple(p.Coordinates) for p in curve.Points]
    if curve.is_a("IfcCompositeCurve"):
        out: list[tuple] = []
        for seg in curve.Segments:
            pts = _curve_points(seg.ParentCurve)
            if pts is None:
                return None
            if not seg.SameSense:
                pts = pts[::-1]
            out += pts if not out or out[-1] != pts[0] else pts[1:]
        return out
    return None


def boundary_surface(rel, scale: float) -> tuple[list | None, list, str]:
    """(outer, holes, status) of an IfcRelSpaceBoundary's connection surface
    (#51): world [x, y, z] lists in metres — the surface's points in its
    plane's frame, placed by IfcPlane.Position and then by the space's
    ObjectPlacement (the surface on the relating element is in the space's
    local coordinates), scaled by `scale` (project length unit to metres).
    status is "ok", "no-geometry" or "unsupported:<IfcType>"; only an
    IfcCurveBoundedPlane on an IfcPlane with polyline boundaries is read."""
    geometry = rel.ConnectionGeometry
    if geometry is None:
        return None, [], "no-geometry"
    if not geometry.is_a("IfcConnectionSurfaceGeometry"):
        return None, [], f"unsupported:{geometry.is_a()}"
    surface = geometry.SurfaceOnRelatingElement
    if surface is None:
        return None, [], "no-geometry"
    if not surface.is_a("IfcCurveBoundedPlane") or not surface.BasisSurface.is_a("IfcPlane"):
        return None, [], f"unsupported:{surface.is_a()}"
    space = rel.RelatingSpace
    place = ([[float(c) for c in row] for row in
              ifc_placement.get_local_placement(space.ObjectPlacement)]
             if space is not None and space.ObjectPlacement else
             [[float(i == j) for j in range(4)] for i in range(4)])
    plane = [[float(c) for c in row] for row in
             ifc_placement.get_axis2placement(surface.BasisSurface.Position)]
    m = [[sum(place[i][k] * plane[k][j] for k in range(4)) for j in range(4)]
         for i in range(4)]

    def world(points):
        out = []
        for p in points:
            q = (float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0, 1.0)
            out.append([round(sum(m[i][k] * q[k] for k in range(4)) * scale, 6)
                        for i in range(3)])
        return out

    outer = _curve_points(surface.OuterBoundary)
    if outer is None:
        return None, [], f"unsupported:{surface.OuterBoundary.is_a()}"
    holes = []
    for inner in surface.InnerBoundaries or ():
        pts = _curve_points(inner)
        if pts is None:
            return None, [], f"unsupported:{inner.is_a()}"
        holes.append(world(pts))
    return world(outer), holes, "ok"


def _opening_in_wall_position(opening_element, host_wall, host_wall_geom,
                              scale: float = 1.0,
                              log: RunLogger | None = None) -> dict | None:
    """Compute the position of an opening on its host wall surface.

    Uses the opening element's ObjectPlacement relative to the host wall's
    to find the offset along the wall axis and the opening width.

    Returns dict with opening_offset (centre along wall u), opening_width,
    and opening_edge_positions [left_u, right_u], or None on failure.
    """
    try:
        if host_wall_geom is None:
            return None
        # Get opening placement in world coordinates
        o_placement = getattr(opening_element, "ObjectPlacement", None)
        if o_placement is None:
            return None
        o_m = ifc_placement.get_local_placement(o_placement)
        o_x = float(o_m[0][3]) * scale
        o_y = float(o_m[1][3]) * scale

        # Project opening centre onto wall axis
        wall_origin = host_wall_geom["wall_endpoints"][0]
        axis = host_wall_geom["wall_axis"]
        dx = o_x - wall_origin[0]
        dy = o_y - wall_origin[1]
        offset = dx * axis[0] + dy * axis[1]  # dot product = u coordinate

        # Determine opening width: from its Representation bbox along wall axis
        opening_width = None
        for rep in getattr(getattr(opening_element, "Representation", None),
                           "Representations", []):
            for item in getattr(rep, "Items", []):
                if item.is_a("IfcExtrudedAreaSolid"):
                    profile = item.SweptArea
                    if profile.is_a("IfcRectangleProfileDef"):
                        # XDim is typically the opening width
                        opening_width = round(
                            float(profile.XDim) * scale, 4)
                        break

        if opening_width is None:
            # Fallback: try bounding box from representation
            # Use a reasonable default — this is a last resort
            opening_width = 0.0

        half_w = opening_width / 2.0
        left_u = round(offset - half_w, 4)
        right_u = round(offset + half_w, 4)

        return {
            "opening_offset": round(offset, 4),
            "opening_width": round(opening_width, 4),
            "opening_edge_positions": [left_u, right_u],
        }
    except Exception as ex:
        if log:
            log.warning("opening-position-failed",
                        guid=opening_element.GlobalId,
                        error=type(ex).__name__, detail=str(ex))
        return None


def _predefined_type(e) -> tuple[str | None, str | None]:
    """The element's PredefinedType enum value and the entity it came from.

    IFC: "The PredefinedType shall only be used, if no Ifc<X>Type is
    assigned, providing its own Ifc<X>Type.PredefinedType" — so the type
    object decides whenever it states a value, and the occurrence's own
    attribute is the fallback (P10). NOTDEFINED counts as stating nothing.
    USERDEFINED is kept as the enum value, never replaced by the free-text
    ObjectType/ElementType (which ifcopenshell.util.element.get_predefined_type
    does): free text must not be able to match a vocabulary term by accident.
    """
    for source in (ifc_element.get_type(e), e):
        value = getattr(source, "PredefinedType", None) if source else None
        if value and value != "NOTDEFINED":
            return value, source.is_a()
    return None, None


def entity_record(e, dataset: str, scale: float = 1.0,
                  log: RunLogger | None = None, *,
                  area_scale: float = 1.0,
                  volume_scale: float = 1.0) -> dict:
    """One inventory entry for an IFC product: GlobalId, kind, names,
    placement point, quantities (scaled to m, m², m³) and, for walls, the
    axis/normal/thickness geometry used by the derivation rules.
    """
    cls = e.is_a()
    kind = nc.KINDS.get(cls)
    # spatial elements carry the human name in LongName ("Schlafzimmer"),
    # Name is often just a number -> prefer LongName in the label chain
    long_name = getattr(e, "LongName", None)
    best_name = (f"{long_name} ({e.Name})" if long_name and e.Name
                 else long_name or e.Name)
    # Pset_WallCommon.IsExternal — only meaningful for walls, but read for
    # every element so the record shape stays uniform and a future slab or
    # roof variant ("Pset_SlabCommon") drops in without restructuring.
    is_external = _pset_bool(e, "Pset_WallCommon", "IsExternal") if kind == "wall" else None
    # v0.8: thermal transmittance (U-value) and material layer thicknesses.
    # Both are native IFC properties (Pset_WallCommon.ThermalTransmittance
    # and IfcMaterialLayer.LayerThickness) — no calculation needed.
    # Read for walls only; the record shape stays uniform (null for others).
    thermal_transmittance = (
        _pset_float(e, "Pset_WallCommon", "ThermalTransmittance")
        if kind == "wall" else None
    )
    material_layers = _material_layers(e, scale) if kind == "wall" else None

    # v0.9: additional properties for ontology v0.6.0 sync.
    # v1.1: quantity sets matched by candidate name; *_source records which
    # set actually answered, so build_abox's prov:wasDerivedFrom is truthful.
    # --- wall-specific ---
    # Area from {Qto_WallBaseQuantities|BaseQuantities}.NetSideArea (m²)
    area, area_source = (
        _qto_float(e, WALL_QTO_SETS, "NetSideArea", area_scale)
        if kind == "wall" else (None, None)
    )
    # ConstructionType from Pset_WallCommon.Reference (string label)
    construction_type = (
        _pset_string(e, "Pset_WallCommon", "Reference")
        if kind == "wall" else None
    )
    # --- room (IfcSpace) specific ---
    # Volume from {Qto_SpaceBaseQuantities|BaseQuantities}.NetVolume (m³)
    volume, volume_source = (
        _qto_float(e, SPACE_QTO_SETS, "NetVolume", volume_scale)
        if kind == "room" else (None, None)
    )
    # Height from {Qto_SpaceBaseQuantities|BaseQuantities}.Height (m)
    height, height_source = (
        _qto_float(e, SPACE_QTO_SETS, "Height", scale)
        if kind == "room" else (None, None)
    )
    # Floor areas from {Qto_SpaceBaseQuantities|BaseQuantities} (m²), read
    # as the file states them (P11: ArchiCAD's NetFloorArea is its reduced
    # NRF, not the IFC definition — kept, documented, not corrected)
    net_floor_area, net_floor_area_source = (
        _qto_float(e, SPACE_QTO_SETS, "NetFloorArea", area_scale)
        if kind == "room" else (None, None)
    )
    gross_floor_area, gross_floor_area_source = (
        _qto_float(e, SPACE_QTO_SETS, "GrossFloorArea", area_scale)
        if kind == "room" else (None, None)
    )

    # v1.0: wall geometry for C4–C6 distance metrics.
    # wall_axis, wall_normal (2D unit vectors), wall_endpoints (world coords),
    # wall_thickness (m). Extracted from IfcExtrudedAreaSolid, Axis
    # representation, or material-layer thickness as fallback.
    wall_geom = _wall_geometry(e, scale, log) if kind == "wall" else None
    predefined_type, predefined_type_source = _predefined_type(e)

    return {
        "guid": e.GlobalId,
        "ifc_class": cls,
        "kind": kind,
        "iri": nc.mint_ifc_iri(dataset, cls, e.GlobalId) if kind else None,
        "name": e.Name,
        "long_name": long_name,
        "object_type": getattr(e, "ObjectType", None),
        "predefined_type": predefined_type,
        "predefined_type_source": predefined_type_source,
        "label": nc.make_label(best_name, getattr(e, "ObjectType", None),
                               kind or cls, e.GlobalId),
        "placement_point": placement_point(e, scale, log),
        "is_external": is_external,
        "thermal_transmittance": thermal_transmittance,
        "material_layers": material_layers,
        "area": area,
        "area_source": area_source,
        "construction_type": construction_type,
        "volume": volume,
        "volume_source": volume_source,
        "height": height,
        "height_source": height_source,
        "net_floor_area": net_floor_area,
        "net_floor_area_source": net_floor_area_source,
        "gross_floor_area": gross_floor_area,
        "gross_floor_area_source": gross_floor_area_source,
        "wall_axis": wall_geom["wall_axis"] if wall_geom else None,
        "wall_normal": wall_geom["wall_normal"] if wall_geom else None,
        "wall_endpoints": wall_geom["wall_endpoints"] if wall_geom else None,
        "wall_thickness": wall_geom["wall_thickness"] if wall_geom else None,
    }


def sensor_candidate_record(e, container_of: dict[str, str],
                            scale: float = 1.0,
                            log: RunLogger | None = None) -> dict:
    """Raw record of a control element. No IRI, no kind, no interpretation —
    just the facts this stage is the right place to extract (normalised
    coordinates, placement chain, IFC-declared type, spatial container)."""
    return {
        "guid": e.GlobalId,
        "ifc_class": e.is_a(),
        "predefined_type": getattr(e, "PredefinedType", None),
        "name": e.Name,
        "object_type": getattr(e, "ObjectType", None),
        "tag": getattr(e, "Tag", None),
        "placement_point": placement_point(e, scale, log),
        "contained_in": container_of.get(e.GlobalId),
    }


def parse(ifc_path: Path, label: str | None = None,
          log: RunLogger | None = None) -> dict:
    """Parse one IFC file into an inventory dict (entities, relations,
    sensor candidates, georeference); writes no file. The identity is the
    IfcProject GlobalId; `label` overrides the dataset label, which names
    the cache folder and otherwise comes from the file name (see
    `dataset.label_from`)."""
    log = log or RunLogger("parse_ifc", PARSER_VERSION)
    sha = nc.file_hash(ifc_path)
    f = ifcopenshell.open(str(ifc_path))

    # --- identity (from the data) and label (for filenames) ---
    project = f.by_type("IfcProject")
    guid = project_identity(f, ifc_path)
    buildings = f.by_type("IfcBuilding")
    ds = Dataset(id=guid, label=label_from(
        ifc_path,
        building_name=buildings[0].Name if buildings else None,
        project_name=project[0].Name if project else None,
        override=label))
    dataset = ds.id

    log.info("source-opened", source_file=ifc_path.name, sha256=sha,
             ifc_schema=f.schema, dataset=ds.id, label=ds.label,
             ifc_project_guid=guid)
    check_identity(ds, sha, ifc_path.name, log=log)

    # --- length-unit normalisation: ALL coordinates emitted in metres ---
    scale = float(ifc_unit.calculate_unit_scale(f))  # source unit -> metre
    unit = length_unit(f)
    if abs(scale - 1.0) > 1e-9:
        log.warning("unit-scaled", assumption="P5", source_unit=unit,
                    scale_to_m=scale)
    else:
        log.info("unit-check", source_unit=unit, scale_to_m=scale)
    # Quantities carry their own units (IfcUnitAssignment declares AREAUNIT
    # and VOLUMEUNIT independently of LENGTHUNIT), so each gets its own scale.
    area_scale = float(ifc_unit.calculate_unit_scale(f, "AREAUNIT"))
    volume_scale = float(ifc_unit.calculate_unit_scale(f, "VOLUMEUNIT"))
    # --- georeference: read from the file, decided nowhere ---
    georef = georeference(f, log)

    # --- entities (dedupe: by_type returns subclasses too) ---
    seen: dict[str, dict] = {}
    for cls in CAPTURED:
        for e in f.by_type(cls):
            if e.GlobalId not in seen:
                seen[e.GlobalId] = entity_record(
                    e, dataset, scale, log,
                    area_scale=area_scale, volume_scale=volume_scale)
    entities = list(seen.values())

    # --- spatial container of every element (sensor candidates included) ---
    container_of: dict[str, str] = {}
    for rel in f.by_type("IfcRelContainedInSpatialStructure"):
        for el in rel.RelatedElements:
            container_of[el.GlobalId] = rel.RelatingStructure.GlobalId

    # --- sensor candidates: recorded here, interpreted by ingest_sensors ---
    sensor_candidates = [
        sensor_candidate_record(e, container_of, scale, log)
        for e in f.by_type(SENSOR_CANDIDATE_ROOT)
    ]
    candidate_guids = {c["guid"] for c in sensor_candidates}
    if sensor_candidates:
        classes: dict[str, int] = {}
        for c in sensor_candidates:
            classes[c["ifc_class"]] = classes.get(c["ifc_class"], 0) + 1
        log.info("sensor-candidates-recorded", count=len(sensor_candidates),
                 classes=classes)

    # --- uncovered IfcProduct census (never drop silently) ---
    skipped: dict[str, int] = {}
    for e in f.by_type("IfcProduct"):
        if e.GlobalId not in seen and e.GlobalId not in candidate_guids:
            skipped[e.is_a()] = skipped.get(e.is_a(), 0) + 1
    if skipped:
        log.info("uncovered-classes", assumption="P1", census=skipped)

    relations: list[dict] = []

    # spatial decomposition: Project->Site->Building->Storey->Space
    for rel in f.by_type("IfcRelAggregates"):
        parent = rel.RelatingObject
        for child in rel.RelatedObjects:
            if parent.GlobalId in seen or child.GlobalId in seen:
                relations.append({
                    "type": "aggregates",
                    "from_guid": parent.GlobalId,
                    "to_guid": child.GlobalId,
                    "ifc_rel": rel.is_a(),
                })

    # element -> spatial container
    for rel in f.by_type("IfcRelContainedInSpatialStructure"):
        container = rel.RelatingStructure
        for el in rel.RelatedElements:
            if el.GlobalId in seen:
                relations.append({
                    "type": "containedIn",
                    "from_guid": el.GlobalId,
                    "to_guid": container.GlobalId,
                    "ifc_rel": rel.is_a(),
                })

    # space boundaries (-> bot:Interface later); the connection surface
    # decides which face of a wall bounds the room (#51)
    for rel in f.by_type("IfcRelSpaceBoundary"):
        space = rel.RelatingSpace
        el = rel.RelatedBuildingElement
        outer, holes, status = boundary_surface(rel, scale)
        relations.append({
            "type": "spaceBoundary",
            "from_guid": space.GlobalId if space is not None else None,
            "to_guid": el.GlobalId if el is not None else None,
            "ifc_rel": rel.is_a(),
            "internal_or_external": rel.InternalOrExternalBoundary,
            "physical_or_virtual": rel.PhysicalOrVirtualBoundary,
            "name": rel.Name,
            "description": rel.Description,
            "surface": outer,
            "surface_holes": holes,
            "surface_status": status,
        })

    # window/door hosted in wall: RelVoids (wall->opening) + RelFills
    # (opening->filler)  =>  fills: filler -> wall  (-> bot:hasSubElement)
    # v1.0: enriched with opening position along host wall for C4 metrics.
    opening_to_host = {
        rel.RelatedOpeningElement.GlobalId: rel.RelatingBuildingElement.GlobalId
        for rel in f.by_type("IfcRelVoidsElement")
    }
    # Map opening guid -> the IfcOpeningElement itself (for position extraction)
    opening_elements = {
        rel.RelatedOpeningElement.GlobalId: rel.RelatedOpeningElement
        for rel in f.by_type("IfcRelVoidsElement")
    }
    # Pre-build wall_geom lookup from the entities we already parsed
    _wall_geom_lookup = {
        e_rec["guid"]: {
            "wall_axis": e_rec["wall_axis"],
            "wall_normal": e_rec["wall_normal"],
            "wall_endpoints": e_rec["wall_endpoints"],
            "wall_thickness": e_rec["wall_thickness"],
        }
        for e_rec in entities
        if e_rec["kind"] == "wall" and e_rec.get("wall_axis") is not None
    }
    for rel in f.by_type("IfcRelFillsElement"):
        host = opening_to_host.get(rel.RelatingOpeningElement.GlobalId)
        for filler in [rel.RelatedBuildingElement]:
            if host and filler.GlobalId in seen:
                # Compute opening position on host wall
                opening_elem = opening_elements.get(
                    rel.RelatingOpeningElement.GlobalId)
                host_wg = _wall_geom_lookup.get(host)
                pos = None
                if opening_elem is not None and host_wg is not None:
                    pos = _opening_in_wall_position(
                        opening_elem, None, host_wg, scale, log)
                fills_rec = {
                    "type": "fills",
                    "from_guid": filler.GlobalId,
                    "to_guid": host,
                    "ifc_rel": "IfcRelVoidsElement+IfcRelFillsElement",
                }
                if pos is not None:
                    fills_rec["opening_offset"] = pos["opening_offset"]
                    fills_rec["opening_width"] = pos["opening_width"]
                    fills_rec["opening_edge_positions"] = pos[
                        "opening_edge_positions"]
                relations.append(fills_rec)

    log.info("parsed", entities=len(entities), relations=len(relations),
             sensor_candidates=len(sensor_candidates))
    return {
        "meta": {
            "schema_version": SCHEMA_VERSION,
            "parser_version": PARSER_VERSION,
            "run_id": log.run_id,
            "dataset": ds.id,
            "label": ds.label,
            # Where the identity came from, recorded so it stays auditable:
            # a later dataset from CityJSON or CityGML will name a different
            # source here without anything downstream changing.
            "identity_source": "IfcProject.GlobalId",
            "ifc_project_guid": guid,
            "source_file": ifc_path.name,
            "sha256": sha,
            "ifc_schema": f.schema,
            "length_unit_source": unit,
            "length_unit_scale_to_m": scale,
            "length_unit": "METRE (normalised)",
            # v1.3: where and which way round the world origin is, as the file
            # states it. `ingest_sensors` decides what a frame makes of it.
            "georeference": georef,
            "parsed_at": datetime.datetime.now(datetime.timezone.utc)
                         .isoformat(timespec="seconds"),
            "entity_count": len(entities),
            "relation_count": len(relations),
            "sensor_candidate_count": len(sensor_candidates),
            "skipped_ifc_classes": skipped,
        },
        "entities": entities,
        "relations": relations,
        "sensor_candidates": sensor_candidates,
    }
