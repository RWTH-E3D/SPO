"""ORM-style pattern queries (#23; design note 20261018 §3).

    from spo.q import Wall, between

    s = b.sensor("37")
    s.room.adjacent_rooms.sensors.where(observes="CO2Concentration")
    s.room.openings.where(type="Window", orientation=between(135, 225, "deg"))
    b.sensors.where(observes="AirTemperature",
                    host_wall=Wall.where(type="ExternalWall"))

A query is lazy and immutable: navigation (`.room`, `.adjacent_rooms`) and
`.where(...)` return a new query, checked at once against the vocabulary
(a wrong name fails here, with a "did you mean"), but nothing runs until
`.result()`, `.to_frame()`, iteration or `len()`. The whole chain compiles
into ONE declaration (spo.relations.pattern), so the three-valued answer is
consistent along the chain and the graph is queried once.

Navigation names live in the registry (`pattern.orm` / `orm_inverse`,
19 Oct 2026); node classes (`Wall`, `Room`, …) are the registry's node
types; attribute values come from spo-voc.ttl. Nothing here is a list of
names.

Every filter is three-valued: a node missing the fact (no element type, no
U-value, a value in another unit) is undecided, never silently dropped.
Anchored queries (from a sensor or element) are strict — one undecided
candidate makes the answer Undeterminable; whole-building queries
(`b.sensors`, `b.query(...)`) give one row per start node, each with its
own status (19 Oct 2026).
"""

from __future__ import annotations

import copy
import difflib
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

import pandas as pd
from spo.relations.pattern import (Exists, Pattern, PatternError, Step,
                                   _vocab, compile_disjunction, compile_pattern,
                                   evaluate)
from spo.relations.registry import load_registry
from spo.relations.results import Undeterminable

__all__ = ["between", "at_least", "at_most", "UndeterminableError", "Query",
           "GroupedQueries", "NodeClass", "PatternError"]


class UndeterminableError(Exception):
    """Iterating (or taking len() of) a query whose answer the graph cannot
    decide; `reason` says why. `to_frame()` never raises — it shows the
    undecided rows with their reasons."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def between(lo: float, hi: float, unit: str) -> dict:
    """A numeric filter lo <= value <= hi in `unit` (a QUDT name, UCUM code
    or symbol: "deg", "W/(m2.K)"). The unit is checked, never converted."""
    return {"between": [lo, hi], "unit": unit}


def at_least(x: float, unit: str) -> dict:
    """A numeric filter value >= x in `unit`."""
    return {"at_least": x, "unit": unit}


def at_most(x: float, unit: str) -> dict:
    """A numeric filter value <= x in `unit`."""
    return {"at_most": x, "unit": unit}


def _v(reg=None):
    """The pattern vocabulary of `reg` (default: the built-in registry)."""
    return _vocab(reg or load_registry())


def _nav(nodes: tuple[str, ...], reg=None) -> dict[str, tuple[str, bool]]:
    """The navigation names valid on every node type in `nodes`, each to the
    same relation and direction."""
    v = _v(reg)
    maps = [v.nav.get(n, {}) for n in nodes]
    out = dict(maps[0]) if maps else {}
    for m in maps[1:]:
        out = {k: t for k, t in out.items() if m.get(k) == t}
    return out


def _attributes(nodes: tuple[str, ...], reg=None) -> dict[str, tuple]:
    """Attribute name -> allowed values (concepts) or () for numeric."""
    v = _v(reg)
    out = None
    for n in nodes:
        spec = v.nodes[n]
        here = {a: tuple(v.values[(n, a)]) for a in spec.get("attributes", {})}
        here.update({a: () for a in v.node_numeric.get(n, {})})
        # an attribute every node type takes; its values are any node's
        out = here if out is None else {
            a: tuple(sorted(set(x) | set(here[a]))) for a, x in out.items() if a in here}
    return out or {}


def _end(start: str, steps: tuple, reg=None) -> tuple[str, ...]:
    v = _v(reg)
    here = (start,)
    # a step may carry a fourth element: the one node type it is narrowed
    # to, through its `kind` call parameter (#41: `.to(Window)` via openings)
    for rel, inverse, _, *narrow in steps:
        r = v.relations[rel]
        here = (r.frm,) if inverse else ((narrow[0],) if narrow and narrow[0] else r.to)
    return here


# --- grouping by containment level (#49) ------------------------------------

# `Space` is BOT's name for the registry node type `Room`.
_LEVEL_ALIASES = {"space": "Room"}


def _subject_iri(subject) -> str | None:
    """The graph node a whole-building row starts from: a placement IRI for a
    Sensor, the element's IRI, or a URI already in string form."""
    from spo.api.entities import Sensor
    if isinstance(subject, Sensor):
        return str(subject.placement) if subject.placement is not None else None
    iri = getattr(subject, "iri", None)
    if iri is not None:
        return str(iri)
    text = str(subject)
    return text if text.startswith(("http://", "https://", "urn:")) else None


