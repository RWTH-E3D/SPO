"""Read the properties of elements, spaces and sensors (decision note 20261012
§16, §16.7).

Every property an object owns hangs off it the same way —
`obj ssn:hasProperty P . P spo:hasPropertyKind spov:<Kind> ;
spo:hasPropertyState S` with a QUDT value or a text label on `S` — so one
reader serves walls, rooms and openings alike. Both answers come from
published SPARQL files in `resources/registries/property-queries/`, run over the two
named graphs; this module only binds the parameters (leading BINDs, LA23),
runs the query and wraps the rows (graph closure, §14):

* `property_value` — one property, three-valued: a `PropertyValue`, or
  `Undeterminable(reason)` when the graph holds no usable value or several
  different ones (layers, conflicts, undated history). The asserted graph
  wins over the derived one; an asserted property without a value lets
  the derived value through.
* `property_table` — every stored state as a DataFrame, plus the
  classifications that do not go through ssn:hasProperty (element type,
  sensor kind, observables), marked by the `via` column.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

import pandas as pd
from rdflib import Dataset, Graph, Literal, URIRef
from rdflib.namespace import SKOS

from spo.graph.namespaces import SPOV
from spo.paths import PROPERTY_QUERIES, SPO_VOC
from spo.relations.results import Undeterminable
from spo.relations.templates import _bind_block, _inject

PROPERTIES_VERSION = "0.1.0"
QUERY_DIR = PROPERTY_QUERIES
TABLE_COLUMNS = ["subject", "guid", "via", "kind", "value", "text", "unit",
                 "graph", "label", "source", "generated_at"]


class UnitlessValueWarning(UserWarning):
    """A property state stores a number without a unit. Units are checked,
    never converted or guessed (LA28), so the number is never used; the
    warning says why a value the graph seems to hold is not returned."""


@dataclass(frozen=True)
class PropertyValue:
    """One decided property value. `value` is a float for a QUDT quantity
    (`unit` its QUDT local name) or a str for a text state such as
    ConstructionType (`unit` None); `graph` says which graph it came from,
    `source` the state's prov:wasDerivedFrom."""
    value: float | str
    unit: str | None
    kind: str
    graph: str
    source: str | None = None


@lru_cache(maxsize=1)
def property_kinds() -> frozenset[str]:
    """The tokens of spov:PropertyKindScheme — the only kinds a caller may
    ask for."""
    voc = Graph().parse(SPO_VOC)
    return frozenset(str(c).rsplit("#", 1)[-1]
                     for c in voc.subjects(SKOS.inScheme, SPOV.PropertyKindScheme))


def _kind_iri(kind: str) -> URIRef:
    if kind not in property_kinds():
        raise ValueError(f"unknown property kind {kind!r}: not in "
                         f"spov:PropertyKindScheme (known: "
                         f"{', '.join(sorted(property_kinds()))})")
    return SPOV[kind]


def _query(name: str) -> str:
    return (QUERY_DIR / name).read_text(encoding="utf-8")


def _run(graph: Dataset, name: str, bindings: dict):
    return graph.query(_inject(_query(name), _bind_block(bindings), name))


def _graphs(base: str) -> dict:
    return {"ga": URIRef(f"{base}asserted"), "gd": URIRef(f"{base}derived")}


def _py(term):
    if term is None:
        return None
    if isinstance(term, Literal):
        value = term.toPython()
        return float(value) if isinstance(value, Decimal) else value
    return str(term)


def property_value(graph: Dataset, base: str, subject: URIRef,
                   kind: str) -> PropertyValue | Undeterminable:
    """The `kind` property of `subject` (a spov:PropertyKindScheme token),
    answered by property-queries/property.rq. ValueError for any other
    kind."""
    return property_answer(graph, base, subject, kind)[0]


