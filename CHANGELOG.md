# CHANGELOG — spo

_The development log of spo, newest first. User-facing changes per version are in [`RELEASE_NOTES.md`](RELEASE_NOTES.md)._
_Entries also mention development inputs, tests, tools and notes that are not part of the public release; `[tool.spo.release]` in `pyproject.toml` defines what ships._

## 2026-12-17 — LICENSE describes its scope in general terms

- `LICENSE` names the kinds of work each licence covers (the library, example code and notebooks, helper scripts; the ontology and schemas, example data, documentation) instead of listing paths, several of which are not released. The copyright line and the attribution are unchanged. A test checks that every path `LICENSE` names is in the release.

## 2026-12-17 — `to_html` creates the form's parent folders

- `InstallationForm.to_html` creates missing parent folders before it writes. The tour writes to `data/processed/`, which the release used to create with an empty `.gitkeep`; the release list's `empty-dirs` group and its handling in `tools/public-tree.py` and the release tests are removed, so the GitHub snapshot no longer carries that placeholder.

## 2026-12-17 — English-only release with the development log

- The release no longer includes `README_CN.md` or `docs/pattern-query-cheatsheet-cn.md`; the Chinese pages stay in the repository. The README, the tour and the generated query guide no longer link to them. The tour says to start JupyterLab in the repository root.
- `CHANGELOG.md` is released. Personal attributions, links to unreleased notes and internal paths were removed from it, and from four code comments. It is no longer excluded from source archives.
- `RELEASE_NOTES.md` says that 0.7.0 is the first version on GitHub, adds the example-data and documentation changes, and lists 0.6.1 and 0.6.0 under a version history. A new test checks that every relative link in a released page points to a released file.

## 2026-12-17 — Released example data is synthetic

- The released installation records read dummy series instead of the measured classroom export: `fzk-living-room-timeseries.csv` (sensor 09) and `fzk-bedroom-timeseries.csv` (sensor 37), copies of the synthetic `LR_BMP280` / `BR_BMP280` series, from 2026-08-25. The other indoor sensors keep their channels without readings, since one export column feeds one channel. The outdoor series is regenerated over the same span; `tools/generate_outdoor_timeseries.py` now also reads a CSV export.
- `data/raw/data-clean-example.xlsx` and the `a1-eqco2` notebook, requirement and algorithm leave the release list. The notebook now reads `tests/fixtures/gold/fzk-placements.json` and runs in the development checkout (slow test). Assumption X5 (EN, CN) records that released example data is synthetic; a test checks it.
- README, developer guides and the `Building` docstring use the new readings window and no longer list `a1-eqco2` as released.

## 2026-12-17 — The release jobs can run the publish script

- `tools/publish-public.sh` is now executable in Git. `.gitlab-ci.yml` calls it directly, so the `public-preview` and `public-release` jobs would have stopped at "Permission denied"; the tests passed because they call it through `bash`. A test now checks the file mode.

## 2026-12-17 — Prepare spo 0.7.0

- Align package metadata and the lockfile. Update the bilingual READMEs and developer guides with occupant channels, readings paths and offline form migration. Summarize changes since v0.6.1 in the release notes.

## 2026-12-17 — Issue labels follow a shared label set

- Added `.issue-labels.toml` with the project labels `area:ui` (was `ui`) and `source:user-feedback` (was `user-feedback`). The renames kept their issues. A project label needs a prefix, because `sync-labels.py` files an unprefixed label under State.
- Regenerated `docs/agents/triage-labels.md` from the shared and project TOML files. `docs/agents/issue-tracker.md` now sends label changes through the TOML and the sync script instead of creating labels by hand.
- On GitLab: moved every issue and MR off the legacy labels `fix`, `doc`, `priority-low`, `priority-high` and `prioritiy-medium` onto `type:*` / `priority:*`, then deleted them. Open issues #55 and #59 got `needs-triage`, and #30 now carries `type:bug`, `priority:low` and `ready-for-human`.

## 2026-12-16 — Installation form quantities and readings

- Mark required, optional and read-only form fields. Update file, column and start date requirements as channels and deployment periods change.
- Updated spo-voc to 0.20 (draft), installation records to 2.4 and internal sensor documents to 3.5. Older schemas remain available. Virtual channels keep optional notes and omit accuracy fields.
- Separate sensor type, observable property and readings source. Brick classes determine their observable. Virtual sensors can select Occupant for self-reported thermal sensation, comfort and preference.
- Store each report as a separate unitless series. The same person makes the observations and is their feature of interest. See the record example.

## 2026-12-15 — OCC integration design discussion

- Documented occupant roles, observable categories and optional stream provenance in the OCC integration note. No schema or runtime changes.

## 2026-12-13 — Note: Brick occupancy extension and Brick gaps

- Research note on the Brick occupancy extension (Luo et al. 2022) compared with Brick: what it adds, defects in its TTL, and which sensor, equipment and property classes Brick lacks. No code changed. See `docs/design-note-brick-occupancy-extension-gap.md`.

## 2026-12-16 — Room highlight no longer hides sensors; no stray "null" (#60)

- The room a selected channel is about is lit light grey at 50% opacity (was orange at 85%, the same as the selected sensor), drawn behind the markers, so other sensors in the room stay visible and clickable. Windows, walls and other elements keep the orange highlight.
- An IFC sensor that has a point no longer shows the text `null` under its installation dates (the missing where-step was appended as `null`).

## 2026-12-16 — Publish tagged SPO snapshots to GitHub

- Preview the tagged release manifest after tests and publish it on manual approval. Keep the GitLab history private and use RELEASE_NOTES.md for the GitHub release. See the release guide.

## 2026-11-13 — Readings fields follow selection order (#52)

- Place the worksheet beside the readings file, with the data column and optional timestamp column on the next row. Disable and dim the worksheet field for CSV, including manually entered CSV paths.
- Show `Auto-detect` for an unset timestamp column. Detection still runs during import: exactly one datetime column is required unless explicitly overridden; the form reads headers only.
- Browser regression covers field order, XLSX worksheet changes, CSV switching and manual paths, and saving/clearing the timestamp override.

## 2026-10-26 — User docs and tour for the 0.6.1 features

