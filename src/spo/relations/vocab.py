"""The closed vocabulary that declared relations are written in (decision
note 20261012 §15): hops, attributes, classes and concepts, all generated
from the committed ontology files — nothing is registered in Python.

* **Hops** are the object properties `spo-ontology.ttl` declares (SPO's own
  and the reused BOT/SOSA/SSN ones), named by the snake case of their local
  name: `spo:inZone` -> `in_zone`, `bot:adjacentZone` -> `adjacent_zone`.
  A hop stands for the property and all its sub-properties
  (`rdfs:subPropertyOf`, transitively), so `contains_zone` matches
  bot:hasStorey and bot:hasSpace without a reasoner.
* **Attributes** are the object properties whose range is skos:Concept
  (`has_element_type`, `has_distance_type`, …); their values are the
  concepts of `spo-voc.ttl`.
* **Classes** are those declared in `spo-ontology.ttl` and `beo.ttl`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from rdflib import Graph, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS

from spo.graph.namespaces import PREFIXES
from spo.paths import BEO_ONTOLOGY, SPO_ONTOLOGY, SPO_VOC


@dataclass(frozen=True)
class Vocabulary:
    """hops: name -> the property IRIs it matches (itself first, then its
    sub-properties); attributes: name -> property IRI; classes and concepts:
    the declared IRIs; concept_schemes: concept -> its skos:inScheme schemes;
    labels: concept -> skos:prefLabel."""
    hops: dict[str, tuple[URIRef, ...]]
    attributes: dict[str, URIRef]
    classes: frozenset[URIRef]
    concepts: frozenset[URIRef]
    concept_schemes: dict[URIRef, frozenset[URIRef]]
    labels: dict[URIRef, str]
    # distance types narrower than spov:ZoneReferencedDistance: one value per
    # placement, so usable in numeric filters (#26)
    zone_distances: frozenset = frozenset()


def snake(local: str) -> str:
    """`adjacentZone` -> `adjacent_zone`."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", local).lower()


def _local(iri: URIRef) -> str:
    return re.split(r"[#/]", str(iri))[-1]


def curie(iri: URIRef) -> str:
    """`https://w3id.org/bot#Space` -> `bot:Space` with the shared PREFIXES;
    the full IRI in angle brackets when no prefix fits."""
    best = max((p for p, ns in PREFIXES.items() if str(iri).startswith(str(ns))),
               key=lambda p: len(str(PREFIXES[p])), default=None)
    if best is None:
        return f"<{iri}>"
    return f"{best}:{str(iri)[len(str(PREFIXES[best])):]}"


def sources() -> tuple[bytes, bytes, bytes]:
    """The bytes the vocabulary is generated from: spo-ontology.ttl,
    beo.ttl and spo-voc.ttl. Callers that cache anything compiled against
    the vocabulary key on these, so an edited ontology is never stale."""
    return SPO_ONTOLOGY.read_bytes(), BEO_ONTOLOGY.read_bytes(), SPO_VOC.read_bytes()


def load_vocabulary() -> Vocabulary:
    """The vocabulary generated from the current ontology files (cached
    per their content)."""
    return _vocabulary(*sources())


@lru_cache(maxsize=4)
def _vocabulary(onto_ttl: bytes, beo_ttl: bytes, voc_ttl: bytes) -> Vocabulary:
    """Parse the ontology, BEO and the SKOS vocabulary and build the hop,
    attribute, class and concept vocabularies. Two properties whose snake
    names collide are an error, never a silent choice."""
    onto = Graph().parse(data=onto_ttl, format="turtle")
    beo = Graph().parse(data=beo_ttl, format="turtle")
    voc = Graph().parse(data=voc_ttl, format="turtle")

    props = sorted(set(onto.subjects(RDF.type, OWL.ObjectProperty)), key=str)
    names: dict[str, URIRef] = {}
    for p in props:
        name = snake(_local(p))
        if name in names and names[name] != p:
            raise ValueError(f"hop name {name!r} names both {names[name]} and {p}")
        names[name] = p

    def subs(p: URIRef) -> list[URIRef]:
        out, todo = [], [p]
        while todo:
            for s in sorted(onto.subjects(RDFS.subPropertyOf, todo.pop()), key=str):
                if s not in out and s != p:
                    out.append(s)
                    todo.append(s)
        return out

    hops = {n: (p, *subs(p)) for n, p in names.items()}
    attributes = {n: p for n, p in names.items()
                  if (p, RDFS.range, SKOS.Concept) in onto}
    classes = frozenset(c for g in (onto, beo)
                        for c in g.subjects(RDF.type, OWL.Class)
                        if isinstance(c, URIRef))
    concepts = frozenset(c for c in voc.subjects(RDF.type, SKOS.Concept)
                         if isinstance(c, URIRef))
    schemes = {c: frozenset(voc.objects(c, SKOS.inScheme)) for c in concepts}
    labels = {c: str(voc.value(c, SKOS.prefLabel) or _local(c)) for c in concepts}
    zone = URIRef(str(PREFIXES["spov"]) + "ZoneReferencedDistance")
    zone_distances = frozenset(voc.subjects(SKOS.broader, zone))
    return Vocabulary(hops, attributes, classes, concepts, schemes, labels, zone_distances)
