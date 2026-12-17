"""Wide sensor tables -> the time-series store. Stage L1c of the pipeline.

Reads the layout building-monitoring exports almost always come in — one
timestamp column plus one column per measurement channel, often one sheet per
room — and writes long-format rows to `spo.storage.timeseries`. There is
no command line: `spo.load` calls `ingest_declared` with the internal sensor
document, whose channels each name the export file they are read from.

WHICH COLUMNS ARE CHANNELS IS NO LONGER GUESSED (v0.2). It used to be a
required `--column-regex`, on the grounds that only the caller knows which
columns are sensor channels. That was right about the knowledge and wrong
about where to put it: a regex on a command line is invisible afterwards,
matches by accident, and silently drops whatever it does not match — eleven
columns of corrected CO2 went that way for a month without anyone seeing it.
The provider now names each column in the JSON installation record
(`timeseries.path` / `column`), `placements_json` turns that into channel
facts, and this stage reads them. A column in the export that no channel
claims is REPORTED, not dropped.

SERIES KEYS ARE IDENTITIES. The store keys on `{dataset}/{sensor_id}/{observable}`, not
on `{sheet}/{column}`: readings belong to a device and a quantity, and where
they happened to sit in somebody's spreadsheet is provenance, kept beside the
value rather than used to find it. Renaming a sheet no longer breaks the join.

UNITS ARE CHECKED, NEVER CONVERTED — `placements_json` has already refused any
channel whose declared unit is not the one the framework stores that quantity
in, so by the time values arrive here they need no rescaling. The claim is
carried into the store so a wrong one stays traceable.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import pandas as pd

from spo.provenance.run_logger import RunLogger
from spo.storage import timeseries as ts_store

INGEST_VERSION = "0.3.0"   # v0.3: multi-file input (files, dirs, or mixed)


def _tables(path: Path) -> dict[str, pd.DataFrame]:
    """{table name -> frame}. One entry per worksheet, or one for a CSV."""
    if path.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        xl = pd.ExcelFile(path)
        return {n: xl.parse(n) for n in xl.sheet_names}
    if path.suffix.lower() == ".csv":
        return {path.stem: _parse_csv_timestamps(pd.read_csv(path))}
    raise ValueError(f"{path.name}: expected .xlsx/.xlsm/.xls or .csv")


def _parse_csv_timestamps(df: pd.DataFrame) -> pd.DataFrame:
    """Give CSV the same dtype signal Excel gets for free.

    A date-typed Excel cell arrives as `datetime64` because openpyxl already
    parsed it; a CSV cell is always text, so `_time_column` would never find
    a candidate without this. Only text (object-dtype) columns are tried — a
    numeric column (an Excel-serial-style timestamp, or a plain id) is left
    alone, which is the same distinction `_time_column`'s docstring relies on
    to tell a real timestamp from a serial number. A column that does not
    parse cleanly is left as text, so `_time_column` still raises exactly as
    before when no (or more than one) datetime column turns up.
    """
    for col in df.columns:
        if df[col].dtype == object:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    df[col] = pd.to_datetime(df[col], errors="raise")
            except (ValueError, TypeError):
                pass
    return df



def _time_column(df: pd.DataFrame, explicit: str | None, ref: str) -> str:
    """The timestamp column, chosen by dtype rather than by name.

    A sheet can carry two columns called some form of "time" — one a real
    datetime, one an Excel serial number of the same instant — and picking by
    name puts every reading in 1900.
    """
    if explicit:
        if explicit not in df.columns:
            raise ValueError(f"{ref}: no column {explicit!r}")
        return explicit
    stamped = [c for c in df.columns
               if pd.api.types.is_datetime64_any_dtype(df[c])]
    if len(stamped) != 1:
        raise ValueError(
            f"{ref}: expected exactly one datetime column, found "
            f"{[str(c) for c in stamped] or 'none'} — pass --time-column")
    return stamped[0]


def channels_of(sensors: dict) -> dict[tuple[str | None, str], dict]:
    """(sheet, column) -> channel, for the channels that name a column.

    A channel with no source_column is not an error here: ingest_sensors has
    already reported it. This stage only has to avoid inventing one.
    """
    wanted: dict[tuple[str | None, str], dict] = {}
    for c in sensors["channels"]:
        if not c.get("source_column") or not c.get("series_key"):
            continue
        wanted[(c.get("source_sheet"), c["source_column"])] = c
    return wanted


def to_long(tables: dict[str, pd.DataFrame], sensors: dict,
            time_column: str | None, log: RunLogger) -> tuple[pd.DataFrame,
                                                              list[dict]]:
    """Wide tables + channel facts -> long rows, plus a census of the rest."""
    wanted = channels_of(sensors)
    frames: list[pd.DataFrame] = []
    seen: set[tuple[str | None, str]] = set()
    unclaimed: list[dict] = []

    for name, df in tables.items():
        tcol = _time_column(df, time_column, name)
        picked = {}
        for column in df.columns:
            if column == tcol:
                continue
            channel = wanted.get((name, str(column))) or wanted.get(
                (None, str(column)))
            if channel is None:
                unclaimed.append({"sheet": name, "column": str(column)})
                continue
            picked[str(column)] = channel
            seen.add((channel.get("source_sheet"), channel["source_column"]))

        if not picked:
            log.warning("no-declared-channels", table=name,
                        columns=[str(c) for c in df.columns][:12])
            continue

        block = (df[[tcol] + list(picked)]
                 .melt(id_vars=[tcol], var_name="column", value_name="value")
                 .rename(columns={tcol: "ts"}))
        block["column"] = block["column"].astype(str)
        block["series"] = block["column"].map(
            lambda c: picked[c]["series_key"])
        block["source_column"] = name + "/" + block["column"]
        block["source_unit"] = block["column"].map(
            lambda c: picked[c].get("source_unit") or picked[c].get("unit"))
        block["ts"] = pd.to_datetime(block["ts"])
        block["value"] = pd.to_numeric(block["value"], errors="coerce")
        dropped = int(block["value"].isna().sum())
        if dropped:
            log.warning("non-numeric-values-dropped", table=name,
                        count=dropped)
        frames.append(block[list(ts_store.VALUE_COLUMNS)]
                      .dropna(subset=["value"]))
        log.info("table-read", table=name, time_column=str(tcol),
                 channels=len(picked), rows=len(df))

    missing = [c for key, c in wanted.items() if key not in seen]
    if missing:
        raise ValueError(
            "the installation record names columns this export does not have:\n  "
            + "\n  ".join(f"{c.get('source_sheet') or '?'}/"
                          f"{c['source_column']} "
                          f"(declared for {c['sensor_id']})"
                          for c in missing))
    if not frames:
        raise ValueError("no declared channel matched a column in this export")
    return pd.concat(frames, ignore_index=True), unclaimed


def ingest_declared(sensors: dict, url: str | None = None,
                    dry_run: bool = False, log: RunLogger | None = None,
                    engine=None) -> dict:
    """Read every export a 3.2 document names, channel by channel.

    The JSON record (2.0 or 2.1, turned into the internal document 3.2)
    says for each channel WHICH FILE its column is in
    (`source_path`), so two exports may both have a column called `temp`
    without one channel claiming the other's readings: tables are read and
    matched per file, never merged into one namespace. A channel's
    `timestamp_column` overrides the single-datetime-column rule; channels of
    one table must agree on it.
    """
    log = log or RunLogger("ingest_timeseries", INGEST_VERSION)
    by_table: dict[tuple[str, str | None], list[dict]] = {}
    for c in sensors["channels"]:
        if c.get("source_path") and c.get("source_column") and c.get("series_key"):
            by_table.setdefault((c["source_path"], c.get("source_sheet")),
                                []).append(c)

    frames: list[pd.DataFrame] = []
    unclaimed: list[dict] = []
    tables_cache: dict[str, dict[str, pd.DataFrame]] = {}
    for (path, sheet), chans in sorted(by_table.items(),
                                       key=lambda kv: (kv[0][0], kv[0][1] or "")):
        p = Path(path)
        if not p.exists():
            raise ValueError(f"{path}: export named by "
                             f"{sorted({c['sensor_id'] for c in chans})} "
                             f"does not exist. Remap the affected sensor channels by updating "
                             f"Readings file (timeseries.path) in the installation record.")
        tables = tables_cache.setdefault(path, _tables(p))
        if sheet is None:
            if len(tables) != 1:
                raise ValueError(f"{p.name} has {len(tables)} sheets "
                                 f"({sorted(tables)}); name the sheet")
            name = next(iter(tables))
        elif sheet in tables:
            name = sheet
        else:
            raise ValueError(f"{p.name}: no sheet {sheet!r}")
        tcols = {c.get("timestamp_column") for c in chans}
        if len(tcols) > 1:
            raise ValueError(f"{p.name}/{name}: channels disagree on the "
                             f"timestamp column ({sorted(map(str, tcols))})")
        # (None, column) keys: within one table the column alone is unique
        sub = {"channels": [dict(c, source_sheet=None) for c in chans]}
        long, left = to_long({name: tables[name]}, sub, tcols.pop(), log)
        frames.append(long)
        unclaimed += [dict(u, file=p.name) for u in left]

    if not frames:
        return {"counts": {}, "unclaimed": unclaimed}
    long = pd.concat(frames, ignore_index=True)
    if dry_run:
        counts = long.groupby("series").size().to_dict()
        return {"counts": {k: int(v) for k, v in counts.items()},
                "unclaimed": unclaimed}
    counts = ts_store.write(long, engine or ts_store.engine(url))
    log.info("written", series=len(counts), rows=sum(counts.values()),
             files=len({k[0] for k in by_table}))
    return {"counts": counts, "unclaimed": unclaimed}

