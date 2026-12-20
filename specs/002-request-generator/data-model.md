# Data Model: Request Generator (feature 002, item 7)

Existing types from `assignment_3.model` (feature 001) are used unchanged: `SimulationConfig`, `Building`,
`Floors`, `TrafficParams`, `TrafficProfile`, `Request`, `SimulationRandom`. New types live in
`assignment_3.generator`.

## Inputs (existing)

| Entity | Fields used | Source | Constraints |
|---|---|---|---|
| `SimulationConfig` | `seed`, `building` | `load_simulation_config(path)` | schema + the 8 semantic rules (feature 001) |
| `Building` | `floors`, `elevators[*].floors`, `lobby_floor` | inside the config | rule 7: a given lobby is a building floor |
| `TrafficParams` | `profile`, `arrival_rate_per_s`, `duration_s` | `load_runtime_config(path).traffic` | rate > 0, duration > 0 (runtime schema) |

## New types

### `TripKind` (StrEnum)

| Value | Pairs `(src, dst)` (all servable, `src ≠ dst`, `L` = lobby) |
|---|---|
| `from_lobby` | `src = L` |
| `to_lobby` | `dst = L` |
| `between` | `src ≠ L` and `dst ≠ L` |
| `any` | all servable pairs (used by `inter_floor`) |

### `PROFILE_SHARES` (constant mapping)

| Profile | Kinds and shares, in this order |
|---|---|
| `up_peak` | `from_lobby` 0.85, `to_lobby` 0.05, `between` 0.10 |
| `down_peak` | `from_lobby` 0.05, `to_lobby` 0.85, `between` 0.10 |
| `lunch` | `from_lobby` 0.45, `to_lobby` 0.45, `between` 0.10 |
| `inter_floor` | `any` 1.0 |

Each profile's shares sum to 1. Fixed in code (spec FR-008), not configurable.

### `TripTable` (frozen)

| Field | Type | Meaning / constraint |
|---|---|---|
| `lobby` | `int` | from `lobby_floor(building)` (research R7) |
| `pairs` | `Mapping[TripKind, tuple[tuple[int, int], ...]]` | each tuple sorted ascending by `(src, dst)`, no duplicates; every pair has `src ≠ dst` and a non-empty `Building.eligible_elevators(src, dst)`; `pairs[ANY]` is the union of the other three |

Built by `TripTable.for_building(building)`. `is_empty` is true when `pairs[ANY]` is empty.

### `RequestGenerationError` (Exception)

Raised by `generate_requests` with a message; cases: no servable pair (FR-009), expected count above
`MAX_EXPECTED_REQUESTS` (FR-014).

### Constants

| Name | Value | Use |
|---|---|---|
| `STREAM_NAME` | `"generator.requests"` | name of the `SimulationRandom.stream` sub-stream |
| `MAX_EXPECTED_REQUESTS` | `1_000_000` | upper bound on `arrival_rate_per_s × duration_s` |
| `DEFAULT_OUTPUT` | `Path("data/requests.csv")` | CLI default |

## Output: generated `Request` sequence

| Field | Rule |
|---|---|
| `request_id` | `f"R{n}"`, `n = 1, 2, …` in time order, no gaps (FR-011) |
| `time_s` | `h / 100` with integer `h ≥ 0`; strictly increasing; `< duration_s` (FR-004, FR-005) |
| `src`, `dst` | a pair from `TripTable.pairs[kind]` (FR-006, FR-008) |

## Generation state per call (draw order, research R2)

```text
t = 0.0; prev_h = -1; n = 0
loop:
    t += rng.expovariate(rate)            # draw 1
    if t >= duration: stop
    kind = choose_kind(rng.random())      # draw 2 (not for inter_floor)
    (src, dst) = pairs[kind][rng.randrange(len(pairs[kind]))]   # draw 3
    h = max(round(t * 100), prev_h + 1)
    if h / 100 >= duration: stop
    n += 1; emit Request(f"R{n}", h / 100, src, dst); prev_h = h
```

## File: `requests.csv` (CONTRACT.md §11)

```text
request_id,time_s,src,dst\n
R1,3.10,0,7\n
```

UTF-8 without BOM, `,` separator, `.` decimal, `time_s` with exactly two decimals, integers for floors, LF line
endings, final newline. A run with no calls gives the header line only.
