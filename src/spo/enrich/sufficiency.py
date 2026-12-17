"""Per-task data sufficiency — "can this task run, and if not, what is
missing?" (CQ-F2). Stage L3c.

This is the check that makes the framework fail visibly instead of letting an
algorithm crash halfway through. `spo.Building.validate()` calls `check()`
with a `Requirement` and returns the report as a `ValidationReport`; nothing
here runs an algorithm.

v0.6 (24 Sep 2026) — relational sufficiency. The question is no longer "does
each required concept occur somewhere in the graph": a U-value on some wall
and an external wall somewhere else used to pass. The task declares a PATTERN
(task schema 2.0: target_entity + inputs), and spo.tasks.binding_resolver
judges every input per candidate target along three dimensions — ownership,
spatial, temporal — each ending satisfied, missing, undeterminable or
ambiguous, with its evidence or its reason. This module turns those cases into
the verdict and the list of rejected series (`gaps`).

v0.7 (24 Sep 2026) — the 1.0 view's flat fields `usable_placements` and
`fabric_missing` are gone: a case's `placements` and its constraints say the
same thing per target.

Nothing here branches on a task id; the pattern, the roles and the concepts
all come from data.

History: v0.2 fabric properties, v0.3 element types, v0.4 per-observable
coverage and distance/zone types, v0.5 element types from
spo:hasElementType — all dataset-level presence checks, replaced by v0.6.

There is no command line (retired with the CLI, 25 Sep 2026).
"""

from __future__ import annotations

import datetime

from rdflib import Graph

from spo.provenance.run_logger import RunLogger
from spo.tasks.binding_resolver import (SATISFIED, Resolver)
from spo.api.requirement import Requirement

def _blocking(case: dict) -> list[dict]:
    return [c for c in case["constraints"]
            if c["status"] != SATISFIED and not c.get("optional")]


def _describe(con: dict) -> str:
    what = con.get("reason") or con["status"]
    return f"{con['input']} ({con['dimension']}) {con['status']}: {what}"


def _verdict(task: Requirement, cases: list[dict]) -> str:
    complete = [c for c in cases if c["complete"]]
    if complete:
        return "sufficient"
    if not cases:
        return (f"INSUFFICIENT: no {task.target_entity['concept']} in the "
                "data" if task.target_entity else "INSUFFICIENT: nothing to "
                "bind")
    # the case that is closest to runnable explains the gap best
    closest = min(cases, key=lambda c: (len(_blocking(c)), c["target_id"] or ""))
    where = (f" — closest: {closest['target_label'] or closest['target_id']}"
             if closest["target_id"] else "")
    head = (f"0 of {len(cases)} case(s) complete{where}: "
            if task.target_entity else "")
    return "INSUFFICIENT: " + head + "; ".join(
        _describe(c) for c in _blocking(closest))


def _gaps(cases: list[dict]) -> list[dict]:
    """Rejected candidates in the view's 1.0 gap shape, one per series."""
    seen: dict[tuple, dict] = {}
    for case in cases:
        for r in case["rejected"]:
            pid = r["placement_id"] or r["series"]
            key = (pid, r["observes"])
            if key not in seen:
                seen[key] = {"placement_id": pid, "observes": r["observes"],
                             "label": r["label"],
                             "timeseries_ref": r["timeseries_ref"],
                             "missing": list(r["missing"])}
    return sorted(seen.values(), key=lambda g: (g["placement_id"], g["observes"]))


def check(task: Requirement, graph: Graph, series_ranges: dict,
          log: RunLogger | None = None, *, asserted: Graph | None = None,
          time_window: dict | None = None) -> dict:
    """Sufficiency report for one requirement.

    `graph` is asserted + derived merged; `asserted` alone, when given, lets
    every piece of evidence say which graph it came from. `series_ranges` is
    `ts_store.ranges()`: which series have readings, and from when to when.
    """
    res = Resolver(graph, asserted=asserted,
                   series_ranges=series_ranges).resolve(task.pattern,
                                                        time_window)
    cases = res["cases"]
    complete = [c for c in cases if c["complete"]]
    report = {
        "requirement": task.name,
        "description": task.description,
        "mechanism": task.mechanism,
        "granularity": task.granularity,
        "target_entity": task.target_entity,
        "inputs": [i.name for i in task.pattern.inputs],
        "checked_at": datetime.datetime.now(datetime.timezone.utc)
                      .isoformat(timespec="seconds"),
        "resolver_version": res["resolver_version"],
        "time_window": res["time_window"],
        "placement_validity": res["placement_validity"],
        "case_count": len(cases),
        "complete_case_count": len(complete),
        "cases": cases,
        # rejected series across all cases (view meta.sufficiency.gaps)
        "gaps": _gaps(cases),
        "runnable": res["runnable"],
        "verdict": _verdict(task, cases),
    }
    if log:
        log.info("sufficiency", requirement=task.name, runnable=report["runnable"],
                 cases=len(cases), complete=len(complete),
                 time_window=time_window)
        for case in cases:
            for con in _blocking(case):
                log.warning("sufficiency-gap", requirement=task.name,
                            target=case["target_id"], input=con["input"],
                            dimension=con["dimension"], status=con["status"],
                            reason=con.get("reason"))
    return report
