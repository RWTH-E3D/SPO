# SPO query guide: API, composition and custom queries

Generated from the relations registry and `src/spo/resources/ontology/spo-voc.ttl` on 2026-12-17. Do not edit by hand: run `tools/generate_pattern_cheatsheet.py`.

## Choosing a form from the question

First decide what the result is, then check that the conditions can be reached along registered relations. The **node type, relation and attribute tables** later in this guide are the complete vocabulary a query chain supports; `b.pattern_vocabulary()` shows the same vocabulary on the current building. A navigation or attribute missing from the tables cannot be attached to a chain by its name.

| What you want | How | Can it still be composed into one query? |
|---|---|---|
| Find nodes along relations and filter their attributes | `s.room.adjacent_rooms.sensors.where(observes="CO2Concentration")` | Yes: returns a `Query` |
| Require **at least one** related node that meets a condition | `b.sensors.where(host_wall=Wall.where(type="ExternalWall"))` | Yes: a nested filter means "there exists" |
| Accept either of two query conditions | `b.sensors.where(observes="CO2Concentration") | b.sensors.where(host_wall=Wall.where(type="ExternalWall"))` | Yes: `|` returns a `Query` and can be chained |
| Wrap a fixed query in a function for notebooks | The function directly `return`s the query chain above | Yes; you can still navigate or `.where(...)` before reading |
| Register a query as a shared relation | `spo.define(...)`, see below | A compilable chain can be registered; a method call with parameters reads the result directly |
| Group a whole-building query by a level node | `b.sensors.where(...).group_by("Storey")` | Yes: returns an ordered mapping of level entity → `Query`, plus `none` and `undeterminable` |
| Require **all** related nodes to meet a condition, or count, compare | Read the result, then decide in Python; mind undecided states | A plain function can do it; the result is no longer a navigable `Query` |
| Use `occupancy(profile=...)`, read time series or call another dedicated API | Find candidates with a chain, then combine with the dedicated API's result | A plain function can do it; it cannot be merged into one chain yet |
| The graph has the relation, but the chain vocabulary has no navigation for it | Use the relation method, `b.relation(...)` or `b.sparql(...)` | A relation method usually returns a value, not a `Query` |

Whether a Python wrapper stays composable: **before `return`, call no `.result()`, `.to_frame()`, `list()` or `len()`, and do not iterate the result**; use only the navigations and `.where(...)` listed below. `q.help()` lists the next steps available where the query is; `q.explain()` shows the compiled status query and the reasons for undecided answers. A misspelt name fails at once and suggests the nearest valid one.

## Query entry points and results

```python
import spo
from spo.q import Wall, between, at_least, at_most

b = spo.load("data/raw/AC20-FZK-Haus-Sensor-Outdoor.ifc",
             placements="data/examples/fzk-installation-record.json")
s = b.sensor("37")                    # by sensor_id, GlobalId or a unique label
q = s.room.adjacent_rooms.sensors.where(observes="CO2Concentration")
print(q.help())                        # relations and attributes available at this node
answer = q.result()                    # the whole chain runs here
print(q.explain())                     # the query text and the reasons for undecided answers; runs the query on its own too
```

| Entry point | Use and return value |
|---|---|
| `b.sensor(id, at=...)`, `b.element(guid)` | Get one start node; when a sensor has several deployments, `at` picks one |
| `b.sensors`, `b.rooms`, `b.query("Wall")` | Whole-building start, returns a `Query`; `.result()` gives status rows per start node |
| `q.group_by("Storey")` | Groups a whole-building query by any registry node type reachable from the start (`Room`/`Space`, `Storey`, `Site`, …), through the same relation as `.to()`; returns group → `Query` plus `none` and `undeterminable` |
| `b.elements(kind=...)` | Lists elements and spaces; returns a DataFrame, not a navigable `Query` |
| `b.match("(s:Sensor)-[in_room]->(r:Room)", s=s)` | One Cypher-style path; binding the first node anchors the query |
| `b.relations()` | Every built-in and loaded user relation, including those that cannot be navigated |
| `b.pattern_vocabulary()` | Three tables `nodes`, `relations`, `attributes`: the complete names and values a chain allows |
| `s.<relation>()`, `b.relation(id, s, ...)` | Runs one registered relation; pair relations such as `s.same_storey(other)` are used here |
| `b.occupancy_profiles()`, `b.occupancy(profile=...)` | Lists occupancy profiles; decides occupied-zone membership per deployment, with reasons when undecided |
| `s.occupancy_zones()` | IRIs of the occupancy-zone memberships already generated; `b.occupancy(...)` is the authority on completeness |
| `b.properties(...)`, `s.properties()`, `element.properties()` | Stored property states and classifications |
| `b.property(element, kind)`, `element.property(kind)` | Reads one property of an element or space, keeping undecided states |
| `b.distances(s)` | The derived distances of this sensor deployment |
| `s.readings(start, end, observes=...)`, `b.series(...)` | Reads time series; not part of the spatial query chain |
| `b.validate(requirement, time_window=...)` | Checks an algorithm's input sufficiency and returns the bindings; not part of the spatial query chain |
| `b.sparql(query)` | Queries the RDF graph directly when neither the chain nor a dedicated API can express it |

