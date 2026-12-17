"""Sensor-placement helpers shared by the JSON installation record route.

Since the library refactor (M0.5, 25 Sep 2026) the only producer of the
internal sensor document (resources/schemas/sensor-placement-3.5.json) is
`spo.ingest.placements_json`: positions of modelled sensors from the IFC;
measured positions of devices absent from the IFC (record 2.1
`placed_devices`), installations and channels from the JSON record. The
workbook adapter, the CLI and the IFC-only adapter that used to live here
are gone; what remains are the pieces that route reuses —
the frame (georeferenced from the IFC, with a fallback anchor), device ids,
placement-id minting, and the output contract check.

Rules unchanged from the workbook era:

  - Nothing derivable is accepted (spo:inZone, distances, … are enrich's job).
  - A placement is one installation of one DEVICE; channels say what it
    measures.
  - placement_id is minted, never asked for; IRIs are minted only in
    build_abox via naming_convention.
  - Units are checked, never converted.
"""

from __future__ import annotations

import json

from jsonschema import Draft202012Validator

from spo import vocabulary
from spo.graph import naming_convention as nc
from spo.paths import SENSOR_PLACEMENT_SCHEMA, SENSOR_PLACEMENT_SCHEMAS
from spo.provenance.run_logger import RunLogger

INGEST_VERSION = "0.7.0"   # v0.3: source columns + units, minted placement ids,
                           #       GlobalId as the IFC sensor_id
                           # v0.4: frame georeferenced from the IFC; the CLI
                           #       anchor demoted to a fallback
                           # v0.5: sensor_kind (physical | virtual) and
                           #       feature_of_interest per channel (input 1.1)
                           # v0.6: helpers only (M0.5); JSON record route owns it
                           # v0.7: contract 3.3 — virtual deployments and
                           #       one collection per (deployment, channel)
SCHEMA_VERSION = "sensor-placement-3.5"
SCHEMA_FILE = SENSOR_PLACEMENT_SCHEMA

# Entity kinds a feature of interest may name: a zone or a building element.
FOI_KINDS = {"site", "bldg", "storey", "room",
             "wall", "win", "door", "slab", "roof"}

# Of the control elements parse_ifc records, these are sensors. The rest
# (actuators, alarms, controllers) are reported and skipped, not guessed at.
SENSOR_IFC_CLASSES = {"IfcSensor", "IfcFlowInstrument"}




# --- frame -----------------------------------------------------------------

def frame_id(dataset: str) -> str:
    """Default frame name. The `frame_` prefix comes from naming_convention
    when the IRI is minted, so it must not be repeated here."""
    return dataset


def build_frame(dataset: str, inv: dict | None, anchor: str | None,
                log: RunLogger | None = None) -> dict:
    """One frame per dataset, georeferenced from the IFC where it can be.

    Precedence (20 Aug 2026): what the FILE says beats what the command
    line says. `parse_ifc` reads the anchor and the true-north rotation out of
    the model and puts them in `inventory.meta.georeference`; when they are
    there, they are used, and a `--frame-anchor` passed alongside is ignored
    with a warning naming both values. The reverse order was the original
    plan (6 Aug) and is what this change overturns: the FZK anchor typed on
    the command line for two months sat 1.09 km from what the file itself
    states, and a rule that lets the hand-typed value win is a rule that hides
    exactly that.

    `axis_convention` is gone with schema 3.0. It was a free-text string
    restating what IFC already fixes (right-handed, z-up) and, in its own
    documented example, claimed an orientation ('x-north') that no file has to
    honour. Orientation is now a number with a defined sign:
    `true_north_rotation_deg`.
    """
    geo = (inv or {}).get("meta", {}).get("georeference") or {}
    derived = geo.get("anchor_wkt")

    if derived:
        if anchor and anchor != derived:
            (log.warning if log else lambda *a, **k: None)(
                "cli-anchor-ignored", assumption="S16",
                ifc_anchor=derived, cli_anchor=anchor,
                source=geo.get("anchor_source"))
        anchor_wkt, status = derived, "georeferenced"
        source = geo.get("anchor_source")
    else:
        anchor_wkt = anchor
        status = "placeholder" if anchor else "unset"
        source = "user-supplied" if anchor else None

    return {
        frame_id(dataset): {
            # clockwise degrees from +Y to true north; null when no IFC stood
            # behind this run, because nothing else can state it (S16)
            "true_north_rotation_deg": geo.get("true_north_rotation_deg"),
            "length_unit": "m",
            "anchor_wkt": anchor_wkt,
            "anchor_status": status,
            "anchor_source": source,
        }
    }


