"""JSON installation record 2.0–2.4 -> internal sensor document 3.5.

The library's one hand-edited input (25 Sep 2026, replaces the placement
workbook). Written by hand or exported from the viewer form; validated against
the schema named by its schema_version and then turned into the document
`build_abox.add_sensor_facts` already consumes (resources/schemas/sensor-placement-3.5.json),
so nothing downstream of this module has to know the record exists.

Who says what (unchanged from the 17 Aug split, now in one file):

    IFC      -> which modelled physical devices exist and where they are
    record   -> installations, channels, site-measured physical devices,
                and virtual sensors

Rules worth stating outright:

  - A modelled device (`devices`) is named by the GlobalId of its IfcSensor
    and its position comes from the IFC; the record never overrides it, and
    a GlobalId the IFC does not have is an error. Only when the IFC gives it
    no point may the record fill one in, by measurements (record 2.2); if
    the IFC later states a point, the record's is ignored with a warning.
    A device absent from the IFC (`placed_devices`, record 2.1) carries a
    measured point instead.
  - Every sensor the IFC models becomes a placement, listed in the record or
    not: a device nobody has described yet is still in the building. It is
    reported as measuring nothing.
  - A virtual sensor has channels only and must name its feature of interest
    by GlobalId (R5). Names are not accepted: the record is plain text so
    that it can be checked without ambiguity.
  - Record 2.3: a virtual sensor may carry an installation period, and one
    sensor_id may repeat, one entry per period, when what its series is about
    changes. Periods must not overlap; repeated entries must agree on each
    quantity's series (unit, timeseries, accuracy) — only the feature of
    interest may change, because the store holds one series per (sensor,
    quantity) (decision note 20261012, §12.2).
  - Contract 3.3: every deployment (placement or virtual deployment) gets one
    collection per channel of its sensor; the collection carries the feature
    of interest, the channel only the series.
  - A date alone is normalised (R6-Q2): valid_from -> that day 00:00,
    valid_to -> the next day 00:00, so the written day is included and the
    interval stays half-open. A date-time is taken as written.
  - Units are checked, never converted.
"""

from __future__ import annotations

import datetime
import json
import math
import re
from pathlib import Path

from jsonschema import Draft202012Validator

from spo import vocabulary
from spo.dataset import Dataset
from spo.graph import naming_convention as nc
from spo.ingest import ingest_sensors as core
from spo.paths import BRICK_SENSOR_CLASSES, PLACEMENT_INPUT_SCHEMAS
from spo.provenance.run_logger import RunLogger

PLACEMENTS_JSON_VERSION = "0.5.0"   # virtual occupant reports
INPUT_SCHEMA_VERSION = "sensor-placement-input-2.4"
INPUT_SCHEMA_VERSIONS = tuple(PLACEMENT_INPUT_SCHEMAS)
BRICK_FILE = BRICK_SENSOR_CLASSES

_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Inventory entity kinds whose containment of a located sensor is asserted as
# spo:inZone: the most specific zones only (room = IfcSpace, site = IfcSite).
CONTAINER_ZONE_KINDS = {"room", "site"}


class RecordError(ValueError):
    """The installation record contradicts its schema or the IFC."""


# --- loading ----------------------------------------------------------------

def load_record(path: Path) -> dict:
    """Read an installation record (JSON) from a file, unvalidated."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_record(record: dict, name: str = "record") -> None:
    """Validate a record against the schema its schema_version names (2.0
    to 2.4); raises RecordError listing up to ten problems. Cross-field
    rules (GlobalIds, units, measurements) are checked by `to_sensor_doc`.
    """
    version = record.get("schema_version")
    if version not in INPUT_SCHEMA_VERSIONS:
        raise RecordError(f"{name}: unsupported schema_version {version!r}")
    schema = json.loads(PLACEMENT_INPUT_SCHEMAS[version].read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(record),
                    key=lambda e: list(e.path))
    if errors:
        lines = [f"  {'/'.join(map(str, e.path)) or '<root>'}: {e.message}"
                 for e in errors[:10]]
        raise RecordError(f"{name} does not match {version}:\n"
                          + "\n".join(lines))


# --- dates ------------------------------------------------------------------

def normalise_validity(valid_from: str | None, valid_to: str | None
                       ) -> tuple[str | None, str | None]:
    """Date-only values -> half-open date-time bounds (R6-Q2)."""
    def start(v):
        if v and _DATE_ONLY.match(v):
            return f"{v}T00:00:00"
        return v or None

    def end(v):
        if v and _DATE_ONLY.match(v):
            nxt = datetime.date.fromisoformat(v) + datetime.timedelta(days=1)
            return f"{nxt.isoformat()}T00:00:00"
        return v or None

    return start(valid_from), end(valid_to)


def wall_clock(v: str) -> datetime.datetime:
    """A bound as the resolver compares it (R4): the offset is dropped, not
    converted, because the store keeps the export's naive local timestamps."""
    return datetime.datetime.fromisoformat(v.replace("Z", "+00:00")) \
        .replace(tzinfo=None)


