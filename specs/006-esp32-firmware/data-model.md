# Data Model: ESP32 Dispatch Firmware (006)

The device holds the C++ counterparts of the contract types and of feature 004's dispatcher state. Field names follow the contract (snake_case on the wire); the C++ names are the same. All memory is static ([research R5](research.md#r5-memory-and-limits-fr-015)).

## Contract messages (input)

### SimulationConfigIn

Read from a line with key `building`. Only the fields the algorithms use are kept; other keys are ignored (research R6).

| Field | Type | Check on the device |
|---|---|---|
| `seed` | number | present and a number; never converted (no schema bounds, unused) |
| `building.floors` | Floors | range `{min,max}` with min ≤ max, or a non-empty list of ≤ 256 whole numbers in any order (sorted; a repeat is refused, as `Floors.from_list`) |
| `building.elevators` | 1..16 × ElevatorConfig | count within `MAX_ELEVATORS`; ids unique (byte comparison for equality only, never ordering) |

### ElevatorConfig (one per elevator, in config order; the index is the canonical order)

| Field | Type | Check |
|---|---|---|
| `id` | string, 1–63 bytes | length; no NUL byte (`\u0000`), which a C string cannot hold. The contract only requires a non-empty string, and the engine never produces a NUL. |
| `floors` | Floors | as above |
| `initial_floor` | integer | present and a whole number (unused by the algorithms) |
| `max_persons` | integer | ≥ 1 |
| `max_weight_kg` | double | > 0 |
| `door_open_s`, `door_close_s` | double | ≥ 0 |
| `max_speed_floors_per_s`, `acceleration_floors_per_s2` | double | > 0 (motion divides by them) |
| `boarding_time_s.mean` (`std`, `min` read but unused by the algorithms) | double | mean ≥ 0 |

### Floors

| Form | Storage | Membership |
|---|---|---|
| range | `lowest`, `highest` | `lowest ≤ f ≤ highest`, never expanded |
| list | sorted `int32[≤256]`, count | binary search |

### ElevatorStateIn (key `queue`)

| Field | Type | Check |
|---|---|---|
| `elevator_id` | string | must match a configured id (by bytes) |
| `time_s` | double | present |
| `floor` | integer | present |
| `queue` | integer array, ≤ 256 | each an integer |
| `persons` | integer or absent | absent counts as room (004 FR-003) |
| `load_kg` | double or absent | absent counts as room |

### RequestIn (key `src`)

| Field | Type | Check |
|---|---|---|
| `request_id` | string, 1–63 bytes | longer → no answer (parity-vectors.md rule 9) |
| `time_s` | double | present |
| `src`, `dst` | integer | present. No other check at parse time; the algorithms then decide as Python does: no eligible elevator → no answer; `src == dst` → FCFS and SCAN answer, CostInsertion gives no answer (`sweep._check_floors`) |

"Integer" everywhere means a whole number within `int32`, written as `4` or `4.0` (Python's `_int` accepts both).

## Contract message (output)

### Response

`{"request_id":"<echoed bytes>","elevator_id":"<configured id>"}` + `\n`. Key order as `Response.to_contract()`. Nothing else is ever written to the TCP client.

## Device state

### Model (reset at each `SimulationConfig`)

| Part | Content |
|---|---|
| `configured` | bool |
| `algorithm`, `alpha` | the settings **applied** at this configure (see Settings) |
| `elevators[16]` | ElevatorConfig |
| `building_floors` | Floors |
| `book` | CostInsertion passenger book: per elevator up to 64 `RememberedPassenger` |
| `next_seq` | one counter for all elevators; 0 at configure; +1 only when a passenger is remembered |

### RememberedPassenger (CostInsertion; mirrors `cost_insertion.py`)

| Field | Type |
|---|---|
| `seq` | uint32, assignment order (drop the smallest when a 65th arrives) |
| `src`, `dst` | int32 |
| `phase` | Waiting / Riding (from `_classify` against the elevator's queue) |

Python also keeps the `request_id`, but no rule ever reads it. The board leaves it out, which saves 64 KB of RAM (16 × 64 entries × 64 bytes); the `Response` echoes the id from the `Request` itself.

`reconcile(index, state)` runs for every elevator after the states check and before `candidates`, exactly as in Python ([research R4](research.md#r4-porting-the-algorithms-module-for-module)):
1. a passenger whose `dst` is not in the queue is delivered and removed;
2. the others are re-classified by `_classify` (RIDING may go back to WAITING);
3. if `persons` is known, the earliest RIDING passengers (lowest `seq`) are dropped until at most `persons` ride.

A request refused after this point (no eligible elevator, `src == dst` under CostInsertion) has still reconciled the book.

### Collection (per request)

| Field | Content |
|---|---|
| `states[16]` + `seen[16]` | the `ElevatorState` received since the last `Request`, indexed by config order |
| `invalid` | set when a line in the group was bad (too long, malformed, unknown or duplicate id) |

### Session state machine (`wire/session`)

```text
            SimulationConfig ok                 ElevatorState ok
UNCONFIGURED ───────────────────► READY ────────────────────────► COLLECTING
     ▲   ▲                         ▲  ▲                               │  │
     │   │ SimulationConfig bad    │  └── Request: answer or drop ◄───┘  │ ElevatorState ok
     │   └─────────────────────────┤      (collection cleared)           ▼
     │                             │                                COLLECTING
     └── new client / disconnect ──┘
```

- In UNCONFIGURED every `ElevatorState` and `Request` is dropped (logged "not configured").
- A bad `SimulationConfig` in any state → UNCONFIGURED (spec FR-003).
- A bad line inside COLLECTING marks the collection `invalid`; the next `Request` is dropped and the collection cleared.
- **Starting a new group**: an `ElevatorState` whose id is already in the collection:
  - starts a **new collection** when the current one is complete (every elevator seen) or already invalid. This covers a lost `Request`, for example when the bad line was the `Request` itself: the client's next group repeats every id and must still be answered (SC-005);
  - otherwise (an incomplete, valid group) it is a duplicate, and the collection becomes invalid, so the request gets no answer, as Python refuses duplicates (004 FR-006).
- A `Request` in READY (no states) is dropped: the states check fails (FR-005).
- A new client or a disconnect → UNCONFIGURED (spec US4 scenario 4).

### Settings (console; persisted in NVS)

| Field | Values | Default |
|---|---|---|
| `algo` | `fcfs`, `scan`, `costins` | `costins` |
| `alpha` | finite double ≥ 0 | `1.0` |
| `pending` | bool: a change waiting for the next `SimulationConfig` | false |

Applied (copied into the Model) only at `SimulationConfig`.

### LineFramer

A fixed 8192-byte buffer plus a `discarding` flag (the number-quoting copy has its own 24 KB buffer; a line whose quoted copy does not fit is also "line too long"). Bytes accumulate until `\n`; a trailing `\r` is removed. When the buffer fills before `\n`, the framer switches to `discarding` until the next `\n` and reports one "line too long" event (spec FR-014).
