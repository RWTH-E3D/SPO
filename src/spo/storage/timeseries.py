"""Time-series store — the thin data-access API of the hybrid storage design.

Dense observation values live in a relational store, the graph holds only the
anchors and the join key (`timeseries_ref`). Architecture note §3: no Ontop /
VKG at this stage; a thin Python API bridges the two instead.

Backend is a SQLAlchemy URL, so swapping SQLite for TimescaleDB is a
configuration change, not a code change:

    SPO_TIMESERIES_URL=postgresql+psycopg2://user:pw@host:5432/spo

Default is `sqlite:///data/interim/timeseries.sqlite` — no service to run, so
the pipeline works end-to-end on a laptop; `spo.load` passes
`<cache root>/timeseries.sqlite` instead.

Table `readings(series, ts, value, source_column, source_unit)`.

`series` is an IDENTITY — `{dataset}/{sensor_id}/{observable}` — not a storage path. It
used to be `{sheet}/{column}`, which meant the graph had to know how somebody
else's export file was laid out, and renaming a sheet silently broke the join.
The export's own column name is kept alongside as provenance, so a value can
still be traced back to where it came from and a re-mapping can tell which
series need reloading.

`source_unit` records the unit the provider said the column was in. It is not
a second source of truth for the unit of a series — that is the canonical unit
of the observable, in `spo.vocabulary`, and a column in any other unit is
refused at ingest rather than stored and converted later. What it records is
the CLAIM, which is what makes a wrong claim traceable afterwards.
"""

from __future__ import annotations

import datetime
import os
from collections.abc import Iterable

import pandas as pd
from sqlalchemy import (Column, DateTime, Float, Index, MetaData, String,
                        Table, create_engine, delete, func, inspect, select)
from sqlalchemy.engine import Engine

from spo.paths import DATA_INTERIM

DEFAULT_URL = f"sqlite:///{DATA_INTERIM / 'timeseries.sqlite'}"

_metadata = MetaData()
READINGS = Table(
    "readings", _metadata,
    Column("series", String(128), nullable=False),
    Column("ts", DateTime, nullable=False),
    Column("value", Float, nullable=False),
    # provenance, not identity: where this value sat in the source file, and
    # what the provider claimed its unit was
    Column("source_column", String(128), nullable=True),
    Column("source_unit", String(64), nullable=True),
    Index("ix_readings_series_ts", "series", "ts"),
)

VALUE_COLUMNS = ("series", "ts", "value", "source_column", "source_unit")


def engine(url: str | None = None) -> Engine:
    """Engine for the configured backend; creates the table if absent."""
    url = url or os.environ.get("SPO_TIMESERIES_URL") or DEFAULT_URL
    if url.startswith("sqlite:///"):
        from pathlib import Path
        Path(url[len("sqlite:///"):]).parent.mkdir(parents=True, exist_ok=True)
    eng = create_engine(url, future=True)
    _metadata.create_all(eng)          # only creates what is absent
    _check_shape(eng, url)
    return eng


class StoreOutOfDate(RuntimeError):
    """The existing store predates the current table definition."""


def _check_shape(eng: Engine, url: str) -> None:
    """Refuse an old table rather than failing later with an opaque SQL error.

    `create_all` will not alter a table that already exists, so a store
    written before `source_column`/`source_unit` existed would take an insert
    and reject it deep inside the driver. Migrating it automatically would be
    worse than saying so: the series keys in such a store are the old
    `{sheet}/{column}` form as well, so its contents are stale whatever
    happens to its columns.
    """
    have = {c["name"] for c in inspect(eng).get_columns("readings")}
    missing = set(VALUE_COLUMNS) - have
    if missing:
        raise StoreOutOfDate(
            f"the time-series store at {url} was written by an older version "
            f"and is missing {sorted(missing)}. Its series keys are the old "
            f"{{sheet}}/{{column}} form too, so re-ingest rather than migrate: "
            f"delete the store and run `spo timeseries` again.")


def write(df: pd.DataFrame, eng: Engine) -> dict[str, int]:
    """Upsert long-format readings (columns: series, ts, value [, provenance]).

    Idempotent by replacement: every series present in `df` is deleted first,
    so re-running an ingest never duplicates rows.
    """
    missing = {"series", "ts", "value"} - set(df.columns)
    if missing:
        raise ValueError(f"readings frame missing columns: {sorted(missing)}")
    for optional in ("source_column", "source_unit"):
        if optional not in df.columns:
            df = df.assign(**{optional: None})
    df = df[list(VALUE_COLUMNS)].dropna(subset=["value"])
    counts = df.groupby("series").size().to_dict()
    with eng.begin() as conn:
        for series in counts:
            conn.execute(delete(READINGS).where(READINGS.c.series == series))
        if len(df):
            conn.execute(READINGS.insert(), df.to_dict("records"))
    return {k: int(v) for k, v in counts.items()}


def delete_series(refs: Iterable[str], eng: Engine) -> None:
    """Remove every reading of these series (one transaction) — used when a
    series' source export disappeared or no longer yields readings, so stale
    values cannot outlive their source."""
    refs = list(refs)
    if not refs:
        return
    with eng.begin() as conn:
        conn.execute(delete(READINGS).where(READINGS.c.series.in_(refs)))


def read(refs: Iterable[str], eng: Engine,
         start=None, end=None) -> pd.DataFrame:
    """Long-format readings for the given series refs, ordered by (series, ts).

    The interval is half-open, [start, end) — the same convention as the
    resolver's time window and the installation validity (plan M3.1), so a
    reading at exactly `end` belongs to the next window, never to both."""
    refs = list(refs)
    stmt = select(READINGS).where(READINGS.c.series.in_(refs))
    if start is not None:
        stmt = stmt.where(READINGS.c.ts >= pd.Timestamp(start).to_pydatetime())
    if end is not None:
        stmt = stmt.where(READINGS.c.ts < pd.Timestamp(end).to_pydatetime())
    stmt = stmt.order_by(READINGS.c.series, READINGS.c.ts)
    with eng.connect() as conn:
        return pd.DataFrame(conn.execute(stmt).mappings().all(),
                            columns=list(VALUE_COLUMNS))


def available(eng: Engine) -> set[str]:
    """Series refs currently in the store — used for the sufficiency check."""
    with eng.connect() as conn:
        rows = conn.execute(select(READINGS.c.series).distinct()).scalars()
        return set(rows)


def ranges(eng: Engine, refs: Iterable[str] | None = None
           ) -> dict[str, tuple[datetime.datetime, datetime.datetime, int]]:
    """{series: (first ts, last ts, reading count)} — the time dimension of
    the sufficiency check reads WHEN each series has data without loading it.
    One indexed GROUP BY over (series, ts); `refs` narrows it."""
    stmt = select(READINGS.c.series, func.min(READINGS.c.ts),
                  func.max(READINGS.c.ts), func.count())
    if refs is not None:
        stmt = stmt.where(READINGS.c.series.in_(list(refs)))
    stmt = stmt.group_by(READINGS.c.series)
    with eng.connect() as conn:
        return {s: (pd.Timestamp(lo).to_pydatetime(),
                    pd.Timestamp(hi).to_pydatetime(), int(n))
                for s, lo, hi, n in conn.execute(stmt)}
