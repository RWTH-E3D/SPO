"""Interactive installation-record editor for one loaded IFC building."""

from __future__ import annotations

import json
import re
import tempfile
from copy import deepcopy
from html import escape
from pathlib import Path, PureWindowsPath

import anywidget
import traitlets

from spo import vocabulary
from spo.api.names import display_name
from spo.ingest import placements_json
from spo.ingest.ingest_sensors import FOI_KINDS, SENSOR_IFC_CLASSES, device_ids
from spo.paths import BRICK_SENSOR_CLASSES, VIEWER_THREE, VIEWER_WIDGET_JS
from spo.provenance.run_logger import RunLogger

_JS = VIEWER_WIDGET_JS.read_text(encoding="utf-8")
_THREE = VIEWER_THREE.read_text(encoding="utf-8")
_BRICK = json.loads(BRICK_SENSOR_CLASSES.read_text(encoding="utf-8"))["classes"]


def _esm(three_source: str | None) -> str:
    return _JS.replace("const THREE_SOURCE = null;",
                       "const THREE_SOURCE = " + json.dumps(three_source) + ";", 1)


# The retired static viewer's layer categories (archive/viewer-static-0.5),
# by inventory kind; slabs typed ROOF are drawn as roofs (L5 does the same).
_CAT_OF_KIND = {"wall": "wall", "win": "window", "door": "door", "slab": "slab",
                "roof": "roof", "room": "space", "site": "site"}


def _category(entity: dict) -> str:
    if entity.get("kind") == "slab" and \
            (entity.get("predefined_type") or "").upper() == "ROOF":
        return "roof"
    return _CAT_OF_KIND.get(entity.get("kind"), "elem")


def _storeys_of(inventory: dict) -> dict[str, str]:
    """GlobalId -> GlobalId of the storey that aggregates or contains it."""
    kind = {e["guid"]: e.get("kind") for e in inventory["entities"]}
    out = {}
    for r in inventory.get("relations", []):
        if r["type"] not in ("aggregates", "containedIn"):
            continue
        a, b = r["from_guid"], r["to_guid"]
        if kind.get(a) == "storey":
            out[b] = a
        elif kind.get(b) == "storey":
            out[a] = b
    return out


