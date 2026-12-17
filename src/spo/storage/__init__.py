"""Where readings live: `timeseries` is the half-open [start, end) store API
over any SQLAlchemy URL. Its own default is $SPO_TIMESERIES_URL, else
SQLite at data/interim/timeseries.sqlite; `spo.load` passes
<cache root>/timeseries.sqlite instead.
"""
