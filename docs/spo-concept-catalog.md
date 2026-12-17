# SPO Concept Catalog

Generated from `src/spo/resources/ontology/spo-voc.ttl` on 2026-12-17.  **Do not edit** — regenerate with `tools/generate_concept_catalog.py`.

## Observable properties

ConceptScheme: `spov:ObservableScheme`

Sensor types the pipeline can process. Each concept maps to a Brick sensor class via `skos:notation` and carries its canonical QUDT unit.

| Token | Label | Definition | Unit | Notation |
|-------|-------|------------|------|----------|
| `COConcentration` | CO concentration | The concentration of carbon monoxide in air. | `MilliGM-PER-M3` | CO_Sensor |
| `COConcentration` | CO concentration | The concentration of carbon monoxide in air. | `MilliGM-PER-M3` | CO_Level_Sensor |
| `COConcentration` | CO concentration | The concentration of carbon monoxide in air. | `MilliGM-PER-M3` | COSENSOR |
| `COConcentration` | CO concentration | The concentration of carbon monoxide in air. | `MicroGM-PER-M3` | CO_Sensor |
| `COConcentration` | CO concentration | The concentration of carbon monoxide in air. | `MicroGM-PER-M3` | CO_Level_Sensor |
| `COConcentration` | CO concentration | The concentration of carbon monoxide in air. | `MicroGM-PER-M3` | COSENSOR |
| `CO2Concentration` | CO₂ concentration | Mole fraction of CO₂ in indoor air. | from Brick (2) | CO2_Sensor |
| `CO2Concentration` | CO₂ concentration | Mole fraction of CO₂ in indoor air. | from Brick (2) | CO2_Level_Sensor |
| `CO2Concentration` | CO₂ concentration | Mole fraction of CO₂ in indoor air. | from Brick (2) | Zone_CO2_Level_Sensor |
| `CO2Concentration` | CO₂ concentration | Mole fraction of CO₂ in indoor air. | from Brick (2) | CO2SENSOR |
| `NO2Concentration` | NO₂ concentration | The concentration of nitrogen dioxide in air. | `MilliGM-PER-M3` | NO2_Level_Sensor |
| `NO2Concentration` | NO₂ concentration | The concentration of nitrogen dioxide in air. | `MicroGM-PER-M3` | NO2_Level_Sensor |
| `PM1Concentration` | PM1 concentration | The concentration of particulates with diameter of 1 micron or less in air. | from Brick (3) | PM1_Sensor |
| `PM1Concentration` | PM1 concentration | The concentration of particulates with diameter of 1 micron or less in air. | from Brick (3) | PM1_Level_Sensor |
| `PM10Concentration` | PM10 concentration | The concentration of particulates with diameter of 10 microns or less in air. | from Brick (3) | PM10_Sensor |
| `PM10Concentration` | PM10 concentration | The concentration of particulates with diameter of 10 microns or less in air. | from Brick (3) | PM10_Level_Sensor |
| `PM25Concentration` | PM2.5 concentration | The concentration of particulates with diameter of 2.5 microns or less in air. | from Brick (3) | PM2.5_Sensor |
| `PM25Concentration` | PM2.5 concentration | The concentration of particulates with diameter of 2.5 microns or less in air. | from Brick (3) | PM2.5_Level_Sensor |
| `TVOCConcentration` | TVOC concentration | The concentration of total volatile organic compounds in air. | from Brick (3) | TVOC_Sensor |
| `TVOCConcentration` | TVOC concentration | The concentration of total volatile organic compounds in air. | from Brick (3) | TVOC_Level_Sensor |
| `AirTemperature` | air temperature | Dry-bulb temperature of indoor air. | from QUDT (10) | Air_Temperature_Sensor |
| `AirTemperature` | air temperature | Dry-bulb temperature of indoor air. | from QUDT (10) | Room_Air_Temperature_Sensor |
| `AirTemperature` | air temperature | Dry-bulb temperature of indoor air. | from QUDT (10) | Zone_Air_Temperature_Sensor |
| `AirTemperature` | air temperature | Dry-bulb temperature of indoor air. | from QUDT (10) | TEMPERATURESENSOR |
| `FormaldehydeConcentration` | formaldehyde concentration | The concentration of formaldehyde in air. | `MilliGM-PER-M3` | Formaldehyde_Level_Sensor |
| `FormaldehydeConcentration` | formaldehyde concentration | The concentration of formaldehyde in air. | `MicroGM-PER-M3` | Formaldehyde_Level_Sensor |
| `Illuminance` | illuminance | Luminous flux incident on a surface per unit area. Not luminance (cd/m²), which is light emitted or reflected from a surface in a given direction. | from QUDT (5) | Illuminance_Sensor |
| `Illuminance` | illuminance | Luminous flux incident on a surface per unit area. Not luminance (cd/m²), which is light emitted or reflected from a surface in a given direction. | from QUDT (5) | LIGHTSENSOR |
| `Occupancy` | occupancy | Whether a space is occupied at a given time: 1 = occupied, 0 = not occupied. The feature of interest is the space. Measured (e.g. a presence detector) or stated by a virtual sensor such as an occupancy schedule — which of the two is recorded on the sensor (spo:hasSensorKind), not in this concept, so an algorithm consumes both the same way. | `UNITLESS` | Occupancy_Sensor |
| `OccupantCount` | occupant count | Number of people in a space at a given time. The feature of interest is the space. Distinct from spov:Occupancy, which only says whether anyone is there. | `NUM` | Occupancy_Count_Sensor |
| `OpenState` | open state | Whether an opening is open at a given time: 1 = open, 0 = closed. The feature of interest is the window or door itself (sosa:hasFeatureOfInterest), never inferred from where a sensor is mounted — a BMS status point has no mounting at all. Windows and doors share this concept; which one is observed follows from the feature of interest. | from QUDT (2) | Contact_Sensor |
| `OpenState` | open state | Whether an opening is open at a given time: 1 = open, 0 = closed. The feature of interest is the window or door itself (sosa:hasFeatureOfInterest), never inferred from where a sensor is mounted — a BMS status point has no mounting at all. Windows and doors share this concept; which one is observed follows from the feature of interest. | from QUDT (2) | CONTACTSENSOR |
| `OzoneConcentration` | ozone concentration | The concentration of ozone in air. | `MilliGM-PER-M3` | Ozone_Level_Sensor |
| `OzoneConcentration` | ozone concentration | The concentration of ozone in air. | `MicroGM-PER-M3` | Ozone_Level_Sensor |
| `RadonConcentration` | radon concentration | The concentration of radioactivity due to radon in air (activity concentration). | from Brick (1) | Radon_Concentration_Sensor |
| `RelativeHumidity` | relative humidity | Present state of absolute humidity relative to maximum humidity at the same temperature. | from QUDT (1) | Relative_Humidity_Sensor |
| `RelativeHumidity` | relative humidity | Present state of absolute humidity relative to maximum humidity at the same temperature. | from QUDT (1) | Zone_Air_Humidity_Sensor |
| `RelativeHumidity` | relative humidity | Present state of absolute humidity relative to maximum humidity at the same temperature. | from QUDT (1) | HUMIDITYSENSOR |
| `ThermalComfort` | thermal comfort | How comfortable the respondent feels with the thermal conditions. | `—` | — |
| `ThermalPreference` | thermal preference | The change in thermal conditions the respondent would prefer. | `—` | — |
| `ThermalSensation` | thermal sensation | How warm or cold the respondent feels. | `—` | — |

