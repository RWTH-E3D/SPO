"""Inputs into the framework: the IFC (`parse_ifc` -> inventory), the JSON
installation record (`placements_json` -> internal sensor document 3.2,
with helpers in `ingest_sensors`) and wide time-series exports
(`ingest_timeseries` -> the store). Units are checked, never converted.
"""