# --- conversion -------------------------------------------------------------

def _check_measured(position: dict, where: str, reference_guids: set[str],
                    problems: list[str]) -> None:
    """A measured position: finite numbers, references to IFC rooms or
    elements, unit directions, a point that satisfies every measurement to
    1 mm, and three independent directions that fix it."""
    point = position["point"]
    if not all(math.isfinite(v) for v in point):
        problems.append(f"{where}: point coordinates must be finite numbers")
    directions = []
    residuals = []
    for j, measurement in enumerate(position["measurements"]):
        mw = f"{where}/position/measurements[{j}]"
        if measurement["reference"] not in reference_guids:
            problems.append(f"{mw}: reference is not a GlobalId of a room or building element in the IFC")
        if not all(math.isfinite(v) for v in measurement["origin"] +
                   [measurement["distance"]]):
            problems.append(f"{mw}: origin and distance must be finite numbers")
        direction = measurement["direction"]
        norm = math.sqrt(sum(v * v for v in direction))
        if not math.isfinite(norm) or abs(norm - 1) > 1e-3:
            problems.append(f"{mw}: direction must be a unit vector (length {norm:.6g})")
            continue
        directions.append([v / norm for v in direction])
        residuals.append(abs(sum((point[k] - measurement["origin"][k]) *
                                 direction[k] for k in range(3)) -
                             measurement["distance"]))
    if residuals and max(residuals) > 0.001:
        problems.append(f"{where}: point does not satisfy measurements; "
                        f"worst residual {max(residuals):.6g} m (limit 0.001 m)")
    best_det = 0.0
    for a in range(len(directions)):
        for b in range(a + 1, len(directions)):
            for c in range(b + 1, len(directions)):
                u, v, w = directions[a], directions[b], directions[c]
                det = abs(u[0] * (v[1] * w[2] - v[2] * w[1]) -
                          u[1] * (v[0] * w[2] - v[2] * w[0]) +
                          u[2] * (v[0] * w[1] - v[1] * w[0]))
                best_det = max(best_det, det)
    if best_det <= 1e-3:
        problems.append(f"{where}: measurements do not fix a point "
                        f"(best direction determinant {best_det:.6g})")


def _brick_classes() -> dict:
    return json.loads(BRICK_FILE.read_text(encoding="utf-8"))["classes"]


def _unit_local(value: str) -> str:
    value = value.strip()
    if value.startswith(vocabulary.QUDT_UNIT_NS):
        return value[len(vocabulary.QUDT_UNIT_NS):]
    return value