## Fabric properties

ConceptScheme: `spov:PropertyKindScheme`

Building-fabric quantities that an algorithm may require (e.g. thermal transmittance, wall thickness). Used as the `concept` of a task input that is `of` the target entity.

| Token | Label | Definition | Unit | Notation |
|-------|-------|------------|------|----------|
| `Area` | area | Surface area of a building element or of a space [m²]. IFC source: Qto_*BaseQuantities (GrossSideArea, NetSideArea, NetFloorArea, GrossFloorArea, etc.). | `M2` | — |
| `ClassificationProperty` | classification property | Categorical classification properties of building elements (construction type, material class). | `—` | — |
| `ClearHeight` | clear height | Vertical clear distance between the floor and the ceiling of a space [m], taken as the vertical (z) extent of the space's geometric representation. Only defined when that representation is a vertical prism (flat, level floor and ceiling); a space with a sloped ceiling has no single clear height. | `M` | — |
| `ConstructionType` | construction type | Categorical construction classification of a building element (e.g. lightweight, heavyweight, timber-frame). Source: IFC property sets or manual classification. | `—` | — |
| `GeometricProperty` | geometric property | Properties describing the geometric/dimensional attributes of building elements or spaces (area, thickness, volume, length, height, orientation). | `—` | — |
| `GrossArea` | gross area | Surface area of a building element without subtracting openings [m²]. For a wall, its gross side area. IFC source: Qto_WallBaseQuantities.GrossSideArea. | `M2` | — |
| `GrossFloorArea` | gross floor area | Floor area of a space [m²], per IFC: the sum of all floor areas covered by the space, including the area covered by elements inside it (columns, inner walls, etc.) and excluding the area covered by wall claddings. IFC source: Qto_SpaceBaseQuantities.GrossFloorArea; when the file has none, derived as the horizontal projection of the space's body mesh (rule C9). | `M2` | — |
| `Height` | height | Height of a building element or space [m]. Source: IFC Qto_*BaseQuantities.Height. | `M` | — |
| `Length` | length | Length of a building element along its primary axis [m]. Source: IFC Qto_*BaseQuantities.Length. | `M` | — |
| `NetArea` | net area | Surface area of a building element with openings (windows, doors, voids) subtracted [m²]. For a wall, its net side area. IFC source: Qto_WallBaseQuantities.NetSideArea. | `M2` | — |
| `NetFloorArea` | net floor area | Usable floor area of a space [m²], per IFC: the sum of all usable floor areas covered by the space, excluding the area covered by elements inside it (columns, inner walls, built-ins), slab openings and other protruding elements, with no reduction for low headroom. IFC source: Qto_SpaceBaseQuantities.NetFloorArea. | `M2` | — |
| `Orientation` | orientation | Compass orientation of a building element surface, expressed as azimuth angle [degrees from north, clockwise]. Derived from the element's outward-facing normal projected onto the horizontal plane. | `DEG` | — |
| `SpecificHeatCapacity` | specific heat capacity | Specific heat capacity of a building element or material [J/(kg·K)]. Source: IFC Pset_MaterialThermal.SpecificHeatCapacity. | `J-PER-KiloGM-K` | — |
| `ThermalConductivity` | thermal conductivity | Thermal conductivity of a building element or material layer [W/(m·K)]. Source: IFC Pset_MaterialThermal.ThermalConductivity. | `W-PER-M-K` | — |
| `ThermalProperty` | thermal property | Properties describing thermal behaviour of building elements (thermal transmittance, conductivity, resistance, specific heat capacity). | `—` | — |
| `ThermalResistance` | thermal resistance | Thermal resistance (R-value) of a building element [(m²·K)/W]. Inverse of thermal transmittance for homogeneous layers. Source: IFC Pset_*Common.ThermalTransmittance (inverted) or Pset_MaterialThermal. | `M2-K-PER-W` | — |
| `ThermalTransmittance` | thermal transmittance | U-value of a building element [W/(m²·K)]. IFC source: Pset_*Common.ThermalTransmittance. | `W-PER-M2-K` | — |
| `Thickness` | thickness | Total thickness of a building element [m]. IFC source: Qto_*BaseQuantities.Width or sum of IfcMaterialLayer.LayerThickness. | `M` | — |
| `Volume` | volume | Enclosed volume of a building space [m³]. Source: IFC Qto_SpaceBaseQuantities.GrossVolume or derived from geometry. | `M3` | — |

