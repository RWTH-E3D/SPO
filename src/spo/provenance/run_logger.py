"""Run logging for the SPO ABox pipeline.

Every run mints a run_id and writes:
  - every event as a JSON line to  <log_dir>/{ts}_{script}_{run_id}.jsonl
    (default log_dir: spo.paths.LOGS; `spo.load` uses <cache root>/logs),
    flushed line by line, and
  - warnings, errors, run-start and run-end also as one-line messages to
    the console (stderr); other info events go to the file only.

Events may carry an `assumption` ID from the assumptions register in
`docs/developer-guide.md`; violations and warnings can thus be traced to
the assumption they concern. The run_id is the
designated join key for the future named-graph-per-run provenance layer
(one prov:Activity per run; the JSONL file is its trace).

Usage:
    from spo.provenance.run_logger import RunLogger
    log = RunLogger("parse_ifc", "0.3.0")
    log.info("start", source_file="x.ifc", sha256="...")
    log.warning("unit-scaled", assumption="P5", scale=0.001)
    log.error("register-wall-missing", assumption="B4", guid="...")
    log.close(status="ok")           # writes the closing summary event
"""

from __future__ import annotations

import datetime
import json
import sys
import uuid
from pathlib import Path

from spo.paths import LOGS as LOG_DIR


class RunLogger:
    """Structured JSON-lines log of one run of one stage: a run-start line,
    one line per event (info, warning, error) and a run-end line with the
    duration and counts. The file is
    <log_dir>/<UTC timestamp>_<script>_<run_id>.jsonl, flushed line by
    line. Warnings, errors, run-start and run-end are also printed to
    stderr; other info events go to the file only. Call `close()` to write
    run-end and close the file.
    """
    def __init__(self, script: str, version: str,
                 log_dir: Path | None = None) -> None:
        self.script = script
        self.version = version
        self.run_id = uuid.uuid4().hex[:12]
        ts = datetime.datetime.now(datetime.timezone.utc)
        self.started = ts
        d = log_dir or LOG_DIR
        d.mkdir(parents=True, exist_ok=True)
        self.path = d / (f"{ts:%Y%m%dT%H%M%SZ}_{script}_{self.run_id}.jsonl")
        self._fh = self.path.open("w", encoding="utf-8")
        self.counts = {"info": 0, "warning": 0, "error": 0}
        self._emit("info", "run-start", script=script, version=version,
                   run_id=self.run_id)

    # -- core ---------------------------------------------------------------
    def _emit(self, level: str, event: str, **fields) -> None:
        rec = {
            "t": datetime.datetime.now(datetime.timezone.utc)
                 .isoformat(timespec="milliseconds"),
            "level": level,
            "event": event,
            **fields,
        }
        self._fh.write(json.dumps(rec, ensure_ascii=False,
                                  default=str) + "\n")
        self._fh.flush()
        self.counts[level] = self.counts.get(level, 0) + 1
        if level != "info" or event in ("run-start", "run-end"):
            a = f" [{fields['assumption']}]" if "assumption" in fields else ""
            detail = {k: v for k, v in fields.items()
                      if k not in ("script", "version")}
            print(f"{level.upper()}{a} {event} "
                  f"{json.dumps(detail, ensure_ascii=False, default=str)}",
                  file=sys.stderr)

    def info(self, event: str, **fields) -> None:
        """Log an informational event with its fields."""
        self._emit("info", event, **fields)

    def warning(self, event: str, **fields) -> None:
        """Log a warning event (counted in run-end)."""
        self._emit("warning", event, **fields)

    def error(self, event: str, **fields) -> None:
        """Log an error event (counted in run-end)."""
        self._emit("error", event, **fields)

    # -- lifecycle -----------------------------------------------------------
    def close(self, status: str = "ok", **fields) -> None:
        """Write the run-end line (status, duration, warning and error counts,
        extra fields) and close the log file.
        """
        dur = (datetime.datetime.now(datetime.timezone.utc)
               - self.started).total_seconds()
        self._emit("info", "run-end", status=status,
                   duration_s=round(dur, 2),
                   warnings=self.counts.get("warning", 0),
                   errors=self.counts.get("error", 0), **fields)
        self._fh.close()
