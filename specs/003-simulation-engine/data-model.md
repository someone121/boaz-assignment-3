# Data Model: Simulation Engine (feature 003)

Entities of the running simulation. The immutable building and message types come from `assignment_3.model`
(feature 001) unchanged: `SimulationConfig`, `Building`, `Elevator`, `Request`, `Response`, `ElevatorState`,
`Passenger`, `RuntimeConfig`, `SimulationRandom`. The public value types (snapshot, metrics, errors) are defined in
[contracts/engine-api.md](contracts/engine-api.md) and only summarized here. Everything else is internal to
`assignment_3.engine` and may change without a joint PR.

## Engine run (internal; public face `SimulationEngine`)

One simulation from time 0 to the end. It is created by `SimulationEngine(...)` / `load_engine(...)` and rebuilt by
`reset`.

| Field | Type | Notes |
|---|---|---|
| `config` | `SimulationConfig` | validated; elevator order = configuration order |
| `runtime` | `RuntimeConfig` | weight distribution, dispatcher name, traffic profile |
| `dispatcher` | `Dispatcher` | configured with `config` before the first request |
| `rng` | `SimulationRandom` | `SimulationRandom(config.seed)`, created once per run (constitution II) |
| `requests` | `tuple[Request, ...]` | the validated file requests, in file order |
| `next_request` | `int` | index of the next file request whose call time has not come |
| `time_s` | `float` | current simulated time, ≥ 0 |
| `cars` | `tuple[Car, ...]` | one per elevator, configuration order |
| `passengers` | `dict[str, PassengerRun]` | by original request id; insertion order = call order (never iterated for decisions without an explicit sort key) |
| `manual_counter` | `int` | next manual number (`M{n}`), 1 after load or reset |
| `events` | `EventLog` | ASSIGN/PICKUP/DROPOFF records and failed attempts |
| `failed` | `DispatcherAnswerError \| None` | set by an invalid dispatcher answer, cleared by reset (research R12) |
| `end_time_s` | `float \| None` | the moment the run last became finished (R14) |

**Invariants** (checked by the post-run invariant checker, SC-002):

- every passenger ends `DELIVERED`;
- every served request has exactly 3 event records;
- no car ever exceeds `max_persons` or `max_weight_kg`;
- a car's `floor` changes by 1 at a time;
- every DROPOFF is later than the passenger's original call;
- the dispatcher was configured before its first `assign`.

## Car (internal)

The live state of one configured elevator.

| Field | Type | Notes |
|---|---|---|
| `elevator` | `Elevator` | static parameters |
| `index` | `int` | position in `config.json` (tie-break order) |
| `state` | `CarState` | see the state machine |
| `phase_start_s` | `float` | when the current state began |
| `phase_end_s` | `float \| None` | when it ends; `None` for `IDLE` (no pending event) |
| `origin` | `float` | position at `phase_start_s` (an exact floor unless re-targeted mid-move) |
| `motion` | `MotionProfile \| None` | set while `MOVING` (dispatch contract) |
| `direction` | `Direction` | current or departure direction (research R5) |
| `target` | `int \| None` | the floor it is moving to or stopped at |
| `riders` | `list[PassengerRun]` | in boarding order |
| `assigned_waiting` | `list[PassengerRun]` | passengers assigned to this car and still waiting |
| `dwell_end_s` | `float \| None` | end of the door-open period (grows when someone joins) |
| `no_retry_this_visit` | `list[PassengerRun]` | waiting passengers who failed to board at this floor (by identity); left out of the plan until the car arrives at another floor (same-visit rule, R6) |

Derived (pure functions of the fields and a time `t`):

- `position(t)`: `origin ± motion.distance_at(t − phase_start_s)` while moving, else `target`.
- `velocity(t)`, `last_floor(t)`.
- `persons = len(riders)`, `load_kg = fsum(r.weight_kg for r in riders)`.
- `route()`: the output of `plan_route` (research R5).
- `to_state(t) -> ElevatorState(elevator_id, t, last_floor(t), queue=route(), persons, load_kg)`.

### State machine (FR-004, research R4)

```text
IDLE ──(stop here)──► DOORS_OPENING ──(door_open_s)──► DOORS_OPEN ──(dwell ends)──► DOORS_CLOSING
 │                        ▲                                                             │
 │ (stop elsewhere)       │ (arrival)                                     (door_close_s)│
 ▼                        │                                       nothing planned → IDLE
MOVING ───────────────────┘                                       stop here       → DOORS_OPENING
 ▲                                                                stop elsewhere  → MOVING
 └──────────────────────────────────────────────────────────────────────────────────────┘
```

While `MOVING`, a change of the first planned stop re-targets the motion from the current position and speed.