def mint_placement_ids(rows: list[dict], kind: str = "plc"
                       ) -> list[tuple[str, bool]]:
    """`{kind}_{sensor}_{YYYYMMDD}` per row, disambiguated where it has to be.

    `kind` is `plc` for a placement, `dep` for a virtual sensor's deployment
    (contract 3.3); both follow the same rule.

    The record does not ask for a placement_id — nobody writes one down on
    site. That removes the provider's escape hatch for assumption N6 (the same
    device reinstalled on the same day), so the framework breaks the tie
    itself: an ordinal in input row order. Deterministic while the rows keep
    their order, which is why each result says whether it was disambiguated
    (the bool) instead of quietly carrying a number nobody knows the origin
    of.

    A row with no installation date gets a date-less id (`{kind}_{sensor}`).
    This function reports nothing; `placements_json` records the missing
    date as a gap.
    """
    minted: list[tuple[str, bool]] = []
    seen: dict[str, int] = {}
    for row in rows:
        sensor = nc.slugify(str(row["sensor_id"]))
        valid_from = (row.get("valid_from") or "").strip()
        if valid_from:
            base = nc.DERIVED_TEMPLATES[kind].format(
                sensor=sensor, date=valid_from[:10].replace("-", ""))
        else:
            base = f"{kind}_{sensor}"
        seen[base] = seen.get(base, 0) + 1
        if seen[base] == 1:
            minted.append((base, False))
        else:
            minted.append((f"{base}-{seen[base]}", True))
    return minted


# --- sensors embedded in the IFC --------------------------------------------

def device_ids(sensors: list[dict]) -> dict[str, str]:
    """GlobalId -> the id this device carries in the graph.

    This is the DEFAULT `sensor_id` of a modelled sensor; a record entry
    finds its sensor by `ifc_guid` and may give its own `sensor_id`.
    `Name` wins when it is present and unique across the file's sensors,
    because the id ends up in store keys and column mappings people read and
    write: a GlobalId is not that string — nobody types 22 base64
    characters into a spreadsheet.

    GlobalId stays the fallback and the tie-breaker, for the reason S10 gives:
    of the four identifiers an IfcSensor carries it is the only one the schema
    makes mandatory AND unique, and what an exporter puts in Name or Tag varies
    wildly ('Basiswand:…:2497044' in one file, a second GUID in another). So a
    missing Name degrades to the GlobalId, and a DUPLICATED Name degrades too —
    silently merging two devices into one would be worse than an id nobody
    wants to type.
    """
    counts: dict[str, int] = {}
    for c in sensors:
        name = (c.get("name") or "").strip()
        if name:
            counts[name] = counts.get(name, 0) + 1
    ids = {}
    for c in sensors:
        name = (c.get("name") or "").strip()
        ids[c["guid"]] = name if name and counts[name] == 1 else c["guid"]
    return ids


# --- assembly + contract check ----------------------------------------------

