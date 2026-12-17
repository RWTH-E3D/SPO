"""SHACL validation of the asserted + derived graphs. Stage L3b.

Consistency, not sufficiency: this answers "is what we built well-formed
against the SPO shapes", while `sufficiency.py` answers the different question
"is there enough here to run a given task". Both must pass before an algorithm
sees anything, and they fail for different reasons.

Shapes, ontology and vocabulary default to the single SPO module files named
in `spo.paths` (`resources/ontology/spo-shacl.ttl`, `resources/ontology/spo-ontology.ttl`,
`resources/ontology/spo-voc.ttl`); the parameters exist to point a check at a variant,
not to pick between copies.

The vocabulary is not optional the way the ontology is: shapes like rule 4c2
and rule 8 require an ABox value (e.g. `spov:HeightAboveFloor`) to already be
typed `skos:Concept`, and that triple lives in spo-voc.ttl, not the ontology
or the ABox itself. Without it every such shape fails on a class it never
actually violated.

`validate_graph(graph)` checks an in-memory graph (what `spo.load` does);
`validate(paths, shapes)` checks graph files. Both return
(conforms, report text, report graph); `spo.load` refuses a non-conforming
graph when `strict`.
"""

from __future__ import annotations

from pathlib import Path

from pyshacl import validate as shacl_validate
from rdflib import Graph, Namespace

from spo.paths import SPO_ONTOLOGY, SPO_SHACL, SPO_VOC
from spo.provenance.run_logger import RunLogger

SH = Namespace("http://www.w3.org/ns/shacl#")

VALIDATE_VERSION = "0.4.0"   # v0.4: sh:Warning results pass (rule 9b), reported
                             # v0.3: spo-voc.ttl loaded (skos:Concept typing)


def validate(graphs: list[Path], shapes: Path, ontology: Path | None = None,
             vocab: Path | None = SPO_VOC,
             log: RunLogger | None = None) -> tuple[bool, str, Graph]:
    """Validate graph FILES (kept for callers that hold paths)."""
    data = Graph()
    for p in graphs:
        data.parse(p)
    return validate_graph(data, shapes, ontology, vocab, log)


def validate_graph(data: Graph, shapes: Path = SPO_SHACL,
                   ontology: Path | None = SPO_ONTOLOGY,
                   vocab: Path | None = SPO_VOC,
                   log: RunLogger | None = None) -> tuple[bool, str, Graph]:
    """Validate an in-memory graph (M1.2). `data` is copied, never mutated:
    the ontology and vocabulary are added to the copy only."""
    data = data + Graph()
    if ontology is not None:
        # ontology axioms are needed for shapes that target inferred classes
        data.parse(ontology)
    if vocab is not None:
        # spov: concept typing (skos:Concept) that class-constraint shapes
        # (e.g. rule 4c2, rule 8) check ABox values against
        data.parse(vocab)
    shapes_graph = Graph().parse(shapes)
    # allow_warnings: a graph whose only results are sh:Warning conforms
    # (rule 9b reports a number without a unit, it does not reject the
    # file); the warnings stay in the report — see `warning_messages`
    conforms, report_graph, report_text = shacl_validate(
        data, shacl_graph=shapes_graph, advanced=True, inference="none",
        allow_warnings=True)
    if log:
        log.info("shacl", conforms=conforms, data_triples=len(data),
                 shapes=shapes.name,
                 ontology=ontology.name if ontology else None,
                 vocab=vocab.name if vocab else None)
        if not conforms:
            log.error("shacl-violations", report=report_text[:2000])
        for msg in warning_messages(report_graph):
            log.warning("shacl-warning", message=msg)
    return conforms, report_text, report_graph


def warning_messages(report_graph: Graph) -> list[str]:
    """One line per sh:Warning result of a validation report: the focus
    node, the offending value when there is one, and the message."""
    out = []
    for r in report_graph.subjects(SH.resultSeverity, SH.Warning):
        focus = report_graph.value(r, SH.focusNode)
        value = report_graph.value(r, SH.value)
        msg = report_graph.value(r, SH.resultMessage)
        out.append(f"{focus}" + (f" ({value})" if value is not None else "")
                   + f": {msg}")
    return sorted(out)
