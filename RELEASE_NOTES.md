# spo 0.7.0 release notes

0.7.0 is the first version published on GitHub. Versions 0.6.0 and 0.6.1 were shared privately; their changes are listed under [Version history](#version-history). The full development log is in [`CHANGELOG.md`](CHANGELOG.md).

## What is included

- A Python API that loads an IFC building and a JSON sensor installation record, then answers room, opening, wall, height, distance, storey, and time series questions.
- Pattern queries and saved relations for multi-step spatial questions.
- An offline 3D installation form with search by GlobalId, sensor ID, or name and a downloadable record.
- The FZK-Haus example, with 11 indoor sensors and one outdoor sensor, two installation records, synthetic time series (one sensor in the living room, one in the bedroom, and the outdoor sensor), and the library tour notebook.
- Ontology, SHACL shapes, vocabularies, schemas, and third-party notices needed to use the library and inspect its data model.

## Changes in 0.7.0

- A virtual sensor can represent an occupant reporting thermal sensation, comfort or preference. Each property has its own unitless series. The person is both the observer and the subject. Keep the rating scale with your dataset.
- The installation form separates sensor type, observable property and readings source. Brick sensor types determine their property. Red stars mark export requirements, and the sidebar explains which sensor to add.
- The viewer highlights the selected channel’s subject, including virtual channels. Rooms appear in translucent grey so sensors remain visible. Storey and quantity controls and installation-side references have been updated.
- Select the readings file and worksheet before choosing columns. CSV files skip the worksheet. The importer can detect a single timestamp column automatically.
- `to_html` creates missing parent folders before it writes the form.
- The example time series are synthetic. Sensor 37 (bedroom) and sensor 09 (living room) have temperature, humidity and CO₂ readings from 25 to 26 August 2026; the outdoor sensor has an hourly temperature series. The other indoor sensors have channels without readings.
- The release contains the English documentation, the library tour and [`CHANGELOG.md`](CHANGELOG.md). The Chinese documentation and the `a1-eqco2` worked example are no longer included.

## Upgrading from 0.6.1

This applies only if you used a privately shared 0.6.x copy.


- Regenerate standalone HTML forms with `b.viewer().to_html("my-building-form.html")`. Existing HTML files retain the previous interface.
- Installation records 2.0–2.3 remain readable. Use `sensor-placement-input-2.4` for occupant reports. Only physical channels accept accuracy in 2.4. The internal sensor document is now 3.5 and the SPO vocabulary is 0.20 (draft).
- The form exports absolute readings paths. Choosing a file reads its headers. Enter the full path in **Readings file** and update it if the table moves to another machine.

## Known limitations

- The Postgres/TimescaleDB time series backend has not been exercised with a live server; the example uses SQLite.
- IFC geometry and relation behavior have been checked on FZK-Haus, SampleHouse, and DigitalHub examples. Other IFC exporters may require further validation.
- The room-side face needs a straight wall with two parallel faces, and space boundaries are read only as `IfcCurveBoundedPlane` surfaces. Curved walls and other connection geometries leave the face undecided.
- A virtual sensor has no placement; its feature of interest must be stated in the installation record.

## Version history

### 0.6.1 (26 October 2026, shared privately)

- Time series can be queried by their feature of interest: a `Series` node and the relations `about`, `about_room`, `about_storey`, `about_building` and `about_site` cover physical and virtual series.
- `Query.group_by(level)` groups pattern query results by a room, storey, site or another level reachable in the relations registry. Results with no such level, or whose level cannot be determined, are kept in separate `none` and `undeterminable` groups with their reasons.
- `AlongWallToCorner` now gives one value per adjacent wall, measured to the corner line between the two room-side faces. `AlongWallToEdge` also reaches an opening on an adjacent wall, unfolded across one corner. The concept catalog links a figure of both definitions.
- The room-side face of a wall now comes from the room's boundary: the IFC space-boundary surfaces first, the room's body mesh second. A sensor near a re-entrant corner of a non-convex room is no longer measured to the far face. When neither source decides the face, the affected distances are left out and `host_wall` / `on_external_wall` answer undeterminable instead of guessing.
- The distance from a sensor to a wall (C10) is measured to the room-side face, so it is no longer zero for a point inside the wall's thickness.
- The README, the tour notebook and the testing guide show grouping, series by feature of interest and the along-wall distances. JupyterLab starts with `uv run jupyter lab`.
- The IFC inventory now records space-boundary surfaces (parser 1.4.0, inventory-1.11). Cached inputs from 0.6.0 are rebuilt on the first load.

### 0.6.0 (24 October 2026, shared privately)

- The form keeps its header search visible while the view refreshes and labels its record controls “Open record” and “Download record.”
- Pattern query `.to()` returns a list of matches; `sensors(in_room_with=[...])` accepts several opening types with OR or AND matching.
- Opening orientation uses the host wall recorded by the IFC topology.
- The release copy contains only the example inputs and user documentation needed to run the notebooks. Its wheel carries the license texts and third-party notices.

For the API and record format, see [README](README.md) and the [installation record schema](src/spo/resources/schemas/sensor-placement-input-2.4.json).