`s.room` is a lazy one-step `Query`, while `s.room()` runs the older one-step relation method. The same distinction holds for other relations that have a navigation form. `.where(...)` filters the nodes at the **end of the chain**; navigation can continue after `.where(...)`. `q.result()` returns an entity, a list, `None` or `spo.Undeterminable(reason)`; a whole-building query returns one `Row(subject, value, status, reason)` per start node. `q.to_frame()` shows the status table and never raises on undecided states; iterating directly or `len(q)` raises `UndeterminableError` when anything is undecided.

An anchored `.to()` always returns a sorted list from `.result()` (`[x]` for one result, `[]` for none), or `Undeterminable`; a hand-written chain keeps its usual shape. `b.sensors(in_room_with=["Window", "Door"])` finds rooms with either opening; `match="all"` requires both. Any undecidable needed opening keeps the entire sensor answer undecidable.

Use a list to match any value of one categorical attribute, for example `b.sensors.where(observes=["CO2Concentration", "AirTemperature"])`. Lists also work for `kind` and `type`; numeric attributes use `between`, `at_least` or `at_most` instead. A missing categorical fact remains undecided.

Use `a | b | c` for OR across complete query conditions. Every operand must use the same building, start node type, anchor (or all must be whole-building queries), and end node types. Each answer is true when any condition passes, false only when all fail, and otherwise undecidable with the missing fact's reason. The combination is compiled into one SPARQL query. Anchored lists stay strict; whole-building results keep status per row.

Group a whole-building query by a level node with `q.group_by("Storey")` — any registry node type reachable from the start (`Room`/`Space`, `Storey`, `Site`, …), resolved by the same relation and path as `.to()`. It returns an ordered mapping `level entity → Query` plus explicit `none` (decided: no such level) and `undeterminable` (facts missing) entries; each group is still a lazy query. A start node in two groups appears in both, never in an arbitrary one, and grouping never changes its answer. `Building` and `FunctionalZone` need a registry node type first.

Name only the two ends and let the registry fill in the path: `b.sensors.to(Wall)` runs the first candidate path (shortest first, ties in registry order) and says which one in `q.path`; `q.candidates` lists them all, and `.to(Wall, path=("room", "bounded_by"))` runs another. `b.paths("Sensor", "Wall")` lists the candidates without running anything. Only relations the registry marks `autofill` take part — never `nearest_*` / `farthest_*`. The target can be filtered: `b.sensor("37").to(Window.where(...))`. When the first path finds nothing (None, an empty list or Undeterminable; for a whole building, not one True row) the next runs, and `q.tried` lists the paths passed over: `b.sensor("37").to(Wall)` hangs on no wall, so its room's walls answer. Put filters inside `.to(...)`, since choosing runs the candidates; `path=` or `fallback=False` turns the fallback off.

## Custom queries: complete examples

**1. A plain function returning a composable query.** It only assembles the path; the caller decides when to read:

```python
def neighbours_observing(sensor, quantity):
    return sensor.room.adjacent_rooms.sensors.where(observes=quantity)

q = neighbours_observing(s, "CO2Concentration")
q = q.where(kind="Physical")           # more conditions can still be added
rows = q.to_frame()                     # read last; status/reason can be checked
```

**2. A shared named relation.** `spo.define` compiles the chain on a symbolic start node and writes it into your own registry; it becomes a method or pattern step only once that registry is loaded. Only `Sensor` and `Room` can be start nodes; the chain must walk at least one relation; parameters must be declared as concept schemes of the SPO vocabulary; the function cannot read queries, loop or run arbitrary Python computation. A relation without parameters can be navigated and composed further; a method call with parameters returns its result directly and cannot be used as a nested filter yet.

