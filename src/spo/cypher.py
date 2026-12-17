"""Cypher-style pattern queries (#24; design note 20261018 §4).

    b.match("(s:Sensor {observes: CO2Concentration}) -[in_room]-> (r:Room)"
            " <-[in_room]- (t:Sensor)")
    b.match("(s:Sensor) -[in_room]-> (:Room) -[has_opening]->"
            " (w {type: Window, orientation: 135..225 deg})", s=b.sensor("37"))

A second front end on the same vocabulary and compiler as the ORM one
(spo.q): the text is parsed into exactly the query the equivalent ORM chain
builds, so both answer identically. Five rules:

1. nodes  `(var:Type {props})`; only the first node needs `:Type`
2. edges  `-[relation]->` walks a pattern relation left to right,
          `<-[relation]-` right to left (the left node is its to-node)
3. props  `key: Value` (a concept name or a quoted string),
          `key: lo..hi UNIT`, `key: >= x UNIT`, `key: <= x UNIT`
4. anchor `b.match(text, s=sensor)` binds the first variable: a strict
          answer; without it, one row per start node (whole building)
5. value  the last node

The text is one chain; branches and cycles are out of scope.
"""

from __future__ import annotations

import difflib
import re

from spo.q import Query, _v, at_least, at_most, between, node_type_of
from spo.relations.pattern import PatternError

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUM = r"-?\d+(?:\.\d+)?"
_RANGE = re.compile(rf"^({_NUM})\s*\.\.\s*({_NUM})\s+(\S.*)$")
_CMP = re.compile(rf"^(>=|<=)\s*({_NUM})\s+(\S.*)$")


class CypherSyntaxError(ValueError):
    """A pattern text that does not parse; `column` is 1-based."""

    def __init__(self, column: int, message: str):
        super().__init__(f"col {column}: {message}")
        self.column = column


class _Scanner:
    def __init__(self, text: str):
        self.text, self.i = text, 0

    def col(self) -> int:
        return self.i + 1

    def space(self) -> None:
        while self.i < len(self.text) and self.text[self.i].isspace():
            self.i += 1

    def peek(self, s: str) -> bool:
        self.space()
        return self.text.startswith(s, self.i)

    def expect(self, s: str) -> None:
        if not self.peek(s):
            found = self.text[self.i:self.i + 8] or "end of text"
            raise CypherSyntaxError(self.col(), f"expected {s!r}, found {found!r}")
        self.i += len(s)

    def ident(self, what: str) -> str:
        self.space()
        m = _IDENT.match(self.text, self.i)
        if not m:
            raise CypherSyntaxError(self.col(), f"expected {what}")
        self.i = m.end()
        return m.group()

    def at_end(self) -> bool:
        self.space()
        return self.i >= len(self.text)

    def value(self) -> tuple[str, int]:
        """The raw text of a property value: up to a top-level `,` or `}`
        (parentheses and quotes may contain either)."""
        self.space()
        start, depth, quote = self.i, 0, None
        while self.i < len(self.text):
            c = self.text[self.i]
            if quote:
                if c == "\\":
                    self.i += 1               # an escaped character
                elif c == quote:
                    quote = None
            elif c in "\"'":
                quote = c
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            elif depth == 0 and c in ",}":
                break
            self.i += 1
        if quote:
            raise CypherSyntaxError(start + 1, "unterminated string")
        raw = self.text[start:self.i].strip()
        if not raw:
            raise CypherSyntaxError(start + 1, "expected a value")
        return raw, start + 1


def _value(raw: str, col: int):
    if raw[0] in "\"'" and raw[-1] == raw[0] and len(raw) >= 2:
        return re.sub(r"\\(.)", r"\1", raw[1:-1])
    m = _RANGE.match(raw)
    if m:
        return between(_number(m.group(1), col), _number(m.group(2), col), m.group(3).strip())
    m = _CMP.match(raw)
    if m:
        f = at_least if m.group(1) == ">=" else at_most
        return f(_number(m.group(2), col), m.group(3).strip())
    if _IDENT.fullmatch(raw):
        return raw
    raise CypherSyntaxError(col, f"expected a concept name, a quoted string, "
                                 f"'lo..hi UNIT', '>= x UNIT' or '<= x UNIT', "
                                 f"not {raw!r}")


def _number(text: str, col: int = 0):
    try:
        return float(text) if "." in text else int(text)
    except ValueError:
        raise CypherSyntaxError(col, f"not a usable number: {text[:20]}…") from None


