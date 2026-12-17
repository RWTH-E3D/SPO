"""spo — sensor spatial context from IFC, as a knowledge graph, for algorithm
developers.

    import spo
    b = spo.load("house.ifc", placements="house-placements.json")
    b.sensor("03").closest_opening("Window")
    b.sensors(observes="CO2Concentration", in_room_with="Window")
    report = b.validate(spo.Requirement(...))

Imports are lazy so that `import spo` stays cheap and submodules (the
pipeline stages) can be used without pulling in the API layer.
"""

from __future__ import annotations

__all__ = ["load", "define", "Building", "Requirement", "Input", "Target",
           "Sensor", "Element", "Room", "ValidationReport", "Undeterminable",
           "UnitWarning"]


def __getattr__(name):
    if name == "define":
        from spo.user_relations import define
        return define
    if name in ("load", "Building", "GraphInvalid", "UnitWarning"):
        from spo.api import building
        return getattr(building, name)
    if name in ("Requirement", "Input", "Target", "RequirementError"):
        from spo.api import requirement
        return getattr(requirement, name)
    if name in ("Sensor", "Element", "Room", "Channel"):
        from spo.api import entities
        return getattr(entities, name)
    if name == "ValidationReport":
        from spo.api.report import ValidationReport
        return ValidationReport
    if name == "Undeterminable":
        from spo.relations.results import Undeterminable
        return Undeterminable
    raise AttributeError(f"module 'spo' has no attribute {name!r}")