@dataclass(frozen=True)
class _Grouping:
    """The membership computed by `Query.group_by`: group key -> subject
    IRIs, the reason behind the `none` and `undeterminable` keys, and the
    per-subject reason in each of them."""
    level: str
    by: str
    membership: dict
    reasons: dict
    subject_reasons: dict

    def slice(self, key, rows: list) -> list:
        allowed = self.membership.get(key, frozenset())
        return [row for row in rows if _subject_iri(row.subject) in allowed]


class GroupedQueries(OrderedDict):
    """An ordered mapping `level entity -> Query`, plus the explicit `none`
    (decided: no such level) and `undeterminable` (facts missing) entries.
    Iterating it keeps the groups' order (by IRI, then none, then
    undeterminable); `.reasons` says why a row is in either, and
    `.to_frame()` concatenates every group with its `group` column."""

    def __init__(self, *args, reasons: dict | None = None, **kw):
        super().__init__(*args, **kw)
        self._reasons = dict(reasons or {})

    @property
    def none(self) -> "Query | None":
        """The rows decided to belong to no node of the level (an outdoor
        sensor has no storey)."""
        return self.get("none")

    @property
    def undeterminable(self) -> "Query | None":
        """The rows whose level cannot be decided (empty when every row was
        grouped)."""
        return self.get("undeterminable")

    @property
    def reasons(self) -> dict:
        """Why the none and undeterminable groups have rows (key -> reason)."""
        return dict(self._reasons)

    def to_frame(self) -> pd.DataFrame:
        """Every group's rows, once per group, with the `group` column (and
        `group_reason` for the none and undeterminable entries)."""
        frames = [query.to_frame() for query in self.values()]
        if not frames:
            return pd.DataFrame(columns=["subject", "value", "status",
                                         "reason", "group"])
        return pd.concat(frames, ignore_index=True)


class NodeClass:
    """A node type of the registry (`Wall`, `Room`, …): `Wall.where(...)` is
    a nested filter — "a related wall such that …" — for `.where`."""

    def __init__(self, name: str, where: dict | None = None):
        _v().nodes[name]                       # KeyError for an unknown type
        self.name, self._where = name, dict(where or {})

    def where(self, **filters) -> "NodeClass":
        """This node type with more filters (AND), for nesting."""
        return NodeClass(self.name, {**self._where, **filters})

    def help(self) -> str:
        return _help((self.name,))

    def __repr__(self) -> str:
        if not self._where:
            return self.name
        args = ", ".join(f"{k}={v!r}" for k, v in sorted(self._where.items()))
        return f"{self.name}.where({args})"


def __getattr__(name: str) -> NodeClass:
    """`from spo.q import Wall`: node classes generated from the registry."""
    if name.startswith("_") or name not in _v().nodes:
        raise AttributeError(f"module 'spo.q' has no attribute {name!r}")
    return NodeClass(name)


def __dir__():
    return sorted(set(__all__) | set(_v().nodes))


def _help(nodes: tuple[str, ...], reg=None) -> str:
    v = _v(reg)
    lines = [f"{' | '.join(nodes)}", "", "navigation:"]
    for name, (rel, inverse) in sorted(_nav(nodes, reg).items()):
        r = v.relations[rel]
        to = r.frm if inverse else " | ".join(r.to)
        lines.append(f"  .{name:<18} -> {to}   ({rel}{' backwards' if inverse else ''})")
    lines += ["", "filters (.where):"]
    for attr, values in sorted(_attributes(nodes, reg).items()):
        lines.append(f"  {attr:<22} " + (", ".join(values) if values
                                          else "numeric: between / at_least / at_most, unit required"))
    for name, (rel, inverse) in sorted(_nav(nodes, reg).items()):
        r = v.relations[rel]
        to = r.frm if inverse else " | ".join(r.to)
        lines.append(f"  {name:<22} nested: {to}.where(...) — a related node such that …")
    return "\n".join(lines)