def _node(sc: _Scanner) -> tuple[str | None, str | None, dict, int]:
    """(variable, label, properties, column of the label — or where it
    would be)."""
    sc.expect("(")
    var = label = None
    sc.space()
    if _IDENT.match(sc.text, sc.i):
        var = sc.ident("a variable")
    sc.space()
    col = sc.col()
    if sc.peek(":"):
        sc.expect(":")
        sc.space()
        col = sc.col()
        label = sc.ident("a node type after ':'")
    props = {}
    if sc.peek("{"):
        sc.expect("{")
        while True:
            key = sc.ident("a property name")
            sc.expect(":")
            raw, vcol = sc.value()
            if key in props:
                raise CypherSyntaxError(vcol, f"property {key!r} given twice")
            props[key] = _value(raw, vcol)
            if sc.peek(","):
                sc.expect(",")
                continue
            sc.expect("}")
            break
    sc.expect(")")
    return var, label, props, col


def _edge(sc: _Scanner) -> tuple[str, bool]:
    """(relation, inverse); whitespace is allowed between the tokens of an
    arrow (`- [ in_room ] ->`)."""
    inverse = sc.peek("<")
    if inverse:
        sc.expect("<")
    sc.expect("-")
    sc.expect("[")
    rel = sc.ident("a relation name")
    sc.expect("]")
    sc.expect("-")
    if inverse:
        if sc.peek(">"):
            raise CypherSyntaxError(sc.col(), "an edge has one direction: "
                                              "'<-[r]-' or '-[r]->'")
    else:
        sc.expect(">")
    return rel, inverse


def parse(text: str) -> tuple[list[tuple], list[tuple]]:
    """The nodes [(var, label, props, label column)] and the edges
    [(relation, inverse)] of a chain; CypherSyntaxError otherwise."""
    sc = _Scanner(text)
    if sc.at_end():
        raise CypherSyntaxError(1, "expected '(' — an empty pattern")
    nodes, edges = [_node(sc)], []
    while not sc.at_end():
        edges.append(_edge(sc))
        nodes.append(_node(sc))
    return nodes, edges


def match(building, text: str, **anchors) -> Query:
    """The query a Cypher-style pattern stands for (see the module doc):
    the same `spo.q.Query` the ORM chain builds."""
    nodes, edges = parse(text)
    reg = building.registry
    v = _v(reg)
    var, start, props, col = nodes[0]
    if start is None:
        raise CypherSyntaxError(col, "expected ':Type' — the first node needs a "
                                     "type: (s:Sensor)")
    if start not in v.nodes:
        raise PatternError(f"col {col}: unknown node type {start!r}",
                           _hint(start, v.nodes))
    seen: dict[str, int] = {}
    for k, (name, *_rest) in enumerate(nodes):
        if name is not None and name in seen:
            raise PatternError(f"variable {name!r} names two nodes; a pattern is "
                               f"one chain, cycles are out of scope",
                               "give the later node another name")
        if name is not None:
            seen[name] = k
    for name, entity in anchors.items():
        if entity is None or not hasattr(entity, "building"):
            raise PatternError(f"{name} must be bound to a Sensor or an Element, "
                               f"not {entity!r}")
    for name in anchors:
        if name != var:
            raise PatternError(f"{name!r} is not the start variable",
                               f"only the first node can be bound: {var!r}"
                               if var else "name the first node: (s:Sensor)")
    anchor = anchors.get(var) if var else None
    if anchor is not None:
        kind = node_type_of(building, anchor)
        if kind != start:
            raise PatternError(f"{var} is bound to a {kind}, not a {start}")
        if props:
            raise PatternError("an anchored start is a given node; its properties "
                               "cannot filter it", "move them onto a later node")
    steps, here = [], (start,)
    for (rel, inverse), (_, label, nprops, lcol) in zip(edges, nodes[1:]):
        if rel not in v.relations:
            raise PatternError(f"unknown relation {rel!r}", _hint(rel, v.relations))
        r = v.relations[rel]
        reached = (r.frm,) if inverse else r.to
        if label is not None:
            if label not in v.nodes:
                raise PatternError(f"col {lcol}: unknown node type {label!r}",
                                   _hint(label, v.nodes))
            if (label,) != tuple(reached):
                if label in reached:
                    raise PatternError(
                        f"col {lcol}: {rel} reaches {' | '.join(reached)}; a label "
                        f"cannot narrow it", f"write {{type: {label}}} to filter")
                raise PatternError(f"col {lcol}: {rel} reaches {' | '.join(reached)}, "
                                   f"not {label}")
        steps.append((rel, inverse, nprops))
        here = reached
    return Query(building, start, anchor=anchor, steps=tuple(steps),
                 start_where=None if anchor is not None else props, registry=reg)


def _hint(word: str, options) -> str | None:
    from spo.relations.pattern import _did_you_mean
    return _did_you_mean(word, options)