| From | Event | To | Effect |
|---|---|---|---|
| `IDLE` | planned stop at current floor | `DOORS_OPENING` | `phase_end = t + door_open_s` |
| `IDLE` | planned stop elsewhere | `MOVING` | `motion = plan_motion(d, 0, …)` |
| `MOVING` | first planned stop changes | `MOVING` | new `motion` from current position and speed |
| `MOVING` | `phase_end` reached | `DOORS_OPENING` | position snapped to `target`; arriving clears `no_retry_this_visit` |
| `DOORS_OPENING` | `phase_end` reached | `DOORS_OPEN` | DROPOFFs; fix the departure direction; PICKUPs / failed attempts; dwell = Σ boarding times |
| `DOORS_OPEN` | passenger joins (R6) | `DOORS_OPEN` | PICKUP at call time; dwell += their boarding time |
| `DOORS_OPEN` | dwell ends | `DOORS_CLOSING` | `phase_end = t + door_close_s` |
| `DOORS_CLOSING` | `phase_end` reached | `IDLE` / `DOORS_OPENING` / `MOVING` | by the first planned stop: none / here / elsewhere |

`DoorState` (public): `CLOSED` for `IDLE` and `MOVING`, `OPENING`, `OPEN`, `CLOSING`.

## Passenger in the run: `PassengerRun` (internal)

Wraps the immutable `model.Passenger` (original id, original time, src, dst, keyed weight, attempt).

| Field | Type | Notes |
|---|---|---|
| `passenger` | `Passenger` | `current_request_id` gives `R17`, `R17-2`, …; replaced by `retry()` on failure |
| `call_time_s` | `float` | time of the current call (original time, or the last fail time) |
| `status` | `PassengerStatus` | `WAITING`, `RIDING`, `DELIVERED` |
| `elevator_id` | `str` | assigned elevator of the current call |
| `pickup_s` | `float \| None` | set at PICKUP |
| `dropoff_s` | `float \| None` | set at DROPOFF |
| `manual` | `bool` | created through `add_request` |

- **Weight**: `passenger_weight(rng, original_id, runtime.passenger_weight_kg)`.
- **Boarding time**: `boarding_time(rng, original_id, car.elevator.boarding_time_s)`, keyed on the original id and
  using the serving elevator's parameters. The same value is used to alight.

Lifecycle:

```text
WAITING ──(board at stop or join open doors)──► RIDING ──(doors open at dst)──► DELIVERED
   │  ▲
   └──┘ failed attempt: FailedAttempt recorded; passenger = passenger.retry(); call_time = fail time;
        re-assigned through the dispatcher at the same instant (research R6)
```

## Event records (internal; written by the writers)

```python
class EventKind(StrEnum): ASSIGN = "ASSIGN"; PICKUP = "PICKUP"; DROPOFF = "DROPOFF"
class FailReason(StrEnum): FULL_PERSONS = "FULL_PERSONS"; FULL_WEIGHT = "FULL_WEIGHT"

@dataclass(frozen=True, slots=True)
class EventRecord:            # one output.csv row
    request_id: str; time_s: float; src: int; dst: int; elevator_id: str; event: EventKind; floor: int

@dataclass(frozen=True, slots=True)
class FailedAttempt:          # one failed_requests.csv row
    request_id: str; time_s: float; src: int; dst: int; elevator_id: str
    fail_time_s: float; reason: FailReason; new_request_id: str
```

- `EventLog` keeps the records per current request id. When an attempt fails, its ASSIGN record is removed from the
  rows that `output.csv` will get, and a `FailedAttempt` is added (FR-014).
- Order on writing: `files.md`.

## Metrics (public types in engine-api.md)

- `LiveMetrics` (public): computed by `snapshot()` in one pass over the passengers. `avg_wait_s` is over those
  with `pickup_s` set, `avg_total_s` over `DELIVERED`, and the counts are by `PassengerRun.status`.
  `failed_attempts` is the number of `FailedAttempt` records.
- `MetricsSummary` / `TimeStats` (public): computed from the delivered `PassengerRun`s:
  - wait = `pickup_s − original_time_s`;
  - ride = `dropoff_s − pickup_s`;
  - total = `dropoff_s − original_time_s`.
  Averages use `math.fsum`, `p95` is the nearest rank, and the values are `None` when nobody was delivered.

## Snapshot (public; engine-api.md)

`Snapshot(time_s, elevators: tuple[ElevatorView, ...], floors: tuple[FloorWaiting, ...], metrics: LiveMetrics,
pending_requests, finished)`. It is built from cars and passengers at the current time. All parts are frozen
dataclasses and tuples, so it shares no mutable state with the engine. It is cached until the next event or time
change.

## Dispatch side (public; dispatch-api.md)

- `Dispatcher` protocol (`configure`, `assign`), `DispatcherNotConfiguredError`, `UnknownDispatcherError`,
  `create_dispatcher`, `available_dispatchers`.
- `FcfsDispatcher`: internal model = configured `SimulationConfig` + the `ElevatorState`s it receives.
- `MotionProfile`, `plan_motion`, `travel_time`, `stopping_distance`.

## Relationships

```text
SimulationEngine 1 ── * Car ── 1 Elevator (model)
SimulationEngine 1 ── * PassengerRun ── 1 Passenger (model)
Car 1 ── * PassengerRun (riders, assigned_waiting)
SimulationEngine 1 ── 1 Dispatcher (protocol)  ◄── FcfsDispatcher (feature 004: SCAN, CostInsertion, Remote)
SimulationEngine 1 ── 1 EventLog ── * EventRecord, * FailedAttempt
SimulationEngine ──snapshot()──► Snapshot ── * ElevatorView ── * RiderView ; * FloorWaiting ── * WaitingView
```
