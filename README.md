# spo — where your sensors are, as Python answers

`spo` is a Python library for people who write algorithms on building sensor
data. Give it a building model in Industry Foundation Classes (IFC) and a small
JSON file that says what each sensor measures, and it answers the spatial
questions your algorithm needs: which room a sensor is in, which window is
nearest, which walls bound the room, how high the sensor hangs, which sensors
share a storey. Your algorithm gets rooms, distances and time series as Python
objects and pandas DataFrames. It never parses IFC and never sees RDF.

Behind the calls, `spo` builds a knowledge graph of the building and its
sensors on open standards and checks it before you use it. You can query that
graph directly when the library's calls are not enough.

## Key features

- **Ready-made spatial relations.** Room membership, nearest and farthest
  window or door, host wall, external wall, adjacent rooms, height above floor,
  distance to ceiling, distances along a wall to its corners and to opening
  edges, opening orientation, same room, storey or building. Wall distances
  are measured to the face on the room's side, read from the IFC space
  boundaries or the room's geometry.
- **Answers that never guess.** Every relation returns a value, `None` when the
  building proves there is none, or `Undeterminable(reason)` when the model
  lacks the facts to decide.
- **Pattern queries for multi-hop questions.** Chain relations and filter on
  attributes, e.g. *CO₂ sensors in the rooms next to this one*, in a Python
  style (`s.room.adjacent_rooms.sensors.where(...)`) or a Cypher-like string.
  A list or `|` expresses OR; `.to(Wall)` fills in a path;
  `.group_by("Room")` splits a whole-building query by room, storey or site.
- **Your own named relations.** Save a pattern with `spo.define` and load it as
  a method on every sensor or room.
- **Occupied zones from the standards.** ASHRAE 55 and EN 16798-3 occupied-zone
  profiles, or your own height bands and wall setbacks.
- **Properties with units.** Wall U-values, floor areas and other stored
  properties come back with their unit. `spo` checks units and never converts
  them.
- **Time series tied to installations.** Readings are clipped to the period a
  sensor was installed at a position, so data from a previous location never
  leaks in. A series can also be found by what it is about: its room, storey,
  site or element, virtual series included.
- **An installation form for non-programmers.** A 3D form, as one offline HTML
  file, lets whoever installed the sensors describe them and place sensors that
  the IFC lacks. A search box finds any element or sensor by GlobalId,
  sensor_id or name; choosing a hit highlights it in the view.
- **Open standards underneath.** Sensor, Observation, Sample and Actuator
  (SOSA) / Semantic Sensor Network (SSN), Building Topology Ontology (BOT),
  Brick sensor classes and Quantities, Units, Dimensions and Types (QUDT)
  units, validated with Shapes Constraint Language (SHACL). SPARQL reaches
  anything the API does not cover.
- **Occupant self-reports.** Record thermal sensation, comfort and preference
  for one person, each with its own readings column.

## Install