## Placement distance types

ConceptScheme: `spov:PlacementDistanceTypeScheme`

Named distance metrics computed during enrichment (e.g. distance to nearest wall, to window).

| Token | Label | Definition | Unit | Notation |
|-------|-------|------------|------|----------|
| `AlongWallToCorner` | along-wall to corner | Horizontal distance along the host wall's room-side face from the sensor projection to the corner line where that face meets an adjacent wall's room-side face, at any angle. The two adjacent walls bounding the host face give one value each; a projection beyond a corner gives zero for that end. Measured along the host wall-local u-axis. Reference element: the adjacent wall for that corner. [Figure](images/along-wall-distances.svg). | `M` | — |
| `AlongWallToEdge` | along-wall to edge | Horizontal distance from the sensor projection to an opening's nearer edge: along the host wall's room-side face for an opening on that wall (zero within its span), or unfolded across one corner to an opening on an adjacent wall. The unfolded value sums the distance along the host wall to its room-side face intersection with the adjacent wall and the distance along that wall's room-side face to the opening's nearer edge. Each leg follows its wall-local u-axis. No value is defined for an opening beyond one adjacent wall. Reference element: the opening. [Figure](images/along-wall-distances.svg). | `M` | — |
| `DistanceToCeiling` | distance to ceiling | Vertical distance from a placement to the top plane of a prismatic room bounding box. | `M` | — |
| `HeightAboveFloor` | height above floor | Vertical distance from the containing zone's floor plane to the sensor, measured along the gravity axis. No spo:referenceElement — the reference plane is implicit (zone floor). | `M` | — |
| `HorizontalEuclidean` | horizontal Euclidean | Horizontal straight-line (2D Euclidean) distance from the sensor to the projected boundary of a building element. General fallback when no wall-relationship classification applies. Reference element: the building element. | `M` | — |
| `HorizontalToFace` | horizontal distance to face | Horizontal (2D) distance from the sensor to the nearest point of the room-side face of a building element bounding the sensor's room: a wall's face (its centreline offset by half its thickness, limited to its length), or the part of the host wall's face an opening (window, door) spans. Zero when the point lies in the element. Reference element: the wall or the opening. Used for the horizontal bounds of an occupied zone (EN 16798-3 §7.2: distance from the inner surface). | `M` | — |
| `NormalDistance` | normal distance | Perpendicular distance from the sensor to the face of an OPPOSITE wall (parallel wall normals). Measured along the wall normal. Reference element: the opposite wall. | `M` | — |
| `ZoneReferencedDistance` | zone referenced distance | Distance measured from a placement to an implicit plane of its containing zone. | `—` | — |

