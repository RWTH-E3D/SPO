"""SPO ABox naming convention — registries + mint functions.

Source of truth for ABox IRIs and minting patterns.
Import this module in every parser / materialisation script; never
hard-code IRI patterns elsewhere.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

# --- §1/§2 Namespace --------------------------------------------------------

# Base confirmed 16 Jul 2026 (old demo ABox on kg.need.energy/abox/ is
# grandfathered; all new minting uses this base).
ABOX_BASE = "https://kg.e3d.rwth-aachen.de/graph/"

# There is deliberately NO dataset registry here any more (removed 10 Aug
# 2026). It was a whitelist of four slugs whose `source_file`, `sha256_prefix`
# and `schema` fields had zero readers — everything real was already computed
# per run from the actual file — and it meant a new building could not be
# processed without editing this module. The identity now comes from the data
# (IfcProject.GlobalId, read by parse_ifc); see spo/dataset.py.


# --- §3 Kind abbreviation registry ------------------------------------------
# lowercase, unique, no internal underscore (underscore = separator only)

KINDS: dict[str, str] = {
    # IFC-native
    "IfcSite": "site",
    "IfcBuilding": "bldg",
    "IfcBuildingStorey": "storey",
    "IfcSpace": "room",
    "IfcWall": "wall",
    "IfcWallStandardCase": "wall",
    "IfcWindow": "win",
    "IfcDoor": "door",
    "IfcSlab": "slab",
    "IfcRoof": "roof",
    # derived / SPO-side
    "Interface": "if",
    "SensorPlacement": "plc",
    "Deployment": "dep",         # deployment of a virtual sensor (no position)
    "PlacementDistance": "dsm",
    "Sensor": "sensor",
    "ObservationCollection": "obscoll",
    "ObservableProperty": "prop",
    "FunctionalZone": "fz",      # was "dz" (DerivedZone era), never minted
    "LocalReferenceFrame": "frame",
    "Geometry": "geom",          # geo:Geometry node of a placement
    "FrameAnchor": "anchor",     # geodetic anchor of a reference frame
    "Observation": "obs",        # algorithm write-back (sosa:Observation)
    "Run": "run",                # one framework run (prov:Activity)
    "Procedure": "proc",         # versioned algorithm (sosa:usedProcedure)
    "SystemCapability": "cap",   # ssn-system capability of a channel sensor
    "Accuracy": "acc",           # ssn-system:Accuracy of a channel sensor
    "QuantityValue": "qv",       # qudt:QuantityValue node of a stated value
    "Agent": "agent",            # prov:SoftwareAgent
}

# --- §4 IFC-native minting ---------------------------------------------------

_GUID_SAFE = re.compile(r"^[0-9A-Za-z_\-]{22}$")


def guid_to_iri_form(global_id: str) -> str:
    """IFC GlobalId -> IRI-safe form ($ -> -). Bijective."""
    out = global_id.replace("$", "-")
    if not _GUID_SAFE.match(out):
        raise ValueError(f"not a valid IFC GlobalId: {global_id!r}")
    return out


_GUID_SHAPED = re.compile(r"^[0-9A-Za-z_$\-]{22}$")


def dataset_segment(dataset: str) -> str:
    """Dataset identity -> IRI path segment.

    The identity is an IfcProject GlobalId, whose alphabet includes '$'. That
    is legal in an IRI but not in a Turtle prefixed name, so it goes through
    the same bijective transform as entity GUIDs. Anything not GlobalId-shaped
    (a test fixture id, say) is slugified instead. Idempotent, so passing an
    already-converted segment back in is harmless.
    """
    if _GUID_SHAPED.match(str(dataset)):
        return guid_to_iri_form(str(dataset))
    return slugify(dataset)


def dataset_base(dataset: str) -> str:
    """ABox namespace of one dataset: `{ABOX_BASE}{segment}/`."""
    return f"{ABOX_BASE}{dataset_segment(dataset)}/"


def mint_ifc_iri(dataset: str, ifc_class: str, global_id: str) -> str:
    """{base}{ds}/{kind}_{GlobalId'} for IFC-native entities."""
    kind = KINDS[ifc_class]
    return f"{dataset_base(dataset)}{kind}_{guid_to_iri_form(global_id)}"


# --- §4b Asserted non-IFC minting --------------------------------------------
# Entities asserted outside the IFC file — sensors, placements, reference
# frames, observable properties — carry a user-supplied local identifier
# rather than a GlobalId. Local ids live in the sensor-placement JSON
# (archive/schemas/sensor-placement-3.0.json); IRIs are minted here and nowhere else.

_SLUG_UNSAFE = re.compile(r"[^0-9A-Za-z_\-]+")


def slugify(value: str) -> str:
    """Free-form local identifier -> IRI-safe slug ([0-9a-z_-], lowercase)."""
    s = _SLUG_UNSAFE.sub("-", str(value).strip()).strip("-").lower()
    if not s:
        raise ValueError(f"cannot slugify {value!r}")
    return s


def mint_local_iri(dataset: str, kind: str, local: str) -> str:
    """{base}{ds}/{kind}_{slug} for asserted non-IFC entities.

    `kind` is a KINDS key, e.g. 'Sensor', 'SensorPlacement',
    'LocalReferenceFrame', 'ObservableProperty'.
    """
    return f"{dataset_base(dataset)}{KINDS[kind]}_{slugify(local)}"


# --- §5 Derived-entity minting -----------------------------------------------
# IRI = f(kind, ordered participant IDs). Deterministic => idempotent re-runs.
# Templates: participant order is FIXED per kind (documented in the note).

DERIVED_TEMPLATES: dict[str, str] = {
    "if": "if_{elem}_{zone}",          # zone = zone local-id or 'ext'
    "dsm": "dsm_{plc}_{tag}",
    "plc": "plc_{sensor}_{date}",      # date: sosa:startTime (YYYYMMDD);
                                       # fallback first-observation date (flag in prov)
    "dep": "dep_{sensor}_{date}",      # virtual sensor's deployment, same rule
    "obscoll": "obscoll_{sensor}_{prop}",
    # occupancy layer (#26): one per profile x version x room x layer
    "fz": "fz_{profile}_{version}_{room}_{layer}",
    "act": "act_{method}_{profile}_{version}",   # the activity that made them
    # derived fabric property (C7/C8): one node per (element, kind); its
    # state is keyed by the rule too, so a later second source becomes a
    # second state on the same property instead of a second property
    "prop": "prop_{elem}_{pkind}",
    "pstate": "pstate_{elem}_{pkind}_{rule}",
}

MAX_LOCAL_NAME = 64  # above this, hash the tuple (§5)


def mint_derived_iri(dataset: str, kind: str, **participants: str) -> str:
    """IRI of a derived node of `kind`, built from DERIVED_TEMPLATES and the
    participants' local names, so the same derivation always gets the same
    IRI. A local name longer than MAX_LOCAL_NAME becomes `<kind>_<hash>`;
    the full participant tuple then goes to dcterms:identifier.
    """
    local = DERIVED_TEMPLATES[kind].format(**participants)
    if len(local) > MAX_LOCAL_NAME:
        digest = hashlib.sha256(local.encode()).hexdigest()[:8]
        local = f"{kind}_{digest}"  # full tuple goes to dcterms:identifier
    return f"{dataset_base(dataset)}{local}"


# --- §2 ingest hash ------------------------------------------------------------

def file_hash(path: str | Path) -> str:
    """Full SHA-256 (hex) of a source file, recorded at ingest as its
    provenance. The dataset id is the IfcProject GlobalId, not this hash."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --- §7 label fallback chain ---------------------------------------------------

def make_label(ifc_name: str | None, object_type: str | None,
               kind: str, global_id: str) -> str | None:
    """Name -> ObjectType -> '{kind} {last6 of GUID}' -> None.
    Labels are convenience only; None must never break the pipeline."""
    if ifc_name and ifc_name.strip():
        return ifc_name.strip()
    if object_type and object_type.strip():
        return object_type.strip()
    if global_id:
        return f"{kind} {global_id[-6:]}"
    return None