- README (EN, CN): key features and getting-started examples for `group_by`, series by feature of interest (`room.series`, `series.about`) and the along-wall distances measured to the room-side face. The change to the JupyterLab start command (`uv run jupyter lab … --no-browser --ip=127.0.0.1`) is carried into the testing guide.
- Tour notebook: along-wall distances of a wall-mounted sensor (sensor 15), a `group_by` section with the `none` / `undeterminable` groups, and series by what they are about; the C3/C10 comment names the room-side face.
- Developer guides (EN, CN): `group_by(by="about")` is not implemented yet (the text still said it needed #48). Testing guide and next steps updated for 0.6.1; next steps list `by="about"`, the #51 face limits and the pre-existing `on_external_wall` host-type gap.

## 2026-10-25 — spo library 0.6.1

- Release the SPO library as version `0.6.1`: #48 (series by feature of interest), #49 (`group_by`), #50 (along-wall corner and edge distances), #51 (room-side wall faces from the room's boundary) and the #46 figure. User-facing notes in `RELEASE_NOTES.md`; the release copy uses the unchanged `[tool.spo.release]` list.
- Verified the offline lock (`uv lock --check --offline`) and the non-slow suite before the MR; the MR pipeline runs the whole suite, slow tests and the release-copy notebooks included.

## 2026-10-25 — Room-side wall faces from the room's boundary, not from a point (#51)

- **Defect fixed:** C3.5, C4/C5, C6 and C10 picked a wall's room-side face by the side of the sensor point. That assumes the room lies wholly on one side of the wall's plane, which fails at a re-entrant corner of a non-convex room (C5 corner and C4 unfolded value off by the wall thickness, C10/C6 measured to the far face).
- New `spo.enrich.room_faces.room_side_face`: per (room, wall), from the room's boundary — the IFC space-boundary surfaces first (2a/2b, or 1st level with geometry), the room's body mesh where it coincides with one face second, otherwise undecidable; conflicting sources are reported and decide nothing; a room bounded by both faces is undecidable. A straight-slab check rejects curved or kinked walls; walls thinner than 2 × 0.05 m are undecidable.
- `parse_ifc` 1.4.0 / inventory-1.11: each `spaceBoundary` relation carries `name`, `description`, `surface` and `surface_holes` (world metres) and `surface_status`; new `boundary_surface(rel, scale)` (IfcCurveBoundedPlane on IfcPlane, polyline or composite-polyline boundaries, in the space's local coordinates).
- Rules: C10 (walls and openings) = distance to the room-side face, no longer 0 inside the wall's thickness, no value when undecidable; C3.5 scores decided walls on their room-side face and an undecidable nearest candidate makes the host undecidable (`rdfs:comment "host-wall-undecidable: …"`, C4/C5/C6 skipped; `host_wall` and `on_external_wall` answer undeterminable, not none); C5 intersects the two decided faces; C6 = normal distance to the room-side face. New stats `faces-*`, `C10-face-undecidable`, `C3.5-host-undecidable`.
- #50's synthetic tests now build walls with thickness, triangle meshes and space-boundary surfaces (they relied on the point rule). Assumptions LA64–LA67; LA63 updated.
- Interface spec cross-reviewed by Codex before implementation; black-box tests written by OpenCode from the spec alone (`tests/test_room_side_faces*.py`, 34 tests: pass here, fail on master).
- Codex implementation review: graph-only `host_wall.rq` (now `host_wall@3`) and a new premise `host_face_decided` (required by `host_wall` and `on_external_wall` before `wall_searched` / `host_searched`, passing when a host wall is recorded) read the `host-wall-undecidable` note, with the same reason precedence as the status query, so `host_wall` and `on_external_wall` are undeterminable for an undecidable host in pattern queries too; a present but non-surface connection geometry (e.g. `IfcConnectionCurveGeometry`) is `unsupported:<type>`, not `no-geometry`; an undecidable face of a wall without geometry is still counted. Gap tests in `tests/test_room_side_faces_review.py`.
- Before/after on FZK (both records) and SampleHouse: every PlacementDistance value and host wall unchanged. On FZK all 26 (room, wall) pairs decide the same face from space boundaries alone and from room meshes alone.

## 2026-10-25 — Implement along-wall corner and edge definitions (#50)

- C5 now measures to each uniquely identified adjacent wall's room-side corner line and references that wall. C4 also measures an opening on one adjacent wall as the unfolded sum across that corner; ambiguous ends emit no value and are counted.
- Align the vocabulary, concept catalog, design note, and both developer guides with the derived values. Record adjacency assumption LA63; retire the temporary E16 gap note.
- Review (Claude): the room-side face is picked with the sensor point, as in C10, not with the room's bounding-box centre, which lies behind the host wall in an L-shaped room (test: 4.000 m instead of 3.927 m); a single corner bounds the host-face end it is nearer to. A sensor-independent room-side face method is deferred to its own issue.
- Add constructed 110°/running-wall tests and update the FZK distance regression. C3, C6 and C10 retain their calculations.

## 2026-10-25 — Group pattern query results by a level node (#49)

- Add `Query.group_by(level, by="location")` on the lazy ORM query. `level` is any registry node type reachable from the start (`Room`, alias `Space`, `Storey`, `Site`, …), resolved by the shortest auto-fill path — the same relation and answer as `.to(level, path=..., fallback=False)`; the grouping code walks no graph terms itself. Returns an ordered `GroupedQueries`: level entity → `Query`, plus explicit `none` (decided: no such level) and `undeterminable` (facts missing) entries with `.reasons`; `to_frame()` adds `group` (and `group_reason` for those two). A start node with several level nodes is in every group; status and value never change. `Building` and `FunctionalZone` have no registry node type yet and are rejected with the reachable levels. `by="about"` raises `NotImplementedError` naming #48.
- Review (Claude): the first version walked `spo:inZone`/`bot:containsZone` in Python, so a placement whose IFC container and C1 disagree — undeterminable for `in_room` — landed in two room groups, and a decided absence was reported as undeterminable. Both fixed; tests pin them.
- Assumptions LA61 (levels only through registry paths) and LA62 (none / undeterminable inherited from the relation) in both developer guides; numbered after #48's LA59–LA60. Generated cheat sheets updated.
- Tests: `tests/test_group_by.py` (15 passed): groups equal the relation answers on FZK for Sensor→Storey/Room/Site, Wall→Room, Window→Storey; a wall in several room groups; indoor sensors in `none` for Site; a contradicted room is undeterminable, not two groups; the combined frame; unchanged undecidable rows; `.where()`/`|`; the Space alias; #48; levels without a registry path.

## 2026-10-25 — Query series by feature of interest (#48)

- Add `Series` (`sosa:ObservationCollection`) and `about`, `about_room`, `about_storey`, `about_building`, `about_site` pattern relations for physical and virtual series. Link placed `Sensor` nodes to their series through `spo:madeInDeployment`; existing location relations stay unchanged.
- Compile alternative ontology-hop paths from registry schema 2.0 so element features reach the rooms they share a `bot:Interface` with — the same bounding as `bounded_by` and `room_has_opening` (`build_abox` writes `bot:adjacentElement` from the same space boundaries, so FZK answers are unchanged). Missing features and unbounded element features remain undeterminable. Add CQ-Q10–Q14, boundary, and FZK checks; record LA59–LA60.

## 2026-10-25 — Draw the along-wall definitions of #50 (#46)

- Replace the elevation figure with a schematic 3D room-corner view and a plan inset: host wall H with the sensor, W1 at 110° and W2 at 90°, a window on W1, one `AlongWallToCorner` value per adjacent wall, and one unfolded `AlongWallToEdge` path (a + b). Embed it in the design note and link it from both catalog rows.
- Rewrite the design note's metric table and caption to the #50 definitions, and state that the implementation still differs: C5 measures to the nearer host-wall mesh end and references the host wall, C4 covers only openings on the host wall. No ontology or code change; those belong to #50. Record the illustrator's assumption as E16 in both developer guides.
- Extend the figure test to the 3D-view and plan-view groups and to the note's stated target semantics. The no-overlap check ran as a Playwright verification script, not as a test.

## 2026-10-24 — Keep agent notes local

- Stop tracking root the agent notes `AGENTS.md`, `CLAUDE.md` and `MEMORY.md` on master. Ignore local copies and exclude them from Git source archives as a safeguard. The v0.6.0 tag already has a curated source tree without these files.

## 2026-10-24 — Clean the 0.6.0 release artifacts

- Remove stale notebook widget state and unused Protégé connection/catalog files; keep the FZK indoor/outdoor example and the legacy input schemas.
- Ship concise user release notes in place of the development changelog, and omit the colleague testing guide and internal roadmap from release archives.
- Bundle LICENSE, LICENSES and third-party notices in wheels; remove dead internal references from public documentation and code. Git source archives omit the internal design notes, the development changelog, internal guides and test fixtures via export-ignore.
- Use GeoSPARQL Simple Features `sf:Point` for sensor point geometries instead of the undefined `geo:Point`.

## 2026-10-24 — Refresh the 0.6.0 release copy

- Curate the published FZK example under `data/examples/`: two 2.3 installation records and outdoor readings. The release list and Hatch source distribution exclude test fixtures, historical data and the internal design notes; remove the measured record that served only the tour from `tests/fixtures/gold/`.
- Point both notebooks and the published guides at the example records, regenerate the query sheets and installation-form screenshot, and remove outdated release and testing guidance.
- Verified the release copy notebooks (2 passed), the non-slow suite (866 passed, 2 skipped, 3 xfailed), the offline lock and wheel/source-distribution builds. The source distribution contains every selected tracked release file and no internal files; the wheel contains only the library and its runtime resources.

## 2026-10-24 — Add raw installation record and rooms IFC

- Add the FZK installation record and second-floor rooms IFC as raw inputs.

## 2026-10-24 — Search in the installation form header

- Keep the centred header search visible and focused across form refreshes, place its results above the canvas, and end picking when a result is chosen. Container queries centre the search from 1198 px form width, keep the flex search clear of the sidebar and at most 480 px, and collapse the search and actions by form width. The scrollable result list shows a sticky match count and a visible scrollbar. Rename the controls to Open record and Download record; record breakpoint assumption LA58. Closes #47.

## 2026-10-23 — spo library 0.6.0

- Release the current SPO library as version `0.6.0`. The release copy uses the existing `[tool.spo.release]` file list; ontology, vocabulary, registry and input-schema versions keep their independent identifiers.
- Verified the offline lock, built the wheel and source distribution, ran the non-slow suite (857 passed, 10 skipped, 3 xfailed), and ran both notebooks in a release copy (2 passed).

## 2026-10-23 — Opening orientation registry candidate follows the host wall

- Correct the `opening_orientation` candidate query to find `wall bot:hasSubElement opening`, matching the asserted IFC topology and the orientation producer. The previous `opening bot:adjacentElement wall` pattern did not describe a host wall. The producer already used the correct path, so this aligns the registry metadata without changing orientation results.
- Verified the candidate query on a minimal graph and ran `tests/test_relations.py::test_metric_and_orientation` (1 passed).

## 2026-10-23 — `.to()` results are lists; `in_room_with` takes a list

- Anchored `.to()` now returns a sorted list (one value becomes `[x]`, None becomes `[]`) or `Undeterminable`; explicit paths, disabled fallback, and later filters keep that contract. Hand-written chains and whole-building status rows retain their shapes; `to_frame()` keeps a `none` row for an empty anchored result.
- `b.sensors(in_room_with=["Window", "Door"])` accepts OR by default and `match="all"` for AND. Invalid values and empty lists raise `ValueError`; any undecidable requested type keeps the strict `Undeterminable` answer with joined reasons.
- Updated the tour, README, testing guide, generated cheat sheets, and both developer guides; recorded assumption LA57. Tests cover both API contracts on FZK.

## 2026-10-23 — Installation form: search highlights only the chosen hit

- Typing lists hits without lighting the view; clicking a hit or pressing Enter for a single or exact ID hit highlights only that choice. Editing or clearing the query clears the choice.
- The search highlight is dusty rose (`#c9789a`), distinct from roofs and placed sensors.
- The search floats at the top centre with the storey bar and banner; input, placeholder and cancel control use light colours.
- `tests/test_viewer_search.py` covers selection, clearing, colour and placement (#37).

## 2026-10-23 — Docs and tour catch up with recent query and form changes

- Updated the tour, README and testing guide for search, IFC names, feature-of-interest sources, OR queries and path auto-fill; updated both developer guides for the query API and path benchmark, and recorded the remaining work in next steps.
- The generated pattern-query cheat sheets were left as generated.

## 2026-10-23 — Both IFC Name and LongName, never a guess at which is readable (#45)

- **Problem:** `room_name` and `foi_name` showed the IFC `Name`, a number for FZK's rooms (`2`, `5`), while the form guessed per type (spaces → `LongName`, storey/building/site → `Name`), so form and API named the same room differently; the guess came from FZK alone.
- **API** (Q38): `b.sensors()` gains `room_long_name` and `foi_long_name` (parallel to `foi`); `b.rooms()` / `b.elements()` gain `long_name`; `Element.long_name`. `name`, `room_name`, `foi_name` keep their meaning (IFC `Name`).
- **Form:** one label for every type — "LongName (Name)" when both exist and differ, else the one that exists, else the GlobalId (Q39: FZK's storeys read `ACID… (Erdgeschoss)`; the storey tabs and chips still use the Name). Search (#37) finds by either.
- Assumption **LA56** (EN, CN). Tests: `tests/test_names.py` (expected values read directly from the IFC); form tests now find entities by the raw attributes, not the display label.
- After the Codex review: positional `Element` / `Room` construction and existing frame columns keep their order; room pills truncate at a width cap and stay see-through for orbit and picking, with the full name in the tooltip while choosing a feature of interest (Claude, on review of Codex's first version, which made the pills catch clicks); gap labels share the form's display rule; tests read expected names from the IFC and cover missing or equal names.

## 2026-10-23 — Benchmark: query time and Undeterminable rows per candidate path (#43)

- **`tools/benchmark_paths.py <model.ifc> [--placements …] [--pairs START:TARGET …] [--starts …] [--repeats 5] [--shuffle SEED] [--out …]`**: every candidate of `b.paths(start, target)` runs explicitly as a whole-building query (a named path never falls back). Per path: hop count, cold time (its first run), warm median and minimum (the repeats after it, at least one), rows by status (`true` / `none` / `undeterminable`) and start nodes by what their rows say (`total`, `any_true`, `any_undeterminable`, `only_none`; a whole-building query can give several rows per start node) — data for the paper metrics (is the shortest path the fastest; do fewer hops leave more start nodes undeterminable).
- The building is loaded and its union graph built before any timer; each run builds, compiles, parses and evaluates a fresh query. Paths run in registry order, or shuffled (`--shuffle SEED`) to check for order effects.
- Default pairs come from the registry: every ordered pair of node types with at least two candidates. The output, `data/processed/<YYYYMMDD>-<dataset label>-path-benchmark-<HHMMSS>.json`, records its method (dataset, input files with SHA-256, cache setting, registry SHA-256, hop limit, pairs, repeats, order, timing definition, versions, machine) and is never overwritten.
- `spo.paths.DATA_PROCESSED` (new): the folder for dated run outputs, `data/processed/` in a checkout; a run-output folder for the single-source path test, like `DATA_INTERIM`.
- Codex review: input hashes, union built before timing, start-node counts, no overwrite, the full candidate list tested, `--repeats 0` refused — all from its findings.
- **Run output committed** (2026-10-23, Q36): `data/processed/20261023-ac20-fzk-haus-sensor-outdoor-path-benchmark-093712.json`, FZK, 68 paths, 5 warm repeats, after #44. Slowest path 3.75 s (318 s before #44); total warm time 22 s (1710 s). The first candidate is not the fastest in 14 of 29 pairs; the share of start nodes with an undeterminable row grows with hops (1: 0.04, 2: 0.09, 3: 0.18) — FZK only, descriptive.
- Tests: `tests/test_path_benchmark.py` (`slow`).
## 2026-10-23 — `.to()` falls back when the first path finds nothing (#42)

- **Fallback** (2026-10-23, Q33): `none` and Undeterminable both count as "found nothing". A single node falls back on None, an empty list or Undeterminable; a whole building only when not one row is True. One path answers the whole query, never a mix per row; when every candidate finds nothing, the first answers.
- **No budget** (2026-10-23, Q35): the diameter caps the candidates; after #44 the slowest single candidate on FZK takes 3.75 s, so trying every candidate of a pair costs seconds. Revisit with data from a larger building.
- **`q.tried`**: the paths passed over, with what each gave (`"none"` / `"undeterminable"`); `q.path` is the one that answered. `path=` and `fallback=False` turn it off; a chain compiled by `spo.define` (no building) never falls back.
- FZK: `b.sensor("37").to(Wall)` → `("room", "bounded_by")`, tried `host_wall: none`; `b.sensors.to(Wall)` stays on `host_wall` (sensor 15 has one); `b.sensors.to(Wall.where(type="ExternalWall"))` falls back, since sensor 15's host wall is internal.
- Choosing runs the candidates at `.to()`; filters after `.to()` do not take part (assumption **LA54**, EN and CN). Cheat sheet (EN, CN) updated. Tests: `tests/test_to_fallback.py`; the #41 filter test now says `fallback=False`.

## 2026-10-23 — Queries through `bot:Interface` no longer cross every interface with every other (#44)

- **Cause** (investigated on FZK, 4023 triples, 85 interfaces): rdflib ran the class tests of a path (`?x a bot:Interface`, two fixed terms) before its hops, so two of them crossed all 85 × 85 interfaces before a hop narrowed them. The hops alone took 0.19 s; with two class tests 6.3 s. Ruled out: inverse property paths (`^p` written forward: no change) and the asserted/derived union (already a plain in-memory graph). The premise check of `node_requires`, which walks the path again, was about half the cost.
- **Fix** (`spo.relations.declare`): a path's class tests go into one `FILTER EXISTS { … }` after its hops. `Room → bounded_by → rooms` (whole building): 14–32 s → ~3 s; CPU time against the one-step `Room → bounded_by` 160× → 38×. Answers unchanged: the full fast suite passes as before.
- Not done yet: a `DISTINCT` subquery in the premise check measured 0.9 s, but whether rdflib keeps it correlated with the outer subject is unproven on FZK (every reached room passes the premise); left for a test that can tell.
- After the Codex review: a class given by a call parameter (`is: "?level"`) stays a triple of the group, so an unbound parameter is still bound for the filters after it; `tests/test_path_class_tests.py` pins the class semantics on a small graph (wrong class, untyped interface, a node of two classes, `kind` given and omitted) — the same results as before the change.
- Assumption **LA55** (EN, CN). Test: `tests/test_query_speed.py` (CPU-time ratio against a one-step query, so it holds on CI's Raspberry Pi and under pytest-xdist).

## 2026-10-23 — Pattern queries combine conditions with `|` (#39)

- **Kleene OR:** `a | b | c` returns a lazy `Query`. A passing branch makes a row true; every branch must fail for false; otherwise the row is undeterminable with a reason. Start type, anchor, end types and building must match.
- **One graph query:** each branch is a scoped status subquery; SPARQL groups their rows by subject and answer value. No Python result-set merge or `VALUES`. Anchored lists remain strict; whole-building answers retain row status. FZK tests include OUT_01's unknown host wall and a graph-closure comparison.
- Both generated cheat sheets and assumption LA52 in both developer guides describe the contract.
- `.to()` on an OR query is refused: each operand may choose its own path, so `.to()` goes on each operand before `|` (found when stacking on #41/#42).

## 2026-10-23 — `.to()`: name the target, the registry fills in the path (#41)

- **`Query.to(target, path=None)`** and **`Sensor.to` / `Element.to`**: `b.sensors.to(Wall)`, `b.sensors.to(Wall.where(type="ExternalWall"))`, `b.sensor("37").to(Window)`. The first candidate path of `b.paths` runs (shortest first, ties in registry order); **`q.path`** says which (navigation names), **`q.candidates`** lists all; `path=` runs another candidate, and a path that is not a candidate is a `PatternError` listing them. An unreachable target names the reachable node types.
- The result is an ordinary query: it compiles to the same SPARQL as the chain written by hand (`b.sensors.to(Wall)` = `b.sensors.host_wall`), so graph closure holds.
- A last step reaching two node types is narrowed to the target through the relation's `kind` parameter (`room → openings` keeps windows for `.to(Window)`); ORM steps may now carry that narrowed node type (assumption **LA53**, EN and CN).
- After the Codex review: every listed candidate runs (a middle step is narrowed when only one of its node types leads on, e.g. `bounded_by` → Wall before `sensors`); `.to()` also starts from a query at several node types when each has the path (`room.openings.to(Room)`); `.where()` after `.to()` keeps `.path` / `.candidates`; `spo.define` refuses the names `to`, `path`, `candidates` (and other Query names) and chains with a narrowed step, which it cannot store yet.
- No fallback yet: a first path without a True row is #42. Cheat sheet (EN, CN) has one paragraph. Tests: `tests/test_to_path.py`.

## 2026-10-22 — Pattern queries accept OR within a categorical attribute (#38)

- **Categorical lists:** `.where(observes=[...])`, `.where(kind=[...])` and `.where(type=[...])` match any listed registry concept, including after navigation and inside nested filters. Each value is validated; numeric lists point to `between`, `at_least` and `at_most`.
- **One graph query:** the compiler emits a membership `FILTER(?x IN (...))` inside the existing three-valued SPARQL status query. Missing values remain undeterminable, anchored lists remain strict, and whole-building rows keep their own status. Single-value filters keep their existing query form.
- Tests: FZK gold-set ORM behavior in `tests/test_orm_query.py`; both generated cheat sheets and assumption LA51 updated in English and Chinese.

## 2026-10-22 — Path auto-fill: `autofill` relations, a diameter-based hop limit, candidate paths (#40)

- **Registry 1.9** (schema `spatial-relations-1.8.json` → `1.9.json`): a pattern block may say `"autofill": true`. Marked: `in_room`, `adjacent_rooms`, `room_has_opening`, `host_wall`, `in_storey`, `bounded_by`, `on_site`. Ranking relations (`nearest_*`, `farthest_*`) and `on_external_wall` are not.
- **`spo.relations.pattern.hop_limit(registry)`**: the diameter of the auto-fill graph, inverse steps included, computed from the registry (3 on the built-in one). **`candidate_paths(start, target)`** and **`b.paths(start, target)`**: every path within that limit as navigation names (`("room", "bounded_by")` is `s.room.bounded_by`), shortest first, ties in registry order. `b.paths("Sensor", "Wall")` starts `[("host_wall",), ("room", "bounded_by")]`.
- **`spo.define(..., autofill=True)`** marks a user relation; `b.paths` then searches it too.
- After the Codex review: a chain reaching two node types (`openings` → Window | Door) is listed once; the hop limit is cached per registry; redefining a user relation with another `autofill` needs a new version.
- Assumption **LA50** (EN, CN). Tests: `tests/test_autofill_paths.py`.

## 2026-10-22 — Installation form: search by GlobalId, sensor_id or name, and highlight (#37)

- **A search box** in the form (left, under the storey and cut bars; hidden while choosing a feature of interest or measuring). An exact GlobalId or `sensor_id`, or part of a name (any case), finds every IFC entity of the form and every sensor of the record: IFC sensors by their current `sensor_id` (also after a rename in the form) or IFC Name, placed and virtual sensors by `sensor_id`.
- **Matches light up in pink** (`FOUND`, new key entry "search match"), whatever the storey or layer, and draw through what is in front of them, so a room inside the building is visible from outside. A virtual sensor has no position, so its features of interest light up.
- **The matches are listed** with their kind; a click flies the camera there (a sensor is also selected). "No match" when nothing matches; an empty box clears the highlight. Searching never edits the record.
- `searchHits` (exported from `widget.mjs`) computes the matches; the highlight takes a set of ids, for a later `q.show()`.
- After the Codex review: a storey or the building (no shape of its own) lights up what it contains, also as a virtual sensor's feature of interest; a GlobalId the form shows for a missing name matches only whole; a match is never cut away; a placed sensor that matches shows outside its storey; while choosing a feature of interest or measuring the highlight steps aside, so the view shows what a click picks; a selected sensor's room no longer hides a matching room.
- Tests: `tests/test_viewer_search.py` (the matching in Node; the form, the cut and pick mode in Playwright). README mentions the search.

## 2026-10-22 — One sensor ID per IFC sensor (#36)

- A record that gives one IFC GlobalId two different `sensor_id`s now fails with the GlobalId and both IDs, including when one entry uses the IFC Name default. The installation form reports the same conflict in its validation list before download. Identical duplicate entries retain their existing rejection.
- A load round trip pins a renamed sensor's new ID, original GlobalId and IFC Name. Assumption **S26** records the rule in both developer guides; the record schema lists the cross-field check.

## 2026-10-22 — `sensors()` reads every feature of interest from the graph, with its source (#35)

- **Problem:** `foi` came from the features of interest stated in the record, so a physical sensor whose room L6 assigned showed an empty `foi`, although the graph holds that fact.
- **`foi` is now read from the graph** (the placement's observation collections), and a new list column **`foi_source`**, parallel to `foi` and `foi_name`, says `user` (the triple is asserted: chosen in the installation record) or `default` (derived by L6: the placement's room). The label is computed from which graph holds the triple and written nowhere; a feature chosen for one series and derived for another shows once, as `user` (Codex review). Defaults are unchanged. LA22 wording extended (EN and CN).
- Tests: `test_sensors_frame_shows_the_default_room_of_a_physical_sensor`, `test_sensors_frame_tells_a_chosen_feature_from_a_default_one` (a wall chosen, a room both chosen and derived), and `foi_source` in the virtual-sensor test (`tests/test_load.py`).

## 2026-10-22 — Agent-skill configuration: GitLab issue tracker, triage labels, domain docs

- **`CLAUDE.md` and `AGENTS.md`** (new, repo root): each inherits the spo-calibration line file of the same name one level up and adds only an `## Agent skills` block, so the engineering skills (`to-spec`, `triage`, …) know where issues live.
- **`docs/agents/`** (new): `issue-tracker.md` (the project's GitLab issues, reached through `glab api`), `triage-labels.md` (the five default labels), `domain.md` (single-context: `GLOSSARY.md` + `docs/adr/` at the root, created lazily).
- The five triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`) were created on GitLab.
- No code change.

## 2026-10-22 — Date-picker test fixed (the form was right)

- **`test_installation_date_picker_and_optional_minutes` failed on master** (since e4a441e): it expected `2026-10-21` after picking a date, the form wrote `2026-10-21T00:00`. The form is right: the gold record's first device was saved with a time (`2021-12-08T00:00:00+01:00`), so "Specify time" starts ticked and the time is kept. The test now checks that, then unticks the box and expects the date alone.
- A second fault the first had hidden: `get_by_label("Time for From")` also matched the checkbox "Specify time for From"; now `exact=True`.
- No code change.

## 2026-10-22 — Installation form: interior doors can be chosen as a feature of interest

- **Bug:** while choosing what a series is about, the form showed the room volumes and took the nearest thing under the mouse. An interior door sits inside the rooms on both sides, so a click always hit a room first and the door could not be chosen; exterior windows worked only because they lie in front of the rooms.
- **Fix:** the choice is now `foiPick` (exported from `widget.mjs`): room volumes are see-through, so the first wall, window, door or other element behind them wins; a slab, roof or site behind a room (a click on its floor) still picks the room, as before. The hint above the view says so.
- Test: `tests/test_viewer_pick.py` (runs `foiPick` in Node).

## 2026-10-22 — `sensors()` shows what each sensor is about; virtual sensors get a label

- **Problem:** in `b.sensors()` a virtual sensor had `label` None and `room` None, so the room chosen for it in the form looked lost. It was stored, as the channels' feature of interest, but the frame did not show it.
- **`sensors()` gains `foi` and `foi_name`:** the distinct features of interest of the sensor's channels (GlobalIds) and their names, as lists like `observes`. `room` keeps its meaning — the room the placement is in — so it stays empty for a virtual sensor (LA22, wording extended in EN and CN).
- **A virtual sensor's `label` is its `sensor_id`**, the same fallback a measured device without an IFC name already had.
- Test: `test_sensors_frame_shows_what_a_virtual_sensor_is_about` (`tests/test_load.py`).

## 2026-10-22 — Synthetic example data: `BR_BMP280` series and LR/BR window and occupancy states

- **`data/raw/BR_BMP280_timeseries.csv`** (new, synthetic): temperature, humidity and CO₂ for a bedroom BMP280, same columns and same time axis as `LR_BMP280_timeseries.csv` (2026-08-25 00:00 – 2026-08-26 23:59, 1 min, 2880 rows). CO₂ comes from a single-zone mass balance (one sleeper, 35 m³, outdoor 440 ppm, 0.5 ACH shut / 4 ACH open, start 1200 ppm); temperature and humidity are LR's, offset for a cooler bedroom, an open window and a sleeper; fixed-seed noise.
- **`data/raw/window_occupancy_timeseries.xlsx`** (new, synthetic): sheet `window_state` (columns `LR_window_open`, `BR_window_open`) and sheet `occupancy` (`LR_occupied`, `BR_occupied`), 0/1 per minute on the same axis. Wide layout, one column per channel, because the ingest stage reads a channel as a whole column and does not filter rows by `sensor_id` (a first, stacked version mixed LR and BR in one column). LR intervals are read off LR's measured CO₂ (rise = occupied and shut, sharp drop = window open); BR is a sleeping room (occupied 22:30–06:00, aired 06:10–06:50 and 22:00–22:25). Same schedule both days.
- Not yet registered in any placements record; intended for FZK-Haus. The generator script was not committed.

## 2026-10-21 — Release copy tested; `a1-co2` and `a2-uvalue` notebooks archived

- **`tests/test_release_copy.py`** (new) checks the release list in `pyproject.toml`: every entry matches a tracked file (fast), and a copy of only the listed files runs every listed notebook top to bottom with an empty cache (`slow`). A guard cell first checks the kernel imports `spo` from the copy, not from the checkout the editable install points to. The notebooks to run are read from the list, not named in the test. Assumption **X4** now points to this test.
- **`tests/test_notebooks.py` removed:** the new test runs the same notebooks, in the stricter setting, so each runs once. The tour is now tested too; it was left out because it writes the form into `data/processed/`, which in the copy is a temporary folder.
- **`a1-co2` and `a2-uvalue` notebooks retired** to `archive/examples-a1-co2-a2-uvalue/` with their algorithm modules (`a1_co2_transfer`, `a2_uvalue_calc`), same layout as `examples/`. Kept: `spo-tour` and `a1-eqco2`. `examples/requirements/a1-co2.json` and `a2-uvalue.json` stay, since `test_binding_resolver.py` and `test_load.py` read them.
- **Release list:** notebooks `spo-tour` and `a1-eqco2`, `examples/requirements/a1-eqco2.json` and `examples/algorithms/a1/` (were all notebooks, requirements and algorithms). READMEs, testing guide and developer guides (EN, CN) updated; historical logs, run outputs and design notes are not.

## 2026-10-21 — Release list moves into `pyproject.toml`

- **`release-manifest.txt` removed;** its list is now `[tool.spo.release]` in `pyproject.toml`, grouped as `environment`, `library`, `example-data`, `examples`, `docs`, `licences`, plus `empty-dirs` (`data/processed/`, which used to be a comment). A future publish job reads it with `tomllib`. Same paths as before except the manifest itself, which the release copy never needed; every entry still matches tracked files (118 in all). The completeness claim is recorded as assumption **X4**.

## 2026-10-21 — Nine indoor-air-quality observables; each observable lists its Brick classes

- **Bug:** each observable named one Brick class, so `CO2_Level_Sensor` (a subclass of `CO2_Sensor`, same quantity) mapped to nothing and its readings were never attached.
- **spo-voc 0.19:** an observable lists every Brick class it accepts (plain `skos:notation`); all must measure one Brick quantity, and a class may belong to one observable only (checked at import). Automatic mapping by quantity was rejected: it would take water and duct-air temperature sensors as room air through the `bot:Zone` default. New annotation property **`spov:excludedBrickClass`** names same-quantity subclasses deliberately not accepted (duct, underfloor plenum, multi-zone aggregates, control differentials) — assumption **S25**, enforced by `tests/test_brick_class_coverage.py`.
- **New observables** (definitions from the Brick quantities, units from Brick): `TVOCConcentration`, `PM1Concentration`, `PM25Concentration`, `PM10Concentration`, `COConcentration` (IFC `COSENSOR`), `FormaldehydeConcentration`, `NO2Concentration`, `OzoneConcentration`, `RadonConcentration` (Bq/m³). Feature of interest defaults to the zone. **S24:** CO, formaldehyde, NO2 and ozone also take mg/m³ and µg/m³ (WHO 2010 indoor guidelines, read; WHO 2021 ozone, second-hand).
- **Codex review:** `Outside_Air_*` / `Outside_Illuminance_Sensor` moved from accepted to excluded (exclusion chosen): the zone default would record an outside-air probe on a device in a room as that room's air; an outdoor sensor uses the plain class. The loader read every observable through one SPARQL join whose optional fields multiplied (48 rows for AirTemperature, ~0.6 s); it now reads triples per property.
- **One table to look things up:** `spo.vocabulary.observable_table()` (live, the same derivation ingest and the form use) and `docs/observable-units.md` generated from it by `tools/generate_observable_table.py`; `tests/test_observable_table.py` fails when the committed copy is stale. The library does not read the file: it would add a way to be stale for under 0.1 s of import time (measured: `import spo.vocabulary` 0.23–0.32 s including rdflib, all 294 classes' allowed units 31 ms).
- `vocabulary.from_brick_class()`; entries carry `brick_classes`, `excluded_brick_classes`, `quantity`, `voc_units` (was `unit_qudt`). Ingest, the form and rule L6 (zone default) use every accepted class. Concept catalogue and cheat sheets regenerated.

## 2026-10-21 — Units come from Brick and QUDT; the sufficiency check knows them (phase 2)

- **Why:** spo-voc repeated what Brick and QUDT state about units, and pinned one "canonical" unit per observable, so a CO2 sensor in PPB was refused. Phase 1 built `allowed_units()`; this switches ingest, the form and the sufficiency check to it.
- **spo-voc 0.18:** `qudt:hasUnit` dropped for CO2Concentration, AirTemperature, RelativeHumidity, Illuminance and OpenState. Occupancy (UNITLESS) and OccupantCount (NUM) keep theirs as named exceptions **S20**, **S21**; the loader reads the unit as optional.
- **Ingest, contract 3.4** (`sensor-placement-3.4.json`; 3.3 archived): `vocabulary.check_unit()` replaces `normalise_unit()`. Verdicts `applicable` / `alias` / `unchecked`; a unit outside the allowed set is refused (**S12** revised). `unit` is the unit the readings are stored in, for unregistered classes too; aliases (`%`, `PERCENT` -> `PERCENT_RH`) apply only where their unit is allowed (**S22**). A class with no known units takes any QUDT unit with a `unit-unchecked` gap (**S23**). Gaps may carry `fix`. Input record 2.3: only the `unit` description changed.
- **Behaviour change to note:** temperature in `DEG_F` or `K`, CO2 in `PPB` and the other units QUDT / Brick list are now accepted and stored as given — never converted.
- **Form:** the unit list is the allowed set with its source (Brick / QUDT / spo-voc) plus aliases; a class with no known units gets a searchable list of every QUDT unit; no unit is preselected, and changing the class clears a unit it does not allow.
- **Sufficiency (F7), task schema 2.1** (2.0 archived; a 2.0 document is valid 2.1): `Input(units=...)`. The resolver reads each series' unit from the graph; a series in another unit is rejected with the reason; evidence and `bindings()` carry the unit. `validate()` warns `UnitWarning` for declared units Brick / QUDT do not allow and for one input bound to series in different units; `ValidationReport.warnings`. Unit handling inside an algorithm stays its author's.
- **`Building.gaps()`:** the load's gaps were only in the internal document; now a table with `fix`, and the repr shows the count.
- **Codex review** (read-only) fixes: a series merged from several deployments of one device kept no unit (now kept; several stated units reject the series for a `units` input with the reason); an explicit QUDT IRI is never read as an alias (`…/unit/PERCENT` is not `PERCENT_RH`); the form's check now trims and reads a full IRI as Python does; guides named contract 3.3; `spo.UnitWarning` exported.
- **Tests:** `tests/test_requirement_units.py`, `tests/test_unit_exceptions.py` (each spo-voc unit names a registered assumption and is not already stated upstream); placements, viewer, catalogue and vocabulary tests updated. Concept catalogue regenerated; four captured docstring lines in `spo-tour.ipynb` updated as text (not re-executed).

## 2026-10-21 — Allowed units from the Brick -> QUDT chain (phase 1: capability only)

- **Why:** spo-voc should not repeat what Brick and QUDT already state about which units a sensor class may use. Brick declares units only on its own quantities; for a QUDT kind the units are in QUDT, and the inverse of `qudt:hasQuantityKind` alone misses kinds whose units are declared on the kind (QUDT 3.5.0: `Illuminance applicableUnit LUX`, while LUX names `LuminousFluxPerArea`).
- **New extract** `src/spo/resources/vendor/qudt/qudt-quantity-kinds-3.5.0.json` (1223 kinds) by the new `tools/extract_qudt_quantity_kinds.py`, from the QUDT 3.5.0 release asset; raw file kept as `Resources/qudt_quantitykind.ttl`. Constant `paths.QUDT_QUANTITY_KINDS`; added to the cache inputs (caches rebuild once). Checked: our `qudt_unit.ttl` equals the release's units file except versioned IRIs and 16 reference URLs.
- **Brick extract regenerated** from the 1.4.4 release `Brick.ttl` (now kept as `Resources/Brick.ttl`; the old extract was reproduced byte-for-byte in `classes` first). The three name patterns allowed no `.`, so `PM2.5_Sensor`, `PM2.5_Level_Sensor` and `PM2.5_Concentration` were dropped; they are in now (294 classes; no other class changed). New `quantities` section: per Brick quantity its label, units and `skos:broader`.
- **`vocabulary.allowed_units(brick_class)`** -> `AllowedUnits(units, source, inferred, inferred_via)`, assumption **X3**. Over the 294 classes: 55 from Brick, 168 from QUDT, 2 from spo-voc only (Occupancy, Occupancy_Count), 69 none (52 have no quantity; 17 end at `brick:Differential_Pressure`, the deprecated `qudtqk:Capacity`/`Conductivity`, or `brick:Air_Quality`).
- **Not changed:** ingest, `normalise_unit`, the form and the contracts still use the spo-voc canonical unit (phase 2).
- **Test:** `tests/test_allowed_units.py`; `tests/test_vendor_extracts.py` (slow) compares both extracts with an rdflib parse of the raw release files (`paths.LINE_RESOURCES`, the nearest `Resources/` above the checkout; skipped without it); `tests/test_viewer_widget.py` counts the classes from the extract instead of pinning 292.
- **Codex review** (read-only, rdflib cross-check of every kind, quantity and class): no data defect; fixed its three low findings — an `en-US` label taken before `en`, the Chinese X2 entry, and the missing source cross-check.

## 2026-10-21 — Outside a checkout, logs and interim outputs go to the user folder

- **Why:** after the resources move, a wheel install still resolved `LOGS` and `DATA_INTERIM` two levels above the package — inside site-packages — and `DATA_RAW` / `EXAMPLES` / `DOCS` to folders that do not exist there.
- **Change (`spo.paths`):** `IN_CHECKOUT` = the package sits in `src/` next to a `pyproject.toml`. In a checkout nothing changes. Outside one, `LOGS` = `<user root>/logs`, `DATA_INTERIM` = `<user root>/interim`, and `PROJECT_ROOT`, `DATA`, `DATA_RAW`, `EXAMPLES`, `DOCS` are None (examples are not shipped; nothing in `src/` reads them). The user root (`$SPO_CACHE_DIR`, else `~/.cache/spo`) is now `paths.user_root()`; `cache.default_root()` calls it.
- `RunLogger` creates missing parent folders; `extract_meshes` creates the output folder.
- Assumption **L1** revised (both languages). **Not tested** (the run was skipped for this change).

## 2026-10-21 — Run-time resources move into the package; one place defines every path

- **Why:** the ontology, shapes, vocabulary, registries, JSON Schemas and vendored extracts sat in `data/raw/` (mixed with example IFCs) and `schemas/` (mixed with vendored Brick/QUDT extracts), and a wheel install carried none of them (the wheel packs only `src/spo`). Several modules also joined `SCHEMAS` / `DATA_RAW` with file names themselves.
- **New layout** (`git mv`, history kept): `src/spo/resources/ontology/` (spo-ontology/shacl/voc.ttl, Protégé catalog and properties), `registries/` (spatial-relations.json + `relation-queries/`, `property-queries/`, occupancy-profiles.json, binding-roles.json), `schemas/` (current JSON Schemas only), `vendor/{beo,brick,qudt}/`. `data/raw/` keeps example inputs only. The folder names `relation-queries/` and `property-queries/` are unchanged: a registry's `query_file` resolves next to the registry file, user registries included.
- **`spo.paths`** names every file spo reads (new constants such as `SPATIAL_RELATIONS`, `BINDING_ROLES`, `PROPERTY_QUERIES`, `PLACEMENT_INPUT_SCHEMAS`, `BRICK_SENSOR_CLASSES`, `QUDT_UNITS`, `VIEWER_WIDGET_JS`); `cache.py`, `registry.py`, `properties.py`, `binding_resolver.py`, `placements_json.py`, `ingest_sensors.py`, `vocabulary.py`, `derive_zones.py`, `requirement.py` and `viewer/widget.py` now import them. Cache keys are file names + bytes, so existing caches stay valid.
- **Archived:** sensor-placement 3.0–3.2, spatial-relations 1.0–1.7, occupancy-profiles 1.0–1.1 → `archive/schemas/` (no code reads them); `schemas/observables-*.json` deleted (identical copies were already in `archive/`).
- **Test:** `tests/test_paths_single_source.py` fails when a module under `src/spo` joins a folder constant to a name or uses `__file__`, and when a `spo.paths` constant names a missing file. Verified: a wheel built from this tree, installed in a clean venv outside the checkout, loads FZK-Sensor-Outdoor with its record (12 sensors).
- **Docs:** developer guide (both languages: layout tree, paths, assumption L1 revised, new **L4**), testing guide, LICENSE (`src/spo/resources/` is CC BY 4.0, not LGPL), THIRD_PARTY_NOTICES, release manifest (`src/` now covers the resources), archive README, notebook prose; concept catalog and cheat sheets regenerated. Tools write new extracts to `resources/vendor/`.
- **Still assumes a checkout (L1):** logs, `data/interim` and example data are resolved from the project root.

## 2026-10-20 — Installation form cuts the full model at its geometry height

- **Bug:** the cut slider stopped at 3 m, worked only with one storey selected, and left slabs and roofs above the cut visible. Site-only IFCs with no storeys could not be cut.
- **Fix:** the All view cuts from the model's minimum to maximum z; a storey cuts from its elevation to the top of its own meshes, with an elevation + 3 m fallback when it has no geometry. The slider value is clamped on view changes. Every building category except site, including slabs and roofs, uses the same clipping plane and hit filter. Outdoors stays uncut; Plan still forces a cut for one storey. Since slabs are cut too, the button reads "Cut building" / "Building cut" (was "Cut walls" / "Walls cut"), and the placing hint says "Cut the building".
- **Test:** `tests/test_viewer_cut.py` covers a site-only IFC with a tall wall and ceiling slab, the FZK storey range, and the range/category contract. The Node contract test fails on the old source. Chromium browser checks skip where its Linux sandbox cannot start.
- **Assumption LA49** (developer guide, both languages).

## 2026-10-20 — Tests run in parallel; slow tests marked

- **Why:** the serial suite took 43 min (604 tests). Timing it (`--durations`) showed builds in fixtures were only ~18 % of that; most went into a few oracle sweeps and the three example notebooks.
- **Parallel by default:** `pytest-xdist` (dev dependency) with `addopts = "-n auto --dist loadfile"` in `pyproject.toml`; a file's module fixtures stay on one worker. Two identical full runs on 12 cores: 607 passed, 2 skipped, 3 xfailed in 13:00 and 11:33. No test needed changing. `-n0` runs serially. CI (`uv run pytest -q`) picks the options up unchanged.
- **`slow` marker** on the tests over ~45 s serially: `test_migrated_answers_equal_frozen_queries`, `test_unbound_parameter_of_a_later_step_is_its_own`, `test_draft_gold_covers_all_fzk_sensors`, `test_fzk_topology_and_pairs`, `test_same_zone_level_matches_the_three_named_relations`, `test_fzk_every_property_value_matches_triple_oracle`, `test_user_registry_bytes_participate_in_cache_key`, and the three notebook runs. `uv run pytest -m "not slow"`: 597 passed in 6:23. The full suite stays the check before a merge.
- Developer guide (both languages): quick-start test commands updated.

## 2026-10-20 — A sensor on the site is outdoors only in a model with rooms

- **Bug:** a sensor contained in the `IfcSite` and in no room was called outdoors, whether or not the model had any rooms. `data/raw/rooms_2nd_sb.ifc` puts every element straight on the site (no `IfcBuilding`, `IfcBuildingStorey` or `IfcSpace`), so its 12 CO₂ sensors showed as "Outdoors" in the form, and `b.sensors(in_room_with=...)` answered with a decided empty list. Two places made the inference: `Building._outdoors` (`src/spo/api/building.py`) and the form payload's `outdoors` flag (`src/spo/viewer/widget.py`).
- **Fix:** both require the model to have at least one room. Without rooms, `_outdoors` is false, so a room question about the sensor is `Undeterminable` ("… is not in exactly one room"), and the form labels the sensor "location undecided — the model has no rooms" (also used for a device placed by measurement). The payload gains `has_rooms`. Models with rooms are unchanged (FZK `OUT_01` stays outdoors).
- **Test:** `tests/test_outdoors_needs_rooms.py` builds a small IFC (site, wall, CO₂ sensor, nothing else) with `ifcopenshell.api`; both tests fail on the old code.
- **Assumption LA48** (developer guide, both languages).
- Known, not changed: `s.room()` still answers `None` both for "outdoors" and for "the model has no rooms"; telling them apart would change its return type.
## 2026-10-20 — Inline installation form: the 3D view no longer goes blank

- **Bug:** the 3D render loop in `src/spo/viewer/static/widget.mjs` disposed the WebGL renderer and stopped for good on the first frame its root was not in the page. Jupyter renders a widget before attaching it, and detaches outputs scrolled out of view, so the inline form (`b.viewer()`) could show the legend and side panels with an empty 3D view and a view cube stuck on an upside-down TOP. No error was raised. The standalone HTML (`to_html`) was not affected. Found with `data/raw/rooms.ifc`; not specific to it.
- **Fix:** a detached root now only pauses drawing; the loop resumes once the root is attached again. `render()` returns a cleanup (anywidget calls it when the view is removed) that ends the loop, removes the window listeners and disposes the renderer; a cleanup before three.js has loaded skips building the scene. The test hook `__spo3d` also exposes `renderer`.
- **Test:** `test_3d_view_survives_a_detached_render` renders the form into a detached element in headless Chromium, attaches, detaches and reattaches it, and checks that frames are drawn and that the cleanup stops them. It fails on the old code (no frame drawn). New dev dependency: `playwright` (the test skips when no Chromium is installed: `uv run playwright install chromium`).
- **Assumption LA47** (developer guide, both languages): the host calls the cleanup when it removes the view.

## 2026-10-19 — CHANGELOG in English; personal attributions removed; cheat sheet in English and Chinese

- The file header and every entry written in Chinese (31 entries from 16 Jul to 3 Sep 2026, plus single lines in the entries of 25 Sep, 24 Sep and 22 Sep) are translated into English. The content is unchanged: numbers, paths, commit ids and quoted messages are kept as they were, including statements that later entries correct.
- The header now points to `docs/developer-guide.md` for the assumptions register.
- **Personal attributions removed** from the CHANGELOG and the remaining docs (`design-note-placement-distances.md`, `design-note-a2-graph-binding-and-sufficiency.md`, `refactor-plan-spo-library.md`): personal decision tags and phrases naming the decider become "decided", "after review", "pending a decision" and the like. The decisions themselves are unchanged.
- **Personal attributions removed from code and data as well:** comments and docstrings in `src/`, `tests/` and `tools/`, the changeNotes of `spo-ontology.ttl`, `spo-voc.ttl` and `spo-shacl.ttl`, the notes in `occupancy-profiles.json`, `binding-roles.json`, `calibration-task-2.0.json`, `qudt-units-3.5.0.json` and `a2-uvalue.json`, the example algorithms, `pyproject.toml`, `.gitlab-ci.yml`, and the gold set's status (`draft — needs review`, with its test). Dates are kept. Behaviour is unchanged; since the TTL, schema and registry files are cache inputs, cached graphs rebuild once. Not touched: the generated forms in `data/processed/`.
- **Tracked backups deleted:** `data/raw/spo-ontology.ttl.bak`, `data/raw/spo-voc.ttl.bak` and `data/raw/AC20-FZK-Haus-Sensor.ifc.bak` (nothing reads them; git history keeps them).
- **Pattern-query cheat sheet in two languages.** `tools/generate_pattern_cheatsheet.py` now writes `docs/pattern-query-cheatsheet.md` (English) and `docs/pattern-query-cheatsheet-cn.md` (Chinese) from the same tables; only the prose differs. The sheet used to mix both languages. Relation definitions come from the registry and stay English in the Chinese sheet. `tests/test_pattern_cheatsheet.py` checks both files. The Chinese README and developer guide link the Chinese sheet; the release manifest lists it; the tour links both.

## 2026-10-19 — User-facing README; the developer reference moves to `docs/developer-guide.md`

- **`README.md`** rewritten for users (150 lines, was 912): what `spo` is, key features, install, a six-step getting-started on FZK-Haus (with a screenshot of the installation form, `docs/images/installation-form-fzk.png`), and a table pointing to the tour, the worked notebooks and the reference docs. Every snippet was run against the FZK gold set on this branch; the commented answers are its output.
- **`README_CN.md`**: the Chinese translation of the new README.
- **Sufficiency check left out for now** (`validate()` has open problems): neither README mentions it, and the tour (`examples/notebooks/spo-tour.ipynb`) drops §7 *Is the data sufficient for an algorithm?* (five cells); SPARQL and the API catalogue become §7 and §8. The A1/A2 notebooks and `validate()` itself are unchanged; `docs/testing-guide.md` marks the check as still in development and points to issue #30. The tour was not re-executed; the remaining cells do not use the removed ones.
- **`docs/developer-guide.md`** / **`docs/developer-guide-cn.md`**: the old `README.md` / `README_CN.md`, moved unchanged apart from the title, an intro line and one relative link. The assumptions register (P, B, S, T, E, F, LA, G, X) now lives here.
- **`docs/` tidied:** seven documents of the pre-library pipeline move to `archive/docs-pipeline-era/` (with a README listing what each was): `adr-run-config.md`, `algorithm-integration-walkthrough.md`, `design-note-viewer-workbench.md`, `design-note-input-vocabulary.md`, `design-note-unified-concept-source.md`, `spo-pipeline-flow.html`, `spo-pipeline-diagram.svg`; also the early library diagram `spo-library-workflow.html`/`.json`, whose main path ends in `validate()`. References in the developer guide, `design-note-a2-graph-binding-and-sufficiency.md` and `archive/README.md` updated.
- **`release-manifest.txt`** (new): the files a release copy needs to install `spo`, run the tour and the three example notebooks, and read the user docs: 101 runtime files (traced from what the four notebooks open; a copy of only these ran all four with an empty cache) plus the docs and `CHANGELOG.md`. No publish job yet.
- **Developer guide (EN and CN) cleaned of personal attributions:** the 31 personal decision tags with a date are removed or reworded ("decided", "pending review"); the decisions themselves are unchanged. `docs/next-steps.md` likewise (6 tags; its "waiting" section becomes "Open decisions").
- **Licences:** `LICENSE` puts the code (`src/`, `examples/algorithms/`, `examples/notebooks/`, `tools/`) under LGPL-3.0-or-later and the ontology, vocabulary, schemas, docs and example data under CC BY 4.0; full texts in `LICENSES/` (LGPL-3.0, GPL-3.0, CC-BY-4.0, from gnu.org and creativecommons.org). `THIRD_PARTY_NOTICES.md` covers three.js (MIT), BEO (CC BY 1.0), the Brick extract (BSD-3-Clause), the QUDT extract (CC BY 4.0 plus the UCUM notice) and the FZK-Haus model. Both READMEs gain a License section; the manifest lists the three.
- References to "the README" for assumptions or the API reference now name `docs/developer-guide.md` (four source comments, `testing-guide.md`, `algorithm-integration-walkthrough.md`, the A2 notebook).

## 2026-10-19 — Tour: the query by hand now matches `help(s.same_zone)`; compiled queries declare `xsd:`

- **Tour** (`examples/notebooks/spo-tour.ipynb`), the cell after the relation table: it showed `help(s.same_zone)` and then, as "the same answer without the library", ran `host_wall.rq` (`None / none`). It now runs `declared/same_zone` with BINDs for `?plc`, `?other` and `?level`, and returns `True / true`, as `s.same_zone('43', 'Building')` does. Only this cell is re-executed.
- **Compiled relation queries** (`spo.relations.declare`) now declare `PREFIX xsd:`. `same_zone` uses `xsd:dateTime` for the validity overlap; rdflib binds `xsd:` by default, so the query ran there but would fail on a strict SPARQL store. New test: every prefix a compiled query uses is declared in it.
- **CI** (`.gitlab-ci.yml`): the `test` job is tagged `docker`, so it runs on the project's own Docker runner (`local-docker`, Raspberry Pi 5). The instance runner fails in "prepare environment" before any script runs; instance runners are disabled for the project.

## 2026-10-19 — Tour, testing guide and next steps brought up to date

- **Tour** (`examples/notebooks/spo-tour.ipynb`): two new sections after *Pattern queries in five steps*.
  - *Occupancy zones*: the two profiles, the EN 16798-3 rows with their setback reasons, and custom bounds and setbacks.
  - *Functions: the built-in ones, and your own* : built-in relations listed with `b.relations()` and called as methods or through `b.relation(id, …)`; a plain Python function returning a query, with and without a parameter, composing further; then `spo.define` plus `spo.load(..., relations=)`, checked equal to the chain.
  - The intro list is updated; all cells are re-executed on master. The executed widget state (`metadata.widgets`, 1.4 MB) is dropped, as before.
- **a1-co2, a1-eqco2, a2-uvalue**: all three re-executed top to bottom; they run unchanged, and are kept without stored outputs as on master.
- **`docs/testing-guide.md`**:
  - new §4 *Asking spatial questions* — methods, ORM and Cypher patterns, the cheat sheet, occupancy zones, own relations;
  - §5 states the answer rules: strict when anchored, per row for the whole building, three-valued filters, when iteration raises;
  - out of scope now lists the occupancy limits and `q.show()` instead of the built `b.find`;
  - two new feedback questions.
- **`Query.help()`** on a one-step query taken from an entity now shows the built-in function's own documentation first. `help(s.nearest_window)` has shown the `Query` class since #23, so the README quick start and the tour now use `print(s.nearest_window.help())`.
- **Codex review of these docs:** five findings, all fixed.
  - The EN figures are the standard's defaults, and the zone is fixed case by case.
  - "One row per placed deployment", not per sensor.
  - A failed setback decides exclusion even when another setback is undecided.
  - Occupancy reasons now name the element as well as its GlobalId (`EG-Fenster-6 (1srAI…)`).
  - The LA24 limitation is restated after #29.
- **`docs/next-steps.md`**: state of 19 Oct (#22–#29, suite 602 passed). Done items (`b.find`, functional zones) are replaced by what is left, plus the LA38 and LA44 limits.

## 2026-10-19 — Wall faces from the mesh for C3.5–C6 (#29)

The IFC wall axis is the wall's placement, not its centreline: in FZK it lies on one face of every wall, and some walls start 0.30 m before the axis end (found in #28). The older rules now read each wall's faces and ends from its mesh (`geometry.wall_extent`), as C10 does (enrich 0.11.0):
- **C3.5 host wall**: a wall counts when its face is within 0.1 m — threshold kept — including the along-wall direction, so a point past the wall's end no longer matches. Host walls are sorted by face distance, then GlobalId; before, "the first (closest)" was not actually sorted. The `host_wall` envelope search uses the same face distance.
- **C5** measures to the mesh ends; **C6** to the face (normal component), not the axis. C4, window orientation, C7 and C10 are unaffected.
- **One host wall** (LA46): C3.5 writes only the closest qualifying wall (ties to the smaller GlobalId), so `host_wall`, `on_external_wall` and C4/C5 all use the same wall. Before, a corner sensor got every wall within 0.1 m, and `host_wall` returned the smaller IRI rather than the closer wall. C10 still keeps the face distance to every wall of the room.
- `WallGeom`'s docstring no longer calls the axis a centreline. LA11 and LA45 updated.
- **Codex review:** in the `host_wall` envelope search, a wall without a mesh no longer blocks a qualifying wall — it makes the answer undeterminable only when no tested wall qualifies. Wall extents are cached there. The LA11 wording and a stale docstring are fixed.

**On FZK** no host wall changes: only sensor 15 touches a wall, on the axis side. Its C5 grows by 0.30 m (mesh end) and its C6 values shrink by 0.30 m (the room-side face of the 0.30 m external walls). The far-face case FZK lacks is tested on constructed geometry.

**Correction to the #28 report:** "most FZK room sensors are wall-mounted" was wrong — only sensor 15 is (0.05 m from an internal wall); LA43 already says so.

Cross-developed with Codex: Codex wrote `tests/test_wall_faces.py` from the contract (mesh oracle, independent of `spo.enrich.geometry`). Three tests passed and one was skipped (FZK has no two-host case). One test failed because it asserted that FZK has a far-face sensor; it now skips with that reason. Claude added `tests/test_wall_faces_compile.py`.

## 2026-10-19 — Occupancy zones: horizontal setbacks (#28)

- **Rule C10** (enrich 0.10.0) stores the horizontal distance from each placement to the room-side face of every wall and every opening bounding its room. The distance type is the new `spov:HorizontalToFace` (spo-voc 0.17). A wall's faces and ends come from its mesh, projected onto the wall's local frame (LA45); for an opening, the host wall's face across the opening's span, clipped to the wall. There is no fact without the wall's axis or mesh.
- **Applied setbacks.** Occupancy profiles (schema 1.2) mark the setbacks they apply with `applies_to`. `en16798-3-occupied` applies C (windows and doors in external walls, 1.00 m), E (external walls, 0.50 m) and F (internal walls, 0.50 m); D and G are recorded only, and ASHRAE stays vertical-only.
- **Membership** (`derive_zones` 1.1.0, `membership` / `check_setbacks`):
  - vertical rule AND every applied setback;
  - a failed setback decides "none";
  - an untyped wall, an opening without a typed host wall, or a missing distance leaves membership undecided.
- **Query side.** `b.occupancy(bounds=…, setbacks=…)` applies custom setbacks and mints nothing; with the EN profile's values it agrees with the profile path.
- **On FZK**, sensors 03, 15, 24, 43 and 47 leave the EN zone (e.g. 03 is 0.60 m from a window, 15 is 0.05 m from an internal wall), while ASHRAE membership is unchanged.
- **Bug caught by SHACL rule 4a while building:** a wall bounding a room through two space boundaries got two values on one distance node. C10 now emits once per wall.
- **Assumptions:** LA42 resolved for EN; LA43 (wall-mounted sensors are never in an EN zone); LA44 (`occupancy_zones()` lists materialised memberships only); LA45 (wall faces from the mesh).

Codex's review found six issues, all fixed and tested:
- **The IFC axis is not the centreline** (FZK: on one face of every wall). The contract's centred oracle was wrong too; faces now come from the mesh, and Codex's oracle is corrected the same way.
- An opening span reaching past its wall is now clipped.
- A room element that has a C10 distance but no interface still counts.
- Custom setbacks reject NaN, negative values and non-list types.
- A distance not in metres is undecided.
- Negative setbacks are refused by the schema.

The C3.5–C6 rules still measure from the axis (LA45) — follow-up issue.

Cross-developed with Codex: Codex wrote `tests/test_occupancy_setbacks.py` from the contract, with an independent oracle from the inventory's wall geometry. Its 9 tests passed on the first run; one xfail it flagged itself. Claude added `tests/test_occupancy_setbacks_compile.py`, covering the three-valued cases on constructed graphs and the face geometry.

## 2026-10-19 — Decisions on the pattern-query open points; EN 16798-3 profile

- **Node types settled**: Storey, Slab and Site are no longer provisional.
- **Occupancy bounds** (LA39): `from <= h < to`, with the topmost layer's upper bound included — decided.
- **Failing start nodes** (LA35): in a whole-building query, a start node that fails its own filter gives no row — decided.
- **`spov:OccupancyZone` redefined** (LA41): the concept now means the occupied zone of ASHRAE 55 / EN 16798-3 §3/§7.2, where people are; no new concept added. The old meaning (one occupancy state or schedule) is dropped; spo-voc 0.16 has a changeNote, and the concept catalog is regenerated.
- **Ranges per node type**: registry schema 1.8 adds `values` on an attribute and a list for `numeric`.
  - `type`: Wall → ExternalWall | InternalWall; Window → Window; Door → Door; Slab → FloorSlab | Roof.
  - Numeric attributes: Room → floor areas, volume, height, clear height; Wall → fabric quantities plus height, length, orientation; Window/Door → orientation, U-value, gross area, height; Slab → fabric quantities.
  - The mapping comes from each concept's definition and FZK's data.
  - Filters, the vocabulary tables, `help()` and the cheat sheet follow these ranges.
- **EN 16798-3 profile** `en16798-3-occupied@2017` (occupancy-profiles schema 1.1):
  - one layer, 0.05–1.80 m — Table 5's default values, primary text read (DIN EN 16798-3:2017-11 §7.2, licensed copy);
  - the usual ranges (lower 0.00–0.20 m, upper 1.30–2.00 m) and the horizontal setbacks C–G are recorded as data but not applied, since v1 is vertical only;
  - values cross-checked independently by Codex against the converted text.
- **The PDF stays out of git** (a licensed copy); it is listed in the local `.git/info/exclude`.
- **Tests**: those that assumed a single profile, or provisional node types, are updated.

Codex's review found six issues; all but the fourth are fixed and tested:
1. a parameterised user relation bypassed the per-node values; its call values are now the targets' allowed values;
2. `help()` over a union (Window | Door) listed only the first node's values;
3. error hints listed attributes that only some nodes of a union take;
4. occupancy membership is vertical only while the concept means the whole occupied zone — recorded as **LA42**, the known v1 limit;
5. schema wording;
6. spo-voc's `dcterms:modified`.

## 2026-10-19 — Teaching pattern queries: cheat sheet, tour steps, error hints (#25)

- **Cheat sheet.** `tools/generate_pattern_cheatsheet.py` writes `docs/pattern-query-cheatsheet.md` from the registry and spo-voc.ttl. It covers both syntaxes side by side, the five rules for reading answers, node types, relations (ORM navigation, way back, Cypher name, result), attributes with their canonical units, a question → pattern table and how to recover from a "no". The table's eight A1/A2 examples are compiled in both forms on every generation. A test keeps the committed file equal to the generated one.
- **Tour.** The notebook gains *Pattern queries in five steps*, one A1/A2 question per step: one hop, several hops (in Cypher, checked equal to the ORM answer), an attribute, a number in a unit with the occupancy profile, and a deliberate undeterminable answer plus a deliberate typo.
- **Error hints.** Every name error now points at a fix: the nearest valid names, or the valid names when none is near.
- **Docs.** `docs/testing-guide.md` asks for "a spatial question you wanted to ask but could not" and points to the cheat sheet; README EN/CN list the cheat sheet.
- **Not built.** `q.show()` (optional: highlight matches in the 3D viewer).

Codex reviewed every statement against the code and found eight issues, all addressed:
- **wrong**: the Cypher examples sat beside anchored ORM chains without binding `s=`; they are now complete anchored `b.match(…, s=s)` calls;
- **unclear**: a legend for answer shapes (`[]`, `None`, `Row`, `status`) and for when iteration raises; imports; the full Cypher rules; `explain()`, which now runs the query itself; and three tour comments: a decided `None`, two questions in step 4, and a reading legend.

## 2026-10-19 — Occupancy layers: the first `spo:FunctionalZone` rule (#26)

Layer profiles are data in `data/raw/occupancy-profiles.json` (new schema `occupancy-profiles-1.0`, a static cache input). The first profile is `ashrae55-occupied`: one layer from the floor to 1.8 m (ASHRAE 55-2023 §3, value from a secondary quotation, primary text not read).

New build step `spo.enrich.derive_zones` (enrich 0.9.0) mints one zone per profile × room × layer:
- each zone is a `spo:FunctionalZone`, typed `spov:OccupancyZone`, with derivation source, generating activity and build time; SHACL rule 5 passes on the real instances;
- zone IRIs are `fz_…` — the unused `dz` naming template is replaced, as the note asked;
- each placement with one room and one C2 height joins its layer.

Query side: `b.occupancy(profile=…)` reads the materialised zones, and `b.occupancy(bounds=…, unit="m")` compares the stored height and mints nothing; the two paths agree. Also new: `b.occupancy_profiles()` and the relation `occupancy_zones` (`s.occupancy_zones()`). Pattern queries gain distance attributes on Sensor (`height_above_floor`, `distance_to_ceiling`), generated from the narrower concepts of `spov:ZoneReferencedDistance` (registry schema 1.7, `node_types.distances`).

**Bug fixed in all numeric filters.** C2 writes heights as `Literal(float, datatype=xsd:decimal)`, so rdflib compared 1.1 m as 1.1000000000000000888, and a value exactly on an inclusive bound failed. Filters now compare the value's exact decimal digits, as `property.rq` already did. Codex's oracle exposed this: four FZK sensors stand at exactly 1.1 m.

Open decisions:
- the bounds rule (half-open, top layer closed, LA39);
- `spov:OccupancyZone`'s definition ("single occupancy state or schedule") does not match ASHRAE's occupied zone (LA41);
- the EN 12792 / 16798-3 default table is still not obtained.

`RELATIONS_VERSION` is now 0.10.0. Assumptions LA39–LA41.

Cross-developed with Codex: Codex wrote `tests/test_occupancy_layers.py` from the contract (10 tests, 8 passed on the first run). Two expectations changed:
- zone labels use the graph's room label ("Wohnen (5)"), not the inventory name, because the derivation reads only the graph;
- the height filter's oracle drops the one-room condition (LA40).

Three older tests assumed the derived graph's `spo:inZone` points at rooms only; they now look at rooms explicitly (the occupancy layers use `spo:inZone` as the ontology prescribes). Codex's review found four issues, all fixed and tested:
- `one_height` ignored units;
- distances to an element (one value per element) were accepted as numeric attributes; only zone-referenced distances are now allowed;
- `_` in layer names or versions could make zone IRIs collide; both now forbid it;
- custom bounds were not validated (overlap, empty, repeated names).

## 2026-10-19 — Cypher-style pattern queries `b.match` (#24)

`spo.cypher` parses a linear pattern into the very `spo.q.Query` the equivalent ORM chain builds (design note §4); no second compiler, so the two front ends answer identically. Example: `(s:Sensor {observes: CO2Concentration}) -[in_room]-> (r:Room) <-[in_room]- (t:Sensor)`.

The five rules:
- **nodes**: `(var:Type {props})`, where only the first node needs `:Type`;
- **direction**: `-[rel]->` walks a relation left to right, `<-[rel]-` right to left;
- **properties**: `key: Concept`, `lo..hi UNIT`, `>= x UNIT` or `<= x UNIT`;
- **anchoring**: `b.match(text, s=sensor)`;
- **result**: the value is the last node.

Parse errors are `CypherSyntaxError` and name the column and the expected token. Name errors are `PatternError` with a "did you mean" hint. A label cannot narrow a relation that reaches several node types; the error suggests `{type: …}` instead.

Cross-developed with Codex: Codex wrote `tests/test_cypher_match.py` from the contract — the ORM patterns of `test_orm_query.py` and the tour in both forms, anchored for every placed sensor and whole-building, plus the error cases. After a collection typo (`WHOLE_BUILD`) was fixed, 30 of its 34 tests passed. The four failures led to these changes:
- whitespace is now allowed inside arrows (`- [ in_room ] ->`), which also moved the bad-arrow column to the end of the text;
- an unknown unit's hint now also matches UCUM codes and ignores case (`degg` → `deg`);
- one expectation was changed: the chain answers `none` for a sensor whose host wall is decided not external, while the nested filter gives that sensor no row (LA35).

Codex's review found six issues, all fixed and tested:
- a repeated variable (a cycle) was silently ignored;
- the column of a missing first-node type was wrong;
- escaped quotes in strings were not supported;
- an oversized number raised a plain `ValueError`;
- `s=None` built an unanchored query;
- unit hints missed symbols (`W/(m2.J)` → `W/(m2.K)`).

## 2026-10-19 — User-defined relations: `spo.define` and user registries (#27)

`spo.define(name, chain, version=, description=, path=, start=None, params=None)` runs a query chain once on a symbolic start and compiles it into one declaration. It writes the declaration and a registry entry into the user's own registry file (new schema `user-relations-1.0`):
- **inferred**: from → to, and the start (Sensor or Room);
- **checked**: name clashes with built-in relation, pattern and navigation names (ValueError); the same version with another chain (error); a new version replaces the old one;
- **optional**: `params` — concepts of a spov scheme, bound at call time, with `?name` variables in the filter.

`spo.load(..., relations=)` merges user registries into a per-building registry (`Building.registry`; `load_registry(user=)`), and their bytes enter the cache key; the built-in registry is untouched. `b.relations()` gains a `source` column. A defined relation answers as a method, a navigation step and a nested filter. Composed relations can now be nested filters, with their premises, intermediate checks and own last-step filter; a parameterised relation cannot yet (LA38). Registry schema 1.6 describes the #23 keys (`filter`, `subject_filter`, `result: self`). `RELATIONS_VERSION` is now 0.9.0.

Cross-developed with Codex: Codex wrote `tests/test_user_relations.py` from the contract (9 tests; all pass, with the README check passing once the docs were written). Claude added `tests/test_user_relations_compile.py`. One of Codex's oracles (the nested filter) omitted the relation's own CO₂ condition and passed only because FZK's neighbours all observe CO₂; the white-box test compares against the chain with both conditions. Codex's review found four issues, all fixed and tested:
- parameter names reserved by the call (`at`, `other`, …) are refused;
- a parameter the chain uses but does not declare is refused (an unbound variable would match anything);
- a building's registry is read once at load, so answers match the cache key;
- navigation clashes in a hand-edited user registry fail at load.

It also flagged that loads without `relations=` miss caches built on `master`: the built-in registry changed (schema 1.6), as with every registry change, so this is intended.

## 2026-10-19 — ORM-style pattern queries with nested filters (#23)

`spo.q` is the first front end on the #22 vocabulary (design note §3). Examples: `s.room.adjacent_rooms.sensors.where(observes="CO2Concentration")`, `s.room.openings.where(type="Window", orientation=between(135, 225, "deg"))`, `b.sensors.where(host_wall=Wall.where(type="ExternalWall"))` and `b.query("Wall")`.
- **Navigation names** live in the registry (schema 1.5: `pattern.orm`, `orm_inverse`; decided) and are checked for uniqueness per node type. Node classes (`Wall`, `Room`, …) are the registry's node types.
- **Queries are lazy and immutable**, and names are checked at once. The whole chain compiles into one status query, read with `.result()`, `.to_frame()`, iteration, `len()` or `.explain()`; `.help()` and `dir()` list what can be written at each node.
- **Old calls are unchanged**: a one-step query is callable, so `s.room()`, `s.host_wall()`, `room.adjacent_rooms()`, `b.sensors(...)` and `b.rooms()` behave as before.

The declaration compiler gains three-valued `filter`s on any path node:
- categorical attributes (a missing value is undecided);
- numeric conditions, also mid-chain;
- nested `exists` with the relation's premises (pass / fail / undecided, recursive).

It also gains `subject_filter` and `result: self` for whole-building queries; a start node that fails its own filter gives no row (LA35). Undecided intermediate nodes make an anchored answer `Undeterminable`, and the reason names the node. Units are given as a QUDT name, UCUM code or symbol (`deg`, `W/(m2.K)`); only the name is resolved, nothing is converted. Pattern filters from #22 (`where`, last-step `value`) are now these three-valued filters; registry declarations compile byte-for-byte unchanged.

The tour's multi-hop cells are rewritten with the ORM and give the same answers: CO₂ sensors 03, 09, 15, 19, 22, 23, 24 and 47 next door, and no south-facing windows. A new cell shows a whole-building query with per-row status. `RELATIONS_VERSION` is now 0.8.0. Assumptions LA35–LA37.

Cross-developed with Codex. Codex wrote `tests/test_orm_query.py` from the contract (13 tests; 10 passed on the first run, 1 is an xfail it flagged itself: no public route to a modified graph). Claude changed two expectations, recorded in the #23 commit message:
- a start node failing its own filter has no row — Claude's reading, recorded as LA35;
- the `host_wall` oracle lacked the relation's point-geometry premise.

Codex's review found five issues; four are fixed and tested:
- a direct `Pattern` accepted a nested filter under any key;
- a non-string categorical value raised `TypeError`;
- `if b.sensors:` ran the query (now always true), and `inspect.signature` and `help()` of a one-step query lost the old method's (now forwarded);
- `hasattr(entity, "building")` could recurse.

The fifth (attribute names missing from `dir()`) is a deliberate deviation from the contract: attributes are listed by `help()`, not by `dir()`.

## 2026-10-19 — Pattern vocabulary: named relations (from → to) and node attributes (#22)

Pattern queries now have their vocabulary and compiler; the front ends follow (#23 ORM, #24 Cypher). See the internal design note, §2. Registry schema 1.4:
- **`node_types`**: Sensor (a placement), Room, Wall, Window and Door, plus Storey, Slab and Site, which are marked `provisional`.
- **`pattern` block** on an entry: the relation's pattern name and its from → to node types.
- **`from: node`** and **`node_requires`** in declarations.

New relations `in_storey` (Room → Storey) and `bounded_by(kind)` (Room → Wall|Slab), which are also Room methods, and `on_site` (Sensor → Site), a Sensor method. `on_site` answers the site for an outdoor placement and None for one in a room; it is `Undeterminable` for a placement in neither, or in both (premise `site_or_room`). It gives the provisional Site node type a use. `adjacent_room` and `host_wall` get pattern-only declarations (new premises `is_room` and `wall_searched`). Their answers equal `adjacent_rooms.rq` and `host_wall.rq` on FZK and degraded graphs; the `.rq` files remain the methods' queries.

`spo.relations.pattern` checks a pattern against the vocabulary and expands it into one declaration:
- every one-step pattern compiles byte for byte to the relation's own status query;
- in longer patterns, a relation's premises move to the path node it leaves, so an undecidable intermediate node makes the answer `Undeterminable`;
- inverse steps walk a relation backwards;
- errors carry a "did you mean" hint.

Attribute values are generated from `spo-voc.ttl`; numeric attributes are the PropertyKind leaves that carry a unit (14). `b.pattern_vocabulary()` lists node types, relations and attributes. Unanchored (whole-building) patterns give one row per start node, each with its own status — an exception to the strict-list rule, **confirmed**. The Storey, Slab and Site node types stay **provisional, pending review**. `RELATIONS_VERSION` is now 0.7.0. Assumptions LA31–LA34.

Cross-developed with Codex. Codex wrote `tests/test_pattern_vocabulary.py` from the contract alone, without seeing the implementation; its sandbox could not write, so the file was relayed and committed verbatim. 13 of its 14 tests passed on the first run; the failing one exposed missing hints. Claude added `tests/test_pattern_compile.py` (white-box, triple-walking oracles). Codex's review found four issues, all fixed and tested:
- a later step's omitted parameter inherited an earlier step's binding;
- an unknown prefix in a filter value raised a plain `ValueError`;
- `adjacent_room` lacked the `.rq`'s `bot:Space` check;
- the cache manifest still pointed at schema 1.3.

## 2026-10-18 — Decision: pattern queries (ORM first, nested filters) and occupancy layers

Design only, no code change. Pattern queries over named spatial/topological relations and node attributes, compiled to one declaration; ORM front end first with nested filters, Cypher strings later; `spo:FunctionalZone` v1 as vertical occupancy layers from standard-based profiles chosen at query time; user-defined relations via `spo.define`. Issues #22–#27. See design note (an internal research note).

## 2026-10-18 — Docs for the first colleague test round

New `docs/testing-guide.md`: for colleagues testing whether `spo` supplies what their own algorithm needs and how easy it is to use — setup, the tour and worked notebooks, the four-step Requirement → validate → bindings → algorithm path, what is out of scope, and what to report (gap / wrong / usability, plus four closing questions). `docs/next-steps.md` rewritten: done and dropped items removed (observable SKOS alignment, room register, frame anchor, pipeline-era viewer and A2 adapter items), remaining work split into not built yet / known limitations / open decisions. README EN/CN: the docs table points to the testing guide instead of the pre-library `algorithm-integration-walkthrough.md`, and names the pipeline-era docs as history only; that walkthrough gets a superseded banner. No code change; suite on `a1971d0`: 440 passed, 1 xfailed.

## 2026-10-15 — Tour notebook: properties and multi-hop declarations

`examples/notebooks/spo-tour.ipynb` gains section 5 (properties: `property(kind)` with a decided and an undeterminable answer, `properties()` on a wall, a room and a sensor, every window's orientation) and fills the "multi-hop query" cell with two declarations — devices with a CO₂ channel in the adjacent rooms (`where` chain) and the room's south-facing windows (`value` filter) — compiled directly, since an ad-hoc `b.find(...)` is not built yet. Later sections renumbered; outputs re-executed. README EN/CN document the property API and the filters.

## 2026-10-15 — Declared relations: numeric filters, `where` chains, hop `observes` (§16 step 4)

A declaration's last step can now filter candidates by a stored property (decision note §16.3 item 4, §16.7): `"value": [{"property": "spov:Orientation", "between": [135, 225], "unit": "unit:DEG"}]`, with `between` / `at_least` / `at_most`, bounds inclusive, AND-ed conditions; `between` [315, 45] wraps through north for `unit:DEG` only. Each candidate passes, fails or is undecided — no usable current value, several different values (asserted and derived disagreeing counts too, the merged graph, LA30), another unit (units are checked, never converted). `list` is strict; `one`, `rank` and `pair` answer `Undeterminable` whenever an undecided candidate could change the answer. A `where` key may be a chain `hop/…/attribute` (`"has_sub_system/observes/has_property_kind": "spov:CO2Concentration"` keeps devices with a CO₂ channel), and `has_property_kind` is checked against the hop that reaches it (`observes` → ObservableScheme, `has_property` → PropertyKindScheme) — the §15.4 gap is closed. Ontology 0.8.2 declares the reused `sosa:observes` (hop `observes`). Registry schema 1.3 gains `value` and the chain key pattern; existing declarations compile byte-for-byte unchanged. `RELATIONS_VERSION` 0.6.0. Cross-developed with Codex: Codex wrote `tests/test_numeric_filters.py` from the contract (triple-walking oracle; FZK orientation and floor-area filters, constructed status cases, compile errors, sub-path and scheme guards) — all passed on the first run; Claude added `rank` by `max`. Codex's review found generated variables that could meet a call parameter (now prefixed `_`), non-finite bounds accepted, and duplicate rows for a node with two identifiers — fixed and tested. LA30.

## 2026-10-14 — Property API: one reader for every object's properties (steps 1–3 of §16)

Every property an element or space owns is read by one published query, three-valued (decision note §16, §16.6–§16.7). `data/raw/property-queries/property.rq` answers `property(kind)` over the two named graphs: the asserted graph wins when it holds a usable state of the kind, else the derived one; a state is current unless a sibling is strictly later (`prov:generatedAtTime`); several distinct current values — material layers, conflicts, undated or tied history — read `Undeterminable` and are all named; no usable value reads `Undeterminable` (open world). Numbers compare by exact decimal value (`0.30` = `0.3`, no rounding). `properties.rq` lists every state plus the classifications that do not go through `ssn:hasProperty` (`spo:hasElementType`, `spo:hasSensorKind`, `sosa:observes`). Python (`spo.properties`) only binds, runs and wraps. API: `Element.property(kind)` / `.properties()`, `Sensor.properties()` (its device: sensor kind and observables), `Building.property(subject, kind)` / `.properties(kind=, of=, subject=)`. `binding_resolver._property` reads through the same query: decided → satisfied, no value → missing, several values → undeterminable (resolver 0.4.0). Observables now link to their concept: `ObservableProperty spo:hasPropertyKind spov:<token>` (`build_abox` 0.15.0; ontology 0.8.1 widens the comment, no new term). A number without a unit is never used (LA28) but always reported: `UnitlessValueWarning` from `property()`/`properties()`, the reason names it, the table lists it with an empty unit, and SHACL rule 9b (new, `sh:Warning`) reports it at load — rule 9's old pair check looked on the PropertyState instead of its `qudt:quantityValue` node and never fired. `validate_graph` lets warning-only graphs conform and `spo.load` raises `ShaclWarning` (validate 0.4.0, shapes v0.10). Assumptions LA27–LA29. Cross-developed with Codex: Codex wrote `tests/test_properties.py` from the contract (triple-walking oracle, constructed cases) and reviewed the code; its findings — graph name taken from the IRI, a variable out of scope, `generated_at` type, shared triples lost by `split_graphs`, `DISTINCT` merging equal-looking states, a lossy `double` key, no resolver conflict test — are fixed and tested. Step 4 (numeric filters in declarations) is next.

## 2026-10-14 — Declared relations: hops plus attribute filters; `farthest_*`

Relations can now be **declared** instead of hand-written (decision note §13, §15): a declaration in the registry's new `declarations` section names a path of hops with class and attribute filters, premises from the new `premises` library, and a result shape (`one`, `list`, `pair`, `rank` by a stored placement distance, min or max). `spo.relations.declare` compiles it into a status query with the usual `?value ?status ?reason` contract when the registry loads. The vocabulary is generated, not registered (`spo.relations.vocab`): hops are the object properties of `spo-ontology.ttl` in snake case, each expanded to its sub-properties (so `contains_zone*` covers `bot:hasStorey|hasSpace` without a reasoner); attributes are the `skos:Concept`-ranged properties with values from `spo-voc.ttl`; classes come from the ontology and BEO. Unknown names fail at load. Migrated to declarations with unchanged answers and versions: `in_room`, `same_room/storey/building`, `same_zone`, `in_adjacent_room`, `room_has_opening`, `on_external_wall`, `nearest_opening/window/door` (their producer kernel is unchanged); their `.rq` files are removed and frozen as test fixtures (`tests/fixtures/legacy-queries/`). The only intended difference: the missing-distance reason of `nearest_*` uses the vocabulary label ("horizontal Euclidean"). New `farthest_opening/window/door`@1 (category `farthest`): the largest stored horizontal distance, ties to the smaller GlobalId. Registry schema 1.3 (`declare` or `query_file`); `in_room`, `in_adjacent_room` and `on_external_wall` lose their unused `kernel: graph` producer fields. The registry SHA-256 covers the compiled texts, and the vocabulary and registry caches key on the ontology files' bytes. `RELATIONS_VERSION` 0.5.0. New assumption LA26 (scheme–attribute pairing not machine-checked). Tests (`tests/test_declared_relations.py`, written by Codex): equivalence with the frozen queries on FZK and seven degraded graphs, a Python oracle for `farthest_*`, vocabulary and compiler rejection. Codex review: four findings (an extra `bot:Space` filter in `in_adjacent_room`, an extra placement type check in `nearest_*`, the reason wording, stale caches after an ontology edit) — the first two and the last fixed, the wording recorded as intended. Class filters compile to `FILTER(?c IN (…))`, not `VALUES`: rdflib joins a VALUES block inside OPTIONAL / NOT EXISTS slowly (the ranked queries ran 3–4× slower than the hand-written ones; now equal, `room_has_opening` 4× faster). The equivalence test compares every subject on the intact FZK graph and only the changed subjects on the degraded ones (the all-pairs sweep, 1089 calls with no difference, was run once by hand); full suite 374 passed, 1 xfailed, 18 min. Known gap: observable properties are not linked to `spov:` concepts in the graph, so "CO₂ sensors in the adjacent room" cannot yet be declared (§15.4).

## 2026-10-12 — `query()` answers from the graph only; legacy dispatch removed

With every relation a status query, `templates.query` loses its fallback to the producer path and its `meshes_path`, `inventory_path` and `_ctx` parameters; meshes and wall geometry are read only by `compute()` inside `derive()`. `Building._relation_ctx` is gone. Registry schema 1.2 makes `query_file` required, and the loader refuses an entry without one. `RELATIONS_VERSION` 0.4.0. LA24's in-room gap (no wall axes → spuriously certain `None`) is kept as a known gap. Tests: query signature has no side-file parameter; registry refuses a relation without a status query. See decision note §14.8 (an internal research note).

## 2026-10-12 — Graph closure step 1: the six side-file relations answer from the graph

`nearest_opening/window/door`, `distance_to_ceiling`, `opening_orientation` and `host_wall` get status queries (`nearest_opening.rq`, `distance_to_ceiling.rq`, `opening_orientation.rq`, `host_wall.rq`) that read only stored base facts: the C3 distances (minimum, ties to the smaller GlobalId, strict when a candidate has no stored distance), the stored `DistanceToCeiling`, the `Orientation` property and `spo:onElement`. Their kernels still run at build time: an entry with both `kernel` and `query_file` is a producer for `derive()` (through the new `templates.compute()`) and a status query for `query()`. `status_query` gains the `none` and `skip` row statuses. The closure test's side-file list is now empty, and graph-only answers equal side-file-context answers on every FZK subject. Side-file degradation tests now exercise the producer (`compute`); new graph-level tests remove or tie stored distances. Costs (LA24): generic reasons for producer-side failures, and OUT_01's `host_wall` reads `Undeterminable` instead of `None` (gold updated). Versions: `nearest_*`@3, `distance_to_ceiling`@3, `opening_orientation`@3, `host_wall`@2. See decision note §14.8 (an internal research note).
## 2026-10-12 — Graph closure complete: all 16 relations answer from the graph (merge of steps 1 and 2)

Every registry relation now has a status query; `templates.query` reaches `compute()` only for an entry without one, and none is left. Merge alignment: `on_external_wall`@4 is undeterminable exactly when `host_wall` is (no stored `spo:onElement`, no room — LA24; gold OUT_01 updated). Step 1 review fixes (Codex): shared candidate set for `nearest_*` and C3 (LA25), ranking on the stored precision, IRI tie fallback, producer–query agreement test. Open: a placement in a room with no stored `spo:onElement` reads `None` even if C3.5 could not run (no wall axes at all; LA24). Next (decision note §14.8): remove the query-time dispatch from `templates.query`.

## 2026-10-12 — Five more graph-only relation status queries

`in_room`@3, `in_adjacent_room`@3, `adjacent_rooms`@4, `on_external_wall`@3, and `height_above_floor`@3 now answer through versioned SPARQL queries returning `?value ?status ?reason`. Their prechecks and legacy reason strings come from the graph; C2 height is read from `PlacementDistance`. `adjacent_rooms` remains a producer of `bot:adjacentZone` during derivation and reads those edges at query time. The query wrapper preserves an unbound value as `None` for a decided empty single result. Parameters use leading `BIND`s (LA23). FZK parity and degraded-graph tests compare query results with `compute()`.

## 2026-10-12 — Status queries: `same_zone(level)`, strict `room_has_opening` (graph closure)

First relations answered by one published SPARQL query over the graph alone, returning `?value ?status ?reason` (decision note §14). `data/raw/relation-queries/same_zone.rq` decides `same_zone(other, level)` with single-room and half-open validity-overlap checks inside the query (non-overlap → `Undeterminable` naming both periods, §9); `same_room/storey/building` become `same_zone` at a fixed level. `room_has_opening.rq` returns a strict list. Parameters are `BIND(<iri> AS ?var)` lines placed first in `WHERE` (never `initBindings`; not `VALUES` either — rdflib 7.6 drops rows for VALUES + an unmatched OPTIONAL, LA23); unsafe IRIs are refused, and the injection point skips comments and strings. Validity bounds compare as wall-clock time inside the query (R4: offsets dropped, not converted — the FZK fixture mixes `+01:00` and offset-free values). `same_zone` requires `level`; `room_has_opening` lists `kind` in `optional_params`. Registry and schema 1.1 (`query_file`, `params`, `call_params`); the registry SHA-256 covers the query files, which also enter the cache key. `Building.sensors(in_room_with=)` and `_rooms_with` are strict: an undecided candidate room or indoor placement makes the answer `Undeterminable`; outdoor and virtual sensors are excluded, and only the candidates' rooms are asked (LA22). Cross-reviewed by Codex; its six findings (open start bound, missing level, mixed offsets, unrelated rooms, comment-borne `WHERE {`, merge with the materialisation branch) are fixed and tested. `RELATIONS_VERSION` 0.3.0. New `tests/test_status_queries.py`. See decision note §13.4, §14 (an internal research note).
## 2026-10-12 — Materialise horizontal distances to every room opening

C3 now writes one `spov:HorizontalEuclidean` `spo:PlacementDistance` per placement and mesh-backed window or door bounding its room, preserving metre units, placement provenance and deterministic opening-based IRIs. Nearest opening/window/door triples still come from relation derivation; they reuse C3 evidence instead of adding duplicate distance nodes. The C3 stat now counts `C3-opening-distances`; `enrich_graph` 0.8.0 invalidates cached derived graphs. `room_has_opening` derivation skips its discarded result because `build_abox` already asserts `room bot:adjacentElement opening` from IFC space boundaries. FZK closure inventory test records the six relations that still read query-time side files. Assumption LA21 records the mesh/frame coverage needed for a graph-only nearest query. See decision note §13.4 and §14.

## 2026-10-12 — Room register removed; `boundary_complete` read from the graph

`build_abox.apply_room_register()` had no live caller (no CLI, not on `spo.load`; register file already in `archive/`), so it and its three tests are deleted. With it gone, every room `bot:Interface` comes from an `IfcRelSpaceBoundary`, and `boundary_complete` (LA9) now asks the graph whether the room has at least one `bot:Interface` instead of reading the inventory. Same answer as the inventory check on every room of the 8 IFC files that parse (FZK ×3, FZK-Buero-Thermal, SampleHouse ×2, DigitalHub, rooms.ifc); a room whose boundary records are all virtual or unresolved would now be `Undeterminable` instead of complete. `RELATIONS_VERSION` 0.2.0 (enters the cache key); `spo-voc` 0.15 drops the register clause from `InternalWall`; README B7, B9, LA9 updated. Interface source provenance (`dcterms:source`) withdrawn — only needed if a second source of room interfaces appears. 336 passed, 1 xfailed (−3 register tests). See decision note §14.5 (an internal research note).

## 2026-10-12 — `opening_orientation`@2: indoor side from the opening's own room

The host wall no longer has to bound exactly one room: the indoor side is the room the opening bounds (fallback: the wall's single room). FZK goes from 2 to 13 decided exterior openings; interior doors stay `Undeterminable`. Gold `expected-relations.json` and `test_metric_and_orientation` updated; 339 passed, 1 xfailed. Assumption LA20. See decision note §13.6 (an internal research note).

## 2026-10-12 — Decision: relation + attribute filter, materialisation principle, strict list results

Design only, no code change. Declarative "hop + attribute filter" relations become one subclass of the §5 `Relation` template; base facts all go into the graph, pair and multi-hop relations are composed at query time; list results use strict three-valued semantics; distances to every opening of the room will be materialised. See decision note §13 (an internal research note).

## 2026-10-12 — API and form: one Sensor per deployment, `sensor(at=)`

Phase 5 of the deployment ↔ collection alignment (decision note §12, decisions §12.2).

- **`Sensor` is one deployment:** new field `deployment_id`; a virtual sensor gives one `Sensor` per period, with its validity, and each channel's `feature_of_interest` is the one of that deployment. `sensors()` has one row per deployment with `deployment_id`, `valid_from`, `valid_to`.
- **`Building.sensor(key, at=None)`:** a sensor with several deployments raises without `at` and lists them; with `at` it picks the deployment whose half-open validity contains it (a date alone is midnight, offsets dropped, open bounds unbounded) and raises when none or several do. `relation(..., at=)` uses the same rule for a sensor named by string.
- **`readings()`** tags every reading with its `deployment_id`. A string naming a sensor with several deployments returns each deployment's readings within its own validity, never one reading twice; with `clip_to_installation=False` the series is read once, untagged.
- **`readings_outside_deployments()`:** per series, the readings no deployment accounts for; logged as `readings-outside-deployments` when `spo.load` refills the store.
- **Form:** a virtual sensor has optional From/Until fields and a "+ New period (reassigned)" button that repeats the entry; editing them sets record 2.3. Python's check (run before every download) catches overlaps.
- README / README_CN API reference updated. Tests: four end-to-end tests on a virtual sensor reassigned at 07:30 (`test_load.py`), one form test. Full suite: 339 passed, 1 xfailed.

## 2026-10-12 — Binding resolver: collections timed by their own deployment

Phase 4 of the deployment ↔ collection alignment (decision note §12).

- **`binding_resolver` 0.3.0:** a collection's placements are now only the deployment it was made in (`spo:madeInDeployment`), a placement or a virtual sensor's plain deployment — no longer every placement of its device. Candidates sharing a store series are merged into one (`_merge_by_key`): the qualifying collections' deployments are united, so the series serves the target only during those periods, and the strongest rank counts. A reassigned virtual sensor or a moved device no longer competes with itself as two equally good candidates.
- **`binding-roles.json` 1.1:** the rank queries (`same_interface`, `on_target`, `in_space`, `exterior_interface`, `in_site`) follow `?oc spo:madeInDeployment ?plc` instead of joining all placements of the device (Codex: P4 had missed these).
- Tests: the installation-union test now builds one collection per placement; new test for a virtual sensor reassigned at noon (one candidate, each collection timed by its own period). Full suite: 334 passed, 1 xfailed.

## 2026-10-12 — spo:madeInDeployment: one observation collection per deployment and channel

Phases 2–3 of the deployment ↔ collection alignment (internal decision note, §11–12).

- **Ontology 0.8.0 (draft):** ADDED `spo:madeInDeployment` (domain `sosa:ObservationCollection`, range `sosa:Deployment`), not functional, no inverse. A virtual sensor's periods are plain `sosa:Deployment`s without position. The changeNote records that SOSA/SSN 2023 (public draft) has no collection → deployment property, and the `sosa:Deployment` / `ssn:deployedSystem` namespace boundary left for a SOSA 2023 upgrade.
- **SHACL 0.9:** rule 13 (exactly one `spo:madeInDeployment`; the collection's sensor is the deployment's system or one of its sub-systems; the target is a `sosa:Deployment`). Rule 2 now covers every `sosa:Deployment`, and 2b refuses an undated deployment next to another one of the same sensor. Rule 11b only refuses a `spo:SensorPlacement` for a virtual sensor (Codex: it rejected any deployment).
- **Graph (`build_abox` 0.14.0):** collections are minted from the deployment (`obscoll_{deployment id}-{token}`) — collection IRIs change. The store key on `dcterms:identifier` is shared by a sensor's deployments and is no longer unique per collection.
- **Rule L6 (`enrich` 0.7.0):** follows the collection's own placement. A device with two placements now gets one feature of interest per placement instead of none.
- Tests: rule 13a–c, rule 2/2b on virtual periods (half-open, back to back allowed), L6 per placement, two periods → two deployments and one series in the graph. Full suite: 333 passed, 1 xfailed.
- Not yet: the binding resolver and `binding-roles.json` still join placements by device (phase 4); `Building.sensor(at=)` and per-deployment `Sensor`s (phase 5).

## 2026-10-12 — Record 2.3 and contract 3.3: virtual sensor periods, one collection per deployment and channel

Phase 1 of the deployment ↔ collection alignment (internal decision note, §11–12).

- **Record 2.3** (`schemas/sensor-placement-input-2.3.json`): a virtual sensor may carry `installation: {valid_from, valid_to}`, and one `sensor_id` may repeat, one entry per period, when what its series is about changes. Periods must not overlap (half-open, wall-clock); with several periods each needs `valid_from`; repeated entries must agree on unit and timeseries (LA18, LA19). Records 2.0–2.2 still load: an undated virtual sensor becomes one undated deployment.
- **Contract 3.3** (`schemas/sensor-placement-3.3.json`): new `virtual_deployments` (id `dep_{sensor}_{YYYYMMDD}`, minted like placements) and `collections` (one per deployment × channel). The feature of interest moves from `channels` to `collections`; a channel is now the series identity only, so a series key still appears once. `validate_output` checks exactly one collection per (deployment, channel of its sensor) and that every virtual sensor is deployed.
- Transitional: `build_abox` and `Building` still mint one observation collection per (sensor, quantity) and take its feature of interest when all of its collections agree. Phase 3 mints one per deployment.
- The form accepts 2.3, keeps a virtual sensor's `installation`, counts repeated virtual ids once, and checks their dates; overlap is checked by Python before download.
- Versions: `placements_json` 0.4.0, `ingest_sensors` 0.7.0; both new schemas are cache inputs, so cached graphs rebuild.
- Tests: periods with different features of interest, overlap (including the included end day), undated period, differing source, 2.2 refusing `installation`; existing tests read the feature of interest from `collections`. Full suite: 325 passed, 1 xfailed.

## 2026-09-30 — opening_orientation reads its host wall from the graph

- **Graph-first rule applied to `_orientation()`** (`src/spo/relations/templates.py`): the host wall now comes from `<wall> bot:hasSubElement <opening>` instead of the inventory's `fills` records. Exactly one host is still required ("opening has no unique host wall"); a host that is not a `beo:Wall`, or has no axis geometry or mesh, is still "host wall or its geometry is missing". Wall geometry and true north stay in the side files. New assumption LA17.
- **`_boundary_complete()` deliberately not moved.** `build_abox.apply_room_register` mints `bot:Interface`s to register rooms with the same shape, in the same graph, as space-boundary interfaces, so a graph check would call a register room's boundaries complete (and e.g. `room_has_opening` would return `[]` instead of `Undeterminable`). LA9 now records why.
- Evidence: old and new host lookups, `opening_orientation` values and the inventory vs graph boundary check agree on every opening and room of AC20-FZK-Haus(-Sensor), Ifc4_SampleHouse(-Sensor) and rooms.ifc (throwaway comparison script, not committed). No test changed.

## 2026-09-28 — Fixes from the Codex review of record 2.2 and relation methods

- **An ignored record position no longer stops the load.** `placements_json` validated a record position before testing whether the IFC has its own point. A stale survey (e.g. a 2 mm residual) therefore raised `RecordError` instead of producing `record-position-ignored`. The measurements are now checked only when they are used. The form already behaved this way.
- **A device may have a position and no channels (schema 2.2).** Where a sensor hangs can be recorded before what it measures is known. It is reported as `device-measures-nothing`. The schema enforces the rule with `if`/`then`: an entry with neither channels nor a position is still refused. The form agrees.
- **Generated relation methods refuse a name given twice.** `room_has_opening("Window", kind="Door")` now raises `TypeError` instead of silently using "Window".
- Not fixed: concurrent widget copies restoring AMD early, and `same_building` when a room sits under two buildings.
- Tests: two in `test_placed_devices.py`, and one case each in `test_viewer_widget.py` and `test_load.py`.

## 2026-09-28 — New relation: same_building

- `Sensor.same_building(other)`. This is one new entry in `data/raw/spatial-relations.json`; no Python changed. It follows the `same_storey` pattern one level up, room → `bot:hasSpace` → storey → `bot:hasStorey` → building. It returns True or False. It is `Undeterminable` when either placement is in no room, is in two rooms, or its room or storey is not linked upward. An outdoor sensor is therefore undecided, as it is for `same_storey`. The registry is a cache input, so cached graphs rebuild.
- Tests: FZK has one building, so `tests/test_relations.py` builds a two-building graph that covers True across storeys, False across buildings, and undecided outdoors.

## 2026-09-28 — Generated relation methods bind positional arguments by name

- `room.room_has_opening("Window")` raised `KeyError: no sensor 'Window'`. Generated methods passed every positional argument on as `other`. `_registry_method` in `src/spo/api/entities.py` now binds positional arguments by the names in the registry's `api` field (`same_room(other)`, `room_has_opening(kind)`), and raises a `TypeError` when given too many. The existing test used only the keyword form; `tests/test_load.py` now covers both.

## 2026-09-28 — Record 2.2: a measured point for an IFC sensor the IFC does not place

- FZK's sensor 19 is an IfcSensor with a room but no coordinates. It could not be seen in the form's 3D view, and the record had nowhere to put a position. New `schemas/sensor-placement-input-2.2.json` adds an optional `devices[].position`, with the same shape and checks as a placed device's (a point plus at least three measurements, residual ≤ 1 mm). Records written as 2.0 or 2.1 still load. Two decisions, recorded as LA15:
  - **The IFC always wins.** If the IFC states a point, the record's point is ignored, logged, and reported as the gap `record-position-ignored`. This is the S16 rule.
  - **Measurements are required.** A bare point is not accepted.
- `placements_json`: the measurement checks moved into `_check_measured`, which placed devices and IFC devices now share. The IFC container is still asserted, so a measured point in another room is reported by the existing mismatch check.
- `Building._sensors`: an IFC sensor with measured coordinates keeps its GlobalId, so `b.sensor("<GlobalId>")` still finds it. The old test ("has measurements, so it is not from the IFC") would have dropped the GlobalId.
- The form: an IFC sensor without a point gets an optional "Where is it?" step. It uses the same 3D move-and-measure tool as "+ Sensor not in the IFC", now keyed through `measuredOf(key)`. A measured point on a sensor the IFC now places is shown with a button to remove it. The standalone `checkRecord` mirrors the Python rules.
- **The measured point decides the room (LA16).** Sensor 19 was measured in the Flur, but the IFC puts it in Wohnen. Both rooms were asserted, so `room_of` returned None. The IFC container is no longer asserted for a record-measured sensor. `spo.load` adds the gap `ifc-container-differs` when the IFC names another room. `PLACEMENTS_JSON_VERSION` 0.2.0 → 0.3.0, so cached graphs rebuild.
- Tests: five in `tests/test_placed_devices.py` (point taken; the Flur case; IFC point wins; bad residual refused; a 2.1 record refuses `position`), plus one in `tests/test_viewer_widget.py` that runs node and Python on the same records.

## 2026-09-28 — Form widget: 3D view under an AMD loader

- In Jupyter Notebook and VS Code notebooks, the inline form showed "3D view unavailable: Cannot read properties of undefined (reading 'WebGLRenderer')". Those hosts load RequireJS, and the UMD `three.min.js` then registered through `define()` and never set `globalThis.THREE`. `ensureThree()` in `src/spo/viewer/static/widget.mjs` now hides `define` while the bundle loads, and rejects with a clear message if `THREE` is still missing. The standalone HTML from `to_html` was not affected.

## 2026-09-28 — Tour notebook: the whole library in one pass

- New `examples/notebooks/spo-tour.ipynb`, on the FZK gold set. It covers load, the installation form (`to_html` plus a `FileLink` that opens it in a browser tab), browsing, the spatial relations on one sensor, readings, a `Requirement` with `validate`/`bindings`/`series`, and SPARQL. It ends with an API catalogue that is generated by introspecting the installed library, together with the registry's relation methods.
- It is not in `tests/test_notebooks.py`: it writes the form into `data/processed/`, and a test run should not write there.

## 2026-09-27 — Concept catalog generator moved to tools/

- `src/spo/catalog.py` → `tools/generate_concept_catalog.py`. It is a documentation step that the library never imports, like the `extract_*` tools. Run it with `uv run python tools/generate_concept_catalog.py`. `docs/spo-concept-catalog.md` was regenerated; only the date and the two lines that say how to regenerate it changed.
- New `tests/test_concept_catalog.py`: the committed catalog must equal the generated one, date aside. This catches a TTL edit without a regenerated catalog.

## 2026-09-27 — Library cleanup: dead code out, READMEs describe the library only

- **Dead code removed.** Found with vulture and pyflakes, cross-checked by a read-only Codex review, and each candidate grepped across `src`, `tests`, `examples`, `tools` and the notebooks before deletion:
  - `vocabulary`: the uncalled resolvers for output observables, fabric properties, distance types and zone types, with their exceptions and loaded schemes; the uncalled `from_brick_class`, `brick_iri`, `unit_iri`, `units_for` and `QUDT_QK_NS`.
  - `_wkt_point`, `load_bboxes`, `series_ref`, `iri_form_to_guid`, `paths.DATA_PROCESSED`, `SUFFICIENCY_VERSION`, the `index_series` alias and the `CalibrationTask` shim in `sufficiency`.
  - The script-era `ingest_timeseries.ingest()` entry and its multi-file merge. `spo.load` only ever used `ingest_declared`; the four tests that called `ingest()` now test `ingest_declared`.
  - The orphaned `storage/rdb_table_loader.py` (Excel/CSV → PostgreSQL, with `sys.exit` and print reporting), `.env.example` and the `python-dotenv` dependency that only it used. `psycopg2-binary` stays: the store still accepts a `postgresql+psycopg2` URL (T6).
  - Two copies of the GlobalId lookup became one (`graph_queries.guid_of`), and two SHA-256 file hashes became one (`naming_convention.file_hash`). Also: unused imports, a duplicate dict key, a duplicate `INGEST_VERSION`.
- **README.md narrowed to the library** (947 → 521 lines):
  - The sensor-distance design section moved to `docs/design-note-placement-distances.md`, and Next steps moved to `docs/next-steps.md`.
  - Deleted: the CLI-era competency questions, the Data inventory, and the retired assumption groups (V, A/W, F4, F6, T1–T3, T5, E6, and the workbook rows S3/S7/S9/S11/S14/S15/S17/S18).
  - S5, S6, S10, S12, S16, T8 and T9 were reworded to the record and `spo.load`.
- **README_CN.md** is now a full translation of the new README (it described the pre-refactor pipeline).
- Suite: 309 passed, 1 xfailed.

## 2026-09-27 — CI runs on the instance's shell runner

- The first pipeline (444) failed before any test. The instance runner is a Debian 13 *shell* executor: it ignores `image`, and it refuses `pip install uv` into the system Python (PEP 668). `.gitlab-ci.yml` now installs uv into a throwaway venv and lets uv bring the project's Python 3.10 (`.python-version`). node and python3-venv are installed only when missing. The uv cache and uv's Python are cached between runs. Simulated in a clean clone from empty caches: install 25 s, suite 175 s (309 passed, 1 xfailed), well under the runner's 15-minute limit.

## 2026-09-26 — Docstrings completed and corrected

- Added docstrings wherever a public definition had none. That was 70 functions, classes and methods, plus the 8 subpackage `__init__` modules, all written after reading the code. Every public top-level definition and method under `src/spo` now has one.
- Corrected 31 existing docstrings that no longer matched the code. Codex audited them read-only, and Claude checked each finding against the code before editing. The corrections cover:
  - record 2.1 and `placed_devices`: a record can carry measured positions;
  - store keys, which are `{dataset}/{sensor_id}/{observable}`;
  - command-line usage in nine modules, which no longer exists;
  - the workbook and `sensor_metadata` wording, now the JSON record;
  - list-valued relations, which return `[]` when there are none;
  - `Input` rules for `of`/`role`;
  - the provenance scope of C1/C3.5 triples;
  - `load()`'s `log` parameter and the exceptions it raises;
  - six vocabulary schemes rather than four;
  - how `RunLogger` echoes events to stderr;
  - the wall-geometry strategies in `parse_ifc`;
  - the file-hash role in `naming_convention`.
  Two user-facing error messages that still spoke of the workbook now name the installation record.
- **Code fix:** the cache manifest now also hashes `schemas/sensor-placement-input-2.1.json`. Before this, a change to that schema alone did not invalidate a cache. Existing caches rebuild once.
- `docs/spo-concept-catalog.md` regenerated: it now includes the vocabulary rows added since 24 Sep, and says to regenerate with `spo.catalog.write()` instead of the retired CLI.

## 2026-09-26 — Form: a virtual sensor about a storey or the building

- While choosing what a series is about, the banner now also offers "Whole building", each storey and "Outdoors (site)" as buttons. A storey or the building has no shape to click, so before this a virtual sensor could not be about one. Storeys, the building and the site are shown by IFC Name, because FZK's storey LongNames are ids; rooms keep LongName ("Küche"). A test covers the storey feature of interest in both checks, and `spo.load` accepts it under strict SHACL.
- Rooms and elements inside a storey can be chosen (asked for: "no way to click rooms"). While choosing, the storey tabs and "Cut walls" stay available under the banner, and so does the view cube. On a single storey, room names become buttons. A click on a room's floor gives the room, not the slab under it (they sit at the same depth).

## 2026-09-26 — Form: open a saved record

- "Open JSON" in the form header reads an installation record (2.0/2.1) saved before, to go on editing. A file that is not JSON, not a record, or written for another IfcProject is refused with the reason, and the form is left unchanged. Replacing a filled form asks first. After opening, the record is checked as before a download, and "Go to" leads to what is missing. Checked in the browser with a broken file, a foreign record and the FZK gold record (12 of 12 described, no problems).

## 2026-09-26 — README: API reference

- New section "API reference", taken from the code: `spo.*`, the `Building` methods, the entities and their fields, the 14 relation methods generated from the registry (with their tri-state answers), `Requirement`/`Input`/`Target`/`ValidationReport`, and the installation form. Pipeline modules are marked internal. The entity attributes are still open for discussion.

## 2026-09-26 — Measured placement in the viewer form (branch `feature/measured-placement`)

- "+ Sensor not in the IFC": click where it is (a wall, floor, ceiling or window face). It then carries three arrows, like AutoCAD push/pull: one along the normal of that face and two in the face (on a floor or ceiling: x, y, z). Drag an arrow to move the sensor along that axis; it snaps onto a face within 2 cm. The distance to the nearest face on both sides of each axis is shown live, and on the wall it was put on that distance is 0. Click a distance to type the value measured on site. "⇄" measures from the face on the other side. Each chosen distance is stored as a plane measurement (record 2.1). This replaces the first version (pick a face, then an edge, then type), which proved awkward to use.
- After testing, the following changes. Sensors added by hand are spheres like IFC sensors, but violet instead of blue. All markers are 20 % smaller. "Confirm position" hides the arrows and distances. "Reposition" shows them again, together with editable x/y/z coordinates.
- Chosen reference faces (outdoors, extend the building's outer wall): "⌖" on an axis row, then click any face. Its plane, extended beyond its edges, becomes that axis' reference (drawn as a patch, label marked ⟂) until "×" releases it. An axis with no face along it keeps the plane already stored in the record. Placed sensors outside every room show in the Outdoors view and read "outside the rooms".
- A wall chosen as a reference (or a window or door, via its host wall from IfcRelFillsElement) is snapped to one of its two main faces, whichever face was clicked. For a sensor outside the rooms this is the outer face, the interface to the site, even beside the wall's extension. For a sensor in a room it is the face on the sensor's side, as a tape measures. A face with no room 5 cm beyond it counts as outer; this is geometric, because FZK has no `is_external` values. Labels say "outer" or "inner face".
- Revised after review: an outer wall always gives its outer face (the interface to the site), for sensors indoors too. A wall counts as outer when it has a `bot:Interface` to the `bot:Site` in the graph (EXTERNAL* space boundary or Pset IsExternal, the same interface rule L4 uses), passed to the form as `outer` in the payload. FZK: the 8 `Wand-Ext-*` walls. See assumption LA14.
- View cube (as in AutoCAD) in the top-right corner of the view. It turns with the camera. Click a face (TOP / FRONT / RIGHT …) or a corner to get that view, animated. Four arrows turn the view by 90°, so a face seen edge-on can still be reached. Dragging the cube turns the view freely, in the same directions as dragging the model; a click without a drag still jumps to that view.
- The form opens on all storeys ("All"). The start panel on the right now also offers "+ Sensor not in the IFC" and "+ Virtual sensor", each with one line on when to use it. The blue buttons' text uses its dark colour again (a generic `color:inherit` had overridden it).
- README: new section "The installation form, for any IFC", covering how to write the form for another model (`spo.load(...).viewer().to_html(...)`), `frame_anchor` for files without a geodetic anchor, caching, and shared IfcProject GlobalIds. Checked with `Ifc4_SampleHouse_Sensor.ifc`.
- `checkRecord` mirrors the loader: residuals against the stored point, calendar dates, half-open bounds, and graph-id slug collisions. The layers panel is now collapsible and collapsed by default. An untouched 2.0 record is written back unchanged.
- Codex cross-review: 8 findings; 7 fixed in the viewer. The 8th (a "geometry" reference branch) was dead backend code and has been removed. Measurement references are rooms and elements (FOI kinds) on both sides.

## 2026-09-26 — Measured placement for devices absent from the IFC (backend)

- Installation record 2.1 adds `placed_devices` with a point and at least three signed plane measurements. The 2.0 schema remains loadable by its declared version.
- The loader checks IFC reference GlobalIds, unit direction vectors, every point residual within 1 mm, independent directions, unique device IDs, and the existing physical-channel rules. Measurements remain in the internal placement document as provenance; the RDF graph receives the resulting point.
- A measured device gets a physical placement without an IFC sensor GlobalId. The API returns `guid=None`, derives its room from the point, and supports spatial relations. Added FZK end-to-end and rejection tests. Assumption LA13 records the coordinate frame and tolerance.

## 2026-09-25 — Library refactor: `spo` becomes a notebook library for algorithm developers

After a discussion with a colleague, the direction is settled: the framework's goal is to cut algorithm developers' IFC-parsing work, not to run algorithms on behalf of two kinds of user. The plan and all decisions are in `docs/refactor-plan-spo-library.md` (revision 2, after two Codex review rounds). Branch `refactor/spo-library`; Claude and Codex (gpt-6-sol) developed in parallel and reviewed each other.

- **M0**: the JSON installation record 2.0 replaces the Excel workbook (`schemas/sensor-placement-input-2.0.json` → internal `sensor-placement-3.2`, `spo.ingest.placements_json`); the CLI, run-config, adapters, writeback, view_builder and task_registry are deleted; the A1/A2 code moves to `examples/`; gold set: `AC20-FZK-Haus-Sensor-Outdoor.ifc` (the outdoor sensor OUT_01 is generated by a script, Codex).
- **M1**: `spo.load()` → `Building` session (in-process rdflib Dataset, two named graphs asserted/derived, TriG cache + dependency manifest, strict SHACL); the IFC's direct container (IfcSpace/IfcSite) is written as asserted `spo:inZone`; OUT_01 gets the Site as its FOI through L6, so A2's `exterior_side_or_site` is satisfied on all 8 external walls; readings use the half-open interval `[start, end)`.
- **M2** (Codex): spatial-relations registry `data/raw/spatial-relations.json` + four templates + three-valued queries; ontology 0.8.0 draft adds `spo:nearestOpening/Window/Door`, `spov:DistanceToCeiling`, `spov:ZoneReferencedDistance` (names pending review); SHACL 4e/4f now rest on the superclasses. API methods are generated from the registry's `api` names.
- **M3**: `Requirement`/`validate()`/`ValidationReport`; sensor accuracy → `ssn-system:Accuracy` (SHACL rule 12).
- **M4**: the A1/A2 example notebooks serve as acceptance tests (nbclient); for the viewer form see the next entry.
- Finding: temporal sufficiency checks only first-to-last coverage, not gaps inside the window (LA12).
- Cross-review: three Codex review rounds (M0.1, M1–M3, final) found 4 blocking and 13 important issues, all fixed; Claude reviewed Codex's M0.6/M2/M4 and fixed, among others, the viewer not loading the record by default.
- Performance: rdflib evaluates pre-bound variables too late (`in_adjacent_room` 4 s per call → 0.01 s with the IRI inlined, with injection protection); adjacent rooms are now computed by a Python kernel equivalent to the CONSTRUCT (tested). Full suite 12.5 min → 2.5 min, 290 passed + 1 xfail.
- GitLab CI (`.gitlab-ci.yml`) runs the whole suite, including two notebooks.

## 2026-09-25 — Interactive pipeline data-flow diagram

Added `docs/spo-pipeline-flow.html`, an interactive data-flow diagram of the whole `spo run` pipeline (raw inputs → L1 ingest → L2 graph build → L3 enrich/validate → L4 view/algorithm → L5 write-back, plus the viewer), generated with the `archify` skill from the README pipeline table and source layout. Standard composition profile (the dense multi-producer topology — `build_abox`/`meshes` each feeding several downstream stages — does not fit the stricter showcase no-crossing rule at a readable size). README now links it next to `docs/spo-pipeline-diagram.svg`.

## 2026-09-24 — Viewer: element and space properties in the fact card

Selecting an element or a space now shows a **Properties** section in the fact card. It lists what the graph states and nothing else.

**Changes:**
- `build_viewer` 0.6.0, payload `viewer-data-1.1`:
  - Each entity gains optional `properties`, resolved out of the blank-node chain `ssn:hasProperty` → `spo:ElementProperty` → `spo:PropertyState` → QUDT value. Each entry carries the kind, the value and unit or a categorical `text`, the source (`prov:wasDerivedFrom`) and the graph (asserted or derived).
  - Each entity also gains an optional `element_type` (`spo:hasElementType`).
  - A property without a value is dropped; an entity with none has no key. `meta.counts.properties` is new.
  - The asserted graph is kept separately, so a property can say which graph states it.
- Template:
  - `propertiesSection()` is used by the element and space cards. It shows the element type first, then one row per property: value, unit, source, and "derived" when the derived graph states it.
  - Per-layer material properties show the layer name under the property name.
  - Unit display spellings were added for m², m³, W/(m²·K), W/(m·K) and J/(kg·K). These change only how units are written; no value is converted.
- README assumption **V8**. The workbench design note moves its planned `tasks` payload to `viewer-data-1.2`, since 1.1 is now taken.
- Tests: `test_viewer.py` gains 4 tests: wall properties and element type, space properties, no empty rows, and asserted vs derived on a synthetic graph. Result: 302 passed + 1 xfail, with the template syntax-checked by node.

**Results (`spo run`, conform):**
- FZK: 93 properties (13 walls × 5, 7 spaces × 4).
- SampleHouse: 36 properties.

I checked the card by running `propertiesSection` in node on the FZK payload:
- Wand-Ext-ERDG-4 shows External wall, U 0.400 W/(m²·K), net area 22.02 m², thickness 0.300 m, and two Leichtbeton layer properties that the IFC states as 0.00.
- Büro (2) shows net floor area 12.60 m², gross floor area 12.98 m², height 2.50 m and volume 32.46 m³.
- The roof shows only its element type.

It has not been checked in a browser.

## 2026-09-24 — Evaluation fixes: temporal selection, valid readings, pre-window state

A Codex evaluation pass read the code but ran nothing, because its sandbox was read-only. It reported 11 suspected defects. I reproduced 8 of them with small tests on the synthetic building. Codex (gpt-6-sol, high effort) then fixed them to the accepted recommendations. I reviewed the diff, tidied it and ran the full tests and e2e myself.

**Changes:**
- `binding_resolver` 0.2.0:
  - **Time before rank (F3).**
    - Candidates that individually fail the run window, when the task declares `placement_validity`, are rejected first.
    - The required series are then selected jointly: at the feasible interval start covered by the most candidates, earliest on ties (new assumption **R5**).
    - `one_or_more` keeps the candidates covering that point, so one disjoint series is rejected on its own instead of blocking the case.
    - `exactly_one` ranks only among the covering candidates.
  - **Optional series (F1)** neither block nor narrow the case. The common period comes from the required series only; an optional series that does not overlap it is rejected with that reason.
  - **Intervals are unions (F2).** `series_interval` returns the merged intervals of each dated placement ∩ data, so an installation gap no longer counts as installed. A single reading is rejected with an explicit reason. R2 and R3 are revised.
  - **Properties (F5).** A property needs a numeric value or a categorical label to be satisfied. A non-satisfied optional property no longer blocks.
  - When every candidate of an input is rejected, the input's reason now lists why, so the verdict names the run window or the missing geometry.
- `view_builder` 0.6.0:
  - Readings are filtered per series to its installation-valid intervals, then to the window (F4).
  - Every series entry carries a new required field, `last_before_window` (F9), in `schemas/view-2.0.json` (still unreleased, changed in place).
- A1-eq adapter: state series (open, occupancy, occupant count) start from `last_before_window` before falling back to the default; provenance `input_pre_window` records where that happened.
- `run_config`: the window order is checked in wall-clock time (F7, R4). Before, `07:00+02:00 → 06:30+01:00` passed.
- `sufficiency` 0.8.0: temporal evidence lists the interval unions.
- Tests:
  - The `view_json` fixture no longer reads the latest file in `data/processed`; the contract tests build their own view (F11).
  - Regression tests for every fix; the two window tests now check the case outcome and the window wording.
  - Result: 298 passed + 1 xfail.
- Docs:
  - README F3/F4/F5, R2/R3 and new R5; the quick start no longer quotes a stale test count.
  - Task schema descriptions.
  - `docs/algorithm-integration-walkthrough.md` §4.

**My review changes on top of Codex's diff:**
- **Removed a spurious blocking constraint.** When every required input was already missing for a non-temporal reason, a blocking temporal constraint with no candidates ("no common period") was added. It no longer is.
- **Restored wording and wrapped long lines.** The apostrophes are back in the reason strings, and over-long lines are wrapped.

**Not fixed (accepted or planned):**
- F6: the exterior role accepts any `bot:Site`. This is a single-site assumption; every IFC has one site.
- F8: `targets` are resolved only after sufficiency. This is the cost of "stop and list the complete cases".
- F10: result-graph scalars have no machine-readable link to their wall. This is W9.

**Results (`spo run`, all conform):** unchanged from step ④.
- A1 FZK: 273 readings, 114 values.
- A1 SampleHouse: 5760 readings, 2880 values.
- A1-eq FZK: 380 values.
- A2 FZK: 0 of 8 cases, and the verdict is now free of a spurious temporal gap.

## 2026-09-24 — Step ④ (W7): view 2.0 by cases; adapters read their inputs from the view

The view is now organised by **cases**, one per complete binding of the task's input pattern. The framework runs the adapter once per case, and no adapter picks a wall or a sensor by ID any more.

**Changes:**
- `schemas/view-2.0.json` (new; replaces view 1.0's flat `placements` / `building_fabric`):
  - `meta` holds the task, dataset, sufficiency (`runnable`, `verdict`, `gaps`), `case_count` and `reading_count`, plus the optional `time_window`.
  - `cases[]` has `case_id`, `target` (GlobalId, label, type, or null), `period` and `inputs` keyed by the task's input names. A value input carries value, unit, source and graph. A series input carries a list of series entries with sensor kind, placement, zone, feature of interest, binding method and relative positions.
  - `readings` is one table keyed by `timeseries_ref`.
  - **One identifier space:** `zone`, `feature_of_interest` and `relative_positions.reference` are all GlobalIds (`dcterms:identifier`). Before this, the first draft gave IRI local names for the zone and reference element, so A1-eq would have counted one window as two. Test in `test_view_carries_derived_facts_the_algorithm_needs`.
  - Timestamps are ISO 8601 with a `T`, including at midnight. This fixes the old `astype(str)` quirk that dropped the time part.
- `view_builder` 0.5.0:
  - `select_cases()` works as follows:
    - A task with a target entity runs only the cases the operator names in run-config `targets`, given as GlobalIds or labels. A label must be unique; it is never guessed.
    - Without `targets` the build stops and lists the complete cases.
    - A named case that is incomplete is refused with its blocking constraints.
    - A task without a target entity refuses `targets`.
  - `case_frames(view)` hands an adapter its one case as DataFrames. `as_frames` is removed.
  - CLI `--target`.
- `run-config-1.1.json`: top-level `targets` (non-empty, unique strings). `spo init` writes a `targets:` block for tasks with a target entity. `generate_template` now loads the task itself when no declaration is passed; before, a bare call silently dropped the block.
- `spo algo` loops over cases. Each case gets its own run id (`<run>-1`, `<run>-2`, …), its own named graph and its own result series, all in one TriG file. `spo check` lists the cases (GlobalId, label, status, common period).
- Adapters (Codex, reviewed):
  - A1 reads `co2` + `temperature` from the case.
  - A1-eq reads `open_state` (a window is open if any series says so), `occupancy` (any) and `occupant_count` (sum) from the view, forward-filled onto the CO₂ timestamps. **The old `window_states` / `occupied` / `occupant_count` params are deleted**. With no such series it assumes all windows closed and the room occupied, and records the defaults in provenance.
  - A2 reads `u_value` / `thickness` values and exactly one indoor and one outdoor series. **`wall_element_id` / `indoor_placement_id` / `outdoor_placement_id` are deleted**. The deprecated `window_start` / `window_end` stay until the W11 transition ends.
  - All three task JSONs declare `*-view-2.0`. The adapter template has been rewritten for 2.0.
- Viewer: series are grouped by placement, and virtual sensors (no position) are skipped.
- Step ③ compat removed:
  - `sufficiency` 0.7.0 drops `usable_placements` and `fabric_missing`; a case's `placements` and constraints carry the same information.
  - `task_registry` drops the `requires_*` / `min_usable_placements` read-only attributes; only `requires_timeseries` stays, for `spo tasks`.
- `runs/fzk-a1-eqco2.yaml`: run-config 1.1; the comment now says the states come from the view.
- Docs:
  - README F4 revised, F6 added, schema listing.
  - README_CN listing.
  - `docs/algorithm-integration-walkthrough.md` §4 rewritten for view 2.0.
  - Design note W7 marked done.
- Tests:
  - `test_view_cases.py`: 14 tests covering A1 as one case, target selection by GlobalId or label, refusals, run-config `targets`, the template, and `spo algo` running once per case.
  - `test_adapters_v2.py` (Codex): the adapters on schema-validated synthetic cases.
  - The view 1.0 contract tests have been migrated.
  - Result: 281 passed + 1 xfail.

**Results (`spo run`, all conform):**
- A1 FZK: 1 case, 10 CO₂ + 11 temperature series, 273 readings, 114 predicted values.
- A1 SampleHouse: 1 case, 5760 readings, 2880 predicted values.
- A1-eq FZK: 1 case, no state series (defaults recorded), 380 predicted values.
- A2 is not run end to end: FZK has no outdoor sensor, and SampleHouse's indoor role is undeterminable. It is tested on FZK plus a fixture with an interface-mounted indoor sensor and a virtual outdoor feed.

## 2026-09-24 — Step ③ (W1–W3, W12): relational sufficiency — task schema 2.0 and the binding resolver

Sufficiency no longer asks whether each required concept occurs **somewhere** in the graph. It asks whether the task's inputs stand in the right relations to a target. Each input is judged per candidate target along three dimensions — **ownership, spatial, temporal** — and each check ends satisfied, missing, undeterminable or ambiguous, carrying its evidence or its reason.

**Changes:**
- `schemas/calibration-task-2.0.json` and `task_registry`:
  - Tasks declare an optional `target_entity` and named `inputs`. Each input is a property `of` the target, a series in a `location_role` relative to it, or an unrelated series; `cardinality` and `required` are optional.
  - `placement_validity` (`whole_window` | `any_overlap`) is also optional.
  - **The 1.0 `requires_*`, `min_usable_placements` and `requires_timeseries` fields are removed**. The three tasks are migrated.
  - Registration checks the pattern: concepts exist, `of` names the target, roles exist, a property says whose it is.
  - The old attribute names remain as read-only values derived from `inputs`, only because the 1.0 view reads them. Step ④ retires them.
- `data/raw/binding-roles.json`: roles `interior_side` and `exterior_side_or_site`, each with:
  - a premise (if it fails: undeterminable);
  - a qualifying query, **by feature of interest** (the feature of interest decides);
  - evidence ranks **by placement** (`same_interface` > `on_target` > `in_space`/`in_site` > `feature_only`).

  It also maps each target type to the classes whose untyped elements are undeterminable candidates.
- `src/spo/tasks/binding_resolver.py`:
  - Enumerates cases and judges every input.
  - Evidence names the source graph (asserted/derived), the rule or source, the binding method and the placement.
  - Temporal dimension: each series serves [installation dates ∩ data]. Undated → data only (Q7). The data interval runs to the last reading + one sampling step. The case's common period is reported and, when the task declares `placement_validity` and the run gives a window, checked against it.
  - Assumptions R1–R4.
- `storage.timeseries.ranges()`: first/last/count per series in one GROUP BY.
- `sufficiency` 0.6.0:
  - The report carries the cases, a verdict naming the closest case's blocking constraints, and — derived from the cases — the flat fields the 1.0 view reads (`usable_placements`, `gaps`, `fabric_missing`).
  - `spo check` prints cases and the common period.
  - `spo tasks <id>` lists the inputs.
  - `view_builder` passes the store ranges and the window.
- Docs: README F1/F3/F5 revised, R1–R4 added, "Adding an algorithm" rewritten for 2.0 (README_CN in step). Catalog wording and ADR-007 mention updated. Design note W1–W3, W12 marked done.
- Tests: `test_binding_resolver.py` (31: resolver rules on synthetic graphs, registration, sufficiency on FZK). Older contract tests migrated to store ranges and 2.0 declarations. `test_granularity_changes_the_verdict` now checks what it was about (the unsurveyed sensor is a gap for A1, not for A2), since A2 is correctly not runnable on FZK. 259 passed + 1 xfail.

**Results (`spo run` / `spo check`, both conform):**
- A1 FZK: sufficient, sensor 19 rejected (no point), common period 06:59:53–07:03:20.
- A1 SampleHouse: sufficient, 2026-08-25 00:00 – 08-27 00:00.
- A2 FZK: 0 of 8 cases. Indoor role missing or ambiguous per wall; outdoor missing.
- A2 SampleHouse: 0 of 3 cases. **Indoor role undeterminable** (no space boundaries); outdoor missing.

**Behaviour changes:**
- A1-eq no longer requires that "a Window exists" (the adapter ran without one anyway). It declares occupancy, occupant count and open state as optional inputs.
- An `exactly_one` input with several equally ranked candidates is `ambiguous`, not picked. The 9/23 "nearest to the wall" rule is not implemented: there is no sensor-to-wall distance fact to rank by (design note §12).

## 2026-09-24 — Step ② (W11): run time window in the run-config

The operator's run window is now framework-visible: top-level `time_window` in the run-config instead of A2's `algo_params`, which the framework never reads (ADR-007). Implemented by Codex, then reviewed and re-tested here.

**Changes:**
- `schemas/run-config-1.1.json` = 1.0 plus the optional `time_window: {start, end}`, half-open `[start, end)`. Every 1.0 file still validates. `run_config` requires parseable `start < end` and normalises both to ISO strings. The template shows a commented example.
- `run.py` passes the window to the view stage, and to the check stage for step ③.
- `view_builder.build(..., time_window=)`: readings are restricted to the window and recorded as `view.meta.time_window`. `schemas/view-1.0.json` gains this optional field (additive, still 1.0).
- A2 adapter reads the window from the view. `algo_params.window_start` / `window_end` still work during the transition, with a `DeprecationWarning`. Both present and different is a `ValueError` (the old fields are kept for now).
- Tests: `test_time_window.py` (13). The legacy A2 window test now asserts the deprecation warning. 249 passed + 1 xfail.
- `spo run` on FZK-Haus and SampleHouse conforms. A windowed SampleHouse run (06:00–18:00) gives 1440 readings (2 series × 720 min): 06:00 kept, 18:00 excluded.

**Changed in review:** Codex's version treated naive store timestamps as UTC and **converted** a window bound with an offset to UTC. The store keeps the export's naive local times, so `07:00+01:00` would have moved the window by an hour. View and adapter now drop the offset and compare wall-clock time (R4), the same rule as the step-③ resolver. A test covers it.

**Found along the way (not changed):** `view_builder` serialises timestamps with pandas `astype(str)`, which writes `2026-01-15` without a time when every remaining timestamp is midnight. It still parses as midnight, but the view's timestamp format then depends on the data.

## 2026-09-24 — Step ①: physical vs virtual sensors, feature of interest, occupancy and open/closed state

First implementation step of the relational-sufficiency design (decisions in the design note, "Decisions (24 Sep 2026, second round)"). What a series is **about** (its feature of interest) is now separate from where a sensor is **mounted** (its placement). Schedules and BMS points can enter as virtual sensors.

**Changes:**
- Vocabulary 0.13:
  - `spov:Occupancy` (0/1, `UNITLESS`, Brick `Occupancy_Sensor`), `spov:OccupantCount` (`NUM`, `Occupancy_Count_Sensor`) and `spov:OpenState` (0/1, `UNITLESS`, `Contact_Sensor`, windows and doors alike).
  - New `spov:SensorKindScheme` (`Physical`, `Virtual`).
  - Room quantities carry `spo:defaultFeatureOfInterest bot:Zone`.
- Ontology 0.8.0:
  - `spo:hasSensorKind` (on the device, `ssn:System`).
  - `sosa:hasFeatureOfInterest` declared as a reused term, attached to `sosa:ObservationCollection`.
  - **New term `spo:defaultFeatureOfInterest`** (annotation property on observable concepts). No existing vocabulary term says "this quantity describes the zone the sensor is in unless stated otherwise"; it is read by both the ingest check and rule L6, so the list of room quantities lives in data, not code.
- Workbook contract `sensor-placement-input-1.1` (1.0 workbooks still valid): `sensor_metadata` gains `sensor_kind` (dropdown `physical` / `virtual`, empty = physical) and `feature_of_interest` (GlobalId, Name or LongName of a zone or element). `spo template` generates it.
- `ingest_sensors` 0.5.0 / output `sensor-placement-3.1`:
  - A physical sensor needs a placement row; a virtual one must not have one.
  - `sensor_kind` must be the same on all rows of a sensor.
  - `feature_of_interest` must match exactly one entity, otherwise the workbook is refused, naming the candidates.
  - A virtual sensor, or a quantity without a zone default (`OpenState`), must state it.
- `build_abox` 0.12.0: `spo:hasSensorKind` on every device. Virtual sensors are emitted without a placement. A stated feature of interest becomes `sosa:hasFeatureOfInterest` on the collection.
- `derive_logical`, rule **L6**: a physical sensor's room-quantity series with nothing stated gets the zone its placements are in, if exactly one. The quantity is recognised by the channel sensor's Brick class, and the list is read from the vocabulary.
- SHACL 0.7, **rule 11**:
  - 11a: one sensor kind per device, from the scheme.
  - 11b: a virtual sensor has no placement.
  - 11c: a physical sensor has at least one placement.
  - 11d: at most one feature of interest per collection.
  - 11e: a virtual sensor's collections state their feature of interest.
  - 11f: a feature of interest is a zone or an element.
- `vocabulary`: `SENSOR_KINDS`, `resolve_sensor_kind()`, `foi_default` on observables, display units `0/1` and `count`. `catalog` lists sensor kinds. `docs/spo-concept-catalog.md` regenerated.
- README: assumptions S17–S19, T10, E15.
- Tests: `test_sensor_kind_foi.py` (26). 215 passed + 1 xfail. `spo run` on FZK-Haus and SampleHouse: both conform; L6 gives 33/33 FZK and 4/4 SampleHouse series their zone.

**Caught by the new tests:** SHACL-SPARQL does not allow `VALUES` inside a constraint. With it, pyshacl reports a failure of the whole validation instead of a rule violation, so a test that only checked "rule 11 not in the report" would have passed vacuously. Rule 11f uses `FILTER … IN`, and the rule-11 tests now assert that no validation failure occurred.

**Open (T10):** text states (`TRUE` / `open`) in a measurement export are dropped as non-numeric. Only 0/1 or spreadsheet booleans arrive.

**Found along the way (not changed):** both example workbooks carry installation dates (FZK `valid_from` 2021-12-08; SampleHouse 2026-08-25 → 2026-08-26). Both sensor sets are also in the IFC, whose placements win and take nothing from the workbook row (S15), so the graph has no dates. This matters for step ③'s temporal check. Separately, the workbook `zone` column is resolved by GlobalId in `build_abox`, although its help text asks for the IfcSpace Name, so a name there never resolves. It has no effect today because the IFC route wins for both datasets, and `feature_of_interest` resolves by name correctly.

## 2026-09-24 — Design note: relational sufficiency (ownership, spatial, temporal)

Proposal only, no code changed. `docs/design-note-a2-graph-binding-and-sufficiency.md` has been revised. Sufficiency no longer asks whether a value exists in the graph. It asks whether the value stands in the right relations, along three dimensions: **ownership** (which entity carries it), **spatial** (where that entity is relative to the target) and **temporal** (whether it is valid in the run window). Each constraint is judged satisfied / missing / undeterminable and carries its evidence (§2.1, §8.2).

**Decisions:** temporal v1 covers only placement validity against the run window (§5.4). The algorithm author declares the requirement (`placement_validity`: `whole_window` | `any_overlap`), and the operator gives `time_window` at the top level of run-config. A2's `window_start` / `window_end` move out of `algo_params`, which the framework never reads (new W11). The design note is revised rather than replaced.

**Proposed, awaiting a decision:** Q7 — a placement with no install date is `undeterminable` once a window is given. This reverses the 9/23 convention "undated = valid throughout". Q8 — drop A2's old window fields without a transition period. Q9 — order of the deferred temporal checks (series overlap, property-state validity, data quality).

**Also in the revision:** §7.3 explains why the resolver is SPARQL plus Python rather than task declarations compiled to SHACL. SHACL cannot express undeterminable, rank candidates, combine several entities into a case or see the time-series store, so it stays on consistency only. §11 was re-measured on the 2026-09-24 graphs. External-wall classification and wall area are no longer blockers (#20, C7). What remains are real data gaps: no outdoor sensor, no install dates, and no wall–Space interfaces in SampleHouse, which makes its `interior_side` role undeterminable. W4 is marked done, W5 partly done, and W11/W12 plus acceptance tests 16–23 are added.

## 2026-09-24 — Room floor areas: read Net/Gross, C9 fallback for Gross only (#21)

Rooms now carry `spov:NetFloorArea` and `spov:GrossFloorArea`, read from the IFC. Before this, the graph had no room area at all. When the file states no `GrossFloorArea`, rule **C9** derives it from the space's mesh. `NetFloorArea` is never derived.

**Changes:**
- `parse_ifc` 1.3.0 / `inventory-1.10`: `net_floor_area` / `gross_floor_area` (+ `_source`) on rooms, from the same quantity-set candidates as the other room quantities, scaled by `AREAUNIT`.
- `build_abox` 0.11.0: both as `spo:SpaceProperty` (OPM/QUDT pattern, `prov:wasDerivedFrom` = the set that answered).
- Vocabulary 0.12: `spov:NetFloorArea` and `spov:GrossFloorArea` under `spov:Area`, with definitions quoted from the IFC4 `Qto_SpaceBaseQuantities` template. `spov:Area` now covers spaces as well as elements. `docs/spo-concept-catalog.md` regenerated.
- `derive_computed`: **C9** gives `GrossFloorArea` = the horizontal projection of the space's mesh (`geometry.mesh_footprint_area`, which until now only served C8's prism test), gap-fill only. `enrich_graph` 0.5.0; the derived graph's provenance comment now reads "C1-C9" (it had still said "C1-C6" after C7/C8).
- README: assumptions **P11** (floor areas read as stated; ArchiCAD's `NetFloorArea` is its reduced NRF, an exception to P8), **E13** (C9), **E14** (Net never derived).
- Tests: C9 unit tests, a check that C9 reproduces every stated `GrossFloorArea` on both buildings, and provenance of the asserted values. `conftest.inventory_older_than()` compares schema versions numerically: as strings, `"inventory-1.9"` sorts after `"inventory-1.10"`, which would have silently skipped the #20 FZK slab test. 189 passed + 1 xfail.

**Measured (all 11 spaces):** the mesh footprint matches the file's `GrossFloorArea` within 0.001 m² (FZK-Haus, Brep bodies) and 0.01 m² (SampleHouse, extrusions), including FZK's sloped attic. Down-facing faces gave the same values here but would double-count a split level. Lowest faces only would miss one. Extrusion profiles do not exist for Brep bodies.

**Finding:** FZK-Haus's `NetFloorArea` is not the IFC quantity. ArchiCAD writes its NRF: measured net area × a room factor of 0.97 (five rooms), and for the Galerie a deduction under the roof (107.16 → 74.51 m²). IFC's definition makes no headroom reduction, and none of these rooms contains anything to subtract. The values are kept as the file states them (P11). SampleHouse (Revit) has Net = Gross everywhere.

**Why no Net fallback (24 Sep):** Net = Gross minus what stands inside the space. IFC containment cannot prove that nothing does, because an element is contained in exactly one spatial structure: a column in the storey can still stand in the room. A geometric inside-test would have no data to validate it.

**Result:** C9 does not fire on either reference building, since both state `GrossFloorArea` for every space. Both runs conform to SHACL.

**Validation on unseen buildings (same day):** DigitalHub_Architektur (no floor areas at all; C9 fires on all 64 spaces) against each space's extrusion-profile area: 61 spaces, max 0.026 m² (0.013 %); 3 `IfcAdvancedBrep` stairwells unverifiable. Lehrstuhlgebäude_ARC_v2 (Revit 2019) against its stated `GrossFloorArea`: 105 spaces, max 0.010 m² (0.057 %), Net = Gross in all of them. Recorded in E13; run by hand, not in the test suite (mesh extraction 95 s / 517 s).

## 2026-09-24 — Vocabulary 0.11 (BREAKING): `spov:Floor` renamed `spov:FloorSlab` (#20)

The element-type concept for floor slabs is now `spov:FloorSlab`, labelled "floor slab". The old IRI is gone, with no deprecated alias, as with the 0.6.0 renames. "Floor" read as the floor *surface* of a room. The same slab is the floor of the space above and the ceiling of the space below, and IFC itself keeps that on the space side (`Qto_SpaceBaseQuantities.NetFloorArea` / `NetCeilingArea`). The element type describes the slab's role in the building, which does not depend on the viewpoint. The new definition says so explicitly.

**Changes:** `spo-voc.ttl` 0.11 (IRI, prefLabel, definition, `skos:changeNote`); L5 rows; the three `beo:Slab-*` stubs and the `spo:hasElementType` comment in the ontology; tests; README (P10, E12); `docs/spo-concept-catalog.md` regenerated. No task JSON required `Floor`, and no graph emitted it before #20.

**Not done, by decision:** room floor area. It is not in the graph at all — no asserted or derived value, and `geometry.mesh_footprint_area` is used only inside C8's prism test. Both IFCs carry `NetFloorArea` / `GrossFloorArea` (standard IFC4 `Qto_SpaceBaseQuantities` names). Adding it is a separate step.

## 2026-09-24 — Slab types from `PredefinedType`; `EXTERNAL_FIRE` is not an outdoor side (#20)

Follow-up to the entry below, after the IFC definitions were checked (IFC4.3 source docs, buildingSMART/IFC4.3.x-development).

**Changes:**
- `parse_ifc` 1.2.0 / `inventory-1.9`: every element carries `predefined_type` and `predefined_type_source`. Per IFC, the type object's `PredefinedType` wins whenever it states one; the occurrence's own attribute is the fallback (P10). `USERDEFINED` is kept as the enum value, and the free-text `ObjectType` is never used in its place, which is why this does not use `ifcopenshell.util.element.get_predefined_type`.
- BEO v0.1.0 vendored as `data/raw/beo.ttl` (`paths.BEO_ONTOLOGY`). `build_abox` also asserts `beo:{Class}-{PredefinedType}` when BEO declares that class (B11), e.g. `beo:Slab-ROOF`. The subclass IRI comes from BEO's own naming pattern and is checked against the file; no table in code.
- L5 maps `beo:Slab-FLOOR` / `Slab-BASESLAB` → `spov:Floor` and `beo:Slab-ROOF` → `spov:Roof`. A plain `beo:Slab` (`LANDING`, `USERDEFINED`, none) gets no type (E12, now fixed). Ontology 0.7.0 gains the three reused stubs.
- `EXTERNAL_FIRE` means "another building on the other side" (a party wall), not fire exposure, so it no longer mints a Site interface. The wall stays unclassified, with a log entry `adjacent-building-boundary` (B8, confirmed). The earlier entry below said "every `EXTERNAL*` value counts" — that is superseded.
- Vocabulary: the `ExternalWall` definition no longer lists `EXTERNAL_FIRE`.
- Tests: `test_element_type.py` now has 30 tests. 184 passed + 1 xfail. `spo run` on both buildings conforms.

**Result:** FZK-Haus slabs 4 Floor → 2 Floor + 2 Roof (the two roof slabs had been typed as floors). SampleHouse unchanged (2 `FLOOR` slabs; its roof is an `IfcRoof`). FZK's ground slab is `BASESLAB` on the occurrence but `FLOOR` on its `IfcSlabType`, so it becomes `beo:Slab-FLOOR`; both map to `spov:Floor`.

## 2026-09-24 — External/internal walls: one topological rule, `spo:hasElementType` (#20)

A wall is now an `spov:ExternalWall` when it shares a `bot:Interface` with a `bot:Site`. Rule **L4** in `derive_logical` infers the type from that interface, so the classification works the same whether the IFC states `IsExternal`, only has space boundaries, or has a room register. `spov:BuildingElementTypeScheme` said it was "used with `spo:hasElementType`", but that property had never been declared or emitted. The classification lived only in a Python function (`element_types.classify`), which treated every wall without a Site interface as internal.

**Bug this fixes:** on the IFC path, `Pset_WallCommon.IsExternal` was never read. Only the room-register path used it. Ifc4_SampleHouse has an `IfcSite` but no `IfcRelSpaceBoundary` at all, so it got no interfaces, and its three `IsExternal = true` walls were classified `InternalWall`. A2 (`requires_element_types: [ExternalWall]`) reported `ExternalWall` missing there. Checked against the HEAD code on the same inventory: before, available = Door/Floor/InternalWall/Roof/Window; after, SampleHouse has 3 ExternalWall + 2 InternalWall, and A2's element-type check passes.

**Changes:**
- `build_abox` 0.10.0:
  - `IsExternal = true` mints `if_{wall}_ext` on the IFC path too, and synthesises a Site when the file has none (B7).
  - Every `EXTERNAL*` boundary value counts as an outdoor side, not just the literal `EXTERNAL` (B8).
  - `spov:InternalWall` is asserted from positive evidence only: `IsExternal = false`, all-`INTERNAL` boundaries when the Pset is absent, or a register partition wall (B9).
  - Contradictions are kept and logged as `wall-evidence-conflict` (B10).
  - Register "shared" walls no longer imply internal.
- `derive_logical`: **L4** (wall + Site interface → `ExternalWall`) and **L5** (`beo:Window/Door/Slab/Roof` → `spov:Window/Door/Floor/Roof`, via one `VALUES` table). `enrich_graph` 0.4.0.
- `sufficiency` 0.5.0 and `view_builder` 0.4.0 read `spo:hasElementType` instead of re-deriving it. `view_builder` keeps `is_external` topological (any element with a Site interface), so the view contract is unchanged. `src/spo/graph/element_types.py` is deleted.
- Ontology 0.7.0: `spo:hasElementType` declared (domain `bot:Element`, range `skos:Concept`).
- Vocabulary 0.10: the `ExternalWall` / `InternalWall` definitions and the scheme comment now describe the evidence actually used; `docs/spo-concept-catalog.md` regenerated.
- SHACL 0.6: **rule 10** — 10a value must be in `BuildingElementTypeScheme`, 10b no element is both `ExternalWall` and `InternalWall`.
- README: assumptions B7–B10, plus E12 (open: `beo:Slab` → `Floor` also types roof slabs as floors; unchanged behaviour, now written down).
- Tests: `test_element_type.py` (19). 173 passed + 1 xfail. `spo run` on FZK-Haus and SampleHouse: both conform. FZK is unchanged at 8 external / 5 internal walls, from boundaries.

**Behaviour changes to know about:** a wall with no Pset and no space boundaries is now unclassified instead of `InternalWall`. A wall with `IsExternal = false` but an `EXTERNAL` boundary now fails `validate`, where before it was silently external.

## 2026-09-24 — Missing wall/room geometry: relaxed Qto matching, C7/C8 mesh fallbacks, `spov:ClearHeight`

Asserted quantities are now read from quantity sets named `BaseQuantities` as well as the standard `Qto_*BaseQuantities` names. What the IFC does not state at all is estimated from the element's mesh in the derived graph. This is W4 of `docs/design-note-a2-graph-binding-and-sufficiency.md`, done with the mesh instead of axis length × extrusion height.

**Changes:**
- `parse_ifc` 1.1.0 / `inventory-1.8`: `_qto_float` tries `WALL_QTO_SETS` / `SPACE_QTO_SETS` in order, per quantity, and returns the set that answered (`area_source`, `volume_source`, `height_source`). Area and volume are scaled by the file's `AREAUNIT` / `VOLUMEUNIT` instead of length² / length³ (P9: SampleHouse is mm / m² / m³). FZK-Haus now gets `NetSideArea` on all 13 walls, and `NetVolume` + `Height` on all 7 rooms (all were `None`).
- `build_abox`: `prov:wasDerivedFrom` on Area/Volume/Height states is the inventory's `*_source`. For pre-1.8 inventories it falls back to the old standard name.
- `spo-voc.ttl` 0.9: `spov:ClearHeight` (broader `GeometricProperty`, deliberately not narrower than `Height`).
- `derive_computed`: new `derive_fabric()` with rules **C7** (wall `Area` = mean of the two side faces of the mesh, net of openings; `Thickness` = profile width, else mesh extent along the normal) and **C8** (room `Volume` = enclosed mesh volume; `ClearHeight` = z extent, prismatic rooms only). Each rule fires only where the asserted graph lacks that kind (E11). Property/state nodes use minted IRIs (`naming_convention` templates `prop`, `pstate`). Assumptions E7–E11, P8–P9 in the README.
- `geometry`: `load_meshes`, `bbox_of`, `mesh_volume`, `mesh_footprint_area`, `mesh_z_extent`, `mesh_area_facing`, `mesh_extent_along`.
- Tests: `test_fabric_fallback.py` (new) plus mesh tests in `test_geometry.py`. 154 passed + 1 xfail.

**Deviations from the original plan, and why (measured on the two datasets):**
- Wall area from axis length × extrusion height gives a *gross* area and overstates FZK's gable walls by up to 83 %. The mesh side-face mean matches `NetSideArea` (10/13 to 0.01 m², the rest within 3 %). No `wall_height` field is needed.
- Room volume from footprint × z extent overstates the FZK attic (Galerie) by 67 %. The enclosed mesh volume matches `NetVolume` exactly.
- `ClearHeight` from the z extent is only emitted for prismatic rooms. The Galerie has no single clear height, and ArchiCAD's own `ClearHeight` for it (4.0 m) differs from its geometry (3.387 m).
- Thickness from `wall_geoms[guid].thickness` alone would have filled nothing. The three SampleHouse walls without a layer set also have no profile thickness, so the mesh extent is the second source.

**Decisions (same day):** design-note Q1 → net area. `spov:Area` becomes an umbrella concept with new narrower concepts `spov:NetArea` / `spov:GrossArea`. `build_abox` and C7 emit `NetArea`, and `tasks/a2-uvalue.json` now requires `NetArea` instead of `Area`. `docs/spo-concept-catalog.md` regenerated (it was last generated on 3 Sep). `catalog.py` now generates `BuildingElementTypeScheme` too; that section had been hand-appended to the generated file, so every regeneration would have deleted it. Exporter-specific quantities (ArchiCAD's `ClearHeight`) are not read, because `ClearHeight` is not in the IFC4 / IFC4.3 `Qto_SpaceBaseQuantities` template.

**Result on the current data:** FZK — no fallback fires, because relaxed matching covers everything. SampleHouse — C7: 5 areas and 3 thicknesses (0.29 m); C8: 4 volumes (within 0.01 m³ of the file's `GrossVolume`); no `ClearHeight`, because `Height` is asserted. Asserted + derived conforms to SHACL, and the derived graph is deterministic. `data/interim` inventories must be regenerated (`spo run`) to pick up the new fields; the committed ones are pre-1.8.

## 2026-09-23 — Design note: graph-pattern input binding generalised to all tasks

Proposal only, no code changed. `docs/design-note-a2-graph-binding-and-sufficiency.md` revised after checking the FZK and SampleHouse graphs and after the decisions taken then. Sufficiency moves from per-concept presence to one input-pattern mechanism for every task: authors declare domain roles (`name`, `concept`, `of`/`location_role`), and an internal role registry maps each role to ranked graph paths (§6.8). Gap states become satisfied / missing / undeterminable (§8.3). Decisions: derive wall `Area` from geometry (§4.3); indoor weak match picks the nearest candidate, with wall-mounted sensors as the expected real case (§5.2); outdoor role = `spo:inZone` Site, with a Site synthesised whenever the IFC has none (§5.3). Findings: no wall carries `Area` in either dataset; SampleHouse has 0 wall–Site interfaces; 1/11 FZK placements carries `onElement`; no placement has `sosa:startTime`; C3.5 measures to the wall centreline, so face-mounted sensors on walls thicker than 0.2 m are missed. Work packages W1–W10 listed; implementation order and Q1–Q5 still open (§12, §16).

## 2026-09-23 — Vocabulary: `spov:Illuminance` added; SampleHouse bedroom sensor now ingested

The SampleHouse bedroom sensor `BR_VEML7700` had no time series in the store. Its workbook row declared `Luminance_Sensor`, which is not in `ObservableScheme`, so `ingest_sensors` flagged it `sensor-type-not-registered` and `ingest_timeseries` skipped `illuminance_lux` (`no-declared-channels`). The declaration was also wrong: lux measures illuminance, while luminance is measured in cd/m².

**Changes:**
- `data/raw/spo-voc.ttl`: new concept `spov:Illuminance` (`qudt:hasUnit unit:LUX`, `skos:notation "Illuminance_Sensor"`); `dcterms:modified` set to 2026-09-23.
- `src/spo/vocabulary.py`: `_DISPLAY_UNIT` gains `LUX → lux`.
- `data/raw/SampleHouse_placement.xlsx`: `sensor_metadata` row 5 changed from `Luminance_Sensor` to `Illuminance_Sensor` (cell edited in the XML, so the dropdown validation is kept).
- Rerun `runs/samplehouse-a1-co2.yaml`: 4 series / 11520 rows stored (was 3 / 8640), 0 gaps, 0 warnings. 141 passed + 1 xfail.

Still open: the viewer shows only the readings in the task view. A1 needs CO₂ and can also use air temperature, so the illuminance and humidity readings are stored but not shown.

## 2026-09-23 — Design note: viewer-as-workbench revised after Codex review

Proposal only, no code changed. Codex rated `docs/design-note-viewer-workbench.md` a conditional no-go. The main problem is that the viewer HTML is generated after the algorithm runs, so it cannot produce that run's parameters. The note is revised accordingly: a new §2.1 sets out the timelines for the two kinds of user and when HTML ① (workbench) and HTML ② (results) are generated. Decisions: run-config 1.1 makes `task` optional, so one command runs in two stages; exported configs resolve their paths against the project root (`inputs.base: project`) and carry hashes for every input; the local-service (Docker) idea is deferred. Stages 0 and 1 are rewritten: the element-type and property-query merges already done are dropped, a dedicated `x-spo-ref` validator and a shared candidate module are added, A1 becomes the acceptance task, and A2 indoor/outdoor is recorded as a blocking open question (Q8). Details in §10 of the note.

## 2026-09-23 — Viewer v0.5.0: layout reorganised around the user's questions

The viewer template is rebuilt so each question has one place to go: *where are the sensors and what do they measure* (Sensors tab), *what bounds a room* (Building tab), *what is in the graph* (Graph tab). Payload contract unchanged (`viewer-data-1.0`); only `viewer_template.html` and `BUILDER_VERSION` changed.

**Changes:**
- Left panel: three tabs instead of one RDF-class tree. Sensors are listed one row per placement, grouped by room (`spo:inZone`), with height and quantity chips; room-only placements are labelled as not shown in 3D. Building = storey → room → bounding elements by kind. Graph = every entity by first asserted class (the old view, kept for ABox checks).
- Right panel: a building overview when nothing is selected, then one card per kind (sensor placement, room, element, storey/building/site, generic). The raw links and the provenance moved into collapsed sections at the bottom of each card.
- 3D: labelled storey picker; camera buttons (fit all, top view, zoom to selection); the legend is now the layer toggle; a controls hint; walls hide markers as before, and picking a storey cuts the model away to it; only the selected marker is drawn over the fabric; distance lines with value labels for the selected placement (payload `distances[].ref` was already there).
- Readings: sparklines in the sensor card and a large readings panel over the 3D view. One chart per quantity, each with its own axis and unit (the 0.4.0 chart drew °C and ppm on one axis). Shared time axis with a synced crosshair; lines break at sampling gaps; optional overlay of the other sensors in the same room.
- Global search (`/`), a data-sources dialog, a help dialog, Esc handling.
- Marker colour no longer depends on the payload `marker` value (every FZK marker had `""`, because the device carries no `sosa:observes`; README V2 revised). New assumptions V5–V7 in README.
- `tests/test_viewer.py`: the template's scripts are syntax-checked with node when node is available.

## 2026-09-22 — Viewer v0.4.0: time-series chart panel

`build_viewer` now accepts an optional `--view-json` parameter. When the algorithm view JSON is provided, the viewer embeds readings data and shows an interactive SVG time-series chart in the right panel whenever a sensor placement is selected.

**Changes:**
- `build_viewer.py` (v0.3.0→v0.4.0): new `view_json` parameter; embeds `timeseries` section (placement-to-series mapping + readings) in the viewer payload; adds `dcterms:identifier` to entity records.
- `viewer_template.html`: inline SVG chart renderer with hover tooltips, multi-series support (AirTemperature + CO₂), auto-linked to entity selection via `identifier`→`placement_id` matching.
- `run.py`: `cmd_run` now passes the view JSON path from `cmd_view` to `cmd_viewer`; `spo viewer` CLI gains `--view-json` flag.
- All 140 tests pass unchanged.

## 2026-09-22 — Documentation sweep (post Phase 2+3)

Comprehensive audit and fix of outdated documentation across the project.

**High priority (user-facing):**
- `README.md` / `README_CN.md`: test count (94→140 passed), task discovery output (added `a1-eqco2`, updated adapter display), removed false claim about bare CLI flags (now YAML-only), updated `a2-uvalue` status (DUMMY adapter exists), added `meshes` stage to sample output and pipeline table, `spo.observables`→`spo.vocabulary`, removed retired `relative` from degradation ladder, updated repository layout (new modules, schemas, task files).
- `tools/author_ifc_sensors.py`: fixed broken `from spo import observables` → `from spo import vocabulary`.
- `runs/samplehouse-a1-co2.yaml`: fixed header/usage pointing to fzk config instead of its own.
- `runs/fzk-a1-co2.yaml`, `runs/samplehouse-a1-co2.yaml`: updated stale `a1_co2_adapter.PARAMS_SCHEMA` comments → `tasks/<id>.json params_schema`.
- `src/spo/ingest/ingest_sensors.py`, `src/spo/storage/timeseries.py`: updated `spo.observables` references in strings/docstrings to `spo.vocabulary`.

**Medium priority (module docstrings):**
- `sufficiency.py`: documented v0.2–v0.4 check additions (fabric, element types, per-observable coverage, distance/zone types).
- `result_graph.py`: documented QUDT two-tier unit on results (v0.2).
- `view_builder.py`: documented building_fabric, topology enrichment, and view JSON schema validation.

**Low priority (schema descriptions, the internal design notes):**
- Schema JSON files (`sensor-placement-3.0.json`, `sensor-placement-input-1.0.json`): `spo.observables`→`spo.vocabulary`.
- the internal design notes: test count, CLI shape (removed legacy flags), store key format (dataset-scoped), vocabulary section.

## 2026-09-22 — Phase 3: architecture cleanup

Five items from the architecture review action plan (the internal design notes), branch `17-phase3-architecture-cleanup`.

**P3.1 — Extract element classification.** `_BEO_TO_ELEMENT_TYPE` dict and classify function moved from `sufficiency.py` and `view_builder.py` into `spo.graph.element_types` (single source of truth). Both consumers now import from there.

**P3.2 — Promote `_property_token` / `_series_ref` to public API.** Moved from `sufficiency.py` private functions into `spo.graph.graph_queries` as `property_token()` and `series_ref()`. `view_builder.py` no longer reaches into sufficiency's internals.

**P3.3 — Fix `no_meshes` flag passthrough.** `cmd_all` now passes `no_meshes` to `cmd_enrich`. Previously, `cmd_enrich` would discover and load existing mesh files even when `no_meshes=True` in the run config.

**P3.4 — Refactor `cmd_all` synthetic Namespace.** Replaced 11 verbose `argparse.Namespace(...)` calls with `_ns(**overrides)` helper that provides safe defaults. Added `_ensure_path()` for consistent Path coercion.

**P3.5 — Add view JSON schema.** Created `schemas/view-1.0.json` (JSON Schema 2020-12). `view_builder.build()` validates its output before returning; `cmd_algo` validates on load from disk. Covers meta, placements (with relative_positions), building_fabric, and readings.

## 2026-09-22 — Phase 2: data correctness fixes

Five items from the architecture review action plan (the internal design notes).

**P2.1 — Dataset-scoped time-series keys.** Series key changed from `{sensor_id}/{observable}` to `{dataset_id}/{sensor_id}/{observable}` in `ingest_sensors.py`. Two datasets with the same sensor IDs no longer collide in a shared store. **Breaking:** existing `timeseries.sqlite` must be re-populated with `spo timeseries`.

**P2.2 — Sufficiency per-observable coverage.** The sufficiency check now groups usable placements by observable and requires `min_usable_placements` per required observable. Previously, 3 CO₂ sensors and 0 temperature sensors would pass a task requiring both. Sufficiency version bumped to 0.4.0.

**P2.3 — Enforce `requires_distance_types` / `requires_zone_types`.** These task fields were vocabulary-validated at load but never checked by sufficiency. Now checked with the same pattern as fabric properties and element types. No current task uses them, but the check exists for future tasks.

**P2.4 — Persist `AlgorithmResult.unit` in the result graph.** Scalar `sosa:Observation` nodes now carry `qudt:quantityValue` → `qudt:QuantityValue` with `numericValue` + `hasUnit` (same pattern as build_abox's fabric properties). Series `sosa:ObservationCollection` nodes get `qudt:hasUnit`. The QUDT local name is resolved from the vocabulary, not from the display string. `sosa:hasSimpleResult` kept for backward compatibility. Writeback version bumped to 0.2.0.

**P2.5 — View-meta validation in `cmd_algo`.** `cmd_algo` now checks that the view JSON's `meta.dataset` and `meta.task_id` match the command's arguments before running the algorithm. Catches wrong-view mistakes early.

## 2026-09-22 — Phase 1: architecture review fixes (fixes after the Codex review)

Full Codex architecture review: an internal research note.
Action plan in the internal design notes § "Architecture Review Action Plan".

**P1.2 — `validate_params` preflight fix.** `run.py` `cmd_all`: `if algo_params:` → `if algo_params is not None:`. Previously, an empty `algo_params` dict (from a YAML with no params) skipped preflight validation — a task with required params (e.g. A1's `query_points`) would run the entire pipeline (IFC parse → enrich → SHACL → sufficiency → view) before failing inside `cmd_algo`. Now caught at preflight, before `cmd_parse`.

**P1.3 — `spo algo` CLI generalised.** Replaced task-specific `--seed` / `--query-point` flags with generic `--params` (JSON string or file path). The old flags only worked for A1 and even then incompletely (`--query-point` was singular, but A1's `params_schema` requires plural `query_points` with `additionalProperties: false`). A2's required params (`wall_element_id`, `indoor_placement_id`, `outdoor_placement_id`) were entirely unreachable. Now: `spo algo label task --params '{"query_points": [[9,6,1.2]]}'` or `--params params.json`.

P1.1 (4 stale tests) was already done before this session.

## 2026-09-03 — A2 dummy adapter (U-value vocabulary reuse + two-sided mean-temperature algorithm)

**A2 gets its algorithm adapter.** Following the the internal design notes decision of 1 Sep 2026 (to implement it by hand), `tasks/a2-uvalue.json` gains the five fields module/adapter/output_observable/output_unit/params_schema. The structure copies A1's two-file pattern exactly: `algorithms_external/a2_uvalue_calc.py` (an external script in the colleague's style, with no spo/RDF dependency) + `src/spo/algorithms/a2_uvalue_adapter.py` (the translation layer between view/task and the external script).

**Dummy physics (agreed 3 Sep 2026):** `result = U-value × |indoor_mean − outdoor_mean|`. The U-value is the wall's value as declared in the IFC (no real calibration yet). Each side's temperature readings are first filtered to the half-open interval `[window_start, window_end)` and then averaged (readings outside the window are dropped whole; without a window, all readings are averaged). `thickness` is also taken from building_fabric, passed to the external script and recorded in the diagnostics, but the current formula does not use it — a placeholder for a later real ML model. Which wall, and which two sensors form its two sides, is not inferred automatically; it is given explicitly through `algo_params`: `wall_element_id` (the wall's dcterms:identifier / IFC GUID), `indoor_placement_id`, `outdoor_placement_id` — the same pattern as A1's `query_points`.

**Settles the open "A2 result representation" question in the internal design notes.** Which observable token the output should carry had so far only been noted in the internal design notes as "only matters once A2 is being built", without a decision. The choice made here: coin no new concept; declare the existing `spov:ThermalTransmittance` of `PropertyKindScheme` (the wall's U-value property, input side) additionally as `skos:inScheme spov:ObservableScheme` (output side), so that the `output_observable` check (`vocabulary.resolve()`) passes directly, and the meaning is literally "the same quantity, this time computed rather than measured in the IFC". The `spo-voc.ttl` ObservableScheme version goes to v0.8. Since it is not a real Brick sensor class, `skos:notation` uses the placeholder token `ThermalTransmittance_Computed` rather than a real Brick class name, so the Brick reverse index of workbook ingestion is not polluted. Following the project convention ("add a line here when adding an observable"), `_DISPLAY_UNIT` in `vocabulary.py` gains `W-PER-M2-K -> "W/(m2.K)"`. Results reach the graph through the existing `AlgorithmResult.scalars` → `sosa:Observation`/`sosa:hasSimpleResult` path (the `result_graph.py` module docstring already said "Scalar results (a U-value, say)..."; this change merely uses it); `result_graph.py` is unchanged.

**What cannot actually run yet:** neither IFC sample in the repository (fzk, samplehouse) has an outdoor AirTemperature sensor — every AirTemperature placement is inside a room. So no `runs/*.yaml` example is added; the adapter/task docstrings give the full shape of `algo_params`, and a real run only needs `wall_element_id`/`indoor_placement_id`/`outdoor_placement_id` replaced with values from an actual dataset.

**`spo catalog` CLI completed — review pointed out that `catalog.py` had been added but never wired into `run.py`, an existing gap.** `catalog.py` only ever had the two functions `generate()`/`write()`, no `if __name__ == "__main__"`, and "catalog" never appeared in `run.py` — so `spo catalog --update` did not actually run (the 2 Sep entry said a CLI had been added, but the wiring was unfinished). Now `cmd_catalog` follows the same pattern as `cmd_tasks`/`cmd_init` (without `--update` it prints to stdout, with `--update` it writes `docs/spo-concept-catalog.md`), with the matching `sub.add_parser("catalog", ...)`. Verified on the command line: `uv run spo catalog` (prints), `uv run spo catalog --update` (writes the file), and the `catalog` subcommand shows in `uv run spo --help`.

**About `spov:ThermalTransmittance` — not a duplicate concept.** The A2 change above created no new `ThermalTransmittance` concept; the TTL has only ever had one `spov:ThermalTransmittance a skos:Concept` declaration (under `PropertyKindScheme`, since 20 Aug). This change only added a few triples about the *same* IRI elsewhere in the file (`skos:inScheme spov:ObservableScheme` and others). In RDF, triples with the same subject merge into one resource wherever they are written in a file, so no second concept arises. Confirmed with rdflib by counting the triples about `spov:ThermalTransmittance` (10, with `skos:inScheme` twice, pointing to `PropertyKindScheme` and `ObservableScheme`) and the distinct resources whose `skos:prefLabel` contains "thermal transmittance" (1); details in the corresponding conversation record.

**The scheme above is reversed; `spov` stays untouched (after review, corrected the same day).** The review rejected the approach itself, not only the technical "is it a duplicate concept" question: no algorithm output should add or extend a concept in spov because it is computed (not even by adding a scheme membership to an existing concept). The distinction "computed, not measured" belongs where the algorithm's output graph is generated, and the simplest way is **not to state it explicitly** — a graph produced by an algorithm is derived by default and needs no special mark. Accordingly the change to `data/raw/spo-voc.ttl` is reverted (`spov:ThermalTransmittance` is again declared only under `PropertyKindScheme`; the `ObservableScheme` part is back to the three concepts CO2Concentration/AirTemperature/RelativeHumidity; the `editorialNote` is back to the v0.7 text), and the check is relaxed in code instead: the new `vocabulary.resolve_output_observable(token)` tries `resolve()` (ObservableScheme) first, then falls back to `resolve_fabric_property()` (PropertyKindScheme), and fails only when neither knows the token. `task_registry.py`'s `__post_init__` and the place in `result_graph.py` that labels `sosa:ObservableProperty` both use the new function. `output_observable` can therefore point to any existing concept (Observable or PropertyKind) without that concept needing an extra `ObservableScheme` membership. "This is derived" is expressed entirely by structure that already exists, with nothing added: `result_graph.py` already writes each run's results into the run's own named graph and links it via `prov:wasGeneratedBy` to the run's `prov:Activity` — which is exactly the effect of the second option ("graphs generated by algorithms are derived by default; do not express the classification explicitly"), obtained for free. The `_DISPLAY_UNIT["W-PER-M2-K"]` added in `vocabulary.py` for the previous TTL change is reverted too (no ObservableScheme concept uses it any more; it would be dead code). The description of the `output_observable` field in `schemas/calibration-task-1.0.json` now describes the new two-scheme resolution rule. `docs/spo-concept-catalog.md` is regenerated with the fixed `spo catalog --update`: `ThermalTransmittance` disappears from the Observable properties table and stays only in the Fabric properties table, as before the A2 change. The "RESOLVED" note on "A2 result representation" in the internal design notes is rewritten to describe this new scheme, and the statements about the dual scheme membership and TTL v0.8 are removed.

**New/changed files (final state of this entry, including the later corrections):**
- `algorithms_external/a2_uvalue_calc.py` (new)
- `src/spo/algorithms/a2_uvalue_adapter.py` (new)
- `tasks/a2-uvalue.json` (+module/adapter/output_observable/output_unit/params_schema, notes updated)
- `data/raw/spo-voc.ttl` (unchanged — the ObservableScheme membership added earlier is reverted, back to its state before this entry)
- `src/spo/vocabulary.py` (new `resolve_output_observable()`; the earlier `_DISPLAY_UNIT["W-PER-M2-K"]` reverted)
- `src/spo/tasks/task_registry.py` (`output_observable` check now uses `vocabulary.resolve_output_observable()`)
- `src/spo/writeback/result_graph.py` (`sosa:ObservableProperty` label lookup now uses `vocabulary.resolve_output_observable()`)
- `schemas/calibration-task-1.0.json` (`output_observable` field description updated to the two-scheme resolution rule)
- `tests/test_contract_and_algorithm.py` (`test_no_adapter_for_a_declared_but_unimplemented_task` rewritten as the synthetic `test_no_adapter_for_a_task_without_one`, independent of a2's state; 7 new A2 tests, all on hand-written synthetic views, independent of the outdoor sensor that no real dataset has)
- `docs/spo-concept-catalog.md` (regenerated with the fixed `spo catalog --update`; ThermalTransmittance again appears only in the Fabric properties table)
- the internal design notes (A2 adapter moved from "deferred" to "done"; the "RESOLVED" note on the A2 result representation rewritten for the new scheme)
- `src/spo/run.py` (+`cmd_catalog` + `catalog` subcommand registration, fixing `spo catalog --update`, which did not actually run)

**Verification (cloud sandbox, separate venv, `UV_PROJECT_ENVIRONMENT` pointing to a non-synced path, psycopg2 skipped):** a baseline run before the change — `pytest --ignore=tests/test_ingest_sensors.py`: 99 passed + 1 pre-existing failure (`test_output_observable_validated_at_load` refers to the non-existent module `spo.observables`, which should be `spo.vocabulary`; unrelated to this change, left alone) + 1 xfailed; `test_ingest_sensors.py` already fails at collection because of the same leftover `spo.observables` reference, also left alone. After the change, run the same way: 106 passed, the same pre-existing failure unchanged, no new failures. `pyflakes` is clean on the three new/changed files (the only pyflakes note in `test_contract_and_algorithm.py` is in the unchanged `test_incomplete_algorithm_fields_rejected`, unrelated to this change). Checked by hand that `vocabulary.resolve('ThermalTransmittance')` and `vocabulary.resolve_fabric_property('ThermalTransmittance')` both work with the dual membership; `algorithms.get('a2-uvalue')` returns the adapter module. After completing the `spo catalog` CLI, the same suite again: still 106 passed, the same pre-existing failure, no new failures; `pyflakes` is clean on `run.py` (its two existing f-string notes are in the unchanged `cmd_tasks`, unrelated to this change).

## 2026-09-02 — Unified concept source: the observable vocabulary moves into spo-voc.ttl; fabric property validation; concept catalog generation

**Ontology spo-voc.ttl 0.7** — `spo-voc.ttl` becomes the single source of every concept vocabulary in the pipeline.

Design document: `docs/design-note-unified-concept-source.md`.

**ObservableScheme moves into the TTL.** The three observable concepts (CO2Concentration, AirTemperature, RelativeHumidity) move from `schemas/observables-1.0.json` into `spo-voc.ttl` as `skos:Concept`s of `spov:ObservableScheme`. Each carries `skos:prefLabel`, `skos:definition`, `qudt:hasUnit` and `skos:notation` (the local name of the Brick sensor class, e.g. `CO2_Sensor`). `skos:notation` is semantically right — it is an external classification code, not `skos:exactMatch` (CO₂ concentration ≠ CO₂ sensor).

**PropertyKindScheme / PlacementDistanceTypeScheme gain `qudt:hasUnit`.** The 10 leaf concepts of PropertyKindScheme and the 5 concepts of PlacementDistanceTypeScheme each get their canonical QUDT unit.

**`observables.py` refactored.** Instead of loading JSON, it queries the ObservableScheme of `spo-voc.ttl` with rdflib SPARQL. The public API is unchanged (`resolve()`, `from_brick_class()`, `brick_iri()`, `unit_iri()`, `normalise_unit()`, `OBSERVABLES`, `BRICK_NS`, `QUDT_UNIT_NS`). The Brick reverse index is built automatically from `skos:notation`. `IFC_PREDEFINED_TYPE` stays an empty dict (forward compatibility). The `_DISPLAY_UNIT` dict stays for backward compatibility — algorithms see "ppm", not "PPM". Adding an observable now only takes an edit to `spo-voc.ttl` (plus a `_DISPLAY_UNIT` mapping when the QUDT local name is not a natural lower-case display string).

**New `fabric_properties.py`.** Loads the concepts of the TTL's PropertyKindScheme and offers the validation API `resolve(token)`.

**`task_registry.py` validates fabric properties.** `__post_init__` calls `fabric_properties.resolve()` on every token of `requires_fabric_properties` — those tokens were not validated at all before. Validation of `requires_observables` takes effect automatically now that `observables.py` loads from the TTL.

**New `catalog.py` + CLI `spo catalog [--update]`.** Generates `docs/spo-concept-catalog.md` from the TTL's four ConceptSchemes: token, label, definition, unit and notation, one section per scheme. Without `--update` it prints to stdout; with `--update` it writes the file. The first version is generated (22 concepts).

**Archived.** `schemas/observables-1.0.json` and `schemas/observables-schema-1.0.json` move to `archive/`. References to the JSON in the `algorithm_adapter_template.py` docstring now name `spo-voc.ttl`.

**New/changed files:**
- `src/spo/observables.py` (replaced as a whole)
- `src/spo/fabric_properties.py` (new)
- `src/spo/catalog.py` (new)
- `src/spo/paths.py` (+`DOCS`)
- `src/spo/tasks/task_registry.py` (+fabric property validation)
- `src/spo/run.py` (+`spo catalog` subcommand)
- `src/spo/algorithms/algorithm_adapter_template.py` (docstring updated)
- `docs/design-note-unified-concept-source.md` (design document)
- `docs/spo-concept-catalog.md` (generated concept catalog)
- `data/raw/spo-voc.ttl` (v0.7: +ObservableScheme, +qudt:hasUnit)

**Verification (cloud sandbox):** `observables.py` loads 3 observables, the reverse index is correct, and `normalise_unit` gives all five verdicts correctly; `fabric_properties.py` loads 14 concepts and a2-uvalue's three tokens validate; `catalog.py` generates 6459 bytes of Markdown with all four schemes; API compatibility checked one by one for all 6 consumers.

## 2026-09-01 — Viewer shows PlacementDistance; REC→BEO naming fixed in the viewer; `spo enrich` gets its wall-geometry input

**build_viewer 0.3.0** — the viewer reads the derived graph for the first time.

- `build()` gains a `derived_ttl` parameter; by default it finds `*-{label}-abox-derived.ttl` and parses it together with the asserted graph into one rdflib Graph. Until now the viewer parsed only the asserted TTL, so none of the output of `derive_computed` (`spo:inZone`, `spo:onElement`, `spo:PlacementDistance` and others) reached the viewer — a gap that became obvious once C3.5–C6 landed on 31 Aug: the distances were computed but there was nowhere to see them.
- The payload contract gains a `distances[]` field (`viewer-data-1.0` unchanged; the field is additive, not breaking): for every placement carrying `spo:hasPlacementDistance`, the value and unit of its QUDT `quantityValue` blank node (blank nodes are invisible to the generic traversal of entities/triples because they are not URIRefs, so they need a separate lookup), plus an optional `ref` (the reference element, e.g. the curie of the host wall or the nearest opening).
- The fact cards in `viewer_template.html` gain a "Placement Distances" section that renders these values. Not done yet: drawing the distances as lines in the 3D scene (sensor → reference element); the data is already in the payload, the template just does not draw it.
- A naming leftover fixed on the way: the hand-written element colour table `STYLE` in `viewer_template.html` still used `rec:Window`/`rec:Door`/`rec:Roof`/`rec:Slab`/`rec:Wall`, the only place the REC→BEO migration (completed around 26 Aug, see assumption L3 there) missed; it now uses `beo:*` throughout.
- **A hidden bug in `spo run.py cmd_enrich` fixed on the way:** `enrich_graph.enrich()` has long accepted an `inventory_path` argument to run the C3.5–C6 wall-geometry measures, and the standalone CLI `python -m spo.enrich.enrich_graph` finds that file in its own `main()`, but the orchestration functions `cmd_enrich`/`cmd_all` in `spo.run` never passed it — so anyone running the full pipeline through `spo enrich`/`spo run` silently got no C3.5–C6, even with a complete inventory. `cmd_enrich` now takes `--inventory` (default: the newest inventory of that label) and passes it to `enrich()`; `cmd_all` is updated to match.

**Verification:** `Test the new functions with the fzk haus` (committed the same day) reran the full pipeline on the FZK data; the outputs are the new files with the 20260831 prefix under `data/interim/` and `data/processed/`.

**Known side product:** this commit adds a `.ifc.bak` backup next to `data/raw/AC20-FZK-Haus-Sensor.ifc`, and the `.ifc` itself changes by 2 lines (presumably a header timestamp from some tool rerun). Unrelated to the viewer change; its origin was not investigated.

## 2026-08-31 — C3.5–C6 wall-relation measures implemented; C3 precision fixed

**enrich_graph 0.3.0** — four new rules + one fix.

**Phase 1: wall geometry in parse_ifc** (schema `inventory-1.7`)
- New `_wall_geometry(e)`: extracts from an IfcWall its axis (unit vector along the wall), normal (outward normal), endpoints (world coordinates of the centre-line ends) and thickness, with a three-strategy chain: A = IfcExtrudedAreaSolid / B = Axis representation / C = MaterialLayer fallback.
- New `_opening_in_wall_position()`: computes an opening's projected position on its host wall (opening_offset, opening_width, opening_edge_positions [left_u, right_u]).
- Entity records gain the fields `wall_axis`, `wall_normal`, `wall_endpoints`, `wall_thickness`; fill records gain the opening-position fields.

**Phase 2: wall-local coordinate functions in geometry.py**
- New `WallGeom` namedtuple and `load_wall_geoms(inventory_path)`.
- `project_to_wall_local(point_2d, wall)` → (u, v) wall-local coordinates.
- `point_to_wall_normal_dist()`, `along_wall_to_edge()`, `along_wall_to_corner()`, `walls_share_endpoint()`.

**Phase 3: new rules in derive_computed**
- **C3 fix**: `HorizontalEuclidean` now uses the horizontal 2-D distance (Z component dropped), instead of the previous 3-D distance.
- **C3.5 host-wall inference**: a wall within a normal distance ≤ 0.1 m → `spo:onElement`. This makes L1 (`atInterface`), L2 (`Platform/hosts`) and L3 (`mountedOn`) take effect for IFC-path sensors for the first time.
- **C4 `AlongWallToEdge`**: distance along the wall from the sensor to the nearest opening edge on its host wall.
- **C5 `AlongWallToCorner`**: distance along the wall from the sensor to the nearest corner of its host wall.
- **C6 `NormalDistance`**: normal distance from the sensor to openings on walls other than its host.
- `derive()` gains an `inventory_path` keyword argument; `enrich_graph.enrich()` gains it too and finds the inventory file automatically.

**Phase 4: tests**
- New `test_geometry.py`: 21 unit tests for the WallGeom functions.
- `test_graph_and_enrich.py` gains C3.5/C4/C5/C6 integration tests + a provenance check over every `PlacementDistance`.

**Note**: C4–C6 need `parse_ifc` to be rerun to produce an inventory with wall geometry; when an existing inventory has no `wall_axis` and similar fields, C3.5–C6 skip gracefully.

## 2026-08-29 — Ontology 0.6.0: `PlacementDistance` replaces `DerivedSpatialMeasure`; new `FunctionalZone`; SPOV vocabulary extended

> _Written after the fact (30 Aug 2026). Reconstructed from commit `11b696c` and the ontology's own `skos:changeNote`, not written at the time by the person who made the change; the rationale states only what the changeNote itself supports and leaves the rest blank._

The ontology goes from 0.5.0 (draft) to **0.6.0 (draft)**, `spo-voc.ttl` from 0.5 to **0.6**. The change is all "rename + add concepts", with no new modelling decision. The ontology's changeNote says: "class names describe what-it-is, not how-it-was-produced; provenance is in named graphs". A class name should not carry a prefix such as "Derived" that describes how it was produced; provenance already belongs in the named graphs and need not be repeated in the class name.

**Renames:**

| Old | New |
|---|---|
| `spo:DerivedSpatialMeasure` (class) | `spo:PlacementDistance` |
| `spo:hasSpatialMeasure` | `spo:hasPlacementDistance` |
| `spo:hasSpatialMeasureType` | `spo:hasDistanceType` |
| `spo:DerivedZone` (class) | `spo:FunctionalZone` |
| `spov:SpatialMeasureTypeScheme` | `spov:PlacementDistanceTypeScheme` (the 5 concept names are unchanged: AlongWallToEdge / AlongWallToCorner / NormalDistance / HorizontalEuclidean / HeightAboveFloor) |

The abbreviation prefixes of the two classes in `naming_convention.KINDS` (`dsm`, `dz`) are unchanged; only the keys follow the class names, so IRI segments already minted are unaffected. The code follows in `derive_computed.py` (rules C2/C3 now emit `hasPlacementDistance`/`PlacementDistance`/`hasDistanceType`), `build_abox.py`, `naming_convention.py`, `ingest_sensors.py`, `view_builder.py` (SPARQL paths) and `spo-shacl.ttl` (Rule 4 → `PlacementDistanceShape`, Rule 5 → `FunctionalZoneShape`). **Breaking**: a consumer reading the old IRIs or predicate names finds nothing.

**New:**
- `spo:SpaceProperty` (`rdfs:subClassOf ssn:Property`), next to `spo:ElementProperty`, gives room/space-level properties (volume, floor area) a home instead of forcing them into element properties.
- `spo:hasFunctionalZoneType` (domain `FunctionalZone`, range `skos:Concept`), with `spov:FunctionalZoneTypeScheme` and three seed concepts: `ThermalZone`, `OccupancyZone`, `SolarExposureZone` — the hooks the candidate rule families in `README.md` "Spatial-reasoning enrichment rules" (occupancy-layer / solar-exposure / heating-circuit) are meant to use. For now they are only TBox/SHACL declarations; no enrich rule produces them. SHACL Rule 5 gains a constraint: a `FunctionalZone` has exactly one `hasFunctionalZoneType`.
- The domain of `spo:hasPropertyKind` / `spo:hasPropertyState` is **generalised** from `spo:ElementProperty` to `ssn:Property`, so `SpaceProperty` can reuse them without declaring same-named properties again.
- `spov:PropertyKindScheme` changes from a flat list to a broader/narrower hierarchy: three new top concepts `GeometricProperty`/`ThermalProperty`/`ClassificationProperty`; the four old leaf concepts (ThermalTransmittance/Thickness/Area/ConstructionType) move under their top concept; and six new leaf concepts are added (Volume, Length, Height, Orientation, ThermalConductivity, ThermalResistance, SpecificHeatCapacity) — placeholders for `SpaceProperty`/A2 later; no code produces them yet.

**Verification:** during the documentation check on 30 Aug, `uv run pytest` rerun in a clean environment: 94 passed + 1 xfail, the same as before the change. The suite asserts on no old class or predicate name as a string, so the change is "transparent" to the tests — which also shows that the tests cover ontology class renames only indirectly (through graph-structure queries, not by IRI name).

**Known leftovers (not handled here):**
- The "Sensor distance to envelope and openings" section of `README.md` (the 24 Aug design decision document) still uses the renamed old terms `spo:DerivedSpatialMeasure`/`spo:hasSpatialMeasure`/`spo:hasSpatialMeasureType` throughout, and likewise the `spo:DerivedZone` mentioned in "Spatial-reasoning enrichment rules" under "Next steps" — neither has been updated for this rename yet.
- The three concepts of `FunctionalZoneTypeScheme` and `hasFunctionalZoneType` exist only as TBox/SHACL declarations; no rule in `derive_computed.py`/`derive_logical.py` produces `FunctionalZone` instances. This is purely forward-looking modelling.

## 2026-08-27 — Observable vocabulary externalised: `schemas/observables-1.0.json`

> _Written after the fact (30 Aug 2026). Reconstructed from commit `a82bb33`, not written at the time by the person who made the change._

The `OBSERVABLES` dict hard-coded in `spo.observables` (the three entries CO2Concentration/AirTemperature/RelativeHumidity) and the `IFC_PREDEFINED_TYPE` reverse lookup move into a separate `schemas/observables-1.0.json`, validated by `schemas/observables-schema-1.0.json` (`jsonschema.validate`, run once at import, so a validation failure stops at import time instead of halfway through a run). `observables.py` becomes a pure loader: `_load()` reads and validates the JSON and splits it into `(OBSERVABLES, BRICK_NS, BRICK_VERSION)`; `IFC_PREDEFINED_TYPE` is built backwards from each observable's `ifc_predefined_types` field instead of being a separately maintained table — the two tables used to be written separately, so changing one and forgetting the other was easy. The external API (`resolve()` and others) is unchanged; only the "registry rule" in error messages now points to `schemas/observables-1.0.json` instead of `spo.observables.OBSERVABLES`.

New `docs/design-note-input-vocabulary.md` (138 lines) records the design trade-offs of the externalisation; the "Observable registry: keep in Python or externalise to JSON?" item under "Next steps" in `README.md` is marked "resolved 27 Aug 2026" and summarises this change, so it is not repeated here.

**Verification:** during the documentation check on 30 Aug, `uv run pytest` rerun: 94 passed + 1 xfail.

## 2026-08-27 — Simpler algorithm integration: `params_schema` moves into `tasks/*.json`; adapters are discovered automatically

> _Written after the fact (30 Aug 2026). Reconstructed from commit `de69de8`, not written at the time by the person who made the change._

One day after ADR-007 (see the next entry, 26 Aug) landed, the last place in algorithm integration that needed "changes on both sides" is removed: the module-level `PARAMS_SCHEMA` constant of `a1_co2_adapter.py` (together with `TASK_ID`/`ALGORITHM`/`OBSERVED_PROPERTY`/`UNIT`) is deleted as a whole, and `params_schema` becomes a field of `tasks/a1-co2.json`, next to `module`/`adapter`/`output_observable`/`output_unit`, which moved into the JSON on 13 Aug — all of an algorithm's metadata now lives in one place: the task's JSON file. `schemas/calibration-task-1.0.json` gains the type declarations of these four fields and a `dependentRequired`: `module`/`adapter`/`output_observable`/`output_unit` are given all together or not at all, and `params_schema` is independently optional.

**Code changes:**
- The signature of `AlgorithmAdapter.run()` changes from `run(view, **params)` to `run(view, task, **params)` — the adapter reads its metadata (`task.algorithm_module`, `task.output_observable`, …) from the `task` object the framework passes in, instead of module-level constants.
- `validate_params(adapter, params)` becomes `validate_params(task, params)`, validating against `task.params_schema` instead of `getattr(adapter, "PARAMS_SCHEMA", None)`.
- `spo.algorithms.__init__.get(task_id)` no longer looks up a hand-written `ADAPTER_MODULES` dict; it checks `task.has_algorithm`/`task.algorithm_adapter` in `task_registry.TASKS_REGISTRY` — a task whose JSON does not give all four of `module`/`adapter`/`output_observable`/`output_unit` simply "has no adapter yet" (the current state of `a2-uvalue`), with no need to declare "does this task have an algorithm" in two places.
- `algorithm_adapter_template.py` is slimmed down (264 lines changed), dropping the step that told people to "edit `cmd_algo`".

**Why now:** ADR-007's original plan (steps 2–3 of `adr-run-config.md`) had the adapter module export a `PARAMS_SCHEMA` constant itself. During implementation this turned out to contradict the settled principle that "all of a task's metadata lives in its JSON" (the two task externalisations of 13 Aug and 27 Aug) — with the schema in two places (one in the adapter, one in the task JSON), sooner or later someone would change only one. `adr-run-config.md` records this revision; see the "Implementation note" at the end of that file.

**Verification:** `tests/test_contract_and_algorithm.py`, `tests/test_end_to_end.py` and `tests/test_run_config.py` updated to match; during the documentation check on 30 Aug, `uv run pytest` rerun: 94 passed + 1 xfail.

## 2026-08-26 — ADR-007: a run-config YAML replaces CLI flags (Option A)

**Problem:** every input of `spo run` came in through CLI flags, mixing three kinds of parameters that evolve independently (building inputs, task selection, algorithm parameters). Every new algorithm parameter needed a change to the CLI definition in `run.py` and to the parameter forwarding in `cmd_algo`. The default of `--query-point`, `(9.0, 6.0, 1.2)`, was hard-coded to one building, and extending to multi-point prediction was blocked by `nargs=3`.

**Solution: a run-config YAML file + adapter parameter schemas.**

Three separate concerns:
- `tasks/*.json` — task declarations (maintained by the framework designer)
- `runs/*.yaml` — run configurations (maintained by the user/operator)
- `PARAMS_SCHEMA` — algorithm parameter schemas (maintained by the algorithm developer)

**New files:**
- `schemas/run-config-1.0.json` — the JSON Schema of a run configuration
- `src/spo/run_config.py` — the YAML loader: reading, validation, path resolution, `timeseries` normalisation (string → list), template generator
- `runs/fzk-a1-co2.yaml` — a working example configuration for the FZK reference building
- `tests/test_run_config.py` — unit tests for loading, path resolution and validation errors

**Changed files:**
- `pyproject.toml` — new dependency `pyyaml>=6.0`
- `src/spo/algorithms/base.py` — the `AlgorithmAdapter` Protocol gains an optional `PARAMS_SCHEMA`; new helper `validate_params()`; `AlgorithmResult` supports an optional `target` column (multi-point prediction)
- `src/spo/algorithms/a1_co2_adapter.py` — exports `PARAMS_SCHEMA` (a `query_points` list + `seed`); `run()` accepts `query_points` (plural), calls the external algorithm once per point and concatenates the results; `query_point` (singular) still works for backward compatibility
- `src/spo/algorithms/algorithm_adapter_template.py` — integration checklist updated: a `PARAMS_SCHEMA` example added, the "edit `cmd_algo`" instruction removed
- `src/spo/writeback/result_graph.py` — multi-target support: when the series has a `target` column, one `sosa:ObservationCollection` is generated per target; `store_series` stores each target separately
- `src/spo/run.py` — two modes: `spo run config.yaml` (preferred) and `spo run --task T --ifc F` (compatible); `cmd_algo` validates with `validate_params` and passes `**algo_params` through; new `spo tasks [task-id]` (list/details) and `spo init <task-id>` (generates a YAML template)
- `tests/test_contract_and_algorithm.py` — adapted to `query_points` (plural)
- `tests/test_end_to_end.py` — adapted to `query_points` (plural) + the `target` column

**Key invariant:** the framework never inspects `algo_params`. It validates the dict against the schema the adapter declares and passes it on as `**params` to `adapter.run(view, **params)`. A new algorithm parameter = a schema change + an adapter change, with zero edits to `run.py`.

**User workflow:**
```
spo tasks                         # list the available tasks
spo tasks a1-co2                  # task details and parameters
spo init a1-co2                   # generate a YAML template
# edit the YAML: fill in paths and parameters
spo run runs/my-building-a1.yaml  # validate and run
```

**Backward compatibility:** bare CLI flags keep working. Without a config file, `spo run --task a1-co2 --ifc house.ifc` builds an in-memory config dict and behaves exactly as before.

## 2026-08-26 — Second reference building `Ifc4_SampleHouse_Sensor.ifc`; multi-sensor CSV time series; SHACL now loads `spo-voc.ttl` (E6); namespace prefixes unified (L3)

> _Written after the fact (30 Aug 2026). Reconstructed from commits `27207f2`/`0f3b32b`/`c6c3f52` and the `README.md` assumptions table, not written at the time by the person who made the change; E6 and L3 are described in detail in the `README.md` assumptions table and not repeated here._

On the same day, before the ADR-007 run-config work (see the previous entry, from 22:39 that evening), a batch of independent changes:

- **Second reference building.** `data/raw/` gains `Ifc4_SampleHouse_Sensor.ifc` (with sensors, generated by `author_ifc_sensors.py` like `AC20-FZK-Haus-Sensor.ifc`), `SampleHouse_placement.xlsx` (the `sensor_metadata` sheet), and two real single-sensor CSV exports `LR_BMP280_timeseries.csv`/`BR_VEML7700_timeseries.csv`. The aim is to verify CQ-F1 ("new IFC + coordinates → a runnable view, without touching algorithm code") on more than one building instead of on FZK alone — the earlier `rooms.ifc`/`Ifc4_SampleHouse.ifc` had no sensors and could not take the main path, so this is the first second building that really runs through.
- **Multi-sensor CSV time-series input (branch `2-accept-multi-sensor-timeseries-input`).** With the two real CSV files above, the path that merges several time-series files (T9, until now verified only in tests) runs on real data; `ingest_timeseries.py` changes by 84 lines, and several bugs found on the way in `build_abox.py`, `viewer/build_viewer.py`, `enrich/validate.py` and `run.py` are fixed (commit message: "Fix SHACL/CSV/viewer bugs found while wiring up the multi-sensor CSV run").
- **SHACL validation did not load `spo-voc.ttl` (README assumption E6, fixed).** `validate()` gains a `vocab` parameter (default `paths.SPO_VOC`), parsed into the validation graph together with the ontology; `spo validate` / `python -m spo.enrich.validate` gain `--vocab`/`--no-vocab`. Without it, the `rdf:type skos:Concept` triples of SKOS concepts such as `spov:HeightAboveFloor` are not in the validated graph, and any `sh:class skos:Concept` rule (such as Rule 4c2) rejects a value that was never actually wrong.
- **RDF namespace prefixes unified in one place (README assumption L3, fixed).** `spo.graph.namespaces.PREFIXES` gains the two prefixes `prov`/`skos`; `spo.viewer.build_viewer` had its own hand-copied `WELL_KNOWN`/`FORBIDDEN` dictionaries, which missed `beo:` in the REC→BEO migration; it now refers to `namespaces.PREFIXES`/`FORBIDDEN_TOKENS` through aliases and no longer maintains a second copy.

**Verification:** during the documentation check on 30 Aug, `uv run pytest` rerun: 94 passed + 1 xfail.

## 2026-08-24 — Sensor-to-envelope distance model reworked: `RelativePosition` retires in favour of the geometry-derived `DerivedSpatialMeasure` (ontology 0.5.0)

> _Written after the fact (30 Aug 2026). Reconstructed from commits `be6b764`/`3a0a90c` (both 24 Aug 22:31; schema/template/bytecode changes), the version notes of the ontology, vocabulary and SHACL themselves, and the current source code; not written at the time by the person who made the change. The Python source of these changes has no separate commit in git history to compare against — the project was first put under `git init` on 24 Aug at 19:24 (`First commit with a certain level of developing`), and several weeks of earlier development (including most of the code of this entry) went into that single initial commit, so git cannot say which line was written on which day. Dating this to 24 Aug rests on the ontology's `skos:changeNote` ("0.5.0 (24 Aug 2026)"), `spo-voc.ttl` ("v0.5 (24 Aug 2026)") and the scattered `v0.5` version comments in the code corroborating each other, not on git blame._

**Motivation** (already recorded in README "Sensor distance to envelope and openings" §Motivation, not repeated here): the workbook's position columns (x/y/z/frame/ref/direction/distance/distance_type) asked questions users cannot answer — a coordinate in an unknown reference frame, a relative distance to a reference object of the user's choice. The physically meaningful distances can be computed from the IFC geometry the pipeline already has.

**Ontology 0.5.0 (draft):**
- Removed: `spo:RelativePosition` (class) and `spo:hasRelativePosition`/`spo:hasDirection`/`spo:hasDistanceType`/`spo:hasReferenceEntity`.
- New: `spo:DerivedSpatialMeasure` (class; renamed `PlacementDistance` in 0.6.0), `spo:hasSpatialMeasureType` (domain `DerivedSpatialMeasure`, range `skos:Concept`, types from `spov:SpatialMeasureTypeScheme`; renamed `hasDistanceType` in 0.6.0), `spo:hasSpatialMeasure` (`SensorPlacement → DerivedSpatialMeasure`; renamed `hasPlacementDistance` in 0.6.0), `spo:referenceElement` (`DerivedSpatialMeasure → bot:Element`; required for horizontal measures and absent on `HeightAboveFloor`, whose reference surface is the floor of its zone). All five measures follow the two-tier QUDT pattern.

**`spo-voc.ttl`:** removed `DirectionScheme`/`DistanceTypeScheme` (their only consumer, `RelativePosition`, is gone); new `SpatialMeasureTypeScheme` with five seed concepts: `AlongWallToEdge`, `AlongWallToCorner`, `NormalDistance`, `HorizontalEuclidean`, `HeightAboveFloor` (renamed `PlacementDistanceTypeScheme` in 0.6.0, concept names unchanged).

**SHACL:** Rule 1 updated (`hasRelativePosition` → `hasSpatialMeasure`); Rule 4 rewritten as a whole for `DerivedSpatialMeasure` (it was the `RelativePosition` rule) — exactly one QUDT value (4a), the value node has both `numericValue` and `hasUnit` (4b), `prov:wasDerivedFrom` is required (4c), exactly one `hasSpatialMeasureType` (4c2), at most one `referenceElement`, of type `bot:Element` (4d), horizontal measures must have a `referenceElement` (4e), `HeightAboveFloor` must not have one (4f).

**Code:**
- `schemas/sensor-placement-input-1.0.json`: the `point` position group (columns `x`/`y`/`z`/`frame`) and the columns `ref`/`direction`/`distance`/`distance_type` deleted; `zone` is from now on the only position group that can be asserted, and `x-position-groups.derived_kind` simplifies to "zone if a zone is given, otherwise none".
- `placement_template.py`: `TEMPLATE_VERSION` → `0.5.0`.
- `ingest_sensors.py`: `POSITION_PRECEDENCE` simplified to `("point", "zone")` — a `point` can from now on come only from the IFC or an independent measurement, no longer from the workbook; the parsing of `ref`/`direction`/`distance`/`distance_type` deleted entirely.
- `build_abox.py`: the whole block emitting `hasRelativePosition`/`hasDirection`/`hasDistanceType` triples deleted.
- New `enrich/derive_computed.py`, implementing C1 (which `bot:Zone` bounding box a point falls in), C2 (height above floor → `HeightAboveFloor`) and C3 (horizontal Euclidean distance to the nearest opening → `HorizontalEuclidean`, to the **centroid** of the opening's bounding box).

**Known gaps (not handled at the time; still open when found during the 30 Aug documentation check):**
- **C4–C6 not implemented.** The three wall-relation measures `AlongWallToEdge`/`AlongWallToCorner`/`NormalDistance` need wall normals, wall faces and wall endpoints — which `parse_ifc` still does not extract; `derive_computed.py`'s own module docstring lists them as "Future rules".
- **C3 does not fully match the design document.** README "Sensor distance to envelope and openings" describes `HorizontalEuclidean` as "the distance to the nearest point on the opening's projected boundary (not the centroid)", but `derive_computed.py` actually measures to the **centroid** of the opening's bounding box — a simpler placeholder that does not yet do the "nearest point on the boundary segment" the design describes. The README also does not separate "deciding the wall relation" (not implemented) from the current C3's "always measure to the nearest opening, whatever the wall relation" (implemented).
- **README's "Implementation scope (not yet scheduled)" list fell behind.** Of its seven items, five — "remove the workbook position columns", "simplify `ingest_sensors.py`", "remove `RelativePosition` from `build_abox.py`", "add `DerivedSpatialMeasure`/`hasSpatialMeasure`/`referenceElement` to the ontology" and "update SHACL" — were actually done on 24 Aug itself; only "extend `parse_ifc` to extract wall geometry" and "implement the five measures" (strictly, only their C4–C6 part) had not started — so the list, shown as "not yet scheduled" work, did not match the code. Corrected in the README in the same pass (30 Aug).

**Verification:** during the documentation check on 30 Aug, `uv run pytest` rerun: 94 passed + 1 xfail. The suite holds no specific historical evidence for this change (it does not assert old class or predicate names as strings); the description above comes from the current source and the version notes of the ontology, vocabulary and SHACL, not from test output.

## 2026-08-21 — Wall thermal properties enter the graph: `parse_ifc` + `build_abox` v0.8.0

**Problem:** the FZK-Haus IFC file already contains `Pset_WallCommon.ThermalTransmittance` and an `IfcMaterialLayerSet` (on all 13 walls), but the pipeline never read them — the U-value and thickness A2 needs were not in the graph.

**`parse_ifc` v0.8.0 (inventory-1.5): two new extractors.**
- `_pset_float(element, pset_name, prop_name)` — a generic numeric property reader handling the `wrappedValue` of any `IfcPropertySingleValue`.
- `_material_layers(element, scale)` — extracts the `IfcMaterialLayerSet` from `IfcRelAssociatesMaterial`, handling both `IfcMaterialLayerSetUsage` and a directly associated `IfcMaterialLayerSet`.

Each wall's `entity_record()` gains two fields:
- `thermal_transmittance`: `float | None`, unit W/(m²·K)
- `material_layers`: `list[{name, material, thickness_m}] | None`

Measured on FZK-Haus: 5 internal walls U = 1.5 / d = 0.24 m (one layer of Leichtbeton); 4 + 4 external walls U = 0.4 / d = 0.3 m (one layer of Leichtbeton). `IsExternal` is always None for walls (this file has that property only on `Pset_BeamCommon` / `Pset_StairCommon`) — v0.7's `is_external` field has always been empty for walls; not introduced by this change.

**`build_abox` v0.8.0: wall thermal triples (OPM pattern).** Each scalar property is a reified `spo:ElementProperty` attached to the wall node through `ssn:hasProperty`; values follow the two-tier QUDT pattern (`qudt:quantityValue` → `qudt:QuantityValue` + `qudt:numericValue` + `qudt:hasUnit`); `prov:wasDerivedFrom` names the IFC source pset/qto. This follows the convention in the internal design notes §Geometric Measures: "Thing-intrinsic = `ssn:hasProperty` props module, OPM property-state".

Two properties are emitted for now:
- `ThermalTransmittance` (`unit:W-PER-M2-K`, from `Pset_WallCommon.ThermalTransmittance`)
- `Width` (`unit:M`, from the `IfcMaterialLayerSet`, the sum of the layers' `LayerThickness`)

Material layers are extracted by `parse_ifc` but **not put into the graph** — how to express a structured layer composition waits until the TBox is stable. `Decimal(str(...))` is used as for `trueNorthRotation`, so no SHACL datatype problem arises.

**Verification (cloud sandbox):** a simulated 2-wall test produces 38 triples (2 ElementProperties per wall × 7 triples each + 3 type/label triples); the Turtle serialisation is correct.

**Side product:** `FZK-Haus-Buero-Thermal.ifc` was generated before it turned out that the original file already had the data; it is committed to `data/raw/` and can be deleted.

**Ontology still to add:** the class `spo:ElementProperty` has no TBox declaration yet — the ABox goes first, and the declaration follows with the next ontology version. `ssn:hasProperty`, `qudt:quantityValue`, `qudt:numericValue` and `qudt:hasUnit` are all reused terms of existing vocabularies (the 0.3.3 changeNote already records that the QUDT terms lack harvested declarations).

## 2026-08-20 — Frame anchor derived automatically: the anchor and true north are read from the IFC; `--frame-anchor` becomes a fallback

The direction recorded on 6 Aug and the evidence measured on 17 Aug land here. **The `POINT (8.4304 49.0915)` in the README was in use for two months, while the file itself says `POINT (8.436539 49.100435)` — about 1.09 km apart.** No check could have found it: SHACL rule 3b only requires "an anchor" and does not ask whether it is right; the only thing that knew the answer was the file itself, and nobody had asked it.

**`parse_ifc` v0.6.0 (inventory-1.3): new `meta.georeference`.** The two facts are read together, **both derived or neither** (decided 17 Aug): a "geodetic reference" with a translation but no orientation is half a reference, and the missing half gets silently guessed downstream.

- **Anchor**: `IfcSite.RefLatitude/RefLongitude`, converted to decimal degrees by `decimal_degrees()`. IFC's `IfcCompoundPlaneAngleMeasure` gives **every component** of a negative angle a minus sign, so the sign comes from "is any component negative", not from the first component — reading `(-8, 26, 11)` as `-8 + 26/60 + 11/3600` would move the point to the other side of its meridian, almost a degree off. FZK is east and north, so a mistake here would not show today, which is exactly why it has to be right now.
- **Orientation**: `IfcGeometricRepresentationContext.TrueNorth` (a 2D direction) → `atan2(dx, dy)`, the angle "clockwise from the +Y axis to true north", in [0, 360). FZK = **50.0°**, matching the hand calculation of the 17th; IFC defines a missing TrueNorth as "+Y is north", so **reading a missing one as 0.0 follows the standard, it is not a guess**. The synthetic fixture (`sensor-fixture.ifc`, no TrueNorth) covers exactly this branch.
- **Two preconditions, checked rather than assumed**: `WorldCoordinateSystem` is the identity, and `IfcSite.ObjectPlacement` is the identity. Otherwise the latitude/longitude refer to the site or to some offset origin, not to the world origin every other stage actually measures from — using them directly would be a quiet lie. Both hold for FZK (`#59` / `#114` are both the identity), which is asserted. The note of the 17th, "`get_local_placement` ignores `WorldCoordinateSystem`", is closed this way: not by applying it, but by refusing to derive, with a reason, when it is not the identity.
- **Room left for precedence**: `IfcMapConversion` > `IfcSite.Ref*` > nothing. **The MapConversion branch is detected, not implemented** (decided 20 Aug): none of the three datasets has a MapConversion, so no real file could falsify an implementation, and the prerequisite decision from the 6 Aug note — "how to tell a measured MapConversion from template zeros" — is still open. When one is detected, it is recorded in `notes` and **derivation from IfcSite stops**: falling back to a lower-precedence source while a higher one is present but unreadable would mean pretending it is not there.
- When nothing can be derived, no exception is raised; **why** goes into `georeference.notes`: no Model context, several of them, no IfcSite, several of them, IfcSite without latitude/longitude, a non-identity placement… each can be asked about afterwards. `RefElevation` (FZK = 110 m) is recorded too but **not put into the anchor WKT**: the anchor stays two-dimensional, with no CRS claim about an elevation that has no consumer yet.

**`ingest_sensors` v0.4.0: `--frame-anchor` goes from "the only path" to "a fallback when the file cannot answer" (decided 20 Aug).** When the file states it, the file's value is used, and a CLI value passed alongside is **ignored with a warning** (`cli-anchor-ignored`, both values recorded) rather than overriding it. The original plan (6 Aug note) had user > derived; this reverses exactly that: letting the hand-typed value win means letting those 1.09 km keep winning. The parameter stays, because a file with neither a MapConversion nor IfcSite latitude/longitude will turn up sooner or later (a real building's IFC may well be like that), and anchors are still not invented then. New assumption **S16**.

**Output contract `sensor-placement-3.0` (breaking; only `meta.frames` changes).** `axis_convention` deleted; `true_north_rotation_deg` and `anchor_source` added. That free-text field mixed three unrelated things: handedness and z-up (fixed by IFC for every file, and never read back), the length unit (already stated by `spo:frameLengthUnit`), and **orientation** — and the example in its own documentation, `'x-north'`, was **false** for this project's test building. `anchor_source` answers CQ-G3 (has this anchor actually been verified?), with the values `ifc-map-conversion` / `ifc-site-ref-lat-long` / `user-supplied` / null; the `georeferenced` level of `anchor_status` finally has something to hold.

**Ontology 0.3.4 (breaking) + SHACL rule 3b.** `spo:axisConvention` deleted; `spo:trueNorthRotation` added (`xsd:decimal`, domain `spo:LocalReferenceFrame`, with the full sign convention in its comment). Rule 3b changes from "must have an axisConvention string" to "must have exactly one `trueNorthRotation`, in [0, 360)". **No default of 0**: a frame with no IFC behind it cannot say which way it faces; 0 would be a claim, not a default, and a red rule is better than one more false fact in the graph. 500 → **501** triples (0.3.3's changeNote says 499; measured before the change it was 500; the difference was not traced; both counts measured).

**A trap only SHACL can see, pinned down on the way.** `Literal(50.0, datatype=XSD.decimal)` and `Literal(Decimal("50.0"))` **serialise byte for byte the same**, but the former is still a float inside, and `sh:datatype xsd:decimal` rejects it — no difference shows in a TTL diff, and rule 3b fails as soon as it is added. `build_abox` now uses `Decimal(str(...))`, and `test_the_frame_in_the_graph_satisfies_shacl_rule_3b` is added: **the test suite never ran SHACL before** (validation is a CLI stage), so rules of this kind could stay green all the way to `spo validate`. Note: the distance values of `build_abox` and the `qudt:numericValue` of `derive_computed` are still written as floats; no shape checks their type today, so this is no regression — but the moment rule 4 gains an `sh:datatype`, the same trap returns. **Not changed, only recorded.**

**Tests.** `ANCHOR` in conftest keeps the **wrong** value, with the reason noted: it is now material for a negative assertion — if it is ever actually used, the precedence rule is broken. 4 new tests: anchor/true north/the two identity preconditions read from the real IFC (the only test that deliberately hard-codes its expected values, because those two numbers are exactly what this change guards against regressing), the IFC wins over the command line, a silent IFC falls back to the CLI with true north still read as 0.0, and rule 3b. `test_anchorless_point_run_is_refused` keeps its meaning (no inventory + no CLI value is still refused); its wording now says which case it guards.

**Verification** (run in the cloud sandbox, not on Windows; rerun locally): `parse` → `sensors` → `abox` → `validate` all pass, **asserted still 1192 triples** (one `axisConvention` gone, one `trueNorthRotation` added, net zero), the frame node carries `spo:trueNorthRotation "50.0"^^xsd:decimal`, `conforms=True`; `ladder {'point': 10, 'zone': 1}` and 11 placements / 33 channels match the 17 Aug baseline. Tests: 54 passed + 18 skipped (session fixtures lacking meshes/view outputs) + 5 viewer cases erroring in setup for lack of a meshes file — **all missing files in the sandbox, not code problems**; they should recover on a machine with `data/interim/*-meshes*.json`.

**Required rerun order, or misleading failures follow: `spo parse` first.** An old inventory has no `georeference`; the frame's `true_north_rotation_deg` is then null → `build_abox` writes no such triple → rule 3b fails. The two tests depending on it `skip` and say plainly "inventory predates parser 0.6.0 — re-run `spo parse`", instead of failing red and sending people the wrong way.

**A documentation drift fixed on the way.** Two places in the README still said "tasks are declared in `spo/tasks/task_registry.py`" (§Quick start and step 1 of §Adding an algorithm), while since 13 Aug a task is `tasks/<task-id>.json`, validated by `schemas/calibration-task-1.0.json`, and `task_registry.py` only scans the folder — CQ-F4 claims "adding a task needs no Python change", yet the README's first step taught people to change Python. Fixed; `tasks/` and `calibration-task-1.0.json` added to the repository layout, and the test count updated from 73 to 77.

**Change logs merged into one place (20 Aug).** The README used to have its own §Changelog, duplicating this file on 16 Jul, 19 Jul and 11 Aug, while the five entries of 5–6 Aug existed **only** in the README. Compared entry by entry, there is **no factual conflict** — 1204 asserted / 190 derived / 68 tests / `conforms=True` agree on both sides — the differences are only in coverage: the README side is longer (rejected options, the three machine guards, the N9/N10 risks, smp being in millimetres, the viewer embedding by default, …), and this file's side is shorter but has things the README does not (assumptions N9–N11 and the retirement of N7, `pyproject.toml` + `uv.lock`). Resolution: the union goes into this file, with numbers and paths copied verbatim and the wording unified; README §Changelog keeps a single sentence pointing here. In the 5 Aug entry, "`--frame-anchor` becomes required for point placements" is marked on the spot as reversed today, so nobody takes it for the current state. Likewise, the list in the README quick start explaining the triple-count changes is reduced to one sentence plus a pointer — it repeated exactly the 13 Aug and 17 Aug entries. **The same thing recorded in two places will sooner or later be updated in only one.**

**A correction, so this is not investigated again: the "registry rule" wording in `observables.py` is fine.** The 17 Aug entry's note that "the two registries no longer say the same thing" is easily read as inconsistent wording — in fact "registry rule" has always meant the rule of the **observable** registry, used consistently in `observables.py`, the comment at `task_registry.py:62` and `calibration-task-1.0.json`. What actually changed then was only the rejection message of the **task** registry (now "drop a JSON file into `tasks/`"), a different rule of a different registry, which should never have shared the wording. **No change needed.**

**Open decisions / known gaps:**
- The rule for telling a measured `IfcMapConversion` from template-default zeros is still open; the branch is a placeholder.
- A run through the workbook without an IFC gets no true north → its graph fails rule 3b. This is deliberate (S16), but if there turns out to be another IFC-less consumer besides `spo check-placements`, it needs to be discussed again.
- `anchor_elevation_m` is recorded but has no consumer and no ontology property; it waits until a task needs outdoor environmental context (the deferral trigger set on 6 Aug is unchanged).

## 2026-08-17 — Sensor positions move to the IFC path: `AC20-FZK-Haus-Sensor.ifc` + merging the two sources by fact

Decision (same day): stop filling in sensor coordinates in Excel; positions come from the IFC, while `sensor_metadata` stays in the workbook, because the IFC cannot know the column names of a measurement export. The measured evidence behind the decision is in the internal design notes — FZK-Haus's true north is **50°** off the model axis (`TrueNorth = (0.766044, 0.642788) = cos/sin 40°`), which makes any on-site convention such as "the north-east corner is the origin" unusable: project north cannot be seen on site, and the room walls do not run due north–south along true north at all.

**New tool `tools/author_ifc_sensors.py` v0.1.0.** Writes the sensors of a filled-in workbook as `IfcSensor` entities, producing `data/raw/AC20-FZK-Haus-Sensor.ifc` (the original file has 0 sensor candidates; until now the IFC path could only be tested on a synthetic three-entity fixture). It is also the **writing end** of the planned viewer plug-in: the plug-in's job is "the user clicks → a placed IfcSensor exists", and the only difference from this tool is where the coordinates come from.

Key design: the GlobalId is **derived** from a hash of `(IfcProject.GlobalId, sensor_id)`, not random, so a rerun produces the same file — random GUIDs would replace every IRI on each regeneration, exactly what the 11 Aug identity design guards against. The placement is written as an `IfcLocalPlacement` relative to the containing space, so parsing it back through the same `get_local_placement` chain restores the input world coordinates exactly (asserted by `verify`, 11/11 pass). The containing space is **computed geometrically**, not taken from the `label` column (labels never carry meaning), so the label becomes a free cross-check; a point falling in 0 or >1 spaces is skipped and reported, not guessed (E1). Sensor 19 has no coordinates → it is written without an `ObjectPlacement`, with only a spatial containment relation, giving the `contained_in` branch of `from_inventory` a real file to run on for the first time.

**`sensor_id` rule changed (S10 revised).** It used to be the GlobalId; now: **the Name when it is unique, otherwise fall back to the GlobalId and report a gap**. The reason: the Name is the join key with `sensor_metadata` — the IFC cannot say which column holds the readings, so the two halves must meet on a string a person can write in both places, and nobody will type 22 base64 characters into a spreadsheet. The GlobalId is still the only mandatory and unique identifier, so **a missing or duplicate Name always falls back**: silently merging two devices into one is worse than an id nobody wants to type.

**The two adapters become two independent routes producing different kinds of record.** As soon as the sensors were added, they collided: the same device appeared with two placements and two channels with the same key, and `validate_output` reported "two channels would share a store key".

The first version was an arbitration layer "merging the two sources by fact", **rejected on the spot, rightly**: the two adapters are not two sources of the same facts but **two independent routes for two different kinds of record** — the IFC says where a device is; the workbook's `sensor_metadata` says what it measures, in which unit, and in which sheet and column the readings are. Writing arbitration rules for a conflict that should not exist would cast an architecture mistake into a mechanism.

The real root cause was that **`from_inventory` made channels too**: it derived a channel from `IfcSensor.PredefinedType` with an empty `source_column`, then immediately added a `no-source-column` gap to apologise for it. That channel could never reach any readings, yet it shared its store key with the workbook's real channel. Deleted; `from_inventory`'s signature changes accordingly from a triple to `(placements, gaps)` — always returning an empty list is a silent lie. `PredefinedType` is no longer read; it is still in the inventory, and cross-checking it against the workbook's Brick class would be a valuable check (a device the model marks TEMPERATURESENSOR while the workbook registers only a CO2_Sensor deserves a warning), not implemented yet because there is no consumer.

With channels no longer duplicated, only placements can still collide — one device taking both routes. `one_placement_per_device()` handles it: the IFC wins (decided 17 Aug), and the workbook rows not used are **recorded in `meta.unused_placements`** instead of being silently dropped. **No field is handed over**: a device on the IFC route has no installation date (S14) and must be able to say so truthfully; a row not used to place a device should not half-fill it through a side door.

**The cost, quantified.** Against the 14 Aug baseline, asserted 1204 → 1192 and derived 230 → 226; everything missing comes from the workbook's `sensor_placement` sheet: `sosa:startTime` × 11 (installation dates; their absence is accepted for now) and `spo:onElement` × 1 (sensor 37's host wall), the latter taking one `spo:atInterface` / `sosa:hosts` / `rec:mountedOn` / `rdf:type` each with it. **The loss of `spo:atInterface` deserves attention on its own** — it is the "which side of the wall" that A2 needs. The right fix is not to restore field hand-over but to write the host relation into the IFC as well (`author_ifc_sensors.py` currently reads `host_element` but does not write it out); which IFC relation to use (`IfcRelConnectsElements` / `IfcRelAssignsToProduct`) is a question of fidelity to the standard, pending a decision.

**The test suite switches to the IFC route.** Until now `conftest.LABEL = "ac20-fzk-haus"`, pointing to the inventory with 0 sensors, so the whole session fixture chain (`sensor_doc` → `asserted` → `derived` → `view`) still ran the workbook route — production took the IFC route while the tests tested the workbook, and **every test still passed**, because the path they tested was not broken; they were simply testing the wrong path. Changed to `ac20-fzk-haus-sensor`.

On the way, a batch of hard-coded minted ids (`plc_19_20211208`, `plc_37_20211208`) is replaced by the new fixtures `plc` / `plc_iri`, which look up a placement by `sensor_id`. `sensor_id` is stable on both routes (it is the join key where the two halves meet), while the **shape** of a placement_id changes with the route (`plc_37_20211208` vs `37-ifc`). A test that hard-codes a minted id asserts the route, not what its name says. This is exactly the principle `conftest` states at its top: "no test asserts what the identity happens to be".

New `test_the_suite_runs_the_ifc_route` pins the route split itself: every placement has `origin == "ifc"`, every channel `origin == "workbook"`, and the number of unused workbook rows equals the number of placements. Without it, this would be invisible to every other test — switch back to the old file and they all stay green.

**`test_l1_atinterface_needs_both_layers` marked `xfail(strict=True)`.** On the IFC route L1 has **no input**: `spo:onElement` comes only from the workbook's `host_element` column, and only sensor 37 of 11 had it filled in, so the rule had 1/11 coverage to begin with and now has none. **It was not changed to assert 0** — that would quietly delete L1's only coverage. `strict=True` makes the suite demand removal of the mark when either option A or B lands and the test unexpectedly turns green, instead of staying silently red.

**`data/raw/` tidied for the new route.** After checking the references of each file, the conclusion was the opposite of what was expected: **switching to the IFC route did not make any file in `data/raw/` obsolete**. What really changed is the **role** of two files — `AC20-FZK-Haus-Sensor.ifc` becomes the input of `spo run --ifc`, and the original `AC20-FZK-Haus.ifc` steps back to "the source it is authored from" (still needed, or the sensor file cannot be reproduced; checked byte for byte identical to `Research HQ/Data/AC20-FZK-Haus.ifc`, sha `70cc8ff2…`); of the workbook, only the `sensor_metadata` half is still read.

The only file that really had to move was `sensor-placement-template-1.0.xlsx`: **zero references**, rebuildable with one command `uv run spo template`; a blank form is neither a consumed input nor a run output, so it never fitted the `data/` retention rule set on 5 Aug (the README already raised the question on 8 Aug). It moves to the new `archive/input-forms/`, together with two files of the same kind scattered in the root of `archive/` (`20260805-fzk-sensor-placements.csv`, `20260807-fzk-placement-template.xlsx`), with a README saying what superseded each. The CSV is worth keeping — it is the only record of how the coordinates were first written, and on the 17th it located the transcription error in sensor 23's z value.

**Left alone, with reasons:** `rooms.ifc` / `Ifc4_SampleHouse.ifc` (`archive/README.md` says "inputs kept", a decision of that time; but a sentence is added to the README: neither contains sensors, so on the IFC route neither can run the main path — they document the ladder rather than verify it), `Simulation_input_ouput.xlsx` (A2's input in waiting; A2 is an active next step).

**An environment trap fixed on the way:** `tests/conftest.py::_latest()` takes the last matching file in lexicographic order, and the lock file `~$*.xlsx` Excel creates while a workbook is open matches the same pattern and sorts after the real file → the whole suite fails with `PermissionError` (23 errors) while the workbook is open, which is exactly when someone is most likely to run the tests. The `~$` prefix is now skipped.

**Verification.** `AC20-FZK-Haus-Sensor.ifc` runs through the whole pipeline and matches the 14 Aug baseline item by item: 44 entities / **11 sensor candidates** (was 0) → 11 placements + 33 channels, ladder `{point: 10, zone: 1}` → 33 series / 432 rows → **1204 asserted** (predicate distribution identical to the baseline) + **230 derived** → `conforms=True` → a1-co2 sufficient (10 usable, 1 gap = sensor 19) → 38 predicted → viewer 233 entities / 10 markers. Tests 68 → **73** (new: two Name-fallback cases, one two-route case, one "IFC makes no channel" case, one suite-route self-check); **72 passed + 1 expected failure (L1, `xfail(strict=True)`)**, no real failures.

**Findings, to be handled:**
- **Sensor 23's `z` corrected to `1.5`** (changed back in Excel on 17 Aug 2026). Traced: the 08-05 CSV and the 08-08 ingest output both say `1.50`, and every run since 08-10 says `0.0`; and `20260808-fzk-placements-filled.xlsx` was **actually created on 08-10 at 16:13** — the date in the file name is not the day it was made. The 08-10 overhaul of the input layer merged 33 channel-level rows into 11 device rows, which meant retyping the coordinates by hand, and `1.50` became `0` in that step. The other 10 sensors were all transcribed correctly. **No check could have found it**: z = 0 still falls inside the Wohnen bounding box (which starts at z = 0), C1 still derives the room, SHACL still passes — a concrete example of a missing plausibility check of the kind "a sensor should not lie on the floor". After the correction, `AC20-FZK-Haus-Sensor.ifc` and the mesh file were regenerated and rerun; triple counts unchanged (1192/226), and the derived height above floor goes from 0 to 1.5. (Delete the old mesh file before regenerating: `extract_meshes` resumes by guid and would otherwise keep the old marker box position.)
- The README's run-output block still said 190 derived triples, while since 14 Aug it has been 230 (distances now use the reified QUDT `QuantityValue` node: 20 each of `distanceValue` + `distanceUnit` → 20 each of `quantityValue` + `numericValue` + `hasUnit` + `rdf:type`). Corrected in the same pass.
- `tests/test_contract_and_algorithm.py::test_unknown_task_is_refused` was failing before, **unrelated to this change**: after the task registry was externalised to `tasks/*.json`, the error message changed from "registry rule" to "drop a JSON file into …/tasks/", and the test's `match=` was not updated. **Fixed**: now `match="unknown task"` — matching the refusal itself, which is what the test cares about, rather than the folder name, schema name and list of known tasks in the second half, which will keep changing. Note that `observables.py` still uses the shared wording "registry rule", so the two registries no longer say the same thing.
- **The ontology gets its 0.3.3 version record** (version number decided then). Deleting `spo:distanceValue` / `spo:distanceUnit` on 08-13 was a breaking change, but `owl:versionInfo` had stayed at `"0.3.2 (draft)"`, `skos:changeNote` at 0.3.2 and `dcterms:modified` at `2026-07-16`. The CHANGELOG had an entry at the time; what was missing was the ontology file's own record. Now added: `versionInfo` → `"0.3.3 (draft)"`, `dcterms:modified` → `2026-08-13` (the day the content actually changed, not the day of the record), and a new 0.3.3 changeNote stating what was removed, why the two-tier QUDT pattern is used, which constraints SHACL rule 4 gained for it, and 511 → 500 triples. Checked: rdflib parses it, `spo validate` still `conforms=True`, 72 tests pass.
- **A known gap in the ontology, written into the 0.3.3 changeNote rather than patched unasked**: the pattern uses four QUDT terms, but only `qudt:Unit` has a reused-term declaration in the ontology; `qudt:QuantityValue`, `qudt:quantityValue`, `qudt:numericValue` and `qudt:hasUnit` are used by the ABox and SHACL without declarations, departing from the "declare after harvesting" policy recorded in 0.3.1/0.3.2. Adding the declarations means harvesting them from the QUDT snapshot — a separate change.
- Two date corrections recorded: (1) the **code timestamps** of the QUDT distance change and the task-registry externalisation are **both 08-13** (ontology/`derive_computed`/SHACL at 11:16–11:40, task externalisation at 16:51–16:53); the `20260814-…` series is only the output date of a later rerun; (2) `algorithm_adapter_template.py` (08-14 16:09) really had no entry before; one is added, see below.

## 2026-08-14 — Algorithm integration template `algorithm_adapter_template.py`

> _Written after the fact (17 Aug 2026). Reconstructed from the code and outputs, not written at the time by the person who made the change; the rationale states only what the code itself supports and leaves the rest blank._

`src/spo/algorithms/algorithm_adapter_template.py`: an integration template for algorithm authors that turns the three steps of README "Adding an algorithm (CQ-F4)" into a copyable skeleton — the task declaration `tasks/<id>.json`, the external script `algorithms_external/<module>.py` (**must not import anything from `spo`**, asserted by a test on the parsed imports), the adapter `spo/algorithms/<task_id>_adapter.py`, plus one registration. The template notes that the view is turned into two DataFrames, `frames["placements"]` / `frames["readings"]`, by `view_builder.as_frames(view)`, and how results are wrapped in an `AlgorithmResult`.

## 2026-08-13 — Long-lived assets get fixed file names; `validate.py` drops the `_latest` file-guessing logic

Per the project naming rule (11 Aug 2026), long-lived assets have fixed names without dates, and only run outputs keep `YYYYMMDD-`. The three SPO module files belong to the former, yet were named like run outputs.

Renamed (`data/raw/`): `20260711-spo-ontology.ttl` → `spo-ontology.ttl`, `20260710-spo-shacl.ttl` → `spo-shacl.ttl`, `20260710-spo-voc.ttl` → `spo-voc.ttl`, `20260711-spo-ontology.properties` → `spo-ontology.properties` (Protégé's sidecar file, whose stem must follow the ontology file's name); `docs/20260806-spo-pipeline-diagram.svg` → `spo-pipeline-diagram.svg`. Version information already lives in `owl:versionInfo "0.3.2 (draft)"` and in this file; the file name should not carry it as well.

Code: `paths.py` gains the constants `SPO_ONTOLOGY` / `SPO_SHACL` / `SPO_VOC`; `validate.py` drops `_latest()` + `default_shapes()` + `default_ontology()` (11 lines in all), refers to the constants directly and checks they exist, version 0.1.0 → 0.2.0; `run.py` `cmd_validate` follows. `--shapes` / `--ontology` stay, their meaning changing from "pick one of several copies" to "point to a variant".

A trap removed on the way: the old logic took the last file in lexicographic order, so an undated file (such as `spo-shacl-v2.ttl`) would sort after every dated file and be chosen, even if older. New assumption L2 records the rule.

`data/interim`, `data/processed` and `logs` are still globbed by date — those really are new outputs of each run, so `_latest` in `run.py` stays.

Verification: `python -m spo.enrich.validate` and `spo validate ac20-fzk-haus` both `conforms=True`; the whole suite passes.

## 2026-08-13 — Assumption E6 recorded: `spo-voc.ttl` never entered the SHACL validation graph

`spo.enrich.validate` merges asserted + derived + `*-spo-ontology.ttl`, but `*-spo-voc.ttl` is loaded nowhere in `src/`. The derived graph asserts 5 `spov:` concepts (`spo:hasDirection`, `spo:hasDistanceType`, used 30 times in one fzk run), whose `rdf:type skos:Concept` triples are not in the validation graph, so no value check (`sh:class skos:Concept` / `sh:in`) can be written today — a misspelt `spov:Abvoe` would pass silently. No shape tries such a check yet (`spo:hasDirection` has only `sh:maxCount 1`), so this is no regression but a gap to close. Recorded only, no code changed: see assumption E6 in `README.md`.

## 2026-08-13 — CalibrationTask declarations move from hard-coded Python to JSON files

Task declarations move from a Python dict in `task_registry.py` to `tasks/*.json`, the file name being the task_id. New `schemas/calibration-task-1.0.json` (JSON Schema, checks the structure) and `schemas/calibration-task-template.json` (empty template). `task_registry.py` now scans the `tasks/` folder, validates against the schema and instantiates `CalibrationTask`. Downstream consumers (`sufficiency.py`, `view_builder.py`) need no change. An algorithm developer adds a task by dropping in one JSON file, with no Python to edit.

Changed files: `task_registry.py` (rewritten), `paths.py` (+TASKS), `run.py` (help text). New files: `schemas/calibration-task-1.0.json`, `schemas/calibration-task-template.json`, `tasks/a1-co2.json`, `tasks/a2-uvalue.json`.

## 2026-08-13 — RelativePosition values use QUDT standard properties (with a QuantityValue node)

Done in two rounds. Round one: `spo:distanceValue` → `qudt:numericValue`, `spo:distanceUnit` → `qudt:hasUnit`, deleting SPO's home-made value/unit property declarations. Round two: a `qudt:QuantityValue` node is introduced; a RelativePosition no longer carries the value and unit directly but points through `qudt:quantityValue` to a `qudt:QuantityValue` instance, which carries `qudt:numericValue` + `qudt:hasUnit`. This is the standard modelling pattern of QUDT 3.5.0 (checked against the official schema).

Target pattern:
```
:rp a spo:RelativePosition ;
    qudt:quantityValue [ a qudt:QuantityValue ;
        qudt:numericValue 1.1 ;
        qudt:hasUnit unit:M ] .
```

Changed files: `derive_computed.py` (BNode + quantityValue), `build_abox.py` (likewise + BNode import), `view_builder.py` (SPARQL path `qudt:quantityValue/qudt:numericValue`), `test_graph_and_enrich.py` (traversal updated), `spo-ontology.ttl` (two property declarations deleted), `spo-shacl.ttl` (Rule 4 validates the QuantityValue structure). TTL data files already produced need regenerating.

## 2026-08-11 — Files moved (no content change)

The project moves from `Project/20260706-spo/` to `Project/spo-calibration/pipeline/`. **`.venv` needs rebuilding** (the virtual environment contains absolute paths). Relative paths go one level deeper: `../../Data/` → `../../../Data/`.

## 2026-08-11 — Dataset identity = `IfcProject.GlobalId`

> _Merged on 20 Aug 2026 with the same-day entry of README §Changelog (each place used to hold half of it)._

`naming_convention.DATASETS` — a hard-coded whitelist of four slugs — is deleted; adding a new building no longer requires editing a Python file. IRIs move from `graph/fzk/…` to `graph/0lY6P5Ur90TAQnnnI6wtnb/…`.

**From now on the two names are two types.** `spo.dataset.Dataset(id, label)` carries both the identity (for IRIs, from the file) and the label (for file names, from the file-name stem), and **deliberately defines no `__str__`**: a call site that mixes up which one it wants then prints an obviously broken `Dataset(id=…` instead of a plausible wrong value — the most likely failure of this refactor is exactly "it ran successfully, but the namespace is wrong". So `spo run` no longer takes any dataset argument; single-stage commands take the label, use it to find the inventory, and read the identity back from its `meta`.

**Rejected options, on record.** A file hash: it changes on every re-export, so the same wall gets a new IRI each time. The file name: it makes a good label precisely because it is cheap to change, and `slugify` is not injective (`Haus Nord.ifc` and `Haus-Nord.ifc` collide). A hand-maintained registry file: one more source of truth, and one more thing to fill in.

**Replaced by three machine guards** that nobody has to maintain: (1) `check_identity` compares each new parse with the inventories already on disk — the same label with a different identity is a hard error (file discovery would interleave two buildings), the same identity with a different label is a warning naming both source files, and the same identity with a new hash is recognised as what it is: a re-export; (2) the `:dataset` node records where the identity came from, so switching to a CityJSON or CityGML source later needs no rewriting of history; (3) the dataset IRI segment goes through `guid_to_iri_form()` — IFC's base64 alphabet contains `$`, which had been landing unescaped in the namespace.

**Verified**: each of the three IFC files has exactly one `IfcProject` with a usable GlobalId (fzk `0lY6P5Ur…`, rooms `1elHdQPF…`, samplehouse `1o0c33ar…`); an FZK run reproduces **190 derived** triples, `conforms=True`, 38 predicted values, and a viewer with 233 entities / 10 markers; **68 tests pass**; asserted 1203 → **1204**, the extra triple being the provenance of the identity. New assumptions N9–N11; N7 retired.

**Not verified, and it matters**: two different models never share one `IfcProject.GlobalId` (assumption N10) — the real-world failure case is a project created with `Save As` in Revit. Also worth knowing: FZK is an ArchiCAD export whose header says `Option [Global Unique Identifiers (GUID): Keep existing]`, so the stability all of this relies on is an **export setting**, not a guarantee of the IFC standard (N9).

## 2026-08-10 — CLI slimmed down

The `dataset_info` page is deleted as a whole, and `--frame-anchor` returns to the command line; `all` → `run` (`all` kept as an alias); `--algorithm` → `--task`.

## 2026-08-10 — Downstream moves to the 2.0 contract

`build_abox` v0.5.0; `ssn:deployedSystem` now points to the device, not the channel (caught by SHACL rule 1); the double-prefix bug in placement IRIs fixed. **57 tests pass**.

## 2026-08-10 — Input layer rebuilt (breaking)

One workbook replaces the template + CSV + channel register; the output contract `sensor-placement-2.0.json` (breaking); new Brick 1.4.4 and QUDT 3.5.0 extracts; units are checked, never converted; the store key becomes `{sensor_id}/{observable}`.

## 2026-08-08 — Sensor placement input contract 1.0

`schemas/sensor-placement-input-1.0.json` + `placement_template.py`; one row = one installation of one device.

> _The five entries of 5–6 Aug below used to exist only in `README.md` §Changelog. They moved into this file on 20 Aug 2026 (numbers, paths and file names copied verbatim, wording aligned with this file), and the README no longer keeps a copy — the same thing recorded in two places will sooner or later be updated in only one._

## 2026-08-06 — `scripts/` deleted; `data/` reduced to the current run

The 5 Aug clean-up had been undone on this machine by a Sciebo sync conflict, which restored the whole `scripts/` folder. This time it is redone and finished: the five demo builders are byte for byte identical to the copies in `archive/scripts/` (with ARCHIVED headers), and the other nine files are the flat pre-package kernel superseded by `src/spo/` — nothing in `src/` or `tests/` imports them, and they still use flat imports that resolve only while they sit in `scripts/`. From now on `data/interim/` and `data/processed/` keep only the 6 Aug run; the 5 Aug copies differ from it by one `prov:generatedAtTime` line. `logs/` is untouched — the full provenance chain of every run is still there.

A correction on the way: the run_id `0834485fe60a` quoted in the result block never belonged to any run on disk.

## 2026-08-05 — Sensor markers in the viewer; the viewer joins `spo all`

`build_viewer` starts reading `geo:hasGeometry/geo:asWKT` and emits a `marker` field for entities that assert their own coordinates, so the 30 measured placements render as coloured spheres — clickable, searchable, with the derived room / height above floor / nearest opening on their cards. Colour groups come from what each deployed sensor measures, so the viewer needs no list of sensor kinds (the payload contract `viewer-data-1.0` is extended additively). New `sensors` toggle; one more legend row. `build_viewer.main()` becomes a thin wrapper around `build()`, so `run.py` can call it in-process; the last step of `spo all` is the viewer (`--no-viewer` skips it). Sensor 19's three unmeasured channels **deliberately get no marker**. 52 tests (5 new); the template's script block passes `node --check`, and `buildModel()` runs headless against the payload. Drawing the measured values themselves is deferred — see Next steps.

## 2026-08-05 — `data/` tidied

From now on `data/` holds only live inputs and the outputs of the current run. Demo outputs (`20260710-spo-demo-abox.ttl`, `20260706-spo-sensor-viewer.html`, `20260711-spo-full-*`), the superseded FZK inventory / graphs / viewers of 16/19 Jul, and all **outputs** of `rms`/`smp` move to `archive/{scripts,demo-abox,viewers,superseded-graphs,ontology-drafts,reference,rms-line,smp-line}/`, with `archive/README.md` saying what each kind is and what superseded it. **Deliberately left in place**: `20260719-fzk-meshes.json` (enrich's geometry input), `20260716-rms-room-register.json`, the IFC files of the two degraded lines, and the ontology/SHACL layer. Checked afterwards: `spo all` reproduces the same run byte for byte, and all 47 tests pass.

## 2026-08-05 — Framework implemented end to end

`scripts/` becomes the `src/spo/` package of §4 of the architecture note (checked: `build_abox` output is structurally identical to the 16 Jul baseline, and `parse_ifc` byte for byte identical). New: `ingest_sensors` (two adapters) + `schemas/sensor-placement-1.0.json`; `ingest_timeseries` + `storage/timeseries.py`; `build_abox --sensors` (the second JSON input); `enrich/` (geometry rules C1–C3, logic rules L1–L3, run in that order); `validate.py` (pyshacl); `sufficiency.py` (CQ-F2); `tasks/` (CalibrationTask + view_builder ★); the A1 stub in `algorithms/` and `algorithms_external/`; `writeback/result_graph.py` (named graph per run, TriG); the `run.py` CLI. 47 tests, pyflakes clean. One FZK run: **1232 asserted + 556 derived** triples, SHACL passes, A1 is judged sufficient and reports sensor 19 as a gap, 38 predicted values written to the store. A2 is deliberately declared without an adapter, so that the sufficiency check stays honestly generic.

Two findings worth keeping: SHACL rule 3b caught a reference frame without an anchor, so `--frame-anchor` becomes required for point placements (**reversed on 20 Aug 2026**: the anchor is now read from the IFC, and the parameter is only a fallback); rule L1 needs the geometry pass to run first, which fixes a silent no-op.

## 2026-08-05 — `scripts/` reduced to the generic framework kernel

The demo and dataset-specific builders (`build_spo_viewer.py`, `build_spo_full.py`, `spo_viewer_template.html`, `extract_rms_meshes.py`, `build_room_check_viewer.py`) move to `archive/` with ARCHIVED headers naming their successors. Outputs stay in place.

## 2026-07-19 — Generic viewer pipeline (G+V) + uv environment + third dataset smp

> _Merged on 20 Aug 2026 from the four same-day entries of README §Changelog._

**Viewer pipeline (stages G + V)**: `extract_meshes.py` v0.1.0 (all three datasets, 0 failures), `build_viewer.py` v0.1.0 + `viewer_template.html` (payload contract `viewer-data-1.0`) + `vendor/three.min.js`. Embedded by default (fetch is blocked under `file://`), `--external` for development. Meshes with no matching semantic entity render as grey context geometry; the storey filter hides them, and the `context` toggle shows them globally — **no storey is ever guessed from geometry**.

**uv environment**: `pyproject.toml` + `uv.lock`.

**Data layout rearranged after the project template**: the data files in the root folder move into `data/{raw,interim,processed}`.

**Assumptions register + run logs**: an internal research note (N1–N8, P1–P7, B1–B6, Q1–Q3); `pipeline_logging.py` (now `src/spo/provenance/run_logger.py`) mints a run_id per run and writes a JSONL trace to `logs/`, with downstream logs carrying the upstream run_id.

**Third dataset `smp`**: runs end to end with zero code changes; the file is in millimetres (P5 normalisation triggers) and has spaces but no `IfcRelSpaceBoundary` — the middle rung of the degradation ladder fzk / smp / rms.

## 2026-07-16 — ABox naming convention v1.0, stages 1–2 done, ontology v0.3.2

> _Merged on 20 Aug 2026 from the four same-day entries of README §Changelog._

**Stage 1 (naming convention + IFC parser)**: naming convention v1.0 (an internal research note), in executable form in `naming_convention.py`; `parse_ifc.py` on ifcopenshell 0.8.5.

**Stage 2 merged and finalised**: an interface = **any** one face of a room; `bot:adjacentElement` promoted; the asserted stage contains no M rules.

**rms rooms confirmed and instantiated**: `build_abox --register` mints r01–r03 as `bot:Space`, plus 14 wall × room interfaces; 459 triples. The degradation ladder fzk / smp / rms established.

**Ontology v0.3.2**: stub clean-up and class-by-class review; 545 → 511 triples, 38 → 34 classes; both ABoxes pass under pySHACL.
