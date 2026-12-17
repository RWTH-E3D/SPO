"""Compile a declared relation — hops plus attribute filters — into a status
query (decision note 20261012 §13, §15).

A declaration in the registry (`declarations` in spatial-relations.json)
names, in the closed vocabulary of spo.relations.vocab:

    from      the subject variable: "plc" (a placement), "room", or "node"
              (any other node type of a pattern query)
    to        "other" for a pair relation: the path must end at ?other
    requires  premises from the registry's `premises` library, as
              "name(var, …)" or {"premise": "name(var, …)", "reason": "…"};
              while one is false the answer is Undeterminable(reason)
    reason    one reason for every premise (overrides theirs)
    node_requires
              premises on node k of the path (the node after k steps), as
              {node: k, premise: "name(.)", reason?}: while a node k reachable
              from the subject fails one, the answer is Undeterminable(reason)
              (pattern queries, #22: a relation's premises on its from-node
              when it is not the first step)
    path      steps {hop, is?, where?, param?}: hop is a vocabulary hop,
              optionally "^hop" (inverse) and/or "hop*" (zero or more); `is`
              a class CURIE, a list of them, or "?param"; `where` maps
              attributes to spov concepts; `param` names a call parameter
              that, when given, picks one class of the step's `is` list;
              a `where` key may also be a chain "hop/…/attribute": the node
              reaches, through those hops, a node with that attribute value
              (`has_sub_system/observes/has_property_kind`); `value` (last
              step only) lists numeric conditions on a stored property —
              {property, unit, between|at_least|at_most} — each candidate
              passing, failing or undecided (no value, several values, another
              unit); see `_Compiler.value_status`
    result    "one" (the first value by IRI, None when there is none),
              "list" (every value, strict), "pair" (does the path reach
              ?other) or "rank" (the candidate with the smallest — or
              largest — stored placement distance of type `rank.by`, ties to
              the smaller GlobalId; a candidate with no stored distance makes
              the answer Undeterminable)

The compiled text obeys the status-query contract of hand-written `.rq`
files: SELECT ?value ?status ?reason, parameters bound by BINDs that
`templates.status_query` places first in WHERE.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal

from rdflib import URIRef

from spo import vocabulary
from spo.graph.namespaces import PREFIXES, SPOV
from spo.relations.sparql_text import OPAQUE, VAR_END
from spo.relations.vocab import Vocabulary, _local, curie

DCTERMS_NS = "http://purl.org/dc/terms/"
XSD_NS = "http://www.w3.org/2001/XMLSchema#"
_CALL = re.compile(r"^([a-z][a-z0-9_]*)\(([^()]*)\)$")
_VAR = re.compile(r"[?$]([A-Za-z_][A-Za-z0-9_]*)" + VAR_END)
_HOP = re.compile(r"^(\^?)([a-z][a-z0-9_]*)(\*?)$")


def _literal(text: str) -> str:
    """A Python string as a SPARQL string literal."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def _expand(curie_text: str) -> URIRef:
    prefix, sep, local = curie_text.partition(":")
    if not sep or prefix not in PREFIXES:
        raise ValueError(f"not a CURIE with a known prefix: {curie_text!r}")
    return URIRef(str(PREFIXES[prefix]) + local)


def _rename(text: str, mapping: dict[str, str], keep: set[str], suffix: str) -> str:
    """Rename the variables of a premise fragment in query code only: its
    arguments to the caller's variables, its parameters kept, every other
    (local) variable suffixed so two uses of one premise never share one."""
    def sub(m):
        name = m.group(1)
        if name in mapping:
            return "?" + mapping[name]
        if name in keep:
            return "?" + name
        return f"?{name}_{suffix}"
    parts = OPAQUE.split(text)                 # odd indices: opaque tokens
    for k in range(0, len(parts), 2):
        parts[k] = _VAR.sub(sub, parts[k])
    return "".join(parts)