def property_answer(graph: Dataset, base: str, subject: URIRef, kind: str
                    ) -> tuple[PropertyValue | Undeterminable, int, str]:
    """`property_value` plus the number of distinct current values the
    winning graph holds (0: none, 2+: undecided between them) and the
    numbers stored without a unit ("" when there are none), for callers
    that report these cases differently. Warns (UnitlessValueWarning) when
    such numbers exist."""
    kind_iri = _kind_iri(kind)
    rows = list(_run(graph, "property.rq",
                     {**_graphs(base), "subject": subject, "kind": kind_iri}))
    if len(rows) != 1:
        raise ValueError(f"property.rq: expected one row, got {len(rows)}")
    row = rows[0]
    count = int(row["count"])
    unitless = str(row.unitless or "")
    if unitless:
        warnings.warn(f"{subject}: {kind} stored without a unit, not used: "
                      f"{unitless}", UnitlessValueWarning, stacklevel=3)
    if str(row.status) != "true":
        return Undeterminable(str(row.reason)), count, unitless
    if row.value is not None:
        return PropertyValue(float(row.value.toPython()),
                             str(row.unit).rsplit("/", 1)[-1], kind,
                             str(row.graph), _py(row.source)), count, unitless
    return PropertyValue(str(row.text), None, kind, str(row.graph),
                         _py(row.source)), count, unitless


def split_graphs(merged: Graph, asserted: Graph | None,
                 base: str = "urn:spo:split:") -> tuple[Dataset, str]:
    """A Dataset with the named graphs `{base}asserted` and `{base}derived`
    from a merged graph and its asserted part, for callers that hold no
    Dataset. A triple may sit in both originals, so the derived side gets
    the whole merged graph: property.rq only reads it when the asserted side
    holds no usable value, and then every usable value in it is derived.
    Without an asserted part everything counts as asserted."""
    ds = Dataset()
    a = ds.graph(URIRef(f"{base}asserted"))
    d = ds.graph(URIRef(f"{base}derived"))
    for t in merged:
        if asserted is None:
            a.add(t)
        else:
            d.add(t)
    if asserted is not None:
        for t in asserted:
            a.add(t)
    return ds, base


def property_table(graph: Dataset, base: str, *, subject: URIRef | None = None,
                   kind: str | None = None, of: str | None = None) -> pd.DataFrame:
    """Every stored property state and classification, one row each, from
    property-queries/properties.rq. `subject` keeps one object's rows,
    `kind` the ssn:hasProperty rows of one kind, `of` the subjects of one
    class (a CURIE of the relation vocabulary, e.g. "beo:Wall")."""
    bindings = {**_graphs(base), "subject": subject,
                "kindParam": _kind_iri(kind) if kind is not None else None,
                "of": _class_iri(of) if of is not None else None}
    # generated_at stays the literal's lexical form (contract: str); the
    # query's ?state keeps two equal-looking states apart and is dropped here
    rows = [[(str(r.generated_at) if c == "generated_at" and r.generated_at is not None
              else _py(getattr(r, c))) for c in TABLE_COLUMNS]
            for r in _run(graph, "properties.rq", bindings)]
    table = pd.DataFrame(rows, columns=TABLE_COLUMNS)
    bare = table[(table["via"] == "ssn:hasProperty") & table["value"].notna()
                 & table["unit"].isna()]
    if len(bare):
        warnings.warn(f"{len(bare)} property value(s) stored without a unit "
                      f"(rows with an empty unit; never used): "
                      + "; ".join(f"{r.guid or r.subject} {r.kind} {r.value}"
                                  for r in bare.itertuples()),
                      UnitlessValueWarning, stacklevel=2)
    return table


def _class_iri(curie_text: str) -> URIRef:
    from spo.relations.declare import _expand
    from spo.relations.vocab import load_vocabulary
    try:
        iri = _expand(curie_text)
    except ValueError:
        iri = None
    if iri is None or iri not in load_vocabulary().classes:
        raise ValueError(f"unknown class {curie_text!r}: not declared in the "
                         f"ontology or BEO")
    return iri