def validate_output(doc: dict) -> None:
    """Validate an internal sensor document against
    resources/schemas/sensor-placement-3.5.json; raises ValueError with the first ten
    problems.
    """
    version = doc.get("meta", {}).get("schema_version")
    schema_file = SENSOR_PLACEMENT_SCHEMAS.get(version, SCHEMA_FILE)
    schema = json.loads(schema_file.read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(doc),
                    key=lambda e: list(e.path))
    if errors:
        lines = [f"  {'/'.join(map(str, e.path)) or '<root>'}: {e.message}"
                 for e in errors[:10]]
        raise ValueError(f"{SCHEMA_VERSION} validation failed:\n"
                         + "\n".join(lines))

    ids = ([p["placement_id"] for p in doc["placements"]] +
           [d["deployment_id"] for d in doc["virtual_deployments"]])
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise ValueError(
            f"duplicate placement_id: {dupes}. Ids are minted, and the minter "
            f"disambiguates same-day reinstallations, so this means the same "
            f"device was produced twice — most likely one sensor_id is used "
            f"for two entries of the installation record.")

    # One export column cannot be two quantities. Checked here, on the
    # internal document, rather than in the record's input schema.
    # 3.2: the export file is part of the column's identity — two files may
    # both have a column called `temp`.
    columns = [(c.get("source_path"), c["source_sheet"], c["source_column"])
               for c in doc["channels"] if c["source_column"]]
    clash = sorted({c for c in columns if columns.count(c) > 1})
    if clash:
        raise ValueError(f"two channels name the same export column: {clash}")

    keys = [c["series_key"] for c in doc["channels"] if c["series_key"]]
    key_dupes = sorted({k for k in keys if keys.count(k) > 1})
    if key_dupes:
        raise ValueError(
            f"two channels would share the store key {key_dupes} — the same "
            f"device cannot measure the same quantity twice. If the export "
            f"has two columns for it (a raw and a corrected one, say), "
            f"register only the one to be used.")

    frames = set(doc["meta"]["frames"])
    for p in doc["placements"]:
        point = p["position"].get("point")
        if point and point["frame"] not in frames:
            raise ValueError(f"{p['placement_id']}: unknown frame "
                             f"{point['frame']!r} (declared: {sorted(frames)})")

    # 3.3: a channel is a series, one per (sensor, quantity)
    pairs = [(c["sensor_id"], vocabulary.channel_key(c)) for c in doc["channels"]]
    pair_dupes = sorted({p for p in pairs if pairs.count(p) > 1})
    if pair_dupes:
        raise ValueError(f"repeated (sensor_id, sensor_type): {pair_dupes}")
    sensor_of = {p["placement_id"]: p["sensor_id"] for p in doc["placements"]}
    sensor_of.update({d["deployment_id"]: d["sensor_id"]
                      for d in doc["virtual_deployments"]})
    expected = {(dep, sid, typ) for dep, sid in sensor_of.items()
                for s, typ in pairs if s == sid}
    got = [(c["deployment_id"], c["sensor_id"], vocabulary.channel_key(c))
           for c in doc["collections"]]
    if len(got) != len(set(got)) or set(got) != expected:
        raise ValueError(
            "collections must be exactly one per (deployment, channel of its "
            f"sensor); missing {sorted(expected - set(got))[:5]}, unexpected "
            f"{sorted(set(got) - expected)[:5]}")

    placed = {p["sensor_id"] for p in doc["placements"]}
    orphans = sorted({c["sensor_id"] for c in doc["channels"]
                      if c["sensor_kind"] == "Physical"} - placed)
    if orphans:
        raise ValueError(f"channels for physical devices with no placement: "
                         f"{orphans}")
    virtual = {c["sensor_id"] for c in doc["channels"]
               if c["sensor_kind"] == "Virtual"}
    undeployed = sorted(virtual - {d["sensor_id"] for d in doc["virtual_deployments"]})
    if undeployed:
        raise ValueError(f"virtual sensors with no deployment: {undeployed}")
    virtual_placed = sorted(virtual & placed)
    if virtual_placed:
        raise ValueError(
            f"sensors declared virtual but placed: {virtual_placed} — most "
            f"likely the IFC models them as physical devices; a sensor with "
            f"an installation is physical")