def _payload(building) -> dict:
    inv = building.inventory
    meshes = []
    if building.meshes_path and Path(building.meshes_path).exists():
        meshes = [{"guid": m["guid"], "verts": m["verts"], "faces": m["faces"]}
                  for m in json.loads(Path(building.meshes_path).read_text(
                      encoding="utf-8"))["meshes"]]
    storey_of = _storeys_of(inv)
    # the wall a window or door sits in (IfcRelFillsElement): the form measures
    # to that wall's outer face when an opening is chosen as a reference
    host_of = {r["from_guid"]: r["to_guid"] for r in inv.get("relations", [])
               if r["type"] == "fills"}
    # elements with an outer side: a bot:Interface shared with the bot:Site
    # (build_abox B8: an EXTERNAL* space boundary or Pset IsExternal; the same
    # interface rule L4 types spov:ExternalWall by). The form measures to that
    # side of an outer wall.
    guid_of_iri = {e.get("iri"): e["guid"] for e in inv["entities"] if e.get("iri")}
    outer = building.sparql(
        "PREFIX bot: <https://w3id.org/bot#> SELECT DISTINCT ?e WHERE { "
        "?if a bot:Interface ; bot:interfaceOf ?e , ?site . ?site a bot:Site . FILTER(?e != ?site) }")
    has_outer_side = {guid_of_iri.get(str(v)) for v in outer.iloc[:, 0]} if len(outer) else set()
    storeys = sorted(({"guid": e["guid"], "name": e.get("name") or e["guid"],
                       "elevation": (e.get("placement_point") or [0, 0, 0])[2]}
                      for e in inv["entities"] if e.get("kind") == "storey"),
                     key=lambda s: s["elevation"])
    site = next(({"guid": e["guid"], "name": e.get("name") or "Site"}
                 for e in inv["entities"] if e.get("kind") == "site"), None)
    has_rooms = any(e.get("kind") == "room" for e in inv["entities"])
    # every entity a feature of interest may name (ingest_sensors.FOI_KINDS),
    # plus anything that has a mesh, so the 3D view can colour and filter it
    mesh_guids = {m["guid"] for m in meshes}
    entities = {}
    for e in inv["entities"]:
        if e.get("kind") in FOI_KINDS or e["guid"] in mesh_guids:
            entities[e["guid"]] = {
                "kind": e.get("kind"), "cat": _category(e),
                # both IFC attributes, never a guess at which is readable:
                # exporters fill them differently (#45, Q38, LA56)
                "name": display_name(e),
                "storey": storey_of.get(e["guid"]),
                "host": host_of.get(e["guid"]),
                "outer": e["guid"] in has_outer_side,
                "foi": e.get("kind") in FOI_KINDS}
    sensors = []
    candidates = [c for c in inv.get("sensor_candidates", [])
                  if c["ifc_class"] in SENSOR_IFC_CLASSES]
    default_ids = device_ids(candidates)
    for c in candidates:
        token = vocabulary.from_ifc_predefined_type(c.get("predefined_type"))
        try:
            room = building.room_of(building.sensor(c["guid"]))
        except KeyError:
            room = None
        container = c.get("contained_in")
        # on the site and in no room is outdoors only when the model has
        # rooms (LA48): a file with every element on the IfcSite says nothing
        outdoors = has_rooms and site is not None and container == site["guid"]
        sensors.append({
            "guid": c["guid"], "name": c.get("name") or c["guid"],
            "sensor_id": default_ids[c["guid"]],
            "point": c.get("placement_point"),
            "predefined_type": c.get("predefined_type"),
            "brick_class": vocabulary.resolve(token)["brick"] if token else "",
            "room": room.guid if room else None,
            "storey": storey_of.get(room.guid) if room else storey_of.get(container),
            "outdoors": outdoors})
    classes = {}
    for cls, details in _BRICK.items():
        token = vocabulary.from_brick_class(cls)
        # the units Brick / QUDT (or a spo-voc exception) allow; empty means
        # none are known, and the form then offers every QUDT unit
        allowed = vocabulary.allowed_units(cls)
        # a state of one element (OpenState) has no room default
        needs_foi = token is not None and vocabulary.resolve(token)["foi_default"] is None
        # Prefer the SPO observable, which can be more specific than the Brick quantity.
        quantity = (vocabulary.resolve(token)["label"] if token else
                    re.sub(r"(?<=[a-z])(?=[A-Z])", " ",
                           (details.get("quantity") or "").split(":")[-1].replace("_", " ")))
        classes[cls] = {"quantity": quantity,
                        "label": details.get("label") or cls.replace("_", " "),
                        "units": sorted(allowed.units),
                        "aliases": dict(allowed.aliases),
                        "unit_source": allowed.source,
                        "registered": token is not None,
                        "needs_foi": needs_foi}
    return {"project": building.dataset.id, "label": building.dataset.label,
            "meshes": meshes, "sensors": sensors, "storeys": storeys,
            "site": site, "has_rooms": has_rooms, "entities": entities,
            "brick_classes": classes, "occupant_reports": vocabulary.OCCUPANT_REPORTS,
            "qudt_units": sorted(vocabulary.qudt()["units"])}