class Query:
    """A lazy pattern query. Build it by navigation and `.where`; read it
    with `.result()`, `.to_frame()`, iteration, `len()`; see why with
    `.explain()`; see what is possible with `.help()` / `dir()`."""

    def __init__(self, building, start: str, anchor=None, steps: tuple = (),
                 start_where: dict | None = None, legacy=None, registry=None,
                 alternatives: tuple = ()):
        self._b, self._start, self._anchor = building, start, anchor
        self._reg = registry or (building.registry if building is not None
                                 else load_registry())
        self._steps, self._start_where = tuple(steps), dict(start_where or {})
        self._legacy = legacy
        self._alternatives = alternatives
        self._cache: dict = {}
        self._compiled()                       # names fail here, not later

    # --- building -------------------------------------------------------

    @property
    def node_types(self) -> tuple[str, ...]:
        """The node type(s) the query is at."""
        if self._alternatives:
            return self._alternatives[0].node_types
        return _end(self._start, self._steps, self._reg)

    def __or__(self, other):
        if not isinstance(other, Query):
            return NotImplemented
        if (self.__dict__.get("_grouping") is not None
                or other.__dict__.get("_grouping") is not None):
            raise PatternError("combine queries with | before group_by, not after",
                               "group the OR'd query instead")
        left = self._alternatives or (self,)
        right = other._alternatives or (other,)
        if self._b is not other._b:
            raise PatternError("OR operands belong to different buildings")
        if self._start != other._start:
            raise PatternError(f"OR operands have different start node types: "
                               f"{self._start} and {other._start}")
        if self._anchor != other._anchor:
            raise PatternError("OR operands have different anchors")
        if self.node_types != other.node_types:
            raise PatternError(f"OR operands have different end node types: "
                               f"{self.node_types} and {other.node_types}")
        return Query(self._b, self._start, self._anchor, registry=self._reg,
                     alternatives=left + right)

    def _then(self, **kw) -> "Query":
        if self._alternatives:
            return self._carry_group(Query(
                self._b, self._start, self._anchor, registry=self._reg,
                alternatives=tuple(q._then(**kw) for q in self._alternatives)))
        args = {"steps": self._steps, "start_where": self._start_where}
        args.update(kw)
        return self._carry_group(Query(
            self._b, self._start, self._anchor, args["steps"],
            args["start_where"], registry=self._reg))

    def _carry_group(self, q: "Query") -> "Query":
        """Keep the group a `group_by` view stands for through navigation
        and `.where` (a grouped query stays one group's view)."""
        grouping = self.__dict__.get("_grouping")
        if grouping is not None:
            q.__dict__["_grouping"] = grouping
            q.__dict__["_group_key"] = self.__dict__.get("_group_key")
        return q

    def __getattr__(self, name: str) -> "Query":
        if name.startswith("_"):
            raise AttributeError(name)
        nav = _nav(self.node_types, self._reg)
        if name not in nav:
            hint = difflib.get_close_matches(name, sorted(nav), n=3, cutoff=0.6)
            raise AttributeError(
                f"{' | '.join(self.node_types)} has no navigation {name!r}"
                + (f" — did you mean {' or '.join(repr(h) for h in hint)}?" if hint
                   else f"; navigation: {', '.join(sorted(nav)) or 'none'}"))
        rel, inverse = nav[name]
        if self._alternatives:
            return self._carry_group(Query(
                self._b, self._start, self._anchor, registry=self._reg,
                alternatives=tuple(getattr(q, name) for q in self._alternatives)))
        return self._then(steps=self._steps + ((rel, inverse, {}),))

    def where(self, **filters) -> "Query":
        """More filters (AND) on the node the query is at: an attribute
        (`observes=`, `type=`, `kind=`, with one concept or a list), a numeric attribute with
        `between`/`at_least`/`at_most`, or a nested filter
        `<navigation>=<NodeClass>.where(...)`."""
        if not filters:
            return self
        if self._alternatives:
            return self._carry_group(Query(
                self._b, self._start, self._anchor, registry=self._reg,
                alternatives=tuple(q.where(**filters) for q in self._alternatives)))
        if not self._steps:
            if self._anchor is not None:
                raise PatternError("an anchored query starts at a given node; "
                                   "filter after a navigation step")
            return self._then(start_where={**self._start_where, **filters})
        rel, inverse, w, *narrow = self._steps[-1]
        q = self._then(steps=self._steps[:-1] + ((rel, inverse, {**w, **filters}, *narrow),))
        # a filter after .to() keeps what it reports (#41)
        q.__dict__.update({k: v for k, v in self.__dict__.items()
                           if k in ("_path", "_candidates", "_tried", "_to_list")})
        return q

    def group_by(self, level: str, by: str = "location") -> "GroupedQueries":
        """Group a whole-building query's rows by the `level` node each start
        node belongs to (#49), returning an ordered mapping `level entity ->
        Query` plus two explicit entries: `none` (decided: no such level,
        e.g. an outdoor sensor has no storey) and `undeterminable` (the
        facts to decide it are missing). `.reasons` says why.

        `level` is any node type of the registry (`Room` — alias `Space` —,
        `Storey`, `Site`, …), reached by the shortest auto-fill path from the
        start node type (the first candidate of `.to()`, never a fallback):
        the same relations, and so the same answers, as
        `b.query(start).to(level)`. A level the registry has no path to is
        rejected with the reachable ones; adding the relation to the
        registry makes it available.

        Group first, project afterwards: a start node with several level
        nodes appears in every group. A row's own status and value never
        change; a start node whose level is partly undecided is in the
        groups found and in `undeterminable`. `by="about"` will group by a
        series' feature of interest and needs issue #48.
        """
        from spo.relations.pattern import candidate_routes
        if by == "about":
            raise NotImplementedError(
                "group_by(by='about') needs issue #48 (feature-of-interest "
                "relations about_room / about_storey / about_building / "
                "about_site); use by='location' for now")
        if by != "location":
            raise ValueError("by must be 'location' or 'about'")
        if self._b is None:
            raise PatternError("group_by needs a building, not a symbolic chain",
                               "call it on the loaded query, not inside spo.define")
        if self._anchor is not None:
            raise PatternError("group_by needs a whole-building query",
                               "start from b.sensors, b.rooms or b.query(...)")
        if self.__dict__.get("_grouping") is not None:
            raise PatternError("this query is already grouped",
                               "group the ungrouped query instead")
        name = str(level.name if isinstance(level, NodeClass) else level).strip()
        name = _LEVEL_ALIASES.get(name.lower(), name)
        nodes = list(_v(self._reg).nodes)
        reachable = [n for n in nodes
                     if n != self._start and candidate_routes(self._start, n, self._reg)]
        if name not in reachable:
            raise PatternError(
                f"unknown group level {level!r} from {self._start}",
                "level must be one of " + (", ".join(reachable) or "none")
                + " (a node type of the registry with a path from the start)")
        path = candidate_routes(self._start, name, self._reg)[0][0]
        level_rows = Query(self._b, self._start, registry=self._reg).to(
            name, path=path, fallback=False).result()

        found: dict[str, dict] = {}       # subject IRI -> {level IRI: entity}
        undecided: dict[str, str] = {}    # subject IRI -> reason
        for row in level_rows:
            subject = _subject_iri(row.subject)
            if row.status == "true" and row.value is not None:
                found.setdefault(subject, {})[str(getattr(row.value, "iri", row.value))] = row.value
            elif row.status == "undeterminable":
                undecided[subject] = row.reason or f"the {name} cannot be decided"
        members: dict[str, set] = {}
        keys: dict[str, Any] = {}
        none, why_none, why_undecided = set(), {}, {}
        for row in self._ungrouped_result():
            subject = _subject_iri(row.subject)
            for iri, entity in found.get(subject, {}).items():
                members.setdefault(iri, set()).add(subject)
                keys[iri] = entity
            if subject in undecided:
                why_undecided[subject] = undecided[subject]
            elif subject not in found:
                none.add(subject)
                why_none[subject] = (f"{self._start.lower()} has no placement"
                                     if subject is None else
                                     f"decided: in no {name}")
        membership, items = {}, []
        for iri in sorted(members):
            key = keys[iri]
            try:
                hash(key)
            except TypeError:              # an entity class that is not hashable
                key = iri
            membership[key] = frozenset(members[iri])
            items.append((key, self._grouped_view()))
        membership["none"] = frozenset(none)
        membership["undeterminable"] = frozenset(why_undecided)
        items += [("none", self._grouped_view()),
                  ("undeterminable", self._grouped_view())]
        reasons = {k: "; ".join(sorted(set(w.values())))
                   for k, w in (("none", why_none), ("undeterminable", why_undecided)) if w}
        grouping = _Grouping(name, by, membership, reasons,
                             {**why_none, **why_undecided})
        for key, query in items:
            query.__dict__["_grouping"] = grouping
            query.__dict__["_group_key"] = key
        return GroupedQueries(items, reasons=reasons)

    def _grouped_view(self) -> "Query":
        """A lazy copy of this query; `group_by` adds the group it shows."""
        return copy.copy(self)

    def to(self, target, path: tuple[str, ...] | None = None,
           fallback: bool = True) -> "Query":
        """Path auto-fill (#41): the nodes of type `target` (a name or a
        `spo.q` class, filtered with `.where(...)`) reached from here by the
        first candidate path of the registry (`Building.paths`: shortest
        first, ties in registry order), or by `path`, one of the candidates.
        The result says which path it ran (`.path`) and lists all of them
        (`.candidates`). An anchored `.to()` gives a sorted list from
        `result()` (one value becomes `[value]`, None becomes `[]`), or
        Undeterminable; hand-written chains keep their original shape.

        Fallback (#42, 2026-10-23): when the first path finds nothing —
        a single node gives None, an empty list or Undeterminable, a whole
        building not one True row — the next candidate runs, and so on; one
        path answers the whole query. `.tried` lists the paths passed over
        with what they gave ("none" / "undeterminable"); when every path
        finds nothing, the first one answers. Choosing runs the candidates,
        so put target filters into `.to(Wall.where(...))`, not after it. A
        named `path` or `fallback=False` never falls back."""
        from spo.relations.pattern import candidate_routes
        if self._alternatives:
            # each operand may choose its own path (fallback); a mix per row
            # is never given (#42), so the user picks one path per operand
            raise PatternError(".to() on an OR query: call it on each operand "
                               "before |", "e.g. a.to(Wall, path=p) | b.to(Wall, path=p)")
        name = target.name if isinstance(target, NodeClass) else target
        where = target._where if isinstance(target, NodeClass) else {}
        here = self.node_types
        try:
            # from several node types (Window | Door): the paths every one has
            per = [dict(candidate_routes(h, name, self._reg)) for h in here]
        except ValueError as err:
            raise PatternError(str(err)) from None
        cands = [p for p in per[0] if all(p in r for r in per[1:])]
        if not cands:
            reach = [n for n in _v(self._reg).nodes
                     if all(candidate_routes(h, n, self._reg) for h in here)]
            raise PatternError(f"no auto-fill path from {' | '.join(here)} to {name}",
                               "reachable: " + (", ".join(reach) or "none"))
        chosen = cands[0] if path is None else tuple(path)
        if chosen not in cands:
            raise PatternError(f"{chosen} is not a candidate path from "
                               f"{' | '.join(here)} to {name}",
                               "candidates: " + "; ".join(map(str, cands)))
        def run(route):
            through = [frozenset().union(*(r[route][k] for r in per))
                       for k in range(len(route))]
            steps, cur = list(self._steps), here
            for k, step in enumerate(route):
                rel, inverse = _nav(cur, self._reg)[step]
                r = _v(self._reg).relations[rel]
                reached = (r.frm,) if inverse else r.to
                narrow = None
                # narrow a step to the one node type that leads on (LA53)
                if len(reached) > 1 and len(through[k]) == 1:
                    (narrow,) = through[k]
                    if inverse or narrow not in r.entry.get("call_params", {}).get("kind", {}):
                        raise PatternError(f"{rel} reaches {' | '.join(reached)} and "
                                           f"cannot be narrowed to {narrow}")
                steps.append((rel, inverse, {}, narrow))
                cur = (narrow,) if narrow else reached
            q = self._then(steps=tuple(steps))
            return q.where(**where) if where else q

        tried = []
        # no building (a chain spo.define compiles): nothing to run, no fallback
        if path is not None or not fallback or self._b is None:
            q = run(chosen)
        else:
            first = None
            for route in cands:
                q = run(route)
                first = first or q
                nothing = _finds_nothing(q)
                if nothing is None:
                    chosen = route
                    break
                tried.append((route, nothing))
            else:
                q = first                      # every path found nothing: the first
        q.__dict__.update(_path=chosen, _candidates=cands, _tried=tried,
                          _to_list=self._anchor is not None)
        if "result" in q._cache and q._to_list:
            q._cache["result"] = _as_list(q._cache["result"])
        return q

    @property
    def tried(self) -> list[tuple[tuple[str, ...], str]] | None:
        """The candidate paths `.to()` passed over before `.path`, with what
        each gave: "none" or "undeterminable" (#42)."""
        return self.__dict__.get("_tried")

    @property
    def path(self) -> tuple[str, ...] | None:
        """The navigation names `.to()` filled in; None for a query built by
        hand."""
        return self.__dict__.get("_path")

    @property
    def candidates(self) -> list[tuple[str, ...]] | None:
        """Every candidate path `.to()` chose from, the one it ran first."""
        return self.__dict__.get("_candidates")

    @property
    def group(self):
        """The level entity a `group_by` view stands for, or
        `"undeterminable"`; None for an ungrouped query."""
        return self.__dict__.get("_group_key")

    @property
    def group_reason(self) -> str | None:
        """Why this `group_by` view's level could not be decided, if it
        could not."""
        grouping = self.__dict__.get("_grouping")
        return (grouping.reasons.get(self.__dict__.get("_group_key"))
                if grouping is not None else None)

    def __call__(self, *args, **kw):
        """A one-step query taken from an entity (or `b.sensors`,
        `b.rooms`) calls the method of that name as before: `s.room()`,
        `s.host_wall()`, `b.sensors(observes=...)`."""
        if self._legacy is None:
            raise TypeError(f"{self!r} is a query, not a method: read it with "
                            f".result(), .to_frame(), iteration or len()")
        return self._legacy(*args, **kw)

    # --- compiling ------------------------------------------------------

    def _filters(self, nodes: tuple[str, ...], where: dict) -> dict:
        """ORM filters as pattern filters: a NodeClass value under a
        navigation name becomes an Exists."""
        out = {}
        nav = _nav(nodes, self._reg)
        for key, value in where.items():
            if isinstance(value, NodeClass):
                if key not in nav:
                    hint = difflib.get_close_matches(key, sorted(nav), n=3, cutoff=0.6)
                    raise PatternError(f"{' | '.join(nodes)} has no navigation {key!r} "
                                       f"for a nested filter",
                                       f"did you mean {' or '.join(map(repr, hint))}?"
                                       if hint else "navigation: " + ", ".join(sorted(nav)))
                rel, inverse = nav[key]
                out[key] = Exists(rel, value.name,
                                  self._filters((value.name,), value._where), inverse)
            else:
                out[key] = value
        return out

    def _pattern(self) -> Pattern:
        steps, here = [], (self._start,)
        for rel, inverse, w, *narrow in self._steps:
            nxt = _end(self._start, tuple(self._steps[:len(steps) + 1]), self._reg)
            params = {"kind": narrow[0]} if narrow and narrow[0] else {}
            steps.append(Step(rel, inverse, params=params, where=self._filters(nxt, w)))
            here = nxt
        return Pattern(self._start, tuple(steps),
                       where=self._filters((self._start,), self._start_where))

    def _compiled(self):
        if "compiled" not in self._cache:
            if self._alternatives:
                self._cache["compiled"] = compile_disjunction(
                    tuple(q._compiled() for q in self._alternatives), self._reg)
            elif not self._steps and self._anchor is not None:
                self._cache["compiled"] = None          # the anchor itself
            else:
                self._cache["compiled"] = compile_pattern(
                    self._pattern(), registry=self._reg,
                    anchored=self._anchor is not None)
        return self._cache["compiled"]

    # --- reading ----------------------------------------------------------

    def _subject(self):
        from spo.api.entities import Sensor
        a = self._anchor
        if isinstance(a, Sensor):
            return a.placement if a.placement is not None else Undeterminable(
                f"{a} is virtual: it has no placement")
        return a.iri

    def result(self):
        """Anchored: an entity, a sorted list of them, None, or
        Undeterminable(reason); after `.to()`, always a list or
        Undeterminable. Whole-building: a list of Row(subject,
        value, status, reason) with entities, one per start node and value.
        A `group_by` view returns only its group's rows, with the same
        statuses as the ungrouped query."""
        grouping = self.__dict__.get("_grouping")
        rows = self._ungrouped_result()
        if grouping is None:
            return rows
        return grouping.slice(self.__dict__.get("_group_key"), rows)

    def _ungrouped_result(self):
        """The whole-building answer before a `group_by` view slices it."""
        if "result" in self._cache:
            return self._cache["result"]
        c = self._compiled()
        b = self._b
        if c is None:
            out = self._anchor
        elif self._anchor is not None:
            subj = self._subject()
            if isinstance(subj, Undeterminable):
                out = subj
            else:
                v = evaluate(b._union_cached(), c, subj)
                if isinstance(v, list):
                    out = sorted((b._py(x) for x in v), key=_key)
                elif v is None or isinstance(v, Undeterminable):
                    out = v
                else:
                    out = b._py(v)
        else:
            from spo.relations.pattern import Row
            out = [Row(b._py(r.subject), None if r.value is None else b._py(r.value),
                       r.status, r.reason)
                   for r in evaluate(b._union_cached(), c)]
        if self.__dict__.get("_to_list"):
            out = _as_list(out)
        self._cache["result"] = out
        return out

    def to_frame(self) -> pd.DataFrame:
        """The answer as rows: `value`, `status` ("true" | "none" |
        "undeterminable"), `reason`; a whole-building query adds `subject`
        first. Never raises for undecided data."""
        r = self.result()
        if self._anchor is None:
            frame = pd.DataFrame(
                [{"subject": x.subject, "value": x.value,
                  "status": x.status, "reason": x.reason} for x in r],
                columns=["subject", "value", "status", "reason"])
            grouping = self.__dict__.get("_grouping")
            if grouping is not None:
                key = self.__dict__.get("_group_key")
                frame["group"] = key
                if key in ("none", "undeterminable") and r:
                    frame["group_reason"] = [
                        grouping.subject_reasons.get(_subject_iri(row.subject), "")
                        for row in r]
            return frame
        if isinstance(r, Undeterminable):
            rows = [{"value": None, "status": "undeterminable", "reason": r.reason}]
        elif r is None or (self.__dict__.get("_to_list") and r == []):
            rows = [{"value": None, "status": "none", "reason": ""}]
        else:
            rows = [{"value": x, "status": "true", "reason": ""}
                    for x in (r if isinstance(r, list) else [r])]
        return pd.DataFrame(rows, columns=["value", "status", "reason"])

    def _values(self) -> list:
        r = self.result()
        if self._anchor is not None:
            if isinstance(r, Undeterminable):
                raise UndeterminableError(r.reason)
            return [] if r is None else (r if isinstance(r, list) else [r])
        undecided = sorted({x.reason for x in r if x.status == "undeterminable"})
        if undecided:
            raise UndeterminableError("; ".join(undecided))
        out, seen = [], set()
        for x in r:
            if x.status == "true" and x.value is not None and _key(x.value) not in seen:
                seen.add(_key(x.value))
                out.append(x.value)
        return out

    def __iter__(self):
        """The distinct decided values; UndeterminableError when the answer
        (anchored) or any row (whole-building) cannot be decided."""
        return iter(self._values())

    def __len__(self) -> int:
        return len(self._values())

    def __bool__(self) -> bool:
        """A query object is always true: `if b.sensors:` must not run it.
        Use `len(q)` or `q.result()` to ask whether it has answers."""
        return True

    @property
    def __signature__(self):
        """inspect.signature of the method a one-step query stands for."""
        import inspect
        if self._legacy is None:
            raise AttributeError("__signature__")
        return inspect.signature(self._legacy)

    def explain(self) -> str:
        """The chain, the reasons when the answer is undecided (it runs the
        query if it has not run yet), and the compiled SPARQL."""
        lines = [repr(self)]
        if self._compiled() is not None:
            self.result()                     # the reasons need the answer
        r = self.result()
        reasons = ([r.reason] if isinstance(r, Undeterminable) else
                   sorted({x.reason for x in r if getattr(x, "status", "") == "undeterminable"})
                   if isinstance(r, list) and self._anchor is None else [])
        if reasons:
            lines += ["", "undeterminable because:"] + [f"  {x}" for x in reasons]
        grouping = self.__dict__.get("_grouping")
        if grouping is not None and grouping.reasons.get(self.__dict__.get("_group_key")):
            lines += ["", "group undecidable because:",
                      f"  {grouping.reasons[self.__dict__['_group_key']]}"]
        c = self._compiled()
        lines += ["", c.text if c is not None else "(the anchor itself: no query)"]
        return "\n".join(lines)

    def help(self) -> str:
        """Navigation names and filters valid where the query is; for a
        one-step query from an entity, also the method calling it runs."""
        text = _help(self.node_types, self._reg)
        if self._legacy is not None and getattr(self._legacy, "__doc__", None):
            # a built-in function first: what calling it does, then where
            # the query can go on from here
            return ("called, as before:\n" + self._legacy.__doc__
                    + "\n\nas a query, from here on: " + text)
        return text

    def __dir__(self):
        return sorted(set(_nav(self.node_types, self._reg)) |
                      {"where", "group_by", "result", "to_frame", "explain",
                       "help", "node_types"})

    def __repr__(self) -> str:
        if self._alternatives:
            return "<Query " + " | ".join(repr(q)[7:-1] for q in self._alternatives) + ">"
        head = (f"{self._anchor}" if self._anchor is not None
                else f"all {self._start}")
        if self._start_where:
            head += ".where(" + ", ".join(f"{k}={v!r}" for k, v in
                                          sorted(self._start_where.items())) + ")"
        v = _v(self._reg)
        for rel, inverse, w, *narrow in self._steps:
            r = v.relations[rel]
            name = r.entry["pattern"].get("orm_inverse" if inverse else "orm") or rel
            head += f".{name}" + (f"[{narrow[0]}]" if narrow and narrow[0] else "")
            if w:
                head += ".where(" + ", ".join(f"{k}={x!r}" for k, x in sorted(w.items())) + ")"
        return f"<Query {head}>"


