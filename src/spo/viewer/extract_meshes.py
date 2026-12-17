"""IFC -> triangulated mesh JSON. Geometry side-channel of the SPO pipeline.

`spo.load` calls `extract()` and caches meshes.json; there is no command
line. `include_furniture` and `only` narrow or widen the classes extracted.

Output schema (versioned):
    meta   — schema_version, extractor_version, run_id, dataset, label, source file,
             sha256, unit (always metres: ifcopenshell.geom converts to SI),
             bbox (global, QA), skipped-class census, mesh/fail counts
    meshes — flat list: guid, ifc_class, verts (flat xyz, world coords,
             metres, rounded to mm), faces (flat triangle indices)

Design rules honoured:
    - identity from the data: the dataset id is IfcProject.GlobalId, read from
      this file; the label (filename stem by default) names the output file
    - world coordinates, SI metres (assumption P5 counterpart for meshes:
      the global bbox is logged so a unit mistake is visible immediately)
    - geometry lives OUTSIDE the graph (asset-store tier of the two-tier
      geometry rule); the join key to the semantic layer is the GlobalId
    - uncovered/excluded classes are counted, not silently dropped
    - resumable: checkpoints every CHECKPOINT_EVERY elements, re-run to
      continue after a timeout (same pattern as the archived rms extractor)
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom

from spo.dataset import Dataset, label_from
from spo.graph import naming_convention as nc
from spo.ingest.parse_ifc import project_identity
from spo.paths import DATA_INTERIM
from spo.provenance.run_logger import RunLogger

EXTRACTOR_VERSION = "0.2.0"  # v0.2: identity from IfcProject.GlobalId
SCHEMA_VERSION = "meshes-1.0"
CHECKPOINT_EVERY = 10

# Never meshed: voids, annotations, virtual boundaries, structural analysis
EXCLUDED_ALWAYS = {
    "IfcOpeningElement", "IfcAnnotation", "IfcVirtualElement",
    "IfcStructuralItem", "IfcGrid",
}
# Excluded by default (bulk, no semantic layer yet); --include-furniture
EXCLUDED_DEFAULT = {
    "IfcFurniture", "IfcFurnishingElement", "IfcSystemFurnitureElement",
}


def collect_products(f, include_furniture: bool, only: list[str] | None,
                     log: RunLogger):
    """All IfcProducts with a body representation, minus exclusions."""
    skipped: dict[str, int] = {}
    todo = []
    for e in f.by_type("IfcProduct"):
        cls = e.is_a()
        if e.Representation is None:
            continue
        if only and cls not in only:
            skipped[cls] = skipped.get(cls, 0) + 1
            continue
        if cls in EXCLUDED_ALWAYS or any(e.is_a(c) for c in EXCLUDED_ALWAYS):
            skipped[cls] = skipped.get(cls, 0) + 1
            continue
        if not include_furniture and (
                cls in EXCLUDED_DEFAULT
                or any(e.is_a(c) for c in EXCLUDED_DEFAULT)):
            skipped[cls] = skipped.get(cls, 0) + 1
            continue
        todo.append(e)
    if skipped:
        log.info("classes-skipped", census=skipped)
    return todo, skipped



def extract(ifc_path: Path, label: str | None = None,
            out: Path | None = None,
            include_furniture: bool = False,
            only: list[str] | None = None,
            log: RunLogger | None = None) -> tuple[Path, dict]:
    """Extract meshes from an IFC file. Returns (output_path, summary).

    `spo.load` calls this to write the mesh side-channel (meshes.json in the
    cache folder) that the derivation rules and the installation form use.
    """
    log = log or RunLogger("extract_meshes", EXTRACTOR_VERSION)
    sha = nc.file_hash(ifc_path)
    f = ifcopenshell.open(str(ifc_path))
    buildings = f.by_type("IfcBuilding")
    ds = Dataset(
        id=project_identity(f, ifc_path),
        label=label_from(ifc_path,
                         building_name=buildings[0].Name if buildings else None,
                         override=label))

    today = datetime.date.today().strftime("%Y%m%d")
    out = out or DATA_INTERIM / f"{today}-{ds.label}-meshes.json"

    log.info("start", source_file=ifc_path.name, dataset=ds.id,
             label=ds.label, sha256=sha)

    # resume support
    if out.exists():
        data = json.loads(out.read_text(encoding="utf-8"))
        if data.get("meta", {}).get("sha256") not in (None, sha):
            raise ValueError(f"{out} exists but was built from a different "
                             f"source file — remove it or pass a different -o")
        log.info("resuming", already=len(data.get("meshes", [])))
    else:
        data = {"meta": {}, "meshes": []}
    done = {m["guid"] for m in data["meshes"]}

    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)

    todo, skipped = collect_products(f, include_furniture, only, log)
    todo = [e for e in todo if e.GlobalId not in done]
    log.info("todo", n=len(todo), done=len(done))

    fails: dict[str, int] = {}
    n_since_ckpt = 0

    def checkpoint() -> None:
        bbox = [[None] * 3, [None] * 3]
        for m in data["meshes"]:
            v = m["verts"]
            for ax in range(3):
                axis = v[ax::3]
                if not axis:
                    continue
                lo, hi = min(axis), max(axis)
                if bbox[0][ax] is None or lo < bbox[0][ax]:
                    bbox[0][ax] = lo
                if bbox[1][ax] is None or hi > bbox[1][ax]:
                    bbox[1][ax] = hi
        data["meta"] = {
            "schema_version": SCHEMA_VERSION,
            "extractor_version": EXTRACTOR_VERSION,
            "run_id": log.run_id,
            "dataset": ds.id,
            "label": ds.label,
            "identity_source": "IfcProject.GlobalId",
            "source_file": ifc_path.name,
            "sha256": sha,
            "unit": "METRE (ifcopenshell.geom SI output)",
            "world_coords": True,
            "extracted_at": datetime.datetime.now(
                datetime.timezone.utc).isoformat(timespec="seconds"),
            "mesh_count": len(data["meshes"]),
            "failed": fails,
            "skipped_ifc_classes": skipped,
            "bbox_m": bbox,
        }
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data), encoding="utf-8")

    for e in todo:
        try:
            shape = ifcopenshell.geom.create_shape(settings, e)
            verts = [round(v, 3) for v in shape.geometry.verts]
            faces = list(shape.geometry.faces)
        except Exception as ex:
            fails[e.is_a()] = fails.get(e.is_a(), 0) + 1
            log.warning("mesh-failed", guid=e.GlobalId, ifc_class=e.is_a(),
                        error=type(ex).__name__)
            continue
        data["meshes"].append({"guid": e.GlobalId, "ifc_class": e.is_a(),
                               "verts": verts, "faces": faces})
        n_since_ckpt += 1
        if n_since_ckpt >= CHECKPOINT_EVERY:
            checkpoint()
            n_since_ckpt = 0

    checkpoint()
    bb = data["meta"]["bbox_m"]
    size = [round(bb[1][i] - bb[0][i], 2) if bb[0][i] is not None else None
            for i in range(3)]
    log.info("bbox", bbox=bb, size_m=size)
    if size[0] and (size[0] > 1000 or size[0] < 0.5):
        log.warning("bbox-suspicious", assumption="P5", size_m=size)
    summary = {"mesh_count": len(data["meshes"]),
               "failed": sum(fails.values()),
               "size_mb": round(out.stat().st_size / 1e6, 2),
               "bbox_size_m": size}
    log.close(status="ok", meshes=summary["mesh_count"],
              failed=summary["failed"], output=out.name,
              size_mb=summary["size_mb"])
    return out, summary
