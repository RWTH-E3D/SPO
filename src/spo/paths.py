"""Project paths — single source of truth.

Every module resolves data/log/schema locations from here instead of walking
`__file__` itself, and names each file it reads by one of the constants
below rather than joining a folder and a file name on its own.

Two roots:

* `RESOURCES` — what the library reads at run time and that changes only
  with a release: ontology, shapes, vocabulary, registries, JSON Schemas and
  vendored third-party extracts. It lives inside the package, so a wheel
  install carries it.
* `PROJECT_ROOT` — the checkout (`<project>/src/spo/paths.py` next to a
  `pyproject.toml`): example data, run outputs, logs, docs. In an installed
  wheel there is no checkout: `PROJECT_ROOT` and the example folders are
  None, and logs and interim outputs go to the user folder
  (`$SPO_CACHE_DIR`, else `~/.cache/spo`) instead of into site-packages.
"""

from __future__ import annotations

import os
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
RESOURCES = PACKAGE / "resources"


def user_root() -> Path:
    """The per-user folder for the cache and, outside a checkout, logs and
    interim outputs: $SPO_CACHE_DIR if set, else ~/.cache/spo. Read at call
    time, so a test or session can redirect it."""
    env = os.environ.get("SPO_CACHE_DIR")
    return Path(env) if env else Path.home() / ".cache" / "spo"


# a checkout is the src layout with its pyproject.toml; a wheel install has
# site-packages two levels up, which must never be written to
IN_CHECKOUT = (PACKAGE.parent.name == "src"
               and (PACKAGE.parents[1] / "pyproject.toml").is_file())

if IN_CHECKOUT:
    PROJECT_ROOT: Path | None = PACKAGE.parents[1]
    DATA: Path | None = PROJECT_ROOT / "data"
    DATA_RAW: Path | None = DATA / "raw"   # example inputs only (IFC, records, series)
    EXAMPLES: Path | None = PROJECT_ROOT / "examples"
    DOCS: Path | None = PROJECT_ROOT / "docs"
    DATA_INTERIM = DATA / "interim"
    DATA_PROCESSED = DATA / "processed"   # dated run outputs (forms, benchmarks)
    LOGS = PROJECT_ROOT / "logs"
    # the line's raw upstream files (Brick.ttl, qudt_*.ttl) the vendor
    # extracts are made from: the nearest `Resources/` above the checkout
    # (a worktree sits deeper), None in a clone without one
    LINE_RESOURCES: Path | None = next(
        (p / "Resources" for p in PROJECT_ROOT.parents
         if (p / "Resources").is_dir()), None)
else:
    # examples and docs are not shipped: a caller that needs them names
    # its own files, and None fails loudly instead of pointing nowhere
    PROJECT_ROOT = DATA = DATA_RAW = EXAMPLES = DOCS = LINE_RESOURCES = None
    DATA_INTERIM = user_root() / "interim"
    DATA_PROCESSED = user_root() / "processed"
    LOGS = user_root() / "logs"

# --- ontology: the SPO module itself ----------------------------------------
# One file each, fixed name. Long-lived assets, not run outputs — the version
# lives in `owl:versionInfo` and in the changelog.
ONTOLOGY = RESOURCES / "ontology"
SPO_ONTOLOGY = ONTOLOGY / "spo-ontology.ttl"
SPO_SHACL = ONTOLOGY / "spo-shacl.ttl"
SPO_VOC = ONTOLOGY / "spo-voc.ttl"

# --- registries: data the library is driven by -------------------------------
REGISTRIES = RESOURCES / "registries"
SPATIAL_RELATIONS = REGISTRIES / "spatial-relations.json"
OCCUPANCY_PROFILES = REGISTRIES / "occupancy-profiles.json"   # #26
BINDING_ROLES = REGISTRIES / "binding-roles.json"
# A registry's status queries (`query_file`) live in this folder next to it —
# the built-in registry and any copy of it alike (spatial-relations schema).
RELATION_QUERY_DIR = "relation-queries"
RELATION_QUERIES = REGISTRIES / RELATION_QUERY_DIR
PROPERTY_QUERIES = REGISTRIES / "property-queries"

# --- schemas: JSON Schema contracts (current versions only) ------------------
# Retired versions are in archive/schemas/.
SCHEMAS = RESOURCES / "schemas"
SENSOR_PLACEMENT_SCHEMAS = {
    v: SCHEMAS / f"{v}.json" for v in ("sensor-placement-3.4", "sensor-placement-3.5")}
SENSOR_PLACEMENT_SCHEMA = SENSOR_PLACEMENT_SCHEMAS["sensor-placement-3.5"]
PLACEMENT_INPUT_SCHEMAS = {
    v: SCHEMAS / f"{v}.json"
    for v in ("sensor-placement-input-2.0", "sensor-placement-input-2.1",
              "sensor-placement-input-2.2", "sensor-placement-input-2.3",
              "sensor-placement-input-2.4")}
SPATIAL_RELATIONS_SCHEMA = SCHEMAS / "spatial-relations-2.0.json"
USER_RELATIONS_SCHEMA = SCHEMAS / "user-relations-1.0.json"
OCCUPANCY_PROFILES_SCHEMA = SCHEMAS / "occupancy-profiles-1.2.json"
CALIBRATION_TASK_SCHEMA = SCHEMAS / "calibration-task-2.1.json"

# --- vendor: third-party vocabularies the library reads ----------------------
# Licences and provenance: THIRD_PARTY_NOTICES.md.
VENDOR = RESOURCES / "vendor"
# BEO v0.1.0 (27 Dec 2018, CC BY 1.0), vendored unchanged (bar line endings) from
# https://pi.pauwel.be/voc/buildingelement/ontology.ttl. build_abox reads it to
# know which predefined-type subclasses (beo:Slab-FLOOR, …) exist (B11).
BEO_ONTOLOGY = VENDOR / "beo" / "beo.ttl"
# Extracts generated by tools/extract_brick_sensors.py / extract_qudt_units.py.
BRICK_SENSOR_CLASSES = VENDOR / "brick" / "brick-sensor-classes-1.4.4.json"
QUDT_UNITS = VENDOR / "qudt" / "qudt-units-3.5.0.json"
# tools/extract_qudt_quantity_kinds.py: units QUDT declares on the kind itself
QUDT_QUANTITY_KINDS = VENDOR / "qudt" / "qudt-quantity-kinds-3.5.0.json"

# --- viewer front end: the widget's own script and vendored three.js ---------
VIEWER = PACKAGE / "viewer"
VIEWER_WIDGET_JS = VIEWER / "static" / "widget.mjs"
VIEWER_THREE = VIEWER / "vendor" / "three.min.js"