class _Compiler:
    def __init__(self, name: str, decl: dict, premises: dict, vocab: Vocabulary):
        self.name, self.decl, self.premises, self.vocab = name, decl, premises, vocab

    def fail(self, message: str):
        raise ValueError(f"declaration {self.name}: {message}")

    # --- vocabulary checks -------------------------------------------------

    def hop(self, text: str | list[list[str]]) -> str:
        if isinstance(text, list):
            branches = ["/".join(self.hop(part) for part in branch)
                        for branch in text if branch]
            if not branches:
                self.fail("an alternative hop needs a non-empty branch")
            path = "(" + "|".join(branches) + ")"
            return path + "?" if [] in text else path
        m = _HOP.match(text)
        if not m or m.group(2) not in self.vocab.hops:
            self.fail(f"unknown hop {text!r}")
        inverse, name, star = m.groups()
        props = [curie(p) for p in self.vocab.hops[name]]
        path = props[0] if len(props) == 1 else "(" + "|".join(props) + ")"
        if star:
            path = f"({path})*" if len(props) == 1 else path + "*"
        return inverse + path

    def cls(self, text: str) -> str:
        if text.startswith("?"):
            return text
        iri = _expand(text)
        if iri not in self.vocab.classes:
            self.fail(f"unknown class {text!r}")
        return curie(iri)

    def concept(self, text: str) -> str:
        iri = _expand(text)
        if iri not in self.vocab.concepts:
            self.fail(f"unknown concept {text!r}")
        return curie(iri)

    # --- patterns ------------------------------------------------------------

    def path(self, start: str, end: str, tag: str, upto: int | None = None) -> str:
        """The path from ?start to ?end as triple patterns, intermediate
        nodes ?{tag}1, ?{tag}2, …; class and attribute filters per step.
        `upto` k: only the first k steps, ending at ?end (node k).

        A step's `filter` (three-valued, see `node_status`) keeps the nodes
        that pass it; on the last step of the whole path it is left to the
        result shape, which also sees the undecided ones."""
        steps = self.decl["path"]
        if not steps:
            self.fail("empty path")
        if upto is not None:
            steps = steps[:upto]
        return self.render(steps, start, end, tag, filter_last=upto is not None)

    def render(self, steps: list[dict], start: str, end: str, tag: str,
               filter_last: bool = False) -> str:
        """`steps` from ?start to ?end as triple patterns (see `path`)."""
        lines, node, types = [], start, []
        for i, step in enumerate(steps, 1):
            nxt = end if i == len(steps) else f"{tag}{i}"
            lines.append(f"?{node} {self.hop(step['hop'])} ?{nxt} .")
            is_ = step.get("is")
            # class tests go into one FILTER EXISTS after the hops, not plain
            # triples: rdflib runs the triples of a group with the most fixed
            # terms first, so two `?x a bot:Interface` crossed every interface
            # with every other before any hop narrowed them; one EXISTS per
            # path, with every node bound, is a few index lookups (#44, LA55)
            if isinstance(is_, list):
                cv = f"?{tag}c{i}"
                # a FILTER over the node's types, not VALUES: rdflib joins a
                # VALUES block inside OPTIONAL / NOT EXISTS slowly (the
                # ranked queries ran 3-4x slower than the hand-written ones)
                classes = ", ".join(self.cls(c) for c in is_)
                cond = f"{cv} IN ({classes})"
                if step.get("param"):
                    p = step["param"]
                    cond += f" && (!BOUND(?{p}) || {cv} = ?{p})"
                types.append(f"?{nxt} a {cv} . FILTER({cond})")
            elif is_ is not None:
                if step.get("param"):
                    self.fail("`param` needs a list of classes in `is`")
                if str(is_).startswith("?"):
                    # a class given by a call parameter stays a triple of the
                    # group: when the caller leaves it unbound, it binds it for
                    # the filters after it
                    lines.append(f"?{nxt} a {is_} .")
                else:
                    types.append(f"?{nxt} a {self.cls(is_)} .")
            if step.get("value") is not None and i != len(steps):
                self.fail("`value` (a numeric filter) is allowed on the last "
                          "step only")
            for k, (key, value) in enumerate(sorted(step.get("where", {}).items()), 1):
                lines += self.where(nxt, step["hop"], key, value, f"{tag}{i}w{k}")
            if step.get("filter") and (i != len(steps) or filter_last):
                fl, fst, _ = self.node_status(nxt, f"_{tag}f{i}", [], step["filter"],
                                              step["hop"])
                lines += fl + [f'FILTER({fst} = "pass")']
            node = nxt
        if types:
            lines.append("FILTER EXISTS { " + " ".join(types) + " }")
        return "\n    ".join(lines)

    # schemes that `has_property_kind` takes, by the hop that reaches its node
    _KIND_SCHEMES = {"observes": SPOV.ObservableScheme,
                     "has_property": SPOV.PropertyKindScheme}

    def where(self, node: str, step_hop: str, key: str, value: str,
              tag: str) -> list[str]:
        """An attribute filter on ?node: a plain attribute, or a chain
        "hop/…/attribute" whose last node carries the attribute value. A plain
        attribute keeps the pre-chain text exactly."""
        lines, cur, attr = self.chain(node, step_hop, key, value, tag)
        lines.append(f"?{cur} {attr} {self.concept(value)} .")
        return lines

    def chain(self, node: str, step_hop: str, key: str, value: str,
              tag: str) -> tuple[list[str], str, str]:
        """A `where` key's hop chain from ?node, checked: (lines, the node
        that carries the attribute, the attribute CURIE)."""
        *chain, attr = key.split("/")
        if attr not in self.vocab.attributes:
            self.fail(f"unknown attribute {attr!r}")
        lines, cur, reach = [], node, step_hop
        for j, h in enumerate(chain, 1):
            if h.endswith("*"):
                self.fail(f"a `where` chain takes no `*` hop: {key!r}")
            nxt = f"_{tag}h{j}"              # "_": never a call parameter
            lines.append(f"?{cur} {self.hop(h)} ?{nxt} .")
            cur, reach = nxt, h
        if attr == "has_property_kind" and not value.startswith("?"):
            scheme = self._KIND_SCHEMES.get(reach)
            if scheme is None:
                self.fail(f"has_property_kind needs the node reached by "
                          f"`observes` or `has_property`, not {reach!r}")
            if scheme not in self.vocab.concept_schemes.get(_expand(value), ()):
                self.fail(f"{value} is not a concept of {curie(scheme)}, the "
                          f"scheme has_property_kind takes after {reach!r}")
        return lines, cur, curie(self.vocab.attributes[attr])

    def conditions(self, conds: list | None = None) -> list[tuple[URIRef, URIRef, str]]:
        """Numeric conditions (default: the last step's `value`), checked:
        (kind, unit, test template on a value variable {v})."""
        out = []
        if conds is None:
            conds = self.decl["path"][-1].get("value") or []
        for c in conds:
            extra = set(c) - {"property", "unit", "between", "at_least", "at_most"}
            if extra:
                self.fail(f"unknown key(s) in a value condition: {sorted(extra)}")
            try:
                kind = _expand(c.get("property", ""))
            except ValueError:
                self.fail(f"unknown property {c.get('property')!r}")
            schemes = self.vocab.concept_schemes.get(kind, ())
            if (SPOV.PropertyKindScheme not in schemes
                    and kind not in self.vocab.zone_distances):
                self.fail(f"{c.get('property')} is not a concept of "
                          f"spov:PropertyKindScheme, nor a zone-referenced distance "
                          f"(a distance to an element has one value per element)")
            unit = c.get("unit", "")
            if not unit.startswith("unit:") or not vocabulary.qudt_unit_exists(unit[5:]):
                self.fail(f"unknown unit {unit!r} (a QUDT unit as unit:<name>)")
            forms = [f for f in ("between", "at_least", "at_most") if f in c]
            if len(forms) != 1:
                self.fail("a value condition takes exactly one of between, "
                          "at_least, at_most")

            def num(x):
                if (isinstance(x, bool) or not isinstance(x, (int, float))
                        or not math.isfinite(x)):
                    self.fail(f"a bound must be a finite number, not {x!r}")
                return format(Decimal(str(x)), "f")
            if forms[0] == "between":
                b = c["between"]
                if not isinstance(b, list) or len(b) != 2:
                    self.fail("between takes [low, high]")
                lo, hi = num(b[0]), num(b[1])
                if Decimal(lo) <= Decimal(hi):
                    test = f"{{v}} >= {lo} && {{v}} <= {hi}"
                elif unit == "unit:DEG":
                    # an angle range across north: [315, 45]
                    test = f"{{v}} >= {lo} || {{v}} <= {hi}"
                else:
                    self.fail("between [low, high] with low > high wraps only "
                              "for angles in unit:DEG")
            elif forms[0] == "at_least":
                test = f"{{v}} >= {num(c['at_least'])}"
            else:
                test = f"{{v}} <= {num(c['at_most'])}"
            out.append((kind, _expand(unit), test))
        return out

    def value_status(self, node: str, tag: str) -> tuple[list[str], str, str]:
        """`node_status` against the last step's `value` and `filter`."""
        last = self.decl["path"][-1]
        return self.node_status(node, tag, last.get("value") or [],
                                last.get("filter"), last["hop"])

    def node_status(self, node: str, tag: str, conds: list, flt: dict | None,
                    reach: str = "") -> tuple[list[str], str, str]:
        """Lines that bind ?{tag}fst ("pass" | "fail" | "undecided") and
        ?{tag}fwhy for ?node against numeric conditions `conds` and a
        three-valued `filter` (see `filter_parts`),
        over the graph as given (the union). A usable current value has a
        number and a unit and no strictly later sibling state; none, several
        different ones or another unit leave the node undecided (units are
        checked, never converted). Every line is a BIND or an OPTIONAL that
        joins on ?node, so the lines yield one solution per node."""
        # one identifier and one wrong unit per node (the smallest), so the
        # OPTIONALs never multiply a candidate's rows
        lines = [f"OPTIONAL {{ ?{node} dcterms:identifier ?{tag}id\n"
                 f"    FILTER NOT EXISTS {{ ?{node} dcterms:identifier ?{tag}id2\n"
                 f"      FILTER(STR(?{tag}id2) < STR(?{tag}id)) }} }}",
                 f"BIND(COALESCE(STR(?{tag}id), STR(?{node})) AS ?{tag}who)"]
        sts, whys = [], []
        for k, (kind, unit, test) in enumerate(self.conditions(conds), 1):
            t, K, U = f"{tag}{k}", curie(kind), curie(unit)
            kname = _local(kind)
            uname = _local(unit)

            distance = kind in self.vocab.zone_distances

            def usable(x: str) -> str:
                if distance:
                    # a placement distance with no reference element (#26:
                    # height above floor): stored once per derivation, no history
                    return (f"?{node} spo:hasPlacementDistance ?{x}p . ?{x}p spo:hasDistanceType {K} ;\n"
                            f"      qudt:quantityValue ?{x}q .\n"
                            f"    ?{x}q qudt:numericValue ?{x}v ; qudt:hasUnit ?{x}u .\n"
                            f"    FILTER NOT EXISTS {{ ?{x}p spo:referenceElement ?{x}r }}")
                return (f"?{node} ssn:hasProperty ?{x}p . ?{x}p spo:hasPropertyKind {K} ;\n"
                        f"      spo:hasPropertyState ?{x}s . ?{x}s qudt:quantityValue ?{x}q .\n"
                        f"    ?{x}q qudt:numericValue ?{x}v ; qudt:hasUnit ?{x}u .\n"
                        f"    FILTER NOT EXISTS {{ ?{x}p spo:hasPropertyState ?{x}s2 .\n"
                        f"      ?{x}s2 qudt:quantityValue ?{x}q2 . ?{x}q2 qudt:numericValue ?{x}v2 ;\n"
                        f"        qudt:hasUnit ?{x}u2 .\n"
                        f"      ?{x}s prov:generatedAtTime ?{x}t . ?{x}s2 prov:generatedAtTime ?{x}t2 .\n"
                        f"      FILTER(?{x}t2 > ?{x}t) }}")
            a, b, c, d, e = (f"{t}{x}" for x in "abcde")
            lines += [
                f"BIND(EXISTS {{ {usable(a)} }} AS ?{t}has)",
                f"BIND(EXISTS {{ {usable(b)}\n    {usable(c)}\n"
                f"    FILTER(?{b}v != ?{c}v || ?{b}u != ?{c}u) }} AS ?{t}multi)",
                f"OPTIONAL {{ {usable(d)}\n    FILTER(?{d}u != {U})\n"
                f"    FILTER NOT EXISTS {{ {usable(f'{d}x')}\n"
                f"      FILTER(?{d}xu != {U} && STR(?{d}xu) < STR(?{d}u)) }} }}",
                f"BIND(EXISTS {{ {usable(e)}\n    FILTER(?{e}u = {U} && "
                f"({test.format(v=f'COALESCE(<http://www.w3.org/2001/XMLSchema#decimal>(STR(?{e}v)), ?{e}v)')})) }} AS ?{t}in)",
                f'BIND(IF(!?{t}has || ?{t}multi || BOUND(?{d}u), "undecided",\n'
                f'       IF(?{t}in, "pass", "fail")) AS ?{t}st)',
                f'BIND(IF(!?{t}has, CONCAT(?{tag}who, {_literal(" has no " + kname + " value")}),\n'
                f'       IF(?{t}multi, CONCAT(?{tag}who, {_literal(" has several " + kname + " values")}),\n'
                f'       IF(BOUND(?{d}u), CONCAT(?{tag}who, {_literal(" states " + kname + " in ")},\n'
                f'          REPLACE(STR(?{d}u), "^.*/", ""), {_literal(", the filter needs " + uname)}),\n'
                f'       ""))) AS ?{t}why)']
            sts.append(f"?{t}st")
            whys.append(f'IF(?{t}st = "undecided", CONCAT(?{t}why, "; "), "")')
        if flt:
            more, st2 = self.filter_parts(node, tag, flt, reach)
            lines += more
            for st in st2:
                sts.append(f"?{st}st")
                whys.append(f'IF(?{st}st = "undecided", CONCAT(?{st}why, "; "), "")')
        if not sts:
            self.fail("an empty filter")
        anyfail = " || ".join(f'{x} = "fail"' for x in sts)
        anyund = " || ".join(f'{x} = "undecided"' for x in sts)
        lines += [f'BIND(IF({anyfail}, "fail", IF({anyund}, "undecided", "pass")) AS ?{tag}fst)',
                  f'BIND(REPLACE(CONCAT({", ".join(whys)}, ""), "; $", "") AS ?{tag}fwhy)']
        return lines, f"?{tag}fst", f"?{tag}fwhy"

    def filter_parts(self, node: str, tag: str, flt: dict,
                     reach: str) -> tuple[list[str], list[str]]:
        """A `filter` on ?node, three-valued (pattern queries, #23):

        attrs   [{key, value, label}]: a `where` key (hop chain + attribute)
                and a concept or list of concepts; pass when ?node reaches any
                listed concept, fail when
                it reaches another value of that attribute, undecided when it
                reaches none (open world: never silently dropped)
        value   numeric conditions on the node itself (like a step's `value`)
        exists  [{path, requires?, target_requires?, filter?}]: there is a
                node reached by `path` that passes `filter` — pass when one
                passes, undecided when a premise fails (`requires` on ?node,
                `target_requires` on the reached node, both `name(.)`) or a
                reached node is undecided and none passes, fail otherwise

        Returns the lines and the tags whose ?{tag}st / ?{tag}why they bind;
        ?{tag}who (bound by `node_status`) names the node."""
        extra = set(flt) - {"attrs", "value", "exists"}
        if extra:
            self.fail(f"unknown key(s) in a filter: {sorted(extra)}")
        lines, tags = [], []
        if flt.get("value"):
            vl, vst, vwhy = self.node_status(node, f"{tag}v", flt["value"], None)
            t = f"{tag}vv"
            lines += vl + [f"BIND({vst} AS ?{t}st)", f"BIND({vwhy} AS ?{t}why)"]
            tags.append(t)
        for k, a in enumerate(flt.get("attrs", []), 1):
            t = f"{tag}a{k}"
            values = a["value"] if isinstance(a["value"], list) else [a["value"]]
            cl, cur, attr = self.chain(node, reach, a["key"], values[0], f"{t}c")
            cl2, cur2, _ = self.chain(node, reach, a["key"], values[0], f"{t}d")
            # "?name": a call parameter (#27), bound to a concept at query time
            concepts = [(v if v.startswith("?") else self.concept(v)) for v in values]
            hit = (f"?{cur2} {attr} {concepts[0]}" if not isinstance(a["value"], list)
                   else f"?{cur2} {attr} ?{t}member . "
                        f"FILTER(?{t}member IN ({', '.join(concepts)}))")
            label = a.get("label") or a["key"].rsplit("/", 1)[-1]
            lines += [
                f"BIND(EXISTS {{ {' '.join(cl)} ?{cur} {attr} ?{t}any }} AS ?{t}has)",
                f"BIND(EXISTS {{ {' '.join(cl2)} {hit} }} AS ?{t}hit)",
                f'BIND(IF(?{t}hit, "pass", IF(?{t}has, "fail", "undecided")) AS ?{t}st)',
                f"BIND(CONCAT(?{tag}who, {_literal(' has no ' + label)}) AS ?{t}why)"]
            tags.append(t)
        for k, e in enumerate(flt.get("exists", []), 1):
            t = f"{tag}e{k}"
            steps = e.get("path") or self.fail("an `exists` filter needs a path")
            ok = self.exists_checks(node, e, steps, t)
            sub = f"{t}n"

            def reached(u: str, x: str) -> list[str]:
                """the path to ?u with its status as ?{x}s and reason ?{x}w"""
                out = [self.render(steps, node, u, f"{x}p")]
                tok = self.dot_premises(u, e.get("target_requires", []), f"{x}q")
                if e.get("filter"):
                    sl, sst, swhy = self.node_status(u, f"{x}f", [], e["filter"],
                                                     steps[-1]["hop"])
                    out += sl
                else:
                    sst, swhy = '"pass"', '""'
                if tok:
                    out += [f'BIND(IF(!({tok[0]}), "undecided", {sst}) AS ?{x}s)',
                            f"BIND(IF(!({tok[0]}), {tok[1]}, {swhy}) AS ?{x}w)"]
                else:
                    out += [f"BIND({sst} AS ?{x}s)", f"BIND({swhy} AS ?{x}w)"]
                return out
            body = "\n    ".join
            lines += [
                f"BIND(EXISTS {{ {body(reached(sub + 'a', t + 'A'))}\n"
                f'    FILTER(?{t}As = "pass") }} AS ?{t}pass)',
                f"OPTIONAL {{ {body(reached(sub + 'b', t + 'B'))}\n"
                f'    FILTER(?{t}Bs = "undecided")\n'
                f"    FILTER NOT EXISTS {{ {body(reached(sub + 'c', t + 'C'))}\n"
                f'      FILTER(?{t}Cs = "undecided" && STR(?{sub}c) < STR(?{sub}b)) }} }}',
            ]
            if ok:
                lines += [
                    f'BIND(IF(!({ok[0]}), "undecided", IF(?{t}pass, "pass",\n'
                    f'       IF(BOUND(?{sub}b), "undecided", "fail"))) AS ?{t}st)',
                    f"BIND(IF(!({ok[0]}), {ok[1]}, CONCAT(?{tag}who, \": \", ?{t}Bw)) AS ?{t}why)"]
            else:
                lines += [
                    f'BIND(IF(?{t}pass, "pass", IF(BOUND(?{sub}b), "undecided", "fail")) AS ?{t}st)',
                    f"BIND(CONCAT(?{tag}who, \": \", COALESCE(?{t}Bw, \"\")) AS ?{t}why)"]
            tags.append(t)
        return lines, tags

    def exists_checks(self, node: str, e: dict, steps: list, t: str) -> tuple[str, str] | None:
        """What must hold for an `exists` filter on ?node to be decided:
        its `requires` on ?node, its `node_requires` on the nodes of its
        path, and no node on its path undecided by a step's `filter`. One
        boolean expression and the reason expression; None when nothing."""
        parts = []
        first = self.dot_premises(node, e.get("requires", []), f"{t}r")
        if first:
            parts.append(first)
        for k, item in enumerate(e.get("node_requires", []), 1):
            x = f"{t}x{k}"
            check = self.dot_premises(x, [{"premise": item["premise"],
                                           **({"reason": item["reason"]} if "reason" in item else {})}],
                                      f"{t}y{k}")
            prefix = self.render(steps[:item["node"]], node, x, f"{t}z{k}", filter_last=True)
            parts.append((f"NOT EXISTS {{ {prefix} FILTER(!({check[0]})) }}", check[1]))
        for i, step in enumerate(steps[:-1], 1):
            if not step.get("filter"):
                continue
            x = f"{t}u{i}"
            plain = steps[:i - 1] + [{k: v for k, v in step.items() if k != "filter"}]
            prefix = self.render(plain, node, x, f"{t}w{i}", filter_last=True)
            fl, fst, fwhy = self.node_status(x, f"{t}v{i}", [], step["filter"], step["hop"])
            parts.append((f"NOT EXISTS {{ {prefix} " + " ".join(fl)
                          + f' FILTER({fst} = "undecided") }}',
                          _literal("a node on the way cannot be decided by its filter")))
        if not parts:
            return None
        why = '""'
        for x, r in reversed(parts):
            why = f"IF(!({x}), {r}, {why})"
        return " && ".join(f"({x})" for x, _ in parts), why

    def dot_premises(self, node: str, calls: list, tag: str) -> tuple[str, str] | None:
        """Premises `name(.)` on ?node as one boolean expression and its
        reason expression (the first failing premise's reason); None when
        there are none. Premises with a setup are not allowed here."""
        if not calls:
            return None
        exprs, reasons = [], []
        for k, item in enumerate(calls, 1):
            call, why = ((item["premise"], item.get("reason"))
                         if isinstance(item, dict) else (item, None))
            m = _CALL.match(call.replace(" ", ""))
            if not m or m.group(1) not in self.premises:
                self.fail(f"unknown premise {call!r}")
            premise = self.premises[m.group(1)]
            if m.group(2) != "." or len(premise["args"]) != 1 or premise.get("setup"):
                self.fail(f"a filter premise takes one argument `.` and no "
                          f"setup, not {call!r}")
            exprs.append("(" + _rename(premise["ask"], {premise["args"][0]: node},
                                       set(premise.get("params", [])), f"{tag}{k}") + ")")
            reasons.append(_literal(why or premise["reason"]))
        why = '""'
        for x, r in reversed(list(zip(exprs, reasons))):
            why = f"IF(!{x}, {r}, {why})"
        return " && ".join(exprs), why

    def filtered(self) -> bool:
        last = self.decl["path"][-1]
        return bool(last.get("value") or last.get("filter"))

    def requires(self):
        """(setup lines, [(ok variable, reason expression)])."""
        setup, checks = [], []
        for k, item in enumerate(self.decl.get("requires", []), 1):
            call, local_reason = ((item["premise"], item.get("reason"))
                                  if isinstance(item, dict) else (item, None))
            m = _CALL.match(call.replace(" ", ""))
            if not m or m.group(1) not in self.premises:
                self.fail(f"unknown premise {call!r}")
            premise = self.premises[m.group(1)]
            args = [a for a in m.group(2).split(",") if a]
            if len(args) != len(premise["args"]):
                self.fail(f"{call}: needs {len(premise['args'])} argument(s)")
            mapping = dict(zip(premise["args"], args))
            keep = set(premise.get("params", []))
            suffix = f"p{k}"
            if premise.get("setup"):
                setup.append(_rename(premise["setup"], mapping, keep, suffix))
            ok = f"?ok{k}"
            setup.append(f"BIND({_rename(premise['ask'], mapping, keep, suffix)} AS {ok})")
            reason = self.decl.get("reason") or local_reason
            if reason is not None:
                expr = _literal(reason)
            elif "reason_expr" in premise:
                expr = _rename(premise["reason_expr"], mapping, keep, suffix)
            else:
                expr = _literal(premise["reason"])
            checks.append((ok, expr))
        setup2, checks2 = self.node_requires(len(checks))
        setup3, checks3 = self.filter_checks(len(checks) + len(checks2))
        return setup + setup2 + setup3, checks + checks2 + checks3

    def filter_checks(self, done: int):
        """Strictness for three-valued filters off the last step: the subject
        filter (`subject_filter`: a failing subject gives no row, an
        undecided one is Undeterminable), and every intermediate step's
        `filter` (a reachable node that cannot be decided makes the answer
        Undeterminable; the reason names the smallest such node)."""
        setup, checks = [], []
        subj, k = self.decl["from"], done
        if self.decl.get("subject_filter"):
            k += 1
            fl, fst, fwhy = self.node_status(subj, "_sf", [], self.decl["subject_filter"])
            setup += fl + [f'FILTER({fst} != "fail")', f'BIND({fst} = "pass" AS ?ok{k})']
            checks.append((f"?ok{k}", fwhy))
        steps = self.decl["path"]
        for i, step in enumerate(steps[:-1], 1):
            if not step.get("filter"):
                continue
            k += 1
            t = f"_if{k}"

            def undecided(x: str) -> str:
                tl, tst, twhy = self.node_status(f"{x}n", f"{x}s", [], step["filter"],
                                                 step["hop"])
                prefix = self.render(steps[:i], subj, f"{x}n", f"{x}p")
                # the node itself unfiltered: render() filtered it to "pass"
                if steps[i - 1].get("filter"):
                    prefix = self.render(steps[:i - 1] + [{key: v for key, v in steps[i - 1].items()
                                                           if key != "filter"}],
                                         subj, f"{x}n", f"{x}p", filter_last=True)
                return prefix + "\n    " + "\n    ".join(tl) + f'\n    FILTER({tst} = "undecided")', twhy
            a, awhy = undecided(f"{t}a")
            b, _ = undecided(f"{t}b")
            setup.append(f"OPTIONAL {{ {a}\n    FILTER NOT EXISTS {{ {b}\n"
                         f"      FILTER(STR(?{t}bn) < STR(?{t}an)) }} }}")
            setup.append(f"BIND(!BOUND(?{t}an) AS ?ok{k})")
            checks.append((f"?ok{k}", f"COALESCE({awhy}, \"\")"))
        return setup, checks

    def node_requires(self, done: int):
        """`node_requires`: premises on node k of the path (the node after k
        steps), written `.` in the call. The check holds while no node k
        reachable from the subject fails the premise — so one undecidable
        intermediate node makes the whole answer Undeterminable."""
        setup, checks = [], []
        subj = self.decl["from"]
        for k, item in enumerate(self.decl.get("node_requires", []), done + 1):
            node, call = item["node"], item["premise"]
            if not 1 <= node < len(self.decl["path"]) + 1:
                self.fail(f"node_requires: no node {node} on a path of "
                          f"{len(self.decl['path'])} step(s)")
            m = _CALL.match(call.replace(" ", ""))
            if not m or m.group(1) not in self.premises:
                self.fail(f"unknown premise {call!r}")
            premise = self.premises[m.group(1)]
            if m.group(2) != "." or len(premise["args"]) != 1:
                self.fail(f"node_requires takes a one-argument premise on `.`, "
                          f"not {call!r}")
            if "reason" not in item and "reason" not in premise:
                self.fail(f"node_requires {call!r} needs a fixed reason")
            x = f"_nr{k}"
            keep = set(premise.get("params", []))
            inner = [self.path(subj, x, f"_nr{k}n", upto=node)]
            if premise.get("setup"):
                inner.append(_rename(premise["setup"], {premise["args"][0]: x}, keep, f"q{k}"))
            ask = _rename(premise["ask"], {premise["args"][0]: x}, keep, f"q{k}")
            ok = f"?ok{k}"
            setup.append(f"BIND(NOT EXISTS {{\n    " + "\n    ".join(inner)
                         + f"\n    FILTER(!({ask})) }} AS {ok})")
            checks.append((ok, _literal(item.get("reason") or premise["reason"])))
        return setup, checks

    # --- the query -----------------------------------------------------------

    def compile(self) -> str:
        d = self.decl
        subj = d.get("from")
        if subj not in ("plc", "room", "node"):
            self.fail("`from` must be plc, room or node")
        result = d.get("result")
        if result not in ("one", "list", "pair", "rank", "self"):
            self.fail("`result` must be one, list, pair, rank or self")
        if (result == "self") != (not d.get("path")):
            self.fail("an empty path needs `result: self`, and only it")
        if (result == "pair") != (d.get("to") == "other"):
            self.fail("a pair result needs `to: other`, and only it")
        if d.get("path"):
            self.conditions()                # numeric filters fail early
        setup, checks = self.requires()
        ok = " && ".join(v for v, _ in checks) or "true"
        why = '""'
        for v, expr in reversed(checks):
            why = f"IF(!{v}, {expr}, {why})"
        body = getattr(self, f"_{result}")(subj)
        prefixes = "\n".join(f"PREFIX {p}: <{ns}>" for p, ns in sorted(PREFIXES.items()))
        return (f"# {self.name} — compiled from the declaration in "
                f"spatial-relations.json (spo.relations.declare)\n"
                f"{prefixes}\nPREFIX dcterms: <{DCTERMS_NS}>\nPREFIX xsd: <{XSD_NS}>\n"
                f"SELECT DISTINCT ?value ?status ?reason WHERE {{\n  "
                + "\n  ".join(setup)
                + f"\n  BIND({ok} AS ?ok)\n  BIND({why} AS ?why)\n  {body}\n}}\n")

    def _self(self, subj: str) -> str:
        """No path: the subject itself (an unanchored pattern's start nodes
        that pass `subject_filter`)."""
        return (f'BIND(IF(?ok, "true", "undeterminable") AS ?status)\n'
                f'  BIND(IF(!?ok, ?why, "") AS ?reason)\n'
                f'  BIND(IF(?ok, ?{subj}, ?undecided) AS ?value)')

    def _one(self, subj: str) -> str:
        if self.filtered():
            return self._one_filtered(subj)
        return (f"OPTIONAL {{ FILTER(?ok)\n    {self.path(subj, 'value', 'n')} }}\n"
                f"  BIND(!BOUND(?value) || NOT EXISTS {{\n    {self.path(subj, 'alt', 'm')}\n"
                f"    FILTER(STR(?alt) < STR(?value)) }} AS ?first)\n"
                f'  BIND(IF(!?ok, "undeterminable", IF(!BOUND(?value), "none",\n'
                f'       IF(?first, "true", "skip"))) AS ?status)\n'
                f'  BIND(IF(!?ok, ?why, "") AS ?reason)')

    def _live(self, subj: str, status: str = "!= \"fail\"") -> str:
        """EXISTS a candidate whose filter status matches `status`."""
        lines, fst, _ = self.value_status("_any", "_es")
        return (f"EXISTS {{\n    {self.path(subj, '_any', '_r')}\n    "
                + "\n    ".join(lines) + f"\n    FILTER({fst} {status}) }}")

    def _one_filtered(self, subj: str) -> str:
        """`one` with a numeric filter: the passing candidate with the smallest
        IRI, unless an undecided candidate sorts before it."""
        cl, cst, cwhy = self.value_status("_cand", "_cs")
        al, ast, _ = self.value_status("_alt", "_as")
        bl, bst, _ = self.value_status("_alt2", "_bs")
        return (f"OPTIONAL {{ FILTER(?ok)\n    {self.path(subj, '_cand', '_n')}\n    "
                + "\n    ".join(cl) + " }\n"
                f"  BIND(BOUND(?_cand) && NOT EXISTS {{\n    {self.path(subj, '_alt', '_m')}\n    "
                + "\n    ".join(al) + f"\n    FILTER({ast} != \"fail\" && STR(?_alt) < STR(?_cand)) }} AS ?_first)\n"
                f"  BIND(BOUND(?_cand) && NOT EXISTS {{\n    {self.path(subj, '_alt2', '_q')}\n    "
                + "\n    ".join(bl) + f"\n    FILTER({bst} = \"pass\" && STR(?_alt2) < STR(?_cand)) }} AS ?_nopass)\n"
                f"  BIND({self._live(subj)} AS ?_live)\n"
                f'  BIND(IF(!?ok, "undeterminable", IF(!BOUND(?_cand) || ({cst} = "fail" && !?_live), "none",\n'
                f'       IF({cst} = "fail", "skip", IF({cst} = "pass", IF(?_first, "true", "skip"),\n'
                f'       IF(?_nopass, "undeterminable", "skip"))))) AS ?status)\n'
                f'  BIND(IF(!?ok, ?why, IF(?status = "undeterminable", {cwhy}, "")) AS ?reason)\n'
                f'  BIND(IF(?status = "true", ?_cand, ?undecided) AS ?value)')

    def _list(self, subj: str) -> str:
        if self.filtered():
            vl, vst, vwhy = self.value_status("value", "_vs")
            return (f"OPTIONAL {{ FILTER(?ok)\n    {self.path(subj, 'value', 'n')}\n    "
                    + "\n    ".join(vl) + " }\n"
                    f'  BIND(IF(!?ok, "undeterminable", IF(!BOUND(?value), "true",\n'
                    f'       IF({vst} = "undecided", "undeterminable",\n'
                    f'       IF({vst} = "fail", "skip", "true")))) AS ?status)\n'
                    f'  BIND(IF(!?ok, ?why, IF(?status = "undeterminable", {vwhy}, "")) AS ?reason)')
        return (f"OPTIONAL {{ FILTER(?ok)\n    {self.path(subj, 'value', 'n')} }}\n"
                f'  BIND(IF(?ok, "true", "undeterminable") AS ?status)\n'
                f'  BIND(IF(!?ok, ?why, "") AS ?reason)')

    def _pair(self, subj: str) -> str:
        if self.filtered():
            ol, ost, owhy = self.value_status("other", "_os")
            return (f"BIND(EXISTS {{\n    {self.path(subj, 'other', 'n')} }} AS ?_hit)\n  "
                    + "\n  ".join(ol) + "\n"
                    f'  BIND(IF(!?ok, "undeterminable", IF(!?_hit, "false",\n'
                    f'       IF({ost} = "pass", "true", IF({ost} = "fail", "false",\n'
                    f'       "undeterminable")))) AS ?status)\n'
                    f'  BIND(IF(!?ok, ?why, IF(?status = "undeterminable", {owhy}, "")) AS ?reason)\n'
                    f'  BIND(IF(?status = "true", true, IF(?status = "false", false, ?undecided)) AS ?value)')
        return (f"BIND(EXISTS {{\n    {self.path(subj, 'other', 'n')} }} AS ?hit)\n"
                f'  BIND(IF(!?ok, "undeterminable", IF(?hit, "true", "false")) AS ?status)\n'
                f'  BIND(IF(!?ok, ?why, "") AS ?reason)\n'
                f'  BIND(IF(?status = "true", true, IF(?status = "false", false, ?undecided)) AS ?value)')

    def _rank(self, subj: str) -> str:
        rank = self.decl.get("rank") or {}
        if rank.get("order") not in ("min", "max"):
            self.fail("rank.order must be min or max")
        if subj != "plc":
            self.fail("a rank result measures from a placement (`from: plc`)")
        by_iri = _expand(rank.get("by", ""))
        by = self.concept(rank["by"])
        label = self.vocab.labels.get(by_iri, by)
        better = "<" if rank["order"] == "min" else ">"

        def distance(node: str, d: str, v: str) -> str:
            return (f"?plc spo:hasPlacementDistance ?{d} .\n"
                    f"    ?{d} spo:hasDistanceType {by} ; spo:referenceElement ?{node} ;\n"
                    f"        qudt:quantityValue/qudt:numericValue ?{v} .")
        if self.filtered():
            return self._rank_filtered(subj, distance, better, label)
        return (f"OPTIONAL {{ FILTER(?ok)\n    {self.path(subj, 'cand', 'n')}\n"
                f"    OPTIONAL {{ ?cand dcterms:identifier ?cid }}\n"
                f"    OPTIONAL {{ {distance('cand', 'd', 'dv')} }} }}\n"
                f"  BIND(BOUND(?dv) && NOT EXISTS {{\n    {self.path(subj, 'alt', 'm')}\n"
                f"    {distance('alt', 'd2', 'dv2')}\n"
                f"    OPTIONAL {{ ?alt dcterms:identifier ?aid }}\n"
                f"    FILTER(?dv2 {better} ?dv || (?dv2 = ?dv && COALESCE(STR(?aid), STR(?alt))\n"
                f"                                 < COALESCE(STR(?cid), STR(?cand)))) }} AS ?best)\n"
                f'  BIND(IF(!?ok, "undeterminable", IF(!BOUND(?cand), "none",\n'
                f'       IF(!BOUND(?dv), "undeterminable", IF(?best, "true", "skip")))) AS ?status)\n'
                f"  BIND(IF(!?ok, ?why, IF(BOUND(?cand) && !BOUND(?dv),\n"
                f'       CONCAT("candidate ", COALESCE(STR(?cid), STR(?cand)), '
                f'{_literal(" has no stored " + label + " distance")}), "")) AS ?reason)\n'
                f'  BIND(IF(?status = "true", ?cand, ?undecided) AS ?value)')


    def _rank_filtered(self, subj: str, distance, better: str, label: str) -> str:
        """`rank` with a numeric filter: ranked over passing candidates; an
        undecided candidate decides nothing unless a passing one strictly
        beats it (smaller/larger distance, or equal and a smaller GlobalId)."""
        cl, cst, cwhy = self.value_status("_cand", "_cs")
        al, ast, _ = self.value_status("_alt", "_as")
        bl, bst, _ = self.value_status("_alt2", "_bs")

        def beats(node: str, d: str, v: str, i: str) -> str:
            return (f"{distance(node, d, v)}\n"
                    f"    OPTIONAL {{ ?{node} dcterms:identifier ?{i} }}\n"
                    f"    FILTER(?{v} {better} ?_dv || (?{v} = ?_dv && COALESCE(STR(?{i}), STR(?{node}))\n"
                    f"                                 < COALESCE(STR(?_cid), STR(?_cand))))")
        return (f"OPTIONAL {{ FILTER(?ok)\n    {self.path(subj, '_cand', '_n')}\n    "
                + "\n    ".join(cl) + "\n"
                f"    OPTIONAL {{ ?_cand dcterms:identifier ?_cid }}\n"
                f"    OPTIONAL {{ {distance('_cand', '_d', '_dv')} }} }}\n"
                f"  BIND(BOUND(?_dv) && NOT EXISTS {{\n    {self.path(subj, '_alt', '_m')}\n    "
                + "\n    ".join(al) + f"\n    FILTER({ast} != \"fail\")\n    "
                + beats("_alt", "_d2", "_dv2", "_aid") + " } AS ?_best)\n"
                f"  BIND(BOUND(?_dv) && EXISTS {{\n    {self.path(subj, '_alt2', '_q')}\n    "
                + "\n    ".join(bl) + f"\n    FILTER({bst} = \"pass\")\n    "
                + beats("_alt2", "_d3", "_dv3", "_bid") + " } AS ?_beaten)\n"
                f"  BIND({self._live(subj)} AS ?_live)\n"
                f'  BIND(IF(!?ok, "undeterminable", IF(!BOUND(?_cand) || ({cst} = "fail" && !?_live), "none",\n'
                f'       IF({cst} = "fail", "skip",\n'
                f'       IF({cst} = "undecided", IF(?_beaten, "skip", "undeterminable"),\n'
                f'       IF(!BOUND(?_dv), "undeterminable", IF(?_best, "true", "skip")))))) AS ?status)\n'
                f'  BIND(IF(?status != "undeterminable", "", IF(!?ok, ?why,\n'
                f'       IF({cst} = "undecided", {cwhy},\n'
                f'       CONCAT("candidate ", COALESCE(STR(?_cid), STR(?_cand)), '
                f'{_literal(" has no stored " + label + " distance")})))) AS ?reason)\n'
                f'  BIND(IF(?status = "true", ?_cand, ?undecided) AS ?value)')

def compile_declaration(name: str, decl: dict, premises: dict,
                        vocab: Vocabulary) -> str:
    """The status query for one declaration; ValueError when it names a hop,
    attribute, class, concept or premise outside the vocabulary."""
    return _Compiler(name, decl, premises, vocab).compile()
