"""Lightweight handles the API returns for single entities (R1-Q5).

They carry what an algorithm author usually wants at a glance — GlobalId,
name, coordinates — and a back-reference to the `Building` so that the
spatial questions (`closest_opening`, `readings`, …) are one method call
away. Collections come back as pandas DataFrames instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from rdflib import URIRef

if TYPE_CHECKING:
    from spo.api.building import Building

_SENSOR_ROLES = ("placement", "device_pair")
_ELEMENT_ROLES = ("room", "opening")


_RETURNS = {
    "device_pair": "True or False",
    "list": "a list ([] when the graph proves there are none)",
    "one": "one value (an Element, a Room, or a number in metres or degrees), "
           "or None when the graph proves there is none",
}


def _method_doc(entry: dict, names: list[str]) -> str:
    """help() text for a generated relation method: the definition, the
    arguments with their allowed tokens, the return contract, and where the
    answer comes from."""
    call = entry.get("call_params", {})
    args = []
    for n in names:
        if n == "other":
            args.append("other  another sensor: a Sensor or its sensor_id")
        elif n in call:
            opt = " (optional: omit for all)" if n in entry.get(
                "optional_params", ()) else ""
            args.append(f"{n}  one of {', '.join(sorted(call[n]))}{opt}")
        else:
            args.append(n)
    kind = ("device_pair" if entry["subject"] == "device_pair"
            else entry.get("returns", "one"))
    source = (f"relation-queries/{entry['query_file']}" if "query_file" in entry
              else f"the declaration {entry['declare']!r} in spatial-relations.json "
                   f"(hops plus attribute filters)")
    lines = [entry.get("definition", ""), ""]
    if args:
        lines += ["Arguments:"] + [f"    {a}" for a in args] + [""]
    lines += [f"Returns {_RETURNS[kind]}, or Undeterminable(reason) when the "
              f"graph lacks the facts to decide.",
              "",
              f"Registry entry {entry['id']}@{entry['version']}, answered from "
              f"the graph alone by {source}; "
              f"same as Building.relation({entry['id']!r}, …)."]
    return "\n".join(lines)


def _registry_method(obj, name: str, roles: tuple[str, ...]):
    """A query method generated from the registry (R3-Q7): adding a relation
    to resources/registries/spatial-relations.json adds the method, with no API change.

    The method name is the entry's `api` name without its argument list;
    positional arguments bind by the names that list gives them
    (`same_zone(other, level)`: `s.same_zone(t, "Storey")`). The method calls
    `Building.relation(entry id, obj, …)`, so the answer comes from the
    entry's status query over the graph. Only entries whose subject role
    fits the object are offered: placement and device_pair on a Sensor,
    room and opening on an Element. Raises AttributeError for any other
    name, as a normal missing attribute would."""
    if name.startswith("_") or obj.building is None:
        raise AttributeError(name)
    for entry in obj.building.registry.relations:
        api, _, params = (entry.get("api") or entry["id"]).partition("(")
        if api == name and entry["subject"] in roles:
            rid = entry["id"]
            # positional arguments bind by the names the registry's `api`
            # gives them: same_room(other), room_has_opening(kind)
            names = [p.strip() for p in params.rstrip(")").split(",") if p.strip()]

            def method(*args, **kw):
                if len(args) > len(names):
                    raise TypeError(f"{name}() takes {len(names)} argument(s) "
                                    f"({', '.join(names) or 'none'}), got {len(args)}")
                both = sorted(set(names[:len(args)]) & set(kw))
                if both:
                    raise TypeError(f"{name}() got {', '.join(both)} both "
                                    f"positionally and by name")
                kw.update(zip(names, args))
                return obj.building.relation(rid, obj, **kw)
            method.__name__ = name
            method.__doc__ = _method_doc(entry, names)
            return method
    raise AttributeError(f"{type(obj).__name__} has no attribute or spatial "
                         f"relation {name!r}")


def _navigate_or_method(obj, name: str, roles: tuple[str, ...]):
    """`obj.<name>`: a one-step query when `name` is a navigation name of
    the object's node type (calling it runs the relation method of that
    name, if any, as before); otherwise the registry relation method."""
    if name.startswith("_") or name == "building" or obj.building is None:
        raise AttributeError(name)        # "building": no recursion before init
    try:
        method = _registry_method(obj, name, roles)
    except AttributeError as err:
        method, missing = None, err
    from spo.q import navigate
    q = navigate(obj, name, legacy=method)
    if q is not None:
        return q
    if method is None:
        raise missing
    return method


@dataclass(frozen=True)
class Element:
    """A building element or zone (wall, window, door, slab, room, …)."""
    guid: str
    kind: str                        # inventory kind: wall, win, door, room, …
    name: str | None
    iri: URIRef
    element_type: str | None = None  # spov token when classified (ExternalWall…)
    building: "Building | None" = field(default=None, repr=False,
                                        compare=False)
    long_name: str | None = None     # IFC LongName; `name` is the IFC Name (#45)

    def __str__(self) -> str:
        return f"{self.kind} {self.name or self.guid}"

    def to(self, target, path=None, fallback=True):
        """Path auto-fill from this element (#41): `room.to(Window)` — the
        registry fills in the navigation. `result()` gives a list or
        Undeterminable; see `spo.q.Query.to`."""
        from spo.q import Query, node_type_of
        return Query(self.building, node_type_of(self.building, self),
                     anchor=self).to(target, path, fallback)


    def __getattr__(self, name: str):
        """Navigation (#23) and relation methods, from the registry:
        `room.adjacent_rooms` is a query (`room.adjacent_rooms.sensors`),
        and calling it, `room.adjacent_rooms()`, is the relation method as
        before; `room.room_has_opening("Window")`,
        `window.opening_orientation()`. See `_registry_method`."""
        return _navigate_or_method(self, name, _ELEMENT_ROLES)

    def properties(self, kind: str | None = None):
        """This element's stored properties and classifications, one row per
        state (`Building.properties(subject=self)`)."""
        return self.building.properties(kind=kind, subject=self)

    def property(self, kind: str):
        """One property, three-valued: a PropertyValue or
        Undeterminable(reason) (`Building.property(self, kind)`). `kind` is a
        spov:PropertyKindScheme token, e.g. "ThermalTransmittance"."""
        return self.building.property(self, kind)


@dataclass(frozen=True)
class Room(Element):
    """An IfcSpace (bot:Space)."""


@dataclass(frozen=True)
class Channel:
    """One quantity a sensor measures."""
    sensor_type: str                 # Brick class local name
    observes: str | None             # SPO observable token
    unit: str | None                 # QUDT local name the readings are in
    series_key: str | None
    feature_of_interest: str | None  # GlobalId, or the reporting occupant’s sensor_id
    accuracy: dict | None = None


@dataclass(frozen=True)
class Sensor:
    """One deployment of a sensor: a physical device at one placement, or a
    virtual sensor over one validity period (no placement). A sensor_id with
    several deployments gives several Sensor objects; `deployment_id` and the
    validity tell them apart (contract 3.3)."""
    sensor_id: str
    guid: str | None                 # IfcSensor GlobalId; None when virtual or measured
    kind: str                        # "Physical" | "Virtual"
    label: str | None
    placement: URIRef | None
    point: tuple[float, float, float] | None
    channels: tuple[Channel, ...]
    valid_from: str | None = None
    valid_to: str | None = None
    deployment_id: str | None = None  # placement_id, or dep_… for a virtual one
    building: "Building | None" = field(default=None, repr=False,
                                        compare=False)

    def __str__(self) -> str:
        return f"sensor {self.sensor_id}"

    def to(self, target, path=None, fallback=True):
        """Path auto-fill from this sensor (#41): `s.to(Window)` — the
        registry fills in the navigation. `result()` gives a list or
        Undeterminable; see `spo.q.Query.to`."""
        from spo.q import Query, node_type_of
        return Query(self.building, node_type_of(self.building, self),
                     anchor=self).to(target, path, fallback)


    def __getattr__(self, name: str):
        """Navigation (#23) and relation methods for this sensor's placement,
        from the registry: `s.host_wall` is a query
        (`s.host_wall.where(type="ExternalWall")`), and calling it,
        `s.host_wall()`, is the relation method as before; `s.in_room()`,
        `s.nearest_window()`, `s.same_zone(other, "Storey")`. See
        `_registry_method`."""
        return _navigate_or_method(self, name, _SENSOR_ROLES)

    def properties(self):
        """The sensor kind and the observables of this sensor's device, one
        row each (`Building.properties(subject=self)`)."""
        return self.building.properties(subject=self)

    # --- spatial questions (delegated, so the Building owns the graph) ---

    @property
    def room(self) -> Any:
        """The room as a query (#23): `s.room.adjacent_rooms.sensors`.
        Called, `s.room()` is as before: the `Room` this sensor's placement
        is in, or None (see `Building.room_of`; a virtual sensor has no
        placement: None)."""
        from spo.q import navigate
        q = navigate(self, "room", legacy=lambda: self.building.room_of(self))
        if q is None:
            raise AttributeError("room")
        return q

    def relation(self, relation_id: str, **kw) -> Any:
        """Evaluate one registry relation with this sensor as subject:
        `Building.relation(relation_id, self, **kw)`. Returns a value, None
        (decided: there is none) or `Undeterminable(reason)`."""
        return self.building.relation(relation_id, self, **kw)

    def closest_opening(self, kind: str | None = None) -> Any:
        """Nearest window/door of the sensor's room (plan §5 M2): an Element,
        None when the room provably has none, or Undeterminable(reason).
        `kind` None, "Window" or "Door" picks nearest_opening, nearest_window
        or nearest_door — the minimum over the stored horizontal distances,
        ties to the smaller GlobalId (LA25)."""
        rid = {None: "nearest_opening", "Window": "nearest_window",
               "Door": "nearest_door"}.get(kind)
        if rid is None:
            raise ValueError(f"kind must be None, 'Window' or 'Door', "
                             f"not {kind!r}")
        return self.building.relation(rid, self)

    def readings(self, start=None, end=None, observes: str | None = None,
                 clip_to_installation: bool = True):
        """This sensor's readings in [start, end): `Building.readings(self,
        ...)`. `observes` keeps one quantity (a vocabulary token such as
        "CO2Concentration"); readings outside the installation's validity
        are dropped unless `clip_to_installation` is False."""
        return self.building.readings(self, start, end, observes=observes,
                                      clip_to_installation=clip_to_installation)
