"""Logically derivable facts — SPARQL CONSTRUCT over the asserted graph.

Layer (a) of L3 enrichment (architecture note §1): what follows from the
asserted graph by rule alone, without touching geometry. Every rule is a
CONSTRUCT so it is readable, testable and portable to a triplestore later.

Rules, all dataset-agnostic:
    L1  placement onElement E, inZone Z, and an interface of both exists
        -> spo:atInterface  (which SIDE of the element the sensor is on;
           SPO v0.3 resolves side-of-element exclusively this way)
    L2  placement onElement E, deployedSystem S  -> E a sosa:Platform ;
                                                    sosa:hosts S     (M1)
    L3  placement onElement E, deployedSystem S  -> S spo:mountedOn E (M2)
    L4  E a beo:Wall, and an interface of E and a bot:Site exists
        -> E spo:hasElementType spov:ExternalWall
    L5  E a beo:Window / Door / Roof / Slab-FLOOR / Slab-BASESLAB / Slab-ROOF
        -> E spo:hasElementType spov:Window / Door / Roof / FloorSlab /
                                FloorSlab / Roof
        (a slab with no FLOOR/BASESLAB/ROOF predefined type — LANDING,
        USERDEFINED, none — gets no type, E12)
    L6  observation collection C of a PHYSICAL sensor, no stated feature of
        interest, observing a quantity whose spo:defaultFeatureOfInterest is
        bot:Zone, made in a placement (spo:madeInDeployment) that is in
        exactly one zone Z
        -> C sosa:hasFeatureOfInterest Z
        (since 12 Oct 2026 the collection's own placement, not every
        placement of the device: a device that moved gets one feature of
        interest per placement instead of none)

L2/L3 are the M-rule materialisations the asserted stage deliberately omits.

Running them here, into a separate graph, is what keeps asserted and derived
apart.

L4/L5 put every element type except InternalWall on spo:hasElementType, so
the sufficiency check and the view read one predicate instead of re-deriving
it in Python (the old spo.graph.element_types mapping is gone). L4 fires
on the Site interface whatever put it there (an outdoor space boundary,
Pset_WallCommon.IsExternal, a room register).
There is deliberately no rule for spov:InternalWall: a missing Site interface
is not evidence of being internal (open world). InternalWall is asserted by
build_abox from positive evidence only (B9), and a wall that has both is
rejected by SHACL rule 10.

L6 is where "the series is about the room the sensor is in" gets written
down. It never fires for a virtual sensor (no placement), for a quantity with
no zone default (spov:OpenState is about a window, not a room), or when the
device's placements name two zones — an asserted zone that disagrees with the
derived one, or a device moved between rooms. Those stay without a feature of
interest, which the sufficiency check reports rather than guesses at. Which
quantities default to the zone is read from the vocabulary
(spo:defaultFeatureOfInterest), not listed here.

Ordering: these rules run AFTER derive_computed, over the union of the
asserted and derived graphs. L1 needs spo:inZone, which is asserted only for
the degraded `kind=zone` case and otherwise derived geometrically by rule C1 —
so running the logical rules against the asserted graph alone would silently
produce nothing for exactly the well-surveyed sensors.
"""

from __future__ import annotations

from rdflib import Graph

from spo import vocabulary
from spo.graph.namespaces import BOT

# Brick classes of the quantities whose feature of interest defaults to the
# zone the sensor is in — the channel sensor carries its Brick class as a
# type (build_abox), which is how L6 recognises the quantity.
_ZONE_DEFAULT_BRICK = " ".join(
    f"<{vocabulary.BRICK_NS}{cls}>"
    for _, entry in sorted(vocabulary.OBSERVABLES.items())
    if entry["foi_default"] == str(BOT.Zone)
    for cls in entry["brick_classes"])