`spo` needs Python 3.10 and [uv](https://docs.astral.sh/uv/).

From a checkout or an unpacked release copy, run:

```bash
cd <spo-release-directory>
uv sync                     # installs spo and its dependencies
uv run jupyter lab examples/notebooks/spo-tour.ipynb --no-browser --ip=127.0.0.1
```

## Getting started

The examples below use the FZK-Haus building shipped in this release:
a two-storey house with eleven indoor sensors and one outdoor sensor. Run them
from the repository root.

### 1. Load a building

```python
import spo

b = spo.load("data/raw/AC20-FZK-Haus-Sensor-Outdoor.ifc",
             placements="data/examples/fzk-installation-record.json")
```

The first load parses the IFC and builds the graph, which takes about 20
seconds. `spo` caches the result in `~/.cache/spo`, so later loads take under
a second.

### 2. Find sensors

```python
b.sensors()                                    # every sensor, one row each
b.sensors(observes="CO2Concentration",
          in_room_with="Window")               # CO₂ sensors in rooms with a window
b.sensors(in_room_with=["Window", "Door"])       # either opening type
b.sensors(in_room_with=["Window", "Door"], match="all")  # both types
s = b.sensor("37")                             # by sensor id, IFC GlobalId or label
```

### 3. Ask spatial questions

```python
s.room()                    # room 4
s.nearest_window()          # win EG-Fenster-8
s.height_above_floor()      # 1.1 (metres)
s.same_storey("43")         # True
s.nearest_window().opening_orientation()   # 40.0 (degrees clockwise from north)
b.sensor("OUT_01").room()   # None: the outdoor sensor is in no room
b.relations()               # every relation this building can answer
```

### 4. Ask multi-hop questions

```python
# CO₂ sensors in the rooms next to sensor 37's room
s.room.adjacent_rooms.sensors.where(observes="CO2Concentration").result()

# the external walls that bound its room, as a table
s.room.bounded_by.where(type="ExternalWall").to_frame()

# CO₂ sensors of the whole building, grouped by room
b.sensors.where(observes="CO2Concentration").group_by("Room").to_frame()

# which sensors sit in the ASHRAE 55 occupied zone
b.occupancy()
```

[`docs/pattern-query-cheatsheet.md`](docs/pattern-query-cheatsheet.md) lists
every node, relation and attribute you can use, and shows how to save a
pattern as your own relation with `spo.define(...)` and load it back with
`spo.load(..., relations=...)`.

### 5. Read properties and time series

```python
s.room().properties()                          # stored properties of the room
s.readings("2026-08-25T07:00", "2026-08-25T08:00",
           observes="CO2Concentration")        # [start, end), as a DataFrame
s.room.series.to_frame()                       # every series about the room
b.sensor("OUT_01").series.about.to_frame()     # the outdoor series is about the site
```

### 6. Describe your own building's sensors

For your own building, start from its IFC and an empty record, and let the
form produce the JSON:

```python
b = spo.load("my-building.ifc")
b.viewer()                                     # the form, inside the notebook
b.viewer().to_html("my-building-form.html")    # or as one offline file to send
```

![Installation form on FZK-Haus: the header search and record actions, cut ground floor, sensor 37 selected with its installation date and measurement channels](docs/images/installation-form-fzk.png)

Whoever fills in the form needs no Python; "Download record" gives them a
checked record. Load it with `spo.load("my-building.ifc", placements="record.json")`.

The release includes the FZK model, two installation records (the second adds
a measured position), and their readings.

### 7. Add an occupant self-report

Choose **+ Virtual sensor**, enter a person ID such as `P01`, then set **Sensor type** to **Occupant**. Under **Observable property**, choose thermal sensation, comfort or preference. The form sets **About** to `Self` and **Unit** to `UNITLESS`. Use **+ Another quantity** to add another property for the same person.

Under **Where are the readings stored?**, **Choose file** reads the headers. To link readings, enter the absolute path on the importing machine in **Readings file** and choose the data column. Red stars mark fields required for export.

After upgrading, rerun the code above to regenerate offline HTML files. Each file embeds the form that created it. Existing 2.0–2.3 records still load.

## Learn more

| Where | What you find |
|---|---|
| [`examples/notebooks/spo-tour.ipynb`](examples/notebooks/spo-tour.ipynb) | **the full tutorial**: every feature above, step by step; run the cells to see the current output |
| [`docs/pattern-query-cheatsheet.md`](docs/pattern-query-cheatsheet.md) | pattern queries and custom relations on one page |
| [docs/observable-units.md](docs/observable-units.md) | self-report properties, Brick sensor classes and units |
| [`RELEASE_NOTES.md`](RELEASE_NOTES.md) | changes in the 0.7.0 release and the version history |
| [`CHANGELOG.md`](CHANGELOG.md) | the full development log |

## License

The code is under the [GNU LGPL v3.0 or later](LICENSES/LGPL-3.0.txt); the
ontology, vocabulary, schemas, documentation and example data are under
[CC BY 4.0](LICENSES/CC-BY-4.0.txt). [`LICENSE`](LICENSE) says which file falls
under which, and [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) lists the
bundled third-party files and their own licences.