## Functional zone types

ConceptScheme: `spov:FunctionalZoneTypeScheme`

Zone classifications used in the knowledge graph.

| Token | Label | Definition | Unit | Notation |
|-------|-------|------------|------|----------|
| `OccupancyZone` | occupancy zone | The part of a space intended for occupants (the occupied zone): a volume bounded by horizontal and vertical planes at set distances from the floor, the walls, windows and heating or cooling equipment, inside which the indoor-climate requirements must be met. Meaning of ANSI/ASHRAE Standard 55 'occupied zone' and DIN EN 16798-3:2017 §3/§7.2 'Aufenthaltsbereich'. Its bounds are data (occupancy profiles), not part of the concept. | `—` | — |
| `SolarExposureZone` | solar exposure zone | A spatial region with shared solar radiation characteristics — similar direct/diffuse irradiance profile due to window orientation, shading geometry, or facade exposure. Derived from solar simulation or window-to-sensor spatial relationships. Time-varying: sun position and shading change over the day and year. | `—` | — |
| `ThermalZone` | thermal zone | A spatial region within which sensors share a common thermal environment — similar air temperature behaviour, same HVAC zone, or thermally coupled by convection/radiation. Derived from sensor clustering, HVAC zoning, or thermal simulation. | `—` | — |

## Building element types

ConceptScheme: `spov:BuildingElementTypeScheme`

Building element types an algorithm can name as its `target_entity`. Every element of the type is one candidate case.

| Token | Label | Definition | Unit | Notation |
|-------|-------|------------|------|----------|
| `Door` | door | A door element, typically hosted in a wall. IFC source: IfcDoor. | `—` | — |
| `ExternalWall` | external wall | A wall element forming part of the building envelope, separating interior from exterior. In the graph: an element of class beo:Wall that shares a bot:Interface with a bot:Site (derived, rule L4). IFC source of that interface: an IfcRelSpaceBoundary with InternalOrExternalBoundary = EXTERNAL / EXTERNAL_EARTH / EXTERNAL_WATER, or Pset_WallCommon.IsExternal = true. A boundary flagged EXTERNAL_FIRE (another building on the other side, i.e. a party wall) does not make a wall external. | `—` | — |
| `FloorSlab` | floor slab | A slab element whose role in the building is a floor slab: an intermediate slab between storeys, or a base slab against the ground. A role of the element, independent of viewpoint — the same slab is the floor of the space above it and the ceiling of the space below; that space-relative distinction belongs to the space or its bot:Interface with the slab, not to this type. IFC source: IfcSlab with PredefinedType = FLOOR or BASESLAB (the IfcSlabType's value when it states one). | `—` | — |
| `InternalWall` | internal wall | A wall element separating interior spaces. Asserted only from positive evidence: Pset_WallCommon.IsExternal = false; or, when that property is absent, every IfcRelSpaceBoundary of the wall is INTERNAL. A wall without such evidence and without a Site interface is left unclassified — the absence of an outdoor side is not evidence of being internal. | `—` | — |
| `Roof` | roof | A roof element or slab acting as roof. IFC source: IfcRoof, or IfcSlab with PredefinedType = ROOF. | `—` | — |
| `Window` | window | A window element, typically hosted in a wall. IFC source: IfcWindow. | `—` | — |

## Sensor kinds

ConceptScheme: `spov:SensorKindScheme`

Whether a time series comes from an installed device (physical) or from a schedule, BMS data point or manual record (virtual). Given by where the installation record lists the sensor: `devices` and `placed_devices` are physical, `virtual_sensors` virtual.

| Token | Label | Definition | Unit | Notation |
|-------|-------|------------|------|----------|
| `Physical` | physical sensor | A sensor that is a device installed in the building. It has at least one spo:SensorPlacement stating where and when it was installed; its feature of interest may be stated or derived from the space it is in. | `—` | — |
| `Virtual` | virtual sensor | A sensor without a physical installation — a schedule, a building-management-system data point, a manual record, a simulation. It has no spo:SensorPlacement, so its feature of interest cannot be derived from a location and must be stated. | `—` | — |

---

*To add a concept: edit `src/spo/resources/ontology/spo-voc.ttl`, then run `tools/generate_concept_catalog.py`.*