def to_sensor_doc(record: dict | Path, inv: dict, ds: Dataset, *,
                  frame_anchor: str | None = None,
                  base_dir: Path | None = None,
                  log: RunLogger | None = None) -> dict:
    """The record, checked against the IFC's inventory, as a 3.3 document.

    `base_dir` resolves the record's relative time-series paths; it defaults
    to the record file's folder, or the working directory for a dict.
    """
    log = log or RunLogger("placements_json", PLACEMENTS_JSON_VERSION)
    if isinstance(record, (str, Path)):
        path = Path(record)
        base_dir = base_dir or path.parent
        name = path.name
        record = load_record(path)
    else:
        name = "installation record"
    base_dir = Path(base_dir or Path.cwd())
    validate_record(record, name)

    dataset = ds.id
    if inv["meta"]["dataset"] != dataset:
        raise RecordError(f"inventory is for dataset {inv['meta']['dataset']!r}, "
                          f"not {dataset!r}")
    if record["ifc_project"] != dataset:
        raise RecordError(
            f"{name} was written for IfcProject {record['ifc_project']!r}, but "
            f"the IFC loaded with it is {dataset!r} — a record describes one "
            f"building and is not applied to another")

    problems: list[str] = []
    gaps: list[dict] = []

    # --- which IFC sensors exist, and their default ids ---------------------
    candidates = inv.get("sensor_candidates", [])
    sensors = [c for c in candidates if c["ifc_class"] in core.SENSOR_IFC_CLASSES]
    by_guid = {c["guid"]: c for c in sensors}
    other_class = {c["guid"]: c["ifc_class"] for c in candidates
                   if c["ifc_class"] not in core.SENSOR_IFC_CLASSES}
    default_ids = core.device_ids(sensors)

    devices = record.get("devices", [])
    described: dict[str, dict] = {}
    for i, dev in enumerate(devices):
        guid = dev["ifc_guid"]
        where = f"devices[{i}] ({guid})"
        if guid in described:
            first_id = described[guid].get("sensor_id") or default_ids[guid]
            next_id = dev.get("sensor_id") or default_ids[guid]
            if next_id != first_id:
                problems.append(f"{where}: one IfcSensor cannot use two sensor_ids: "
                                f"{first_id!r} and {next_id!r}")
            else:
                problems.append(f"{where}: this IfcSensor is described twice")
        elif guid not in by_guid:
            if guid in other_class:
                problems.append(
                    f"{where}: is an {other_class[guid]}, not one of "
                    f"{sorted(core.SENSOR_IFC_CLASSES)}")
            else:
                problems.append(f"{where}: no sensor with this GlobalId in the IFC")
        else:
            described[guid] = dev

    sensor_id_of = {g: (described.get(g, {}).get("sensor_id") or default_ids[g])
                    for g in by_guid}
    for g, sid in sensor_id_of.items():
        if sid == g:
            ifc_name = (by_guid[g].get("name") or "").strip()
            gaps.append({
                "kind": "device-id-from-guid",
                "subject": g,
                "detail": ("this sensor has no Name" if not ifc_name else
                           f"the Name {ifc_name!r} is used by more than one "
                           f"sensor") + ", so it is identified by its "
                           "GlobalId; give sensor_id in the record to name it",
            })
    placed_devices = record.get("placed_devices", [])
    # a virtual sensor's repeated entries are its periods (record 2.3): one id
    virtual_ids = list(dict.fromkeys(v["sensor_id"]
                                     for v in record.get("virtual_sensors", [])))
    all_ids = (list(sensor_id_of.values()) +
               [v["sensor_id"] for v in placed_devices] + virtual_ids)
    dup_ids = sorted({s for s in all_ids if all_ids.count(s) > 1})
    if dup_ids:
        problems.append(f"sensor_id used more than once: {dup_ids}")
    # Graph ids are slugs: `A B` and `A-B` would become one device there.
    slugs: dict[str, set[str]] = {}
    for sid in set(all_ids):
        slugs.setdefault(nc.slugify(sid), set()).add(sid)
    clash = sorted(sorted(v) for v in slugs.values() if len(v) > 1)
    if clash:
        problems.append(f"sensor_ids that become the same graph id: {clash}")

    # --- placements: every IFC sensor ---------------------------------------
    rows = []
    for guid in sorted(by_guid, key=lambda g: sensor_id_of[g]):
        dev = described.get(guid, {})
        inst = dev.get("installation") or {}
        try:
            vf, vt = normalise_validity(inst.get("valid_from"),
                                        inst.get("valid_to"))
            bounds = [wall_clock(v) if v else None for v in (vf, vt)]
        except ValueError as ex:
            problems.append(f"{sensor_id_of[guid]}: invalid installation "
                            f"date ({ex})")
            vf = vt = None
            bounds = [None, None]
        if bounds[0] and bounds[1] and bounds[0] >= bounds[1]:
            problems.append(f"{sensor_id_of[guid]}: valid_from {vf} is not "
                            f"before valid_to {vt} (compared as wall-clock "
                            f"time, offsets dropped)")
        rows.append({"guid": guid, "sensor_id": sensor_id_of[guid],
                     "valid_from": vf, "valid_to": vt, "dev": dev})

    # LA13: measured points use the IFC project frame, like inventory points
    # and viewer meshes. The record keeps the survey constraints as evidence.
    # A reference is a room or building element: the set a feature of
    # interest may name, and the set the viewer lets the installer pick.
    reference_guids = {e["guid"] for e in inv["entities"]
                       if e.get("kind") in core.FOI_KINDS}
    # Record 2.2: an IFC sensor the IFC gives no point may carry a measured
    # one. The file still wins (S16): when the IFC states a point, the
    # record's is ignored and reported, never used — and, being unused, not
    # checked either, so a stale survey cannot stop the load.
    for row in rows:
        position = row["dev"].get("position")
        if not position:
            continue
        ifc_point = by_guid[row["guid"]].get("placement_point")
        if ifc_point:
            log.warning("record-position-ignored", sensor_id=row["sensor_id"],
                        ifc_point=ifc_point, record_point=position["point"])
            gaps.append({
                "kind": "record-position-ignored",
                "subject": row["sensor_id"],
                "detail": f"the IFC now places this sensor at {ifc_point}; the "
                          f"record's measured point {position['point']} is "
                          f"ignored — remove it from the record",
            })
        else:
            _check_measured(position, f"{row['sensor_id']} (devices, {row['guid']})",
                            reference_guids, problems)
            row["measured"] = position

    for i, dev in enumerate(placed_devices):
        sid = dev["sensor_id"]
        where = f"placed_devices[{i}] ({sid})"
        if sid in by_guid:
            problems.append(f"{where}: sensor_id is an IFC sensor GlobalId; "
                            "use devices so the model position is kept")
        _check_measured(dev["position"], where, reference_guids, problems)
        inst = dev.get("installation") or {}
        try:
            vf, vt = normalise_validity(inst.get("valid_from"), inst.get("valid_to"))
            bounds = [wall_clock(v) if v else None for v in (vf, vt)]
        except ValueError as ex:
            problems.append(f"{where}: invalid installation date ({ex})")
            vf = vt = None
            bounds = [None, None]
        if bounds[0] and bounds[1] and bounds[0] >= bounds[1]:
            problems.append(f"{where}: valid_from {vf} is not before valid_to {vt} "
                            "(compared as wall-clock time, offsets dropped)")
        rows.append({"sensor_id": sid, "valid_from": vf, "valid_to": vt,
                     "dev": dev, "placed": True})

    container_kind = {e["guid"]: e.get("kind") for e in inv["entities"]}
    placements = []
    for row, (placement_id, disambiguated) in zip(
            rows, core.mint_placement_ids(rows)):
        measured = row.get("placed", False)
        c = None if measured else by_guid[row["guid"]]
        dev = row["dev"]
        # measured: a placed device, or an IFC sensor with no IFC point
        survey = dev["position"] if measured else row.get("measured")
        pos = {"kind": "none", "asserted": [], "point": None, "zone": None}
        coordinates = survey["point"] if survey else c.get("placement_point")
        if coordinates:
            pos["point"] = {"coordinates": coordinates,
                            "frame": core.frame_id(dataset)}
            pos["asserted"].append("point")
            pos["kind"] = "point"
        if survey:
            pos["measurements"] = survey["measurements"]
        # The IFC's spatial container is asserted too (plan M1.1), but only
        # when it is the most specific zone — an IfcSpace, or the IfcSite for
        # a sensor outdoors. A storey or building container is NOT written:
        # rule L6 derives a feature of interest only from exactly one zone,
        # and a storey next to the C1 room would silence it.
        # A point measured on site decides the room (LA16): the IFC's
        # container of a sensor it could not place is not asserted beside it;
        # spo.load reports it when the derived room differs.
        container = None if survey else c.get("contained_in")
        if container and (container_kind.get(container) in CONTAINER_ZONE_KINDS
                          or not pos["point"]):
            pos["zone"] = container
            pos["asserted"].append("zone")
            if not pos["point"]:
                pos["kind"] = "zone"
        if dev and not row["valid_from"]:
            gaps.append({
                "kind": "no-installation-date",
                "subject": row["sensor_id"],
                "detail": "without valid_from a reading cannot be attributed "
                          "to this placement by time",
            })
        ref = (f"{name}#{row['sensor_id']}" if measured else
               f"{name}#{row['guid']}" if dev else
               f"{c['ifc_class']}#{row['guid']}")
        placements.append({
            "placement_id": placement_id,
            "placement_id_generated": True,
            "placement_id_disambiguated": disambiguated,
            "sensor_id": row["sensor_id"],
            "device_model": dev.get("device_model") or (c.get("object_type") if c else None),
            "label": (c.get("name") or c.get("tag")) if c else row["sensor_id"],
            "valid_from": row["valid_from"],
            "valid_to": row["valid_to"],
            "installed_by": dev.get("installed_by"),
            "notes": dev.get("notes"),
            "position": pos,
            "host_element": None,
            "source": {"origin": "json" if dev or measured else "ifc", "ref": ref},
        })

    # --- virtual deployments (record 2.3) -------------------------------------
    entries_of: dict[str, list[tuple[int, dict]]] = {}
    for i, v in enumerate(record.get("virtual_sensors", [])):
        entries_of.setdefault(v["sensor_id"], []).append((i, v))
    vrows = []
    for sid, entries in entries_of.items():
        periods = []
        for i, v in entries:
            where = f"virtual_sensors[{i}] ({sid})"
            inst = v.get("installation") or {}
            try:
                vf, vt = normalise_validity(inst.get("valid_from"),
                                            inst.get("valid_to"))
                lo, hi = [wall_clock(x) if x else None for x in (vf, vt)]
            except ValueError as ex:
                problems.append(f"{where}: invalid installation date ({ex})")
                vf = vt = lo = hi = None
            if lo and hi and lo >= hi:
                problems.append(f"{where}: valid_from {vf} is not before "
                                f"valid_to {vt} (compared as wall-clock time, "
                                f"offsets dropped)")
            if len(entries) > 1 and not vf:
                problems.append(f"{where}: {sid} has {len(entries)} periods, so "
                                f"each needs valid_from — an undated period "
                                f"cannot be told apart from the others")
            periods.append((lo, hi, where))
            vrows.append({"sensor_id": sid, "valid_from": vf, "valid_to": vt,
                          "entry": v, "index": i})
        for a in range(len(periods)):
            for b in range(a + 1, len(periods)):
                (la, ha, wa), (lb, hb, wb) = periods[a], periods[b]
                if (la is None or hb is None or la < hb) and \
                        (lb is None or ha is None or lb < ha):
                    problems.append(f"{wa} and {wb}: the periods of {sid} "
                                    f"overlap (half-open, wall-clock)")
    virtual_deployments = []
    for row, (dep_id, disambiguated) in zip(
            vrows, core.mint_placement_ids(vrows, "dep")):
        row["deployment_id"] = dep_id
        virtual_deployments.append({
            "deployment_id": dep_id,
            "deployment_id_disambiguated": disambiguated,
            "sensor_id": row["sensor_id"],
            "valid_from": row["valid_from"],
            "valid_to": row["valid_to"],
            "notes": row["entry"].get("notes"),
            "source": {"origin": "json",
                       "ref": f"{name}#virtual_sensors[{row['index']}]"},
        })

    # --- channels ------------------------------------------------------------
    brick = _brick_classes()
    foi_guids = {e["guid"] for e in inv["entities"]
                 if e.get("kind") in core.FOI_KINDS}
    channels: list[dict] = []

    def channel(sensor_id: str, ch: dict, kind: str, where: str) -> dict:
        cls = ch["sensor_type"]
        person = cls == "Occupant"
        if person:
            if kind != "Virtual" or ch.get("observes") not in vocabulary.OCCUPANT_REPORTS:
                raise RecordError(f"{where}: Occupant requires a virtual self-report property")
            if ch.get("feature_of_interest") != "Self":
                raise RecordError(f"{where}: Occupant must report about Self")
        elif "observes" in ch:
            raise RecordError(f"{where}: only Occupant selects observes explicitly")
        elif cls not in brick:
            problems.append(f"{where}: {cls!r} is not a Brick sensor class")
        token = ch["observes"] if person else vocabulary.from_brick_class(cls)
        source_unit = ch["unit"].strip()
        if token is None:
            gaps.append({
                "kind": "sensor-type-not-registered",
                "subject": f"{sensor_id} / {cls}",
                "detail": f"brick:{cls} has no entry in spo.vocabulary, so no "
                          f"observable token is known and no readings are "
                          f"attached; the statement is kept",
                "fix": "register the observable in spo-voc.ttl "
                       "(ObservableScheme, skos:notation = the Brick class)",
            })
        if person:
            if _unit_local(source_unit) != "UNITLESS":
                raise RecordError(f"{where}: Occupant requires UNITLESS")
            unit, verdict = "UNITLESS", "applicable"
        elif cls in brick:
            unit, verdict = vocabulary.check_unit(cls, source_unit)
        else:
            unit, verdict = None, None
        if verdict == "wrong-unit":
            allowed = vocabulary.allowed_units(cls)
            problems.append(
                f"{where}: {cls} is given in {source_unit!r}, which is not "
                f"among the units {allowed.source.replace('-', ' ')} allows "
                f"for it ({', '.join(sorted(allowed.units))}). Values are not "
                f"converted — re-export the column in one of them.")
        elif verdict == "unknown-unit":
            problems.append(f"{where}: {source_unit!r} is not a QUDT unit")
        elif verdict == "unchecked":
            allowed = vocabulary.allowed_units(cls)
            gaps.append({
                "kind": "unit-unchecked",
                "subject": f"{sensor_id} / {cls}",
                "detail": f"neither Brick nor QUDT states units for brick:{cls} "
                          f"(quantity {allowed.quantity or 'none'}), so "
                          f"{unit} is accepted unchecked"
                          + (f"; one link up suggests {', '.join(sorted(allowed.inferred))}"
                             if allowed.inferred else ""),
                "fix": "register the observable in spo-voc.ttl with its unit "
                       "(an exception with an assumption ID), or wait for "
                       "Brick or QUDT to state one",
            })

        accuracy = None
        acc = ch.get("accuracy")
        if acc:
            if acc.get("unit"):
                local = _unit_local(acc["unit"])
                if not vocabulary.qudt_unit_exists(local):
                    problems.append(f"{where}: accuracy unit {acc['unit']!r} "
                                    f"is not a QUDT unit")
                acc_iri = vocabulary.QUDT_UNIT_NS + local
            else:
                local = unit or _unit_local(source_unit)
                acc_iri = vocabulary.QUDT_UNIT_NS + local
            accuracy = {"value": acc["value"], "unit_iri": acc_iri}

        foi = None
        foi_raw = ch.get("feature_of_interest")
        if person:
            foi = {"asserted": "Self", "guid": None}
        elif foi_raw:
            if foi_raw not in foi_guids:
                problems.append(
                    f"{where}: feature_of_interest {foi_raw!r} is not the "
                    f"GlobalId of a room or building element of the IFC")
            foi = {"asserted": foi_raw, "guid": foi_raw}
        elif kind == "Physical" and token is not None and \
                vocabulary.resolve(token)["foi_default"] is None:
            problems.append(
                f"{where}: {cls} measures {token}, a state of a specific "
                f"element, not of the room — feature_of_interest is required")

        ts = ch.get("timeseries")
        if ts:
            source_path = str((base_dir / ts["path"]).resolve())
            sheet, column = ts.get("sheet"), ts["column"]
            ts_col = ts.get("timestamp_column")
        else:
            source_path = sheet = column = ts_col = None
            gaps.append({
                "kind": "no-source-column",
                "subject": f"{sensor_id} / {cls}",
                "detail": "no timeseries given, so no reading can be attached",
            })

        return {
            "sensor_id": sensor_id,
            "sensor_type": cls,
            "brick_iri": None if person else vocabulary.BRICK_NS + cls,
            "registered": token is not None,
            "sensor_kind": kind,
            "feature_of_interest": foi,
            "observes": token,
            "unit": unit,
            "unit_iri": (vocabulary.QUDT_UNIT_NS + unit) if unit else None,
            "source_unit": source_unit,
            "unit_verdict": verdict,
            "source_sheet": sheet,
            "source_column": column,
            "source_path": source_path,
            "timestamp_column": ts_col,
            "accuracy": accuracy,
            "series_key": f"{dataset}/{sensor_id}/{token}" if token else None,
            "notes": ch.get("notes"),
            "source": {"origin": "json", "ref": f"{name}#{where}"},
        }

    # A channel is the series (one per sensor and quantity); a collection is
    # that series within one deployment, and carries the feature of interest.
    collections: list[dict] = []
    deployments_of: dict[str, list[str]] = {}
    for p in placements:
        deployments_of.setdefault(p["sensor_id"], []).append(p["placement_id"])
    # what may differ between periods of one virtual sensor: the feature of
    # interest and free text; everything that identifies the series may not
    series_fields = ("unit", "source_unit", "source_path", "source_sheet",
                     "source_column", "timestamp_column", "accuracy")

    def add_entry(sid: str, chans: list[dict], kind: str, label: str,
                  deployment_ids: list[str]) -> None:
        seen_types = set()
        for j, ch in enumerate(chans):
            row = channel(sid, ch, kind, f"{label}/channels[{j}]")
            foi = row.pop("feature_of_interest")
            key = vocabulary.channel_key(row)
            if any(c["sensor_id"] == sid and (c["sensor_type"] == "Occupant") !=
                   (row["sensor_type"] == "Occupant") for c in channels):
                raise RecordError(f"{label}: an Occupant cannot share an ID with a Brick sensor")
            if key in seen_types:
                problems.append(f"{label}: repeated sensor_type "
                                f"{row['sensor_type']!r}")
                continue
            seen_types.add(key)
            first = next((c for c in channels if c["sensor_id"] == sid and
                          vocabulary.channel_key(c) == key), None)
            if first is None:
                channels.append(row)
            else:
                differ = [f for f in series_fields if first.get(f) != row.get(f)]
                if differ:
                    problems.append(
                        f"{label}/channels[{j}]: {sid} / {row['sensor_type']} "
                        f"differs from its earlier period in {', '.join(differ)}"
                        f" — the periods of one virtual sensor share one series; "
                        f"if the source really changed, give it a new sensor_id")
            for dep in deployment_ids:
                collections.append({"deployment_id": dep, "sensor_id": sid,
                                    "sensor_type": row["sensor_type"],
                                    "feature_of_interest": foi,
                                    **({"observes": row["observes"]} if key[1] else {})})

    for guid, dev in described.items():
        sid = sensor_id_of[guid]
        add_entry(sid, dev["channels"], "Physical", sid,
                  deployments_of.get(sid, []))
    for dev in placed_devices:
        sid = dev["sensor_id"]
        add_entry(sid, dev["channels"], "Physical", sid,
                  deployments_of.get(sid, []))
    for row in vrows:
        add_entry(row["sensor_id"], row["entry"]["channels"], "Virtual",
                  f"virtual_sensors[{row['index']}] ({row['sensor_id']})",
                  [row["deployment_id"]])

    if problems:
        raise RecordError(f"{name}:\n  " + "\n  ".join(problems))

    for p in placements:
        if not any(c["sensor_id"] == p["sensor_id"] for c in channels):
            gaps.append({
                "kind": "device-measures-nothing",
                "subject": p["sensor_id"],
                "detail": "the IFC models this device but the record gives no "
                          "channel, so no reading can be attributed to it",
            })

    frames = core.build_frame(dataset, inv, frame_anchor, log)
    if any(p["position"]["point"] for p in placements) and \
            not any(fr["anchor_wkt"] for fr in frames.values()):
        raise RecordError(
            "the IFC places sensors by coordinates but states no geodetic "
            "anchor (IfcMapConversion or IfcSite.RefLatitude/RefLongitude), "
            "and no frame_anchor fallback was given (SPO SHACL rule 3b)")

    # periods of one virtual sensor run the same channel checks: report once
    gaps = list({(g["kind"], g["subject"], g["detail"]): g for g in gaps}.values())
    n_json = sum(1 for p in placements if p["source"]["origin"] == "json")
    sources = [{"origin": "json", "ref": name, "placements": n_json,
                "channels": len(channels)}]
    if len(placements) > n_json:
        sources.append({"origin": "ifc", "ref": inv["meta"]["source_file"],
                        "placements": len(placements) - n_json, "channels": 0})

    doc = {
        "meta": {
            "schema_version": core.SCHEMA_VERSION,
            "ingest_version": PLACEMENTS_JSON_VERSION,
            "run_id": log.run_id,
            "upstream_run_id": inv["meta"].get("run_id"),
            "dataset": dataset,
            "label": ds.label,
            "ingested_at": datetime.datetime.now(datetime.timezone.utc)
                           .isoformat(timespec="seconds"),
            "sources": sources,
            "unused_placements": [],
            "gaps": gaps,
            "frames": frames,
        },
        "placements": sorted(placements, key=lambda p: p["placement_id"]),
        "virtual_deployments": sorted(virtual_deployments,
                                      key=lambda d: d["deployment_id"]),
        "channels": sorted(channels,
                           key=lambda c: (c["sensor_id"], c["sensor_type"])),
        "collections": sorted(collections,
                              key=lambda c: (c["deployment_id"], c["sensor_type"])),
    }
    core.validate_output(doc)
    log.info("placements-json", source=name, placements=len(placements),
             described=n_json, channels=len(channels), gaps=len(gaps))
    return doc
