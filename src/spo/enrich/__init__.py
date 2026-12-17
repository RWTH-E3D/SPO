"""Derivation (stage L3): logical rules and computed geometry over the asserted
graph, written to a separate derived graph, then SHACL validation.

`enrich_graph.enrich` runs both layers; `derive_logical` holds the SPARQL
CONSTRUCT rules, `derive_computed` the geometric ones (with `geometry`),
`validate` the SHACL check and `sufficiency` the report for requirements.
"""
