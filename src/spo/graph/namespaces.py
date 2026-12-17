"""RDF namespaces used across the framework — bound once, here.

Vocabulary constraint (6 Jul 2026; updated 20 Aug 2026): the semantic
layer uses ONLY SOSA/SSN, BOT, BEO, GeoSPARQL, SPO and the SPO
vocabularies. No NEED core/n4bldg concepts anywhere — the two lines stay
parallel and only ever meet through a future alignment file.
REC replaced by BEO in v0.4: envelope elements now use BEO (W3C LBD,
direct IFC mapping); rec:mountedOn replaced by spo:mountedOn.
"""

from __future__ import annotations

from rdflib import Namespace

BOT = Namespace("https://w3id.org/bot#")
BEO = Namespace("https://pi.pauwel.be/voc/buildingelement#")
BRICK = Namespace("https://brickschema.org/schema/Brick#")
SOSA = Namespace("http://www.w3.org/ns/sosa/")
SSN = Namespace("http://www.w3.org/ns/ssn/")
SSNS = Namespace("http://www.w3.org/ns/ssn/systems/")
SPO = Namespace("https://w3id.org/spo#")
SPOV = Namespace("https://w3id.org/spo/voc#")
GEO = Namespace("http://www.opengis.net/ont/geosparql#")
SF = Namespace("http://www.opengis.net/ont/sf#")
QUDT_UNIT = Namespace("http://qudt.org/vocab/unit/")
QUDT = Namespace("http://qudt.org/schema/qudt/")
# Plain Namespace, not rdflib's built-in DefinedNamespace: every entry in
# PREFIXES must be a str-subclass so consumers (e.g. the viewer's CURIE
# matching) can do a bare `.startswith()` against it.
PROV = Namespace("http://www.w3.org/ns/prov#")
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")

# Prefixes bound on every graph the framework serialises. Single source of
# truth (L3, docs/developer-guide.md): a consumer that needs a prefix table — e.g. the viewer's
# CURIE-shortening — imports this rather than keeping a parallel copy. A
# second copy is exactly how BEO went missing from the viewer after the
# REC->BEO migration (26 Aug 2026): the migration updated this dict, not the
# viewer's separate one.
PREFIXES = {
    "bot": BOT, "beo": BEO, "brick": BRICK, "sosa": SOSA, "ssn": SSN,
    "ssns": SSNS,
    "spo": SPO, "spov": SPOV, "geo": GEO, "sf": SF, "unit": QUDT_UNIT,
    "qudt": QUDT, "prov": PROV, "skos": SKOS,
}

# Parallel-lines rule: these must never appear in a serialised graph.
FORBIDDEN_TOKENS = ("core:", "n4bldg")


def bind_all(graph, base=None) -> None:
    """Bind the standard prefixes (plus the dataset base) on a graph."""
    if base is not None:
        graph.bind("", base)
    for prefix, ns in PREFIXES.items():
        graph.bind(prefix, ns)