def _finds_nothing(q: "Query") -> str | None:
    """None when the query finds something; otherwise "undeterminable" or
    "none" (#42): a single node gives None, an empty list or Undeterminable;
    a whole building has no True row."""
    r = q.result()
    if q._anchor is None:
        if any(row.status == "true" for row in r):
            return None
        return "undeterminable" if any(row.status == "undeterminable" for row in r) else "none"
    if isinstance(r, Undeterminable):
        return "undeterminable"
    return "none" if r is None or r == [] else None


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, (list, Undeterminable)):
        return value
    return [value]


def _key(x) -> str:
    """A stable sort key for entities: GlobalId, or sensor_id."""
    return str(getattr(x, "guid", None) or getattr(x, "sensor_id", None)
               or getattr(x, "iri", None) or x)


def node_type_of(building, entity) -> str:
    """The registry node type of a Sensor / Element: the node type whose
    class the entity's IRI carries in the graph (a Sensor is a placement)."""
    from spo.api.entities import Sensor
    if isinstance(entity, Sensor):
        return "Sensor"
    from rdflib.namespace import RDF
    from spo.relations.declare import _expand
    types = set(building._union_cached().objects(entity.iri, RDF.type))
    hits = [n for n, spec in _v(building.registry).nodes.items()
            if _expand(spec["class"]) in types]
    if len(hits) != 1:
        raise TypeError(f"{entity} is not one node type of the pattern vocabulary "
                        f"({hits or 'none'})")
    return hits[0]


