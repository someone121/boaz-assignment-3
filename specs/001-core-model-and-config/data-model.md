# Data Model: Core Domain Model and Configuration (001)

Assignment items: **4** (classes and their attributes), **6** (contract and runtime parameters).
All classes are immutable value objects (`frozen=True, slots=True`) in `src/assignment_3/model/`.
Units: floors (int), floors/s, floors/s², seconds, kg. Method signatures are in
[contracts/python-api.md](contracts/python-api.md).

## Overview

```text
SimulationConfig ──1──► Building ──1──► Floors
   (seed)                  │  └─0..1──► BuildingMetadata
                           └─1..n──► Elevator ──1──► Floors
                                         └──1──► BoardingTimeParams

Request ◄── Passenger.to_request()        Response (request_id, elevator_id)
ElevatorState (elevator_id → Elevator.id) Stop (floor, boarding ids, alighting ids)

RuntimeConfig ──► TrafficParams, WeightDistribution, DispatcherParams, Esp32Params, GuiParams
SimulationRandom(seed) ──► boarding_time(...), passenger_weight(...), stream(name)
```

## Configuration entities (from `config.json`, contract sections 3–7)

### Floors

| Field | Type | Notes |
|---|---|---|
| `form` | `FloorsForm` (`RANGE` / `LIST`) | Remembers the contract form for `to_dict()` |
| `lowest` / `highest` | `int` | Range bounds; for a list, its min and max |
| `values` | `tuple[int, ...]` | Ascending; computed lazily for ranges |

Validation: range `max ≥ min` (rule 4, checked before construction; the constructor also raises
`ValueError` as a safety net); list non-empty and duplicate-free (schema). Queries: `__contains__`,
`issubset`, `__iter__`, `__len__`.

### BoardingTimeParams

| Field | Type | Constraint |
|---|---|---|
| `mean` | `float` | > 0 (schema) |
| `std` | `float` | ≥ 0 (schema) |
| `min` | `float` | ≥ 0 (schema), `min ≤ mean` (rule 5) |

### Elevator

| Field | Type | Constraint / source |
|---|---|---|
| `id` | `str` | non-empty; unique in building (rule 1) |
| `floors` | `Floors` | subset of building floors (rule 2) |
| `initial_floor` | `int` | in `floors` (rule 3) |
| `max_weight_kg` | `float` | > 0 |
| `max_persons` | `int` | ≥ 1 |
| `door_open_s`, `door_close_s` | `float` | ≥ 0 |
| `max_speed_floors_per_s` | `float` | > 0 |
| `acceleration_floors_per_s2` | `float` | > 0 (deceleration equal) |
| `boarding_time_s` | `BoardingTimeParams` | |

### BuildingMetadata (all optional, `None` when absent)

`building_type: BuildingType | None` (`office|residential|hotel|hospital|mixed`), `lobby_floor: int | None`
(must be a building floor, rule 7), `occupants: int | None` (≥ 0), `timezone: str | None`, `notes: str | None`.

### Building

| Field | Type | Notes |
|---|---|---|
| `name` | `str` | non-empty |
| `address` | `str \| None` | |
| `floors` | `Floors` | |
| `metadata` | `BuildingMetadata \| None` | `None` when the key is absent |
| `elevators` | `tuple[Elevator, ...]` | ≥ 1, **configuration order is the canonical order** (clarification Q2) |

Derived (built once in `__post_init__`): id → index map. "Lowest id" in any tie-break = smallest index.

### SimulationConfig

`seed: int` (any integer, including negative), `building: Building`. Round-trips to the contract dict.

## Message entities (contract sections 8–10)

| Entity | Fields | Notes |
|---|---|---|
| `Request` | `request_id: str`, `time_s: float ≥ 0`, `src: int`, `dst: int` | rule 6 checked against a Building |
| `Response` | `request_id: str`, `elevator_id: str` | rule 8 checked against its Request + Building |
| `ElevatorState` | `elevator_id: str`, `time_s: float ≥ 0`, `floor: int`, `queue: tuple[int, ...]`, `persons: int \| None`, `load_kg: float \| None` | empty queue = idle; absent optionals stay `None` and are omitted from `to_dict()` |

## Run-time domain entities (used by later features)

### Passenger

| Field | Type | Notes |
|---|---|---|
| `original_request_id` | `str` | key for all keyed random values (R8) |
| `original_time_s` | `float` | metrics start here (spec, problem definition) |
| `src`, `dst` | `int` | |
| `weight_kg` | `float` | from `passenger_weight(...)` |
| `attempt` | `int` | 1 for the original request, k for `<original>-k` |
| `current_request_id` | `str` (derived) | `original` if attempt = 1, else `f"{original}-{attempt}"` |

State transitions: `attempt 1 --(elevator full at src)--> attempt 2 --> ...` via `retry()`; the
passenger never changes `src`, `dst`, weight or original time.

### Stop

`floor: int`, `boarding: tuple[str, ...]` (current request ids picked up), `alighting: tuple[str, ...]`
(request ids dropped off). A stop with both tuples empty is allowed (e.g. a repositioning move).

## Runtime configuration (`runtime_config.json`, project-owned)

Schema: [contracts/runtime_config.schema.json](contracts/runtime_config.schema.json). Defaults
(committed as `config/runtime_config.default.json`):

| Section.key | Type / range | Default |
|---|---|---|
| `traffic.profile` | `up_peak \| down_peak \| lunch \| inter_floor` | `up_peak` |
| `traffic.arrival_rate_per_s` | number > 0 | `0.2` |
| `traffic.duration_s` | number > 0 | `3600` |
| `passenger_weight_kg.mean` | number > 0 | `75` |
| `passenger_weight_kg.std` | number ≥ 0 | `15` |
| `passenger_weight_kg.min` | number > 0, ≤ mean | `40` |
| `passenger_weight_kg.max` | number ≥ mean | `150` |
| `dispatcher.name` | `FCFS \| SCAN \| CostInsertion \| Remote` | `CostInsertion` |
| `dispatcher.alpha` | number ≥ 0 | `1.0` |
| `dispatcher.fallback` | `FCFS \| SCAN \| CostInsertion` | `CostInsertion` |
| `esp32.host` | non-empty string | `"192.168.4.1"` |
| `esp32.port` | integer 1–65535 | `5000` |
| `esp32.timeout_ms` | integer > 0 | `200` |
| `gui.speed_factor` | number > 0 | `1.0` |

Defaults other than the weight distribution (fixed in clarification Q3) are starting values to be tuned in
item 12 experiments; they are changed by editing the default file, never in code.

## Errors

| Type | Raised when | Carries |
|---|---|---|
| `Violation` (value) | – | `source` (`parse`/`schema`/`semantic`/`runtime`), `rule: int \| None`, `path: str` (JSON-pointer-like, e.g. `/building/elevators/1/floors`), `message: str` |
| `ConfigFileError` | file missing, unreadable, invalid JSON, duplicate key, NaN | `path`, `violations` |
| `ContractValidationError` | schema or semantic rule failure in `config.json` or a message | `path`, `violations` (all of them, ordered) |
| `RuntimeConfigError` | runtime file unknown key / bad value | `path`, `violations` |

All derive from `ConfigError(Exception)`. A failed load never returns a partial object.
