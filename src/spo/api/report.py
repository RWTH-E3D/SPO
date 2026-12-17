"""The result of `Building.validate()` (plan §5 M3.2).

A thin, read-only wrapper over the sufficiency report dict: attribute access
for the common questions, `.to_frame()` for one row per (case, input,
dimension), and `.bindings()` for which series, value or label the resolver
chose — the data an algorithm author then reads with `series()` or
`readings()`. Nothing here runs an algorithm.
"""

from __future__ import annotations

import json

import pandas as pd


class ValidationReport:
    """Is the data sufficient for a Requirement? One case per target (or a
    single case when the requirement has no target); a case is complete
    when every required input is satisfied on every dimension. `raw` is the
    resolver's report dict; `bool(report)` is `report.sufficient`."""

    def __init__(self, raw: dict):
        self.raw = raw

    # --- the headline ---------------------------------------------------------

    @property
    def sufficient(self) -> bool:
        """True when at least one case is complete (the old `runnable`)."""
        return bool(self.raw["runnable"])

    @property
    def verdict(self) -> str:
        """One sentence summing up the outcome, for people."""
        return self.raw["verdict"]

    @property
    def cases(self) -> list[dict]:
        """Every case as a dict: target id and label, `complete`, and its
        `constraints` (input, dimension, status, reason, evidence)."""
        return self.raw["cases"]

    @property
    def complete_cases(self) -> list[dict]:
        """The cases whose required inputs are all satisfied."""
        return [c for c in self.cases if c["complete"]]

    @property
    def warnings(self) -> list[str]:
        """What is legal but worth a second look: a declared unit Brick /
        QUDT do not allow, or one input bound to series in different units."""
        return self.raw.get("warnings", [])

    def __bool__(self) -> bool:
        return self.sufficient

    def __repr__(self) -> str:
        return (f"<ValidationReport {self.raw.get('requirement')}: "
                f"{self.raw['complete_case_count']}/{self.raw['case_count']} "
                f"case(s) complete — {self.verdict[:80]}>")

    # --- tables ------------------------------------------------------------------

    def to_frame(self) -> pd.DataFrame:
        """One row per (case, input, dimension) with status and reason."""
        rows = []
        for case in self.cases:
            for con in case["constraints"]:
                rows.append({
                    "target": case.get("target_id"),
                    "target_label": case.get("target_label"),
                    "input": con["input"],
                    "dimension": con["dimension"],
                    "status": con["status"],
                    "optional": bool(con.get("optional")),
                    "reason": con.get("reason"),
                })
        return pd.DataFrame(rows, columns=["target", "target_label", "input",
                                           "dimension", "status", "optional",
                                           "reason"])

    def bindings(self) -> pd.DataFrame:
        """Which series, numeric value or text label each input of each
        complete case bound."""
        rows = []
        for case in self.complete_cases:
            for con in case["constraints"]:
                if con["status"] != "satisfied" or con["input"] == "*":
                    continue
                ev = con.get("evidence") or {}
                # a series can be bound by a spatial role (relative to the
                # target) or by ownership (A1: no target) — the evidence
                # says which, not the dimension
                if ev.get("series"):
                    series = ev.get("series")
                    # one series: `unit`; several (one_or_more): `units` by key
                    units = (ev.get("units") or {} if isinstance(series, list)
                             else {series: ev.get("unit")})
                    for s in (series if isinstance(series, list) else [series]):
                        rows.append({
                            "target": case.get("target_id"),
                            "input": con["input"], "series": s,
                            "value": None, "text": None, "unit": units.get(s),
                            "method": (ev.get("methods") or {}).get(s)
                                      or ev.get("method")})
                elif "value" in ev or "string_value" in ev:
                    rows.append({
                        "target": case.get("target_id"),
                        "input": con["input"], "series": None,
                        "value": ev.get("value"),
                        "text": ev.get("string_value"),
                        "unit": ev.get("unit"),
                        "method": ev.get("source")})
        return pd.DataFrame(rows, columns=["target", "input", "series",
                                           "value", "text", "unit", "method"])

    def to_json(self) -> str:
        """The whole report as indented JSON (for archiving a run)."""
        return json.dumps(self.raw, indent=2, ensure_ascii=False, default=str)
