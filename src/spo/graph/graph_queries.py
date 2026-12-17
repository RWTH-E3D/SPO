"""Reusable SPARQL-level helpers for reading the SPO knowledge graph.

Shared by sufficiency and the library API — anything that resolves an IRI
fragment or traverses a fixed graph pattern belongs here.
"""

from __future__ import annotations

from rdflib import Graph
from rdflib.namespace import DCTERMS


def property_token(prop_iri: str) -> str:
    """`…/prop_co2concentration` -> the registry token, case-insensitively."""
    local = str(prop_iri).rsplit("/", 1)[-1]
    slug = local.split("_", 1)[-1].lower()
    from spo import vocabulary
    for token in vocabulary.OBSERVABLE_TOKENS:
        if token.lower() == slug:
            return token
    return slug


def guid_of(graph: Graph, node) -> str | None:
    """The node's first dcterms:identifier (its IFC GlobalId), or None."""
    return next((str(v) for v in graph.objects(node, DCTERMS.identifier)), None)