RULES: dict[str, str] = {
    "L1-atInterface": """
        PREFIX bot:  <https://w3id.org/bot#>
        PREFIX spo:  <https://w3id.org/spo#>
        CONSTRUCT { ?plc spo:atInterface ?if }
        WHERE {
            ?plc a spo:SensorPlacement ;
                 spo:onElement ?elem ;
                 spo:inZone    ?zone .
            ?if a bot:Interface ;
                bot:interfaceOf ?elem , ?zone .
        }
    """,
    "L2-platform-hosts": """
        PREFIX sosa: <http://www.w3.org/ns/sosa/>
        PREFIX ssn:  <http://www.w3.org/ns/ssn/>
        PREFIX spo:  <https://w3id.org/spo#>
        CONSTRUCT { ?elem a sosa:Platform ; sosa:hosts ?sensor }
        WHERE {
            ?plc a spo:SensorPlacement ;
                 spo:onElement ?elem ;
                 ssn:deployedSystem ?sensor .
        }
    """,
    "L3-mountedOn": """
        PREFIX ssn:  <http://www.w3.org/ns/ssn/>
        PREFIX spo:  <https://w3id.org/spo#>
        CONSTRUCT { ?sensor spo:mountedOn ?elem }
        WHERE {
            ?plc a spo:SensorPlacement ;
                 spo:onElement ?elem ;
                 ssn:deployedSystem ?sensor .
        }
    """,
    "L4-external-wall": """
        PREFIX beo:  <https://pi.pauwel.be/voc/buildingelement#>
        PREFIX bot:  <https://w3id.org/bot#>
        PREFIX spo:  <https://w3id.org/spo#>
        PREFIX spov: <https://w3id.org/spo/voc#>
        CONSTRUCT { ?wall spo:hasElementType spov:ExternalWall }
        WHERE {
            ?wall a beo:Wall .
            ?if a bot:Interface ;
                bot:interfaceOf ?wall , ?site .
            ?site a bot:Site .
        }
    """,
    "L5-element-type": """
        PREFIX beo:  <https://pi.pauwel.be/voc/buildingelement#>
        PREFIX spo:  <https://w3id.org/spo#>
        PREFIX spov: <https://w3id.org/spo/voc#>
        CONSTRUCT { ?elem spo:hasElementType ?type }
        WHERE {
            VALUES (?cls ?type) {
                (beo:Window         spov:Window)
                (beo:Door           spov:Door)
                (beo:Roof           spov:Roof)
                (beo:Slab-FLOOR     spov:FloorSlab)
                (beo:Slab-BASESLAB  spov:FloorSlab)
                (beo:Slab-ROOF      spov:Roof)
            }
            ?elem a ?cls .
        }
    """,
    "L6-feature-of-interest": """
        PREFIX sosa: <http://www.w3.org/ns/sosa/>
        PREFIX ssn:  <http://www.w3.org/ns/ssn/>
        PREFIX spo:  <https://w3id.org/spo#>
        PREFIX spov: <https://w3id.org/spo/voc#>
        CONSTRUCT { ?oc sosa:hasFeatureOfInterest ?zone }
        WHERE {
            {
                SELECT ?oc (SAMPLE(?z) AS ?zone) WHERE {
                    ?oc a sosa:ObservationCollection ;
                        sosa:madeBySensor ?sensor .
                    FILTER NOT EXISTS { ?oc sosa:hasFeatureOfInterest ?stated }
                    ?sensor a ?brick .
                    VALUES ?brick { __ZONE_DEFAULT_BRICK__ }
                    ?oc spo:madeInDeployment ?plc .
                    ?plc a spo:SensorPlacement ;
                         ssn:deployedSystem ?device ;
                         spo:inZone ?z .
                    ?device spo:hasSensorKind spov:Physical .
                }
                GROUP BY ?oc
                HAVING (COUNT(DISTINCT ?z) = 1)
            }
        }
    """.replace("__ZONE_DEFAULT_BRICK__", _ZONE_DEFAULT_BRICK),
}


def derive(source: Graph, target: Graph) -> dict[str, int]:
    """Run every rule against `source`, adding results to `target`.

    `source` is the union of the asserted and computed-derived graphs. No rule
    reads another rule's output, so they are order-independent among
    themselves. Counts are triples produced, before deduplication against
    `target`.
    """
    stats: dict[str, int] = {}
    for name, query in RULES.items():
        produced = 0
        for triple in source.query(query):
            target.add(triple)
            produced += 1
        stats[f"{name}-triples"] = produced
    return stats
