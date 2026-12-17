"""Dataset identity and label — one value object, two jobs kept apart.

A dataset has two names with opposite requirements:

    id     the IRI segment. Must be stable across re-exports of the same model
           and different between models. Read from the data (IfcProject
           GlobalId), never typed by anyone, never used to find a file.
    label  the filename segment. Must be readable and is expected to change
           when someone renames a file. Derived from the IFC filename stem,
           overridable with --label, never used to mint an IRI.

Deliberately NO `__str__` returning either field: a call site that forgets to
say which one it wants produces a visibly broken value (`Dataset(id=…`) rather
than a plausible-looking wrong one. Wrong loudly beats wrong quietly here —
a mixed-up pair would still validate, still conform to SHACL, and put one
building's walls in another building's namespace.

Identity source: the IFC file, via `parse_ifc`. Nothing in this module knows
that; a CityJSON or CityGML ingest can supply an `id` from its own identifier
and everything downstream is unaffected (standard-agnostic by default).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from spo.graph import naming_convention as nc
from spo.paths import DATA_INTERIM
from spo.provenance.run_logger import RunLogger


@dataclass(frozen=True)
class Dataset:
    """What every pipeline stage takes instead of a bare dataset string."""

    id: str
    label: str

    def __post_init__(self) -> None:
        if not self.id or not str(self.id).strip():
            raise ValueError("dataset id is empty — the identity must come "
                             "from the data, never from a default")
        if not self.label or not str(self.label).strip():
            raise ValueError(f"dataset {self.id!r} has no label — a label is "
                             "needed to name its files")

    # --- the two jobs, named ---------------------------------------------

    @property
    def segment(self) -> str:
        """The IRI path segment (see `naming_convention.dataset_segment`)."""
        return nc.dataset_segment(self.id)

    @property
    def base(self) -> str:
        """ABox namespace of this dataset, e.g. `…/graph/0lY6P5Ur…/`."""
        return nc.dataset_base(self.id)

    # --- construction -----------------------------------------------------

    @classmethod
    def from_inventory(cls, inventory: dict | Path | str) -> Dataset:
        """Rebuild from what `parse_ifc` wrote down.

        This is how identity survives between processes: the stages that run
        on their own get a label on the command line, find the inventory with
        it, and read the identity back out of `meta` rather than being told
        what it is."""
        if not isinstance(inventory, dict):
            inventory = json.loads(Path(inventory).read_text(encoding="utf-8"))
        meta = inventory["meta"]
        return cls(id=meta["dataset"],
                   label=meta.get("label") or meta["dataset"])

    @classmethod
    def resolve(cls, label: str, folder: Path | None = None) -> Dataset:
        """Newest inventory carrying this label -> its identity."""
        folder = folder or DATA_INTERIM
        hits = sorted(folder.glob(f"*-{label}-inventory.json"))
        if not hits:
            raise FileNotFoundError(
                f"no inventory for label {label!r} in {folder} — run "
                f"`spo parse <file.ifc>` first; the identity of a dataset is "
                f"read from the IFC file, so it cannot be assumed here")
        return cls.from_inventory(hits[-1])


# --- label derivation -------------------------------------------------------

def label_from(ifc_path: Path, building_name: str | None = None,
               project_name: str | None = None,
               override: str | None = None) -> str:
    """Filename stem -> IfcBuilding.Name -> IfcProject.Name.

    The filename comes first because it is what the caller just typed, so they
    know what they meant by it. The names inside the file are frequently
    exporter residue: the xBIM sample carries 'Project Number', a Revit export
    carries '2018_01', and `rooms.ifc` has no IfcBuilding at all.
    """
    for candidate in (override, ifc_path.stem, building_name, project_name):
        if candidate and str(candidate).strip():
            try:
                return nc.slugify(candidate)
            except ValueError:
                continue
    raise ValueError(f"cannot derive a label from {ifc_path.name!r} — pass "
                     f"--label explicitly")


# --- collision detection ----------------------------------------------------
# The inventories already on disk ARE the register: each one records the
# identity, the label, the source file and its hash. Nothing new to maintain,
# nothing for anyone to fill in — the check reads what the pipeline wrote.

def check_identity(ds: Dataset, sha256: str, source_file: str,
                   folder: Path | None = None,
                   log: RunLogger | None = None) -> list[dict]:
    """Compare a freshly parsed identity against every earlier inventory.

    Two failure modes, treated differently because only one of them is
    certainly wrong:

    * same LABEL, different ID — hard error. File discovery works by label, so
      two buildings sharing one would interleave their artefacts silently.
    * same ID, different LABEL — warning naming both source files. Either
      someone renamed the file (fine) or two models inherited one IfcProject
      GlobalId from a shared template (not fine, and not something this
      function can tell apart).

    Same id + same label + a different hash is the DESIGNED case: a re-export.
    It is reported as such and is not a problem — that stability is the whole
    reason the identity is not the file hash.
    """
    folder = folder or DATA_INTERIM
    findings: list[dict] = []
    for path in sorted(folder.glob("*-inventory.json")):
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))["meta"]
        except (ValueError, KeyError, OSError):
            continue
        other_id = meta.get("dataset")
        other_label = meta.get("label") or other_id
        if other_id is None:
            continue
        if other_label == ds.label and other_id != ds.id:
            findings.append({
                "kind": "label-collision", "file": path.name,
                "detail": f"label {ds.label!r} already names identity "
                          f"{other_id!r} (from {meta.get('source_file')!r}); "
                          f"this file claims {ds.id!r}. Two datasets sharing "
                          f"a label would overwrite each other's artefacts — "
                          f"pass --label to give this one its own name."})
        elif other_id == ds.id and other_label != ds.label:
            findings.append({
                "kind": "identity-reused", "file": path.name,
                "detail": f"identity {ds.id!r} was already seen as label "
                          f"{other_label!r} (from {meta.get('source_file')!r}), "
                          f"now as {ds.label!r} (from {source_file!r}). Either "
                          f"the file was renamed, or two models inherited one "
                          f"IfcProject GlobalId from a shared template — the "
                          f"second would merge two buildings into one "
                          f"namespace. Check before trusting the result."})
        elif other_id == ds.id and meta.get("sha256") not in (None, sha256):
            findings.append({
                "kind": "re-export", "file": path.name,
                "detail": f"same identity, different file content "
                          f"({str(meta.get('sha256'))[:8]} -> {sha256[:8]}) — "
                          f"a re-export, which is exactly what the identity is "
                          f"chosen to survive."})

    for f in findings:
        if f["kind"] == "label-collision":
            if log:
                log.error("dataset-label-collision", assumption="N7", **f)
            raise ValueError(f"{f['detail']} (seen in {f['file']})")
        if log:
            level = log.warning if f["kind"] == "identity-reused" else log.info
            level(f"dataset-{f['kind']}", **f)
    return findings