```python
from pathlib import Path

my_relations = Path("my-relations.json")
spo.define("neighbours_observing",
           lambda sensor, observes: sensor.room.adjacent_rooms.sensors.where(
               observes=observes),
           version=1, description="Sensors next door observing a quantity",
           path=my_relations, params={"observes": "ObservableScheme"})
b_mine = spo.load("data/raw/AC20-FZK-Haus-Sensor-Outdoor.ifc",
                  placements="data/examples/fzk-installation-record.json",
                  relations=my_relations)
result = b_mine.sensor("37").neighbours_observing(
    observes="CO2Concentration")
```

**3. All related nodes: decide from the result.** `.where(adjacent_rooms=Room.where(...))` only means "there is an adjacent room", not "every adjacent room". The function below keeps the "unknown" state; with no adjacent room it returns `False`, by this example's own business rule.

```python
def all_neighbour_rooms_have_external_wall(sensor):
    rooms = sensor.room.adjacent_rooms.result()
    if isinstance(rooms, spo.Undeterminable):
        return rooms
    if not rooms:
        return False
    undecided = []
    for room in rooms:
        walls = room.bounded_by.where(type="ExternalWall").result()
        if isinstance(walls, spo.Undeterminable):
            undecided.append(f"{room}: {walls.reason}")
        elif not walls:
            return False
    return (spo.Undeterminable("; ".join(undecided))
            if undecided else True)
```

**4. CO₂ sensors on the same storey, then filtered by an OccupancyZone profile.** This combines a query chain with a dedicated decision; matching on `(sensor_id, deployment_id)` keeps different deployments of one device apart:

```python
q = s.room.storey.rooms.sensors.where(observes="CO2Concentration")
candidates = q.result()
if isinstance(candidates, spo.Undeterminable):
    print(candidates.reason)
else:
    occupancy = b.occupancy(profile="en16798-3-occupied")
    states = {(row.sensor_id, row.deployment_id): (row.status, row.reason)
              for row in occupancy.itertuples()}
    selected = [x for x in candidates
                if states[(x.sensor_id, x.deployment_id)][0] == "true"]
    undecided = [(x, states[(x.sensor_id, x.deployment_id)][1])
                 for x in candidates
                 if states[(x.sensor_id, x.deployment_id)][0] == "undeterminable"]
```

`selected` holds only the candidates decided to be in that profile's occupied zone; check the `reason` of the `undecided` ones rather than treating them as decided to be outside. `s.occupancy_zones()` lists only memberships already generated; for a sensor lacking evidence on horizontal setbacks, an empty list does not prove it is outside the zone. Nor does the query chain check by itself whether two sensors' deployment periods overlap; when that matters, use the pair relation `same_storey` or check the validity periods separately.

## Limits at a glance

- `.where(attr=value)` and several attribute conditions combine with "and"; `Node.where(...)` as a navigation filter value means "at least one related node meets the condition".
- Navigation can continue from the end of a chain; Cypher `b.match` supports only one path — no branches, cycles, aggregation or arbitrary Python expressions.
- `nearest_*` and `farthest_*` are ranking relations and can only be a pattern step on their own. `same_*` and `in_adjacent_room` are pair relations; use the method or `b.relation`.
- `OccupancyZone` is not a pattern node type yet, and `occupancy_zones` has no ORM navigation name; use the occupancy API to decide membership for a given profile.
- Query chains and named relations use only facts already in the graph. A new geometric computation has to be implemented in the data-generation stage first; a plain wrapper cannot make facts appear that the graph does not hold.

The tables below are generated from the current registry and vocabulary; after changing relations or the vocabulary, run `uv run python tools/generate_pattern_cheatsheet.py` to update this file.


**You do not need to know** RDF, SOSA/SSN, BOT, placements, deployments, channels, named graphs or IRIs. You name building things — node types, relations, attributes — and the library walks the graph.

## Two ways to write a pattern

```python
from spo.q import Wall, between, at_least, at_most   # node classes, numeric filters
s = b.sensor("37"); room = s.room()                 # an anchor: a sensor, a room
```

| | ORM (`spo.q`) | Cypher (`b.match`) |
|---|---|---|
| start | an entity (`s = b.sensor("37")`) or the building (`b.sensors`, `b.rooms`, `b.query("Wall")`) | `(s:Sensor)`; bind `s=` to anchor |
| walk a relation | `.room`, `.adjacent_rooms`, … (navigation names below) | `-[in_room]->`, `<-[in_room]-` (relation names below) |
| filter a node | `.where(attr=value)` | `{attr: value}` |
| number in a unit | `between(lo, hi, "unit")`, `at_least`, `at_most` | `lo..hi unit`, `>= x unit`, `<= x unit` |
| a related node such that … | `host_wall=Wall.where(...)` | write the chain |
| read it | `.result()`, `.to_frame()`, `for x in q`, `len(q)`, `.explain()` | same |

