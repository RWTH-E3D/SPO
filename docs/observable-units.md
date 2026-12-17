# Observables: Brick classes and units

Generated from `src/spo/resources/ontology/spo-voc.ttl`, Brick 1.4.4 and QUDT 3.5.0 on 2026-12-17.  **Do not edit** — regenerate with `tools/generate_observable_table.py`. In a notebook, `spo.vocabulary.observable_table()` returns the Brick mappings. See `spo.vocabulary.OCCUPANT_REPORTS` for self-reports.

What the library accepts for each Brick-backed observable: the Brick sensor classes (all measuring the one Brick quantity), the classes deliberately excluded (S25), every allowed unit with where it comes from — Brick, QUDT, or a spo-voc exception with its assumption ID (X3) — the text aliases, and the IFC `IfcSensorTypeEnum` values that map to it. Units are checked, never converted.

## Occupant self-reports

For a virtual `Occupant` channel, set `feature_of_interest` to `Self` and use one of the following `observes` values. Record the rating scale with the dataset. See the [form instructions](../README.md#7-add-an-occupant-self-report).

| observes | Label | Unit |
|---|---|---|
| `ThermalComfort` | thermal comfort | `UNITLESS` |
| `ThermalPreference` | thermal preference | `UNITLESS` |
| `ThermalSensation` | thermal sensation | `UNITLESS` |

## Summary

| Observable | Label | Brick quantity | Units | IFC |
|---|---|---|---|---|
| `AirTemperature` | air temperature | `qudtqk:Temperature` | `DEG_C`, `DEG_C_GROWING_CEREAL`, `DEG_F`, `DEG_R`, `DecaK`, `K`, `MegaK`, `MilliDEG_C`, `MilliK`, `PlanckTemperature` | `TEMPERATURESENSOR` |
| `CO2Concentration` | CO₂ concentration | `brick:CO2_Concentration` | `PPB`, `PPM` | `CO2SENSOR` |
| `COConcentration` | CO concentration | `brick:CO_Concentration` | `MicroGM-PER-M3`, `MilliGM-PER-M3`, `PPB`, `PPM` | `COSENSOR` |
| `FormaldehydeConcentration` | formaldehyde concentration | `brick:Formaldehyde_Concentration` | `MicroGM-PER-M3`, `MilliGM-PER-M3`, `PPB`, `PPM` | — |
| `Illuminance` | illuminance | `qudtqk:Illuminance` | `FC`, `LM-PER-FT2`, `LM-PER-M2`, `LUX`, `PHOT` | `LIGHTSENSOR` |
| `NO2Concentration` | NO₂ concentration | `brick:NO2_Concentration` | `MicroGM-PER-M3`, `MilliGM-PER-M3`, `PPB`, `PPM` | — |
| `Occupancy` | occupancy | `brick:Occupancy` | `UNITLESS` | — |
| `OccupantCount` | occupant count | `brick:Occupancy_Count` | `NUM` | — |
| `OpenState` | open state | `qudtqk:Dimensionless` | `HeartBeat`, `UNITLESS` | `CONTACTSENSOR` |
| `OzoneConcentration` | ozone concentration | `brick:Ozone_Concentration` | `MicroGM-PER-M3`, `MilliGM-PER-M3`, `PPB`, `PPM` | — |
| `PM10Concentration` | PM10 concentration | `brick:PM10_Concentration` | `MicroGM-PER-M3`, `PPB`, `PPM` | — |
| `PM1Concentration` | PM1 concentration | `brick:PM1_Concentration` | `MicroGM-PER-M3`, `PPB`, `PPM` | — |
| `PM25Concentration` | PM2.5 concentration | `brick:PM2.5_Concentration` | `MicroGM-PER-M3`, `PPB`, `PPM` | — |
| `RadonConcentration` | radon concentration | `brick:Radon_Concentration` | `BQ-PER-M3` | — |
| `RelativeHumidity` | relative humidity | `qudtqk:RelativeHumidity` | `PERCENT_RH` | `HUMIDITYSENSOR` |
| `TVOCConcentration` | TVOC concentration | `brick:TVOC_Concentration` | `MicroGM-PER-M3`, `PPB`, `PPM` | — |

## `AirTemperature` — air temperature

- **Brick quantity:** `qudtqk:Temperature`
- **Accepted Brick classes:** `Air_Temperature_Sensor`, `Room_Air_Temperature_Sensor`, `Zone_Air_Temperature_Sensor`
- **Excluded Brick classes:** `Average_Zone_Air_Temperature_Sensor`, `Coldest_Zone_Air_Temperature_Sensor`, `Exhaust_Air_Temperature_Sensor`, `Intake_Air_Temperature_Sensor`, `Low_Outside_Air_Temperature_Enable_Differential_Sensor`, `Mixed_Air_Temperature_Sensor`, `Outside_Air_Temperature_Enable_Differential_Sensor`, `Outside_Air_Temperature_Sensor`, `Preheat_Supply_Air_Temperature_Sensor`, `Return_Air_Temperature_Sensor`, `Supply_Air_Temperature_Sensor`, `Underfloor_Air_Temperature_Sensor`, `Warmest_Zone_Air_Temperature_Sensor`
- **IFC:** `TEMPERATURESENSOR`
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `DEG_C` | QUDT |
| `DEG_C_GROWING_CEREAL` | QUDT |
| `DEG_F` | QUDT |
| `DEG_R` | QUDT |
| `DecaK` | QUDT |
| `K` | QUDT |
| `MegaK` | QUDT |
| `MilliDEG_C` | QUDT |
| `MilliK` | QUDT |
| `PlanckTemperature` | QUDT |

## `CO2Concentration` — CO₂ concentration

- **Brick quantity:** `brick:CO2_Concentration`
- **Accepted Brick classes:** `CO2_Level_Sensor`, `CO2_Sensor`, `Zone_CO2_Level_Sensor`
- **Excluded Brick classes:** `Outside_Air_CO2_Sensor`, `Return_Air_CO2_Sensor`
- **IFC:** `CO2SENSOR`
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `PPB` | Brick |
| `PPM` | Brick |

## `COConcentration` — CO concentration

- **Brick quantity:** `brick:CO_Concentration`
- **Accepted Brick classes:** `CO_Level_Sensor`, `CO_Sensor`
- **Excluded Brick classes:** `Outside_Air_CO_Sensor`, `Return_Air_CO_Sensor`
- **IFC:** `COSENSOR`
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `MicroGM-PER-M3` | spo-voc (S24) |
| `MilliGM-PER-M3` | spo-voc (S24) |
| `PPB` | Brick |
| `PPM` | Brick |

## `FormaldehydeConcentration` — formaldehyde concentration

- **Brick quantity:** `brick:Formaldehyde_Concentration`
- **Accepted Brick classes:** `Formaldehyde_Level_Sensor`
- **Excluded Brick classes:** —
- **IFC:** —
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `MicroGM-PER-M3` | spo-voc (S24) |
| `MilliGM-PER-M3` | spo-voc (S24) |
| `PPB` | Brick |
| `PPM` | Brick |

## `Illuminance` — illuminance

- **Brick quantity:** `qudtqk:Illuminance`
- **Accepted Brick classes:** `Illuminance_Sensor`
- **Excluded Brick classes:** `Outside_Illuminance_Sensor`
- **IFC:** `LIGHTSENSOR`
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `FC` | QUDT |
| `LM-PER-FT2` | QUDT |
| `LM-PER-M2` | QUDT |
| `LUX` | QUDT |
| `PHOT` | QUDT |

## `NO2Concentration` — NO₂ concentration

- **Brick quantity:** `brick:NO2_Concentration`
- **Accepted Brick classes:** `NO2_Level_Sensor`
- **Excluded Brick classes:** —
- **IFC:** —
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `MicroGM-PER-M3` | spo-voc (S24) |
| `MilliGM-PER-M3` | spo-voc (S24) |
| `PPB` | Brick |
| `PPM` | Brick |

## `Occupancy` — occupancy

- **Brick quantity:** `brick:Occupancy`
- **Accepted Brick classes:** `Occupancy_Sensor`
- **Excluded Brick classes:** —
- **IFC:** —
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `UNITLESS` | spo-voc (S20) |

## `OccupantCount` — occupant count

- **Brick quantity:** `brick:Occupancy_Count`
- **Accepted Brick classes:** `Occupancy_Count_Sensor`
- **Excluded Brick classes:** —
- **IFC:** —
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `NUM` | spo-voc (S21) |

## `OpenState` — open state

- **Brick quantity:** `qudtqk:Dimensionless`
- **Accepted Brick classes:** `Contact_Sensor`
- **Excluded Brick classes:** —
- **IFC:** `CONTACTSENSOR`
- **Feature of interest default:** none — always stated

| Unit | Source |
|---|---|
| `HeartBeat` | QUDT |
| `UNITLESS` | QUDT |

## `OzoneConcentration` — ozone concentration

- **Brick quantity:** `brick:Ozone_Concentration`
- **Accepted Brick classes:** `Ozone_Level_Sensor`
- **Excluded Brick classes:** —
- **IFC:** —
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `MicroGM-PER-M3` | spo-voc (S24) |
| `MilliGM-PER-M3` | spo-voc (S24) |
| `PPB` | Brick |
| `PPM` | Brick |

## `PM10Concentration` — PM10 concentration

- **Brick quantity:** `brick:PM10_Concentration`
- **Accepted Brick classes:** `PM10_Level_Sensor`, `PM10_Sensor`
- **Excluded Brick classes:** —
- **IFC:** —
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `MicroGM-PER-M3` | Brick |
| `PPB` | Brick |
| `PPM` | Brick |

## `PM1Concentration` — PM1 concentration

- **Brick quantity:** `brick:PM1_Concentration`
- **Accepted Brick classes:** `PM1_Level_Sensor`, `PM1_Sensor`
- **Excluded Brick classes:** —
- **IFC:** —
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `MicroGM-PER-M3` | Brick |
| `PPB` | Brick |
| `PPM` | Brick |

## `PM25Concentration` — PM2.5 concentration

- **Brick quantity:** `brick:PM2.5_Concentration`
- **Accepted Brick classes:** `PM2.5_Level_Sensor`, `PM2.5_Sensor`
- **Excluded Brick classes:** —
- **IFC:** —
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `MicroGM-PER-M3` | Brick |
| `PPB` | Brick |
| `PPM` | Brick |

## `RadonConcentration` — radon concentration

- **Brick quantity:** `brick:Radon_Concentration`
- **Accepted Brick classes:** `Radon_Concentration_Sensor`
- **Excluded Brick classes:** —
- **IFC:** —
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `BQ-PER-M3` | Brick |

## `RelativeHumidity` — relative humidity

- **Brick quantity:** `qudtqk:RelativeHumidity`
- **Accepted Brick classes:** `Relative_Humidity_Sensor`, `Zone_Air_Humidity_Sensor`
- **Excluded Brick classes:** `Exhaust_Air_Humidity_Sensor`, `Mixed_Air_Humidity_Sensor`, `Outside_Air_Humidity_Sensor`, `Return_Air_Humidity_Sensor`, `Supply_Air_Humidity_Sensor`
- **IFC:** `HUMIDITYSENSOR`
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `PERCENT_RH` | QUDT |
| `%` | alias of `PERCENT_RH` (S22) |
| `PERCENT` | alias of `PERCENT_RH` (S22) |

## `TVOCConcentration` — TVOC concentration

- **Brick quantity:** `brick:TVOC_Concentration`
- **Accepted Brick classes:** `TVOC_Level_Sensor`, `TVOC_Sensor`
- **Excluded Brick classes:** —
- **IFC:** —
- **Feature of interest default:** `Zone`

| Unit | Source |
|---|---|
| `MicroGM-PER-M3` | Brick |
| `PPB` | Brick |
| `PPM` | Brick |

---

*To change it: edit `src/spo/resources/ontology/spo-voc.ttl` (or upgrade the Brick / QUDT extracts), then run `tools/generate_observable_table.py`.*