class InstallationForm(anywidget.AnyWidget):
    """Notebook and standalone HTML editor of an installation record. The
    model's geometry comes from the IFC; coordinates are measured in the form
    only for devices absent from it (record 2.1 `placed_devices`) and for IFC
    sensors it gives no point (record 2.2 `devices[].position`)."""

    _esm = _esm(_THREE)
    payload = traitlets.Dict(default_value={}).tag(sync=True)
    record = traitlets.Dict(default_value={}).tag(sync=True)

    def __init__(self, building, record: str | Path | dict | None = None, **kwargs):
        self._building = building
        self._record_path = Path(record).absolute() if isinstance(record, (str, Path)) else None
        if self._record_path:
            initial = placements_json.load_record(self._record_path)
        elif record is not None:
            initial = record
        else:
            initial = {"schema_version": placements_json.INPUT_SCHEMA_VERSION,
                       "ifc_project": building.dataset.id, "devices": [],
                       "virtual_sensors": []}
        super().__init__(payload=_payload(building), record=initial, **kwargs)
        self.on_msg(self._on_message)

    def _on_message(self, widget, content, buffers=None):
        """The form's Download button asks Python to validate first; the
        browser downloads only when the answer lists no problems."""
        kind = (content or {}).get("type")
        if kind == "record-opened":
            self._record_path = None
        elif kind in ("validate-download", "validate"):
            problems = self.validate()
            download = kind == "validate-download"
            reply = {"type": "validated", "problems": problems, "download": download}
            if download and not problems:
                reply["record"] = self._export_record()
            self.send(reply)

    def _export_record(self) -> dict:
        record = deepcopy(self.record)
        base = self._record_path.parent if self._record_path else Path.cwd()
        for collection in ("devices", "placed_devices", "virtual_sensors"):
            for sensor in record.get(collection, []):
                for channel in sensor.get("channels", []):
                    if ts := channel.get("timeseries"):
                        path = ts["path"]
                        if not (Path(path).is_absolute() or PureWindowsPath(path).is_absolute()):
                            ts["path"] = str((base / path).resolve())
        return record

    def validate(self) -> list[str]:
        """Return schema and IFC/quantity errors; an empty list means valid."""
        try:
            placements_json.validate_record(self.record)
            frames = self._building.sensor_doc.get("meta", {}).get("frames", {})
            fallback_anchor = next(
                (f.get("anchor_wkt") for f in frames.values()
                 if f.get("anchor_status") == "placeholder"), None)
            with tempfile.TemporaryDirectory(prefix="spo-form-") as log_dir:
                log = RunLogger("placements_json", placements_json.PLACEMENTS_JSON_VERSION,
                                log_dir=Path(log_dir))
                try:
                    placements_json.to_sensor_doc(
                        self.record, self._building.inventory, self._building.dataset,
                        frame_anchor=fallback_anchor,
                        base_dir=self._record_path.parent if self._record_path else Path.cwd(),
                        log=log)
                finally:
                    log.close()
        except (placements_json.RecordError, ValueError, TypeError, KeyError) as exc:
            return [line.strip() for line in str(exc).splitlines() if line.strip()]
        return []

    def export(self, path: str | Path) -> Path:
        """Write the record as JSON to `path` once it validates; raises
        RecordError listing the problems otherwise. The exported readings
        paths are absolute, resolved against the record's current base.
        """
        problems = self.validate()
        if problems:
            raise placements_json.RecordError("Invalid installation record:\n" + "\n".join(problems))
        path = Path(path)
        record = self._export_record()
        path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")
        self.record = record
        self._record_path = path.absolute()
        return path

    def to_html(self, path: str | Path) -> Path:
        """Write a single offline HTML file with the same editor and JSON download.

        Missing parent folders are created."""
        path = Path(path)
        payload = json.dumps(self.payload, ensure_ascii=False).replace("<", "\\u003c")
        record = json.dumps(self.record, ensure_ascii=False).replace("<", "\\u003c")
        js = _esm(None).replace("</script", "<\\/script")
        three = _THREE.replace("</script", "<\\/script")
        html = f'''<!doctype html><html lang="en"><meta charset="utf-8">
<title>Installation form · {escape(self._building.dataset.label)}</title>
<style>html,body{{margin:0;height:100%;font:14px system-ui;background:#edf0f3}}</style>
<div id="spo-widget"></div><script>{three}</script><script type="module">
{js}
const state={{payload:{payload},record:{record}}};
const model={{get:(key)=>state[key],set:(key,value)=>{{state[key]=value}},save_changes:()=>{{}},on:()=>{{}}}};
render({{model,el:document.getElementById('spo-widget'),standalone:true}});
</script></html>'''
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")
        return path