Cypher, in full: only the first node needs `:Type`; a later label must equal what the relation reaches (`(w {type: Window})`, not `(w:Window)`, after `has_opening`); the answer is the LAST node; one chain, no branches or repeated variables; bind only the first variable.

## What an answer looks like

| from | `.result()` | `.to_frame()` columns |
|---|---|---|
| one sensor or element | an entity, a sorted list (`[]` = provably none), `None` (provably none), or `Undeterminable(reason)` | `value`, `status`, `reason` |
| the whole building | a list of `Row(subject, value, status, reason)` | `subject`, `value`, `status`, `reason` |

`status` is `true` (here is a value), `none` (decided: there is none) or `undeterminable` (see `reason`). `for x in q` and `len(q)` give the decided values and raise `UndeterminableError` when any answer is undecided; `to_frame()` never raises.

## Five rules for reading answers

1. **Three values.** An answer is a value, `None` (the graph proves there is none) or `Undeterminable(reason)` (facts are missing). The library never guesses.
2. **Anchored is strict.** From one sensor or element, one undecided candidate makes the whole answer undeterminable.
3. **The whole building is per row.** From `b.sensors` / `b.query(...)` every start node has its own rows and status; a start node that fails its own filter has no row.
4. **Every filter is three-valued.** A node without the fact (no element type, no value, a value in another unit) is undecided, never dropped. Units are checked, never converted.
5. **Several installations need `at=`.** `b.sensor("x", at="2021-12-08")` picks one deployment; asserted and derived facts that disagree are undecided.

## Node types

| node | graph class | note |
|---|---|---|
| `Sensor` | `spo:SensorPlacement` |  |
| `Room` | `bot:Space` |  |
| `Wall` | `beo:Wall` |  |
| `Window` | `beo:Window` |  |
| `Door` | `beo:Door` |  |
| `Storey` | `bot:Storey` |  |
| `Slab` | `beo:Slab` |  |
| `Site` | `bot:Site` |  |
| `Series` | `sosa:ObservationCollection` |  |
| `Building` | `bot:Building` |  |

## Relations

| from → to | ORM navigation | way back | Cypher | result |
|---|---|---|---|---|
| Sensor → Room | `.room` | `.sensors` | `-[in_room]->` | one |
| Room → Room | `.adjacent_rooms` | — | `-[adjacent_room]->` | list |
| Room → Window \| Door | `.openings` | `.rooms` | `-[has_opening]->` | list |
| Sensor → Wall | — | — | `-[on_external_wall]->` | one |
| Sensor → Wall | `.host_wall` | `.sensors` | `-[host_wall]->` | one |
| Sensor → Window \| Door | `.nearest_opening` | — | `-[nearest_opening]->` | rank |
| Sensor → Window | `.nearest_window` | — | `-[nearest_window]->` | rank |
| Sensor → Door | `.nearest_door` | — | `-[nearest_door]->` | rank |
| Sensor → Window \| Door | `.farthest_opening` | — | `-[farthest_opening]->` | rank |
| Sensor → Window | `.farthest_window` | — | `-[farthest_window]->` | rank |
| Sensor → Door | `.farthest_door` | — | `-[farthest_door]->` | rank |
| Room → Storey | `.storey` | `.rooms` | `-[in_storey]->` | one |
| Room → Wall \| Slab | `.bounded_by` | `.rooms` | `-[bounded_by]->` | list |
| Sensor → Site | `.site` | `.sensors` | `-[on_site]->` | one |
| Series → Room | `.about_room` | `.series` | `-[about_room]->` | list |
| Series → Room \| Storey \| Building \| Site \| Window \| Door \| Wall \| Slab | `.about` | — | `-[about]->` | list |
| Series → Storey | `.about_storey` | — | `-[about_storey]->` | list |
| Series → Building | `.about_building` | — | `-[about_building]->` | list |
| Series → Site | `.about_site` | — | `-[about_site]->` | list |
| Sensor → Series | `.series` | — | `-[series]->` | list |

Pair relations (`same_room`, `in_adjacent_room`, …) are not pattern steps: two nodes sharing one variable say the same. A ranking (`nearest_*`, `farthest_*`) must be the only step.