def navigate(entity, name: str, legacy=None) -> Query | None:
    """`entity.<name>` as a one-step query when `name` is a navigation name
    of its node type; None otherwise. `legacy` is what calling it does."""
    b = entity.building
    if b is None:
        return None
    try:
        node = node_type_of(b, entity)
    except TypeError:
        return None
    nav = _v(b.registry).nav.get(node, {})
    if name not in nav:
        return None
    rel, inverse = nav[name]
    entry = _v(b.registry).relations[rel].entry
    required = set(entry.get("call_params", {})) - set(entry.get("optional_params", ()))
    if required and not inverse and legacy is not None:
        return _ParamMethod(legacy, sorted(required))
    q = Query(b, node, anchor=entity, steps=((rel, inverse, {}),))
    q._legacy = legacy
    return q


class _ParamMethod:
    """A relation that needs call parameters (a user relation with
    `params`, #27), taken as an attribute: not a query until the
    parameters are given, so calling it runs the relation method."""

    def __init__(self, method, params: list[str]):
        self._method, self._params = method, params
        self.__doc__ = method.__doc__

    def __call__(self, *args, **kw):
        return self._method(*args, **kw)

    def help(self) -> str:
        return (f"needs {', '.join(self._params)}; called as a method:\n\n"
                + (self._method.__doc__ or ""))

    @property
    def __signature__(self):
        import inspect
        return inspect.signature(self._method)

    def __repr__(self) -> str:
        return f"<relation {self._method.__name__}({', '.join(self._params)})>"


def from_building(building, node: str | NodeClass, legacy=None) -> Query:
    """Every node of a type (whole-building): `b.sensors`, `b.query("Wall")`."""
    name = node.name if isinstance(node, NodeClass) else node
    v = _v(building.registry)
    if name not in v.nodes:
        hint = difflib.get_close_matches(name, sorted(v.nodes), n=3, cutoff=0.6)
        raise PatternError(f"unknown node type {name!r}",
                           f"did you mean {' or '.join(map(repr, hint))}?" if hint
                           else "node types: " + ", ".join(sorted(v.nodes)))
    where = node._where if isinstance(node, NodeClass) else {}
    q = Query(building, name, start_where=where)
    q._legacy = legacy
    return q
