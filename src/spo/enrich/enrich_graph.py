"""Asserted graph -> derived graph. Stage L3 of the pipeline.

Runs both derivation layers and returns their output as a SEPARATE,
in-memory graph; `spo.load` keeps it in its own named graph beside the
asserted one. That separation is the provenance mechanism: an identical
predicate (spo:inZone, say) means "the model or the record states it" in the
asserted graph and "we worked it out" in the derived graph, with no extra
tagging needed. Consumers query one or both, deliberately.

The identity the derived IRIs are minted under is the dataset's (the
IfcProject GlobalId), passed in as `Dataset`.

The meshes file is optional. Without it the logical rules still run and the
geometric ones are reported as skipped — degrading visibly rather than
pretending the derivations happened.
"""

from __future__ import annotations

import datetime
from pathlib import Path

from rdflib import Graph, Literal, Namespace
from rdflib.namespace import DCTERMS, PROV, RDF, RDFS

from spo.dataset import Dataset
from spo.enrich import derive_computed, derive_logical, derive_zones
from spo.graph.namespaces import bind_all
from spo.paths import DATA_INTERIM
from spo.provenance.run_logger import RunLogger
from spo.relations import templates as relations

ENRICH_VERSION = "0.11.0"  # v0.11: C3.5/C5/C6 measure to wall faces (#29); v0.10: C10 face distances, setbacks (#28); v0.9: occupancy layers (#26); v0.8: C3 stores distance to every room opening
                           # v0.7: L6 follows the collection's placement
                           # v0.6.1: C1 mismatch persisted as rdfs:comment
                           # v0.6: spatial-relations registry and provenance
                           # v0.5: C9 room GrossFloorArea fallback
                           # v0.4: L4/L5 element types (spo:hasElementType)
                           # v0.3: C3.5 host-wall inference, C4-C6 wall metrics
                           #       C3 fix: horizontal 2-D distance


def latest_meshes(ds: Dataset) -> Path | None:
    """Newest `*-{label}-meshes*.json` in data/interim — a FILE lookup, so it
    goes by label; the identity has no business naming files."""
    hits = sorted(DATA_INTERIM.glob(f"*-{ds.label}-meshes*.json"))
    return hits[-1] if hits else None


def latest_inventory(ds: Dataset) -> Path | None:
    """Newest `*-{label}-inventory*.json` in data/interim."""
    hits = sorted(DATA_INTERIM.glob(f"*-{ds.label}-inventory*.json"))
    return hits[-1] if hits else None


def enrich(asserted: Graph, ds: Dataset, meshes_path: Path | None,
           log: RunLogger | None = None, *,
           inventory_path: Path | None = None) -> tuple[Graph, dict]:
    """Run both derivation layers (logical rules and computed geometry) over
    `asserted` and return (derived graph, counts). The derived graph is
    separate on purpose: provenance is which graph a triple is in.
    """
    log = log or RunLogger("enrich_graph", ENRICH_VERSION)
    dataset = ds.id
    derived = Graph()
    bind_all(derived, Namespace(ds.base))
    derived.bind("dcterms", DCTERMS)
    derived.bind("prov", PROV)

    # Geometry first, logic second: rule L1 consumes spo:inZone, which rule C1
    # derives (see derive_logical's module docstring).  C3.5 derives
    # spo:onElement, which L1/L2/L3 consume — same ordering benefit.
    stats = {"asserted_triples": len(asserted)}
    if meshes_path is None:
        log.warning("no-meshes-geometric-rules-skipped", dataset=dataset,
                    assumption="E5")
        stats["computed"] = "skipped (no meshes file)"
    else:
        stats.update(derive_computed.derive(
            asserted, derived, meshes_path, dataset, log,
            inventory_path=inventory_path))
    stats.update(derive_logical.derive(asserted + derived, derived))
    stats.update(relations.derive(asserted, derived, meshes_path, inventory_path))
    # last: occupancy layers read the rooms (C1) and C2 heights (#26)
    stats.update(derive_zones.derive(asserted + derived, derived, dataset, ds.base))

    # provenance node for this derivation run
    base = Namespace(ds.base)
    node = base["derived"]
    derived.add((node, RDF.type, PROV.Entity))
    derived.add((node, RDFS.label, Literal(f"{ds.label} derived graph")))
    derived.add((node, PROV.wasDerivedFrom, base["dataset"]))
    derived.add((node, DCTERMS.identifier, Literal(log.run_id)))
    derived.add((node, PROV.generatedAtTime, Literal(
        datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))))
    derived.add((node, RDFS.comment, Literal(
        f"enrich_graph {ENRICH_VERSION}; rules "
        f"{sorted(derive_logical.RULES)} + C1-C9"
        + ("" if meshes_path is None else f"; meshes {meshes_path.name}")
        + ("" if inventory_path is None
           else f"; inventory {inventory_path.name}"))))

    stats["derived_triples"] = len(derived)
    log.info("enriched", **{k: v for k, v in stats.items()})
    return derived, stats