## All one-step relation methods

This table includes the relations that cannot be ORM navigation steps. Each method is called on its subject; `b.relations()` gives the same list, and `help(s.same_storey)` or a navigation object's `.help()` gives the arguments and the return contract. The subjects `placement` and `device_pair` mean a Sensor (the latter also takes `other`); `room` means a Room; `opening` means a Window or Door.

| API | subject | definition |
|---|---|---|
| `in_room` | `placement` | The space containing this placement. |
| `same_room(other)` | `device_pair` | The two placements occupy the same space. |
| `same_storey(other)` | `device_pair` | The two placements occupy spaces on the same storey. |
| `same_building(other)` | `device_pair` | The two placements occupy spaces in the same building. |
| `same_zone(other, level)` | `device_pair` | The two placements occupy the same zone of the given level (Space, Storey or Building), with overlapping validity. |
| `in_adjacent_room(other)` | `device_pair` | The two placements occupy adjacent spaces. |
| `adjacent_rooms` | `room` | Spaces sharing a wall or door through distinct interfaces. The CONSTRUCT is the normative definition; the kernel evaluates the same pattern in Python (equivalence is tested). |
| `room_has_opening(kind)` | `room` | Window or door with an interface to the room. |
| `on_external_wall` | `placement` | Host wall classified as external. A placement on no wall is not on an external wall (None). |
| `host_wall` | `placement` | C3.5 host wall, or the closest wall within 0.1 m normal distance when no room is available. |
| `nearest_opening` | `placement` | Nearest window or door bounding the room. |
| `nearest_window` | `placement` | Nearest window bounding the room. |
| `nearest_door` | `placement` | Nearest door bounding the room. |
| `farthest_opening` | `placement` | Farthest window or door bounding the room: the largest stored horizontal distance, ties to the smaller GlobalId. |
| `farthest_window` | `placement` | Farthest window bounding the room: the largest stored horizontal distance, ties to the smaller GlobalId. |
| `farthest_door` | `placement` | Farthest door bounding the room: the largest stored horizontal distance, ties to the smaller GlobalId. |
| `height_above_floor` | `placement` | Point z minus containing room bbox minimum z. |
| `distance_to_ceiling` | `placement` | Prismatic room bbox maximum z minus placement z. |
| `opening_orientation` | `opening` | Azimuth of host wall outward normal, clockwise from true north; the indoor side is the room the opening bounds. |
| `in_storey` | `room` | The storey containing the room (bot:hasSpace, or a sub-property of bot:containsZone). |
| `bounded_by(kind)` | `room` | Wall or slab with an interface to the room. |
| `on_site` | `placement` | The site the placement is on, outdoors (spo:inZone a bot:Site); None for a placement in a room. |
| `occupancy_zones` | `placement` | The occupancy-layer zones (#26, every registered profile) the placement is in: [] when its C2 height is in no layer. |
| `about_room` | `series` | Rooms containing the feature of interest, including every room an element feature shares a bot:Interface with (the bounding of bounded_by and room_has_opening). |
| `about` | `series` | The feature of interest itself (exact). |
| `about_storey` | `series` | Storeys containing the feature of interest. |
| `about_building` | `series` | Buildings containing the feature of interest. |
| `about_site` | `series` | Sites containing the feature of interest. |
| `series` | `placement` | Observation collections made in this sensor placement. |

## Attributes (`.where` / `{…}`)

| node | attribute | values |
|---|---|---|
| `Sensor` | `observes` | `AirTemperature`, `CO2Concentration`, `COConcentration`, `FormaldehydeConcentration`, `Illuminance`, `NO2Concentration`, `Occupancy`, `OccupantCount`, `OpenState`, `OzoneConcentration`, `PM10Concentration`, `PM1Concentration`, `PM25Concentration`, `RadonConcentration`, `RelativeHumidity`, `TVOCConcentration`, `ThermalComfort`, `ThermalPreference`, `ThermalSensation` |
| `Sensor` | `kind` | `Physical`, `Virtual` |
| `Sensor` | numbers (unit required) | `distance_to_ceiling` [m], `height_above_floor` [m] |
| `Room` | numbers (unit required) | `clear_height` [m], `gross_floor_area` [m²], `height` [m], `net_floor_area` [m²], `volume` [m³] |
| `Wall` | `type` | `ExternalWall`, `InternalWall` |
| `Wall` | numbers (unit required) | `gross_area` [m²], `height` [m], `length` [m], `net_area` [m²], `orientation` [°], `specific_heat_capacity` [J/(kg·K)], `thermal_conductivity` [W/(m·K)], `thermal_resistance` [m²·K/W], `thermal_transmittance` [W/(m²·K)], `thickness` [m] |
| `Window` | `type` | `Window` |
| `Window` | numbers (unit required) | `gross_area` [m²], `height` [m], `orientation` [°], `thermal_transmittance` [W/(m²·K)] |
| `Door` | `type` | `Door` |
| `Door` | numbers (unit required) | `gross_area` [m²], `height` [m], `orientation` [°], `thermal_transmittance` [W/(m²·K)] |
| `Slab` | `type` | `FloorSlab`, `Roof` |
| `Slab` | numbers (unit required) | `gross_area` [m²], `net_area` [m²], `specific_heat_capacity` [J/(kg·K)], `thermal_conductivity` [W/(m·K)], `thermal_resistance` [m²·K/W], `thermal_transmittance` [W/(m²·K)], `thickness` [m] |

## Question → pattern

| question | for | ORM | Cypher |
|---|---|---|---|
| Which room is the sensor in? | A1, A2 | `s.room` | `b.match("(s:Sensor) -[in_room]-> (r:Room)", s=s)` |
| CO₂ sensors in the rooms next door | A1 | `s.room.adjacent_rooms.sensors.where(observes="CO2Concentration")` | `b.match("(s:Sensor) -[in_room]-> (:Room) -[adjacent_room]-> (:Room) <-[in_room]- (t:Sensor {observes: CO2Concentration})", s=s)` |
| South-facing windows of the sensor's room | A1 | `s.room.openings.where(type="Window", orientation=between(135, 225, "deg"))` | `b.match("(s:Sensor) -[in_room]-> (:Room) -[has_opening]-> (w {type: Window, orientation: 135..225 deg})", s=s)` |
| External walls bounding the sensor's room | A2 | `s.room.bounded_by.where(type="ExternalWall")` | `b.match("(s:Sensor) -[in_room]-> (:Room) -[bounded_by]-> (w {type: ExternalWall})", s=s)` |
| Air-temperature sensors on an external wall with U ≤ 0.3 W/(m²·K) | A2 | `b.sensors.where(observes="AirTemperature", host_wall=Wall.where(type="ExternalWall", thermal_transmittance=at_most(0.3, "W/(m2.K)")))` | `b.match("(s:Sensor {observes: AirTemperature}) -[host_wall]-> (w:Wall {type: ExternalWall, thermal_transmittance: <= 0.3 W/(m2.K)})")` |
| Sensors 0.1–1.1 m above the floor | A1 | `b.sensors.where(height_above_floor=between(0.1, 1.1, "m"))` | `b.match("(s:Sensor {height_above_floor: 0.1..1.1 m})")` |
| The storey of a room | A2 | `room.storey` | `b.match("(r:Room) -[in_storey]-> (t:Storey)", r=room)` |
| Sensors outdoors, on the site | A1 | `b.sensors.site` | `b.match("(s:Sensor) -[on_site]-> (x:Site)")` |
| Series about a room, including virtual series | Q10 | `b.query("Series").about_room` | `b.match("(x:Series) -[about_room]-> (r:Room)")` |
| The exact feature of interest of each series | Q11 | `b.query("Series").about` | `b.match("(x:Series) -[about]-> (feature)")` |
| CO₂ sensors on the same storey | A1 | `s.room.storey.rooms.sensors.where(observes="CO2Concentration")` | `b.match("(s:Sensor)-[in_room]->(:Room)-[in_storey]->(:Storey)<-[in_storey]-(:Room)<-[in_room]-(t:Sensor {observes: CO2Concentration})", s=s)` |

Anchored rows bind the Cypher start variable (`s=s`, `r=room`) exactly as the ORM starts from `s` or `room`; without it the pattern runs for the whole building. The ORM's nested filter (`host_wall=Wall.where(...)`) keeps the sensors it selects, plus the undecided ones; the Cypher chain answers with each sensor's wall, and `none` for a sensor whose wall fails the filter.

## When it says no

- A misspelt name fails at once, with the nearest valid one: `s.room.adjacnt_rooms` → *did you mean 'adjacent_rooms'?*
- `q.help()` lists the navigation and filters valid where the query is; `dir(q)` the navigation.
- `q.explain()` runs the query if needed and gives the reasons for an undeterminable answer and the SPARQL.
- `spo.define(...)` saves a pattern as your own named relation (see the complete example above).
