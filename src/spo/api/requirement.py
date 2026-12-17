"""What an algorithm needs, declared in Python — the input of `validate()`.

An algorithm author states the target (optional: e.g. every external wall)
and the named inputs, each one a property OF the target, a series about it,
or a series in a ROLE relative to it (resources/registries/binding-roles.json). The
framework never sees the algorithm itself: `validate()` reports per target
whether each input is satisfied, missing or undeterminable, with evidence and
the series it bound (plan §5 M3.2).

    req = spo.Requirement(
        name="a2-uvalue",
        target=spo.Target("wall", "ExternalWall"),
        inputs=[
            spo.Input("u_value", "ThermalTransmittance", of="wall"),
            spo.Input("indoor", "AirTemperature", role="interior_side"),
            spo.Input("outdoor", "AirTemperature", role="exterior_side_or_site"),
        ],
        placement_validity="whole_window")

A Requirement compiles to the resolver's `Pattern` (binding_resolver), which
is where the semantics live; this module only checks the declaration and
(de)serialises it. `to_json()` writes the calibration-task-2.1 shape, so a
declaration can be archived next to a paper and read back with `from_json()`.

Why Python and not a JSON file (R1-Q7): the declaration lives in the same
notebook as the algorithm, the editor completes the field names, and a broken
declaration fails where it is written.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import jsonschema

from spo import vocabulary
from spo.paths import CALIBRATION_TASK_SCHEMA
from spo.tasks.binding_resolver import (ANY_OVERLAP, EXACTLY_ONE, ONE_OR_MORE,
                                        WHOLE_WINDOW, InputSpec, Pattern,
                                        TargetSpec, load_roles)

COORDINATE, ZONE = "coordinate", "zone"
GRANULARITIES = (COORDINATE, ZONE)
CARDINALITIES = (EXACTLY_ONE, ONE_OR_MORE)
PLACEMENT_VALIDITIES = (WHOLE_WINDOW, ANY_OVERLAP, None)
_SCHEMA_FILE = CALIBRATION_TASK_SCHEMA


class RequirementError(ValueError):
    """The declaration names something the framework does not know."""


@dataclass(frozen=True)
class Target:
    """The entity every case is about: `name` is how inputs refer to it,
    `concept` a spov:BuildingElementTypeScheme token (ExternalWall, …)."""
    name: str
    concept: str


@dataclass(frozen=True)
class Input:
    """One named input. A property input needs `of` (the target's name). A
    series input may give `of` (a series about the target) or `role` (a
    series in a location role relative to the target), never both, or
    neither when the requirement has no target."""
    name: str
    concept: str
    of: str | None = None
    role: str | None = None
    cardinality: str = EXACTLY_ONE
    required: bool = True
    units: frozenset[str] | None = None    # QUDT units accepted; None = any

    def __post_init__(self) -> None:
        if self.units is not None:
            object.__setattr__(self, "units", frozenset(self.units))

    @property
    def is_series(self) -> bool:
        """True when the concept is a registered observable (a quantity
        read as a time series), False for a property or a label."""
        return self.concept in vocabulary.OBSERVABLE_TOKENS

    def spec(self) -> InputSpec:
        """This input in the resolver's terms (`role` becomes
        `location_role`)."""
        return InputSpec(name=self.name, concept=self.concept, of=self.of,
                         location_role=self.role,
                         cardinality=self.cardinality, required=self.required,
                         units=self.units)


@dataclass(frozen=True)
class Requirement:
    """What an algorithm needs, declared once; `Building.validate()` checks
    a building against it and never runs the algorithm.

    name                a label for reports
    inputs              the `Input`s, in any order
    target              the entity each case is about (e.g. a room); None
                        makes one case for the whole building
    granularity         "zone" (a room is enough) or "coordinate" (every
                        required series needs a sensor with a point)
    placement_validity  None, "whole_window" (the series' common period must
                        cover the time window) or "any_overlap" (it must
                        meet it)
    mechanism           free text on how the algorithm uses the data, kept
                        in the calibration-task-2.1 document
    description, notes  free text; `notes` is ignored by equality

    Construction checks the declaration (see `problems()`) and raises
    RequirementError when anything is wrong."""

    name: str
    inputs: tuple[Input, ...]
    target: Target | None = None
    granularity: str = ZONE
    placement_validity: str | None = None
    mechanism: str | None = None
    description: str | None = None
    notes: str = field(default="", compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "inputs", tuple(self.inputs))
        problems = self.problems()
        if problems:
            raise RequirementError(f"{self.name}: " + "; ".join(problems))

    # --- compilation ----------------------------------------------------------

    @property
    def pattern(self) -> Pattern:
        """What binding_resolver evaluates."""
        return Pattern(inputs=tuple(i.spec() for i in self.inputs),
                       target=(TargetSpec(self.target.name, self.target.concept)
                               if self.target else None),
                       granularity=self.granularity,
                       placement_validity=self.placement_validity)

    @property
    def target_entity(self) -> dict | None:
        """The target as {"name", "concept"}, or None without a target."""
        return ({"name": self.target.name, "concept": self.target.concept}
                if self.target else None)

    # --- checks ---------------------------------------------------------------

    def problems(self) -> list[str]:
        """Everything wrong with the declaration (concepts exist, `of` names
        the target, roles exist, each input says whose it is)."""
        problems = []
        if self.granularity not in GRANULARITIES:
            problems.append(f"granularity must be one of {GRANULARITIES}, "
                            f"got {self.granularity!r}")
        if self.placement_validity not in PLACEMENT_VALIDITIES:
            problems.append(f"placement_validity must be one of "
                            f"{PLACEMENT_VALIDITIES[:2]} or None")
        if not self.inputs:
            problems.append("no inputs declared")
        if self.target is not None:
            try:
                vocabulary.resolve_element_type(self.target.concept)
            except KeyError as ex:
                problems.append(str(ex))
        names = [i.name for i in self.inputs]
        dupes = sorted({n for n in names if names.count(n) > 1})
        if dupes:
            problems.append(f"input names repeat: {dupes}")
        roles = load_roles()["roles"]
        for i in self.inputs:
            where = f"input {i.name!r}"
            if i.cardinality not in CARDINALITIES:
                problems.append(f"{where}: cardinality must be one of "
                                f"{CARDINALITIES}")
            if i.concept not in vocabulary.OBSERVABLE_TOKENS and \
                    i.concept not in vocabulary.FABRIC_PROPERTIES:
                problems.append(f"{where}: {i.concept!r} is neither an "
                                f"observable nor a property kind in the SPO "
                                f"concept catalog")
            if i.of is not None and (self.target is None
                                     or i.of != self.target.name):
                problems.append(f"{where}: of={i.of!r} does not name the "
                                f"target")
            if i.role is not None:
                if i.role not in roles:
                    problems.append(f"{where}: unknown role {i.role!r} "
                                    f"(known: {sorted(roles)})")
                if self.target is None:
                    problems.append(f"{where}: a role is relative to a "
                                    f"target, and the requirement has none")
                if not i.is_series:
                    problems.append(f"{where}: a role applies to series, not "
                                    f"to {i.concept!r}")
            if not i.is_series and i.of is None:
                problems.append(f"{where}: a property input must say whose "
                                f"property it is (of = the target's name)")
            if i.of is not None and i.role is not None:
                problems.append(f"{where}: give either `of` or `role`")
            if i.units is not None:
                if not i.units:
                    problems.append(f"{where}: units, when given, names at "
                                    f"least one unit")
                elif not i.is_series:
                    problems.append(f"{where}: units apply to series, not to "
                                    f"{i.concept!r}")
                unknown = sorted(u for u in i.units
                                 if not vocabulary.qudt_unit_exists(u))
                if unknown:
                    problems.append(f"{where}: {unknown} are not QUDT units")
        return problems

    def warnings(self) -> list[str]:
        """What is legal but worth a second look: a declared unit that Brick
        and QUDT do not allow for the observable. The algorithm's author may
        know better, so this never blocks (validate() emits it)."""
        out = []
        for i in self.inputs:
            if not i.units or not i.is_series:
                continue
            allowed = ({"UNITLESS"} if i.concept in vocabulary.OCCUPANT_REPORTS else
                       vocabulary.allowed_units(vocabulary.OBSERVABLES[i.concept]["brick"]).units)
            outside = sorted(i.units - allowed)
            if allowed and outside:
                out.append(f"input {i.name!r}: {outside} are not among the "
                           f"units Brick / QUDT allow for {i.concept} "
                           f"({', '.join(sorted(allowed))}); no series can "
                           f"be in them unless the provider says so")
        return out

    # --- serialisation ----------------------------------------------------------

    def to_json(self) -> dict:
        """calibration-task-2.1 shape (the archived form of a declaration)."""
        doc = {
            "label": self.name,
            "target": self.description or self.name,
            "mechanism": self.mechanism or "unspecified",
            "granularity": self.granularity,
            "inputs": [
                {k: v for k, v in {
                    "name": i.name, "concept": i.concept, "of": i.of,
                    "location_role": i.role,
                    "cardinality": (None if i.cardinality == EXACTLY_ONE
                                    else i.cardinality),
                    "required": None if i.required else False,
                    "units": sorted(i.units) if i.units is not None else None,
                }.items() if v is not None}
                for i in self.inputs],
        }
        if self.target:
            doc["target_entity"] = self.target_entity
        if self.placement_validity:
            doc["placement_validity"] = self.placement_validity
        if self.notes:
            doc["notes"] = self.notes
        jsonschema.validate(doc, _schema())
        return doc

    @classmethod
    def from_json(cls, doc: dict | str | Path, name: str | None = None
                  ) -> "Requirement":
        """Read a calibration-task document, 2.0 or 2.1 (dict, JSON text or file).
        Algorithm fields of old task files (module, adapter, params_schema, …)
        are accepted and ignored: the library never runs algorithms."""
        if isinstance(doc, Path) or (isinstance(doc, str)
                                     and not doc.lstrip().startswith("{")):
            path = Path(doc)
            name = name or path.stem
            doc = json.loads(path.read_text(encoding="utf-8"))
        elif isinstance(doc, str):
            doc = json.loads(doc)
        jsonschema.validate(doc, _schema())
        te = doc.get("target_entity")
        return cls(
            name=name or doc["label"],
            inputs=tuple(Input(name=i["name"], concept=i["concept"],
                               of=i.get("of"), role=i.get("location_role"),
                               cardinality=i.get("cardinality", EXACTLY_ONE),
                               required=i.get("required", True),
                               units=i.get("units"))
                         for i in doc["inputs"]),
            target=Target(te["name"], te["concept"]) if te else None,
            granularity=doc["granularity"],
            placement_validity=doc.get("placement_validity"),
            mechanism=doc.get("mechanism"),
            description=doc.get("target"),
            notes=doc.get("notes", ""),
        )


def _schema() -> dict:
    return json.loads(_SCHEMA_FILE.read_text(encoding="utf-8"))
