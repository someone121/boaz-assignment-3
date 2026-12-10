# Research: Simulation Engine (feature 003)

Phase 0 of the plan. Each entry records a decision, why it was taken, and what else was considered. Nothing
here changes the frozen contract or the `assignment_3.model` interface of feature 001.

## R1. Packages and layering

- **Decision**: two new packages, chosen by the user on 2026-12-06:
  - `assignment_3.dispatch`: the `Dispatcher` interface (`configure`, `assign`), the dispatcher registry, the
    temporary FCFS dispatcher and the motion (kinematics) helpers. Feature 004 adds SCAN and CostInsertion here.
  - `assignment_3.engine`: the simulation, the request-file reader, the output writers, the metrics, the GUI-facing
    API and the headless command line.
  - Dependencies point one way: `engine → dispatch → model`. The GUI (feature 005) depends only on the public names
    of `assignment_3.engine` (R11).
- **Rationale**: constitution III lists `dispatch` and `engine` as separate layers. The engine must not know which
  dispatcher it is using, so it sees only the `Dispatcher` protocol. Choosing a dispatcher by name happens in the
  registry, called by the loader and the command line, not by the engine class.
- **Alternatives**: putting the interface in `engine` (rejected: dispatchers would then depend on the engine layer,
  and feature 004 would edit engine files). Putting it in `model` (rejected: `model` is a shared [S] package that
  holds no behaviour, and changing it needs a joint PR).

## R2. Time model: event-driven inside caller-chosen steps

- **Decision**:
  - The engine keeps simulated time `t`.
  - `advance(dt)` sets `target = t + dt`. It then repeats: find the earliest pending event time `e ≤ target`,
    process every event at `e` in the fixed order of R2.1, and continue until no event is left at or before
    `target`. Finally it sets `t = target`.
  - Pending events are: the next file request's call time, and each car's next phase end (motion end, doors fully
    open, dwell end, doors fully closed).
  - Each car's motion is stored as closed-form phases (R3). Position and velocity at any `t` are computed from
    them, never accumulated step by step.
  - **No state is re-based at a step boundary.** Only events change state, so the step sizes cannot change any
    event time (FR-002, FR-032).
- **R2.1 Order at one instant** (FR-031):
  1. Car phase ends, in configuration order. Inside one car: drop-offs in boarding order, then boarding decisions in
     call order (original call time, then request id).
  2. Re-requests created by step 1, in the order they were created.
  3. File requests due at this instant, in file order.
  4. Manual requests are added between advances at the current time, so they always come after the file requests
     of that instant.
  - Processing an event can create new events at the same instant (for example zero door times). The loop picks
    them up before time moves on.
- **Rationale**: exact event times make the output independent of the step size, which a fixed-`dt` integrator
  cannot guarantee. Finding the next event by scanning the cars (at most 8 in the GUI scenario) is simpler than a
  heap with stale entries, and fast enough (R15).
- **Alternatives**: fixed-step integration (rejected: depends on `dt`, breaks FR-032); a global event heap
  (rejected: cars re-plan when requests arrive, so heap entries go stale and need cancelling; scanning is simpler).

## R3. Motion profile

- **Decision**: one trajectory function, in `assignment_3.dispatch.motion`, used by both the engine and dispatchers.
  - A car moves toward a target floor at distance `d > 0` (floors) with current speed `v0 ≥ 0` toward it,
    acceleration `a` (= deceleration) and top speed `vmax`.
  - It can stop there only if `d ≥ v0² / (2a)` (stopping distance). A floor closer than that is "not reachable"
    on this pass.
  - Peak speed `vp = min(vmax, sqrt(a·d + v0²/2))`.
  - Phases:
    - accelerate from `v0` to `vp`, taking `(vp − v0)/a` s over `(vp² − v0²)/(2a)` floors;
    - cruise at `vp` for `(d − d_acc − d_dec)/vp` s, which is zero when `vp < vmax`;
    - decelerate from `vp` to 0, taking `vp/a` s over `vp²/(2a)` floors.
  - From rest (`v0 = 0`), the trip time is `T(d) = d/vmax + vmax/a` when `d ≥ vmax²/a`, else `2·sqrt(d/a)`, so a
    short trip accelerates to the midpoint and has no cruise (FR-003).
  - Example: `a = 1`, `vmax = 2`, `d = 7` gives `T = 3.5 + 2 = 5.5` s.
  - At arrival the position is set to the exact target floor, so no rounding drift builds up.
  - Reachability uses a tolerance of `1e-9` floors. It is a fixed constant, so the result stays deterministic.
- **Re-targeting**: when the car's next stop changes while it is moving (a new stop on the way, or the turning
  point moving further, R5), a new trajectory starts from the current position and velocity at that event time.
  The new target is always reachable, because the planner only offers reachable floors.
- **Last-passed floor**: `floor(position)` when moving up and `ceil(position)` when moving down, so it changes by one
  integer floor at a time (FR-005, contract §8). When stopped it is the floor the car is at.
- **Rationale**: closed-form phases give exact, step-independent event times and positions. Sharing the function
  keeps the FCFS free-time estimate (R7) and the engine's real motion the same model.
- **Alternatives**: separate copies in engine and dispatch (rejected: they could drift apart); putting it in `model`
  (rejected: would change a shared package, see R1).

## R4. Car state machine and door cycle

- **Decision**: states `IDLE`, `MOVING`, `DOORS_OPENING`, `DOORS_OPEN`, `DOORS_CLOSING` (data-model.md, Car).
  - `IDLE` → `DOORS_OPENING` when its next planned stop is the floor it is at; → `MOVING` when the next stop is
    elsewhere.
  - `MOVING` → `DOORS_OPENING` on arrival.
  - `DOORS_OPENING` lasts `door_open_s`. When the doors are fully open (time `t_open`), everything is decided at
    once, in this order:
    1. riders for this floor alight, and DROPOFF is logged at `t_open`;
    2. the departure direction is fixed (R5);
    3. waiting passengers assigned to this car who may board on this pass are checked in call order. Each one
       either boards (PICKUP at `t_open`) or fails (R6).
    The dwell is the sum of the keyed boarding times of everyone who alighted and boarded, using this elevator's
    `boarding_time_s` parameters.
  - `DOORS_OPEN` → `DOORS_CLOSING` when the dwell ends. A passenger who joins during the dwell (R6) adds their
    boarding time to it.
  - `DOORS_CLOSING` lasts `door_close_s`. When the doors are closed: → `IDLE` if nothing is planned, → `DOORS_OPENING`
    again if the next stop is this floor (a passenger arrived while the doors were closing), else → `MOVING`.
  - The car never moves unless its doors are closed (FR-004). An idle car stays where it is; there is no parking
    or homing to the lobby.
- **Rationale**: deciding everything at `t_open` matches contract §12 (PICKUP and DROPOFF at doors fully open). It
  also gives one exact instant for the capacity check.

## R5. Collective-sweep route planner

- **Decision**: a pure function `plan_route(...)` in `assignment_3.engine.route`. Its inputs are the car's position,
  direction, nearest reachable floor in that direction, riders' destinations, and its assigned waiting passengers
  `(src, dst)`. It returns the ordered list of planned stops. The engine drives the car to the first stop, and the
  same list (never the same floor twice in a row) is the `ElevatorState.queue` (FR-008). A moving car always has a
  stop at or beyond its nearest reachable floor (it is heading to one); the planner rejects any other input.
  - It simulates the sweep symbolically:
    1. While any stop lies ahead in the current direction, go to the nearest one. A stop is a rider's
       destination, a waiting passenger's source when that passenger goes the same way, or the farthest
       opposite-direction pickup, which is the turning point.
    2. At each stop, drop riders, pick up passengers whose direction matches the departure direction, and add their
       destinations.
    3. Then reverse.
  - **Departure direction at a stop**: keep the current direction if any stop is still ahead in it, else reverse if
    any stop is behind, else `none`. A waiting passenger at this floor going the current direction counts as a stop
    ahead (their destination lies ahead; the car stopped there for them). An idle car takes the direction of its nearest stop. On a tie it takes the stop
    of the passenger assigned first. If it is idle at the floor itself, it takes the direction of the first waiting
    passenger there in call order.
  - A waiting passenger boards only if their direction equals the departure direction. Otherwise the car serves
    them on a later pass (FR-006, FR-007).
- **Rationale**: one pure, separately tested function decides both the motion and the reported queue. The dispatcher
  therefore sees exactly the plan the engine will carry out.
- **Alternatives**: a nearest-stop-first policy (rejected by the user in clarify Q1); keeping the queue as a
  separate structure from the motion logic (rejected: the two could disagree).

## R6. Boarding, capacity and re-requests

- **Decision**:
  - Capacity check per passenger, in call order, after alighting: board only if `persons + 1 ≤ max_persons`
    and `load_kg + weight ≤ max_weight_kg`. The persons limit is checked first, so a passenger who breaks both
    limits fails with `FULL_PERSONS` (FR-012, FR-013).
  - **Failure**:
    - A failed attempt is recorded at `t_open` with `fail_time_s = t_open`.
    - The passenger becomes `retry()` (id `<original>-k`), and the new request is sent to the dispatcher at the
      same instant (R2.1 step 2). It is called at `t_open`, so its ASSIGN row carries `t_open`.
  - **Same-visit rule**: a re-request assigned back to the car it just failed on does not board during the same door
    opening. It waits for the car's next stop at that floor. Without this rule, a full car could fail the same
    passenger again and again at one instant.
    - The car holds such a passenger (`Car.hold`) and leaves them out of its plan until it **arrives at another floor** (a zero-time departure that is undone at the same instant does not end the visit).
      Clearing the hold when the doors close would make the full car reopen for them at once and fail them again,
      forever (found in T018).
    - A car with nothing else to do stays idle with the hold. That only happens when the passenger failed on an
      otherwise empty car, i.e. they are too heavy for it; reopening would only fail again. `run_to_completion`
      then raises `RuntimeError`. Dispatchers cannot avoid this case today, because the contract messages do not
      carry passenger weights; the load-time too-heavy check only rejects passengers no serving car can carry.
  - **Joining open doors**:
    - A request whose assigned car is at its source with doors `OPEN` (not closing) joins without reopening, if the
      departure direction is the passenger's or `none`.
    - PICKUP is logged at the call time (FR-017), and the passenger's boarding time extends the dwell.
    - A joiner who does not fit fails at the call time.
  - **Id clashes**: a file id that equals `<another file id>-<k>` (k ≥ 2) is rejected when the file is loaded,
    because that re-request id is reserved. Ids of the form `M<n>` are reserved for manual requests (clarify Q3).
  - **Too heavy**: a passenger whose keyed weight exceeds `max_weight_kg` of every elevator serving both of their
    floors is rejected when the file is loaded (spec edge case).
- **Rationale**: the rules make every capacity outcome a pure function of state at one instant. The id checks keep
  `request_id` unique across a run, which the contract requires (§9).

## R7. Dispatcher interface, registry and the temporary FCFS

- **Decision**:
  - `Dispatcher` is a `typing.Protocol` (runtime-checkable) with `configure(config: SimulationConfig) -> None` and
    `assign(request: Request, elevator_states: Sequence[ElevatorState]) -> Response`.
  - Calling `assign` before `configure` raises `DispatcherNotConfiguredError` (constitution IV).
  - `create_dispatcher(params: DispatcherParams, *, esp32: Esp32Params | None = None) -> Dispatcher` builds one by
    `DispatcherName`; `esp32` is used only by Remote (feature 004). A name with no implementation yet (SCAN,
    CostInsertion, Remote) raises `UnknownDispatcherError`, which lists the available names (FR-024).
  - **FCFS** (temporary, clarify Q2):
    - Its internal model is only the `SimulationConfig` it was configured with and the states it receives
      (constitution IV).
    - For each eligible elevator, the time it becomes free is `state.time_s` plus, for each stop in `state.queue`
      from `state.floor`, `T(|Δfloor|)` (R3, from rest) plus `door_open_s + door_close_s`.
    - It ignores boarding times and the current velocity, because the contract state has neither. An empty queue
      means the elevator is free at `state.time_s`.
    - "Has room" means `persons < max_persons` and `load_kg < max_weight_kg`. The request carries no weight, so
      this is the best check a contract-only dispatcher can make.
    - It picks the minimum free time among eligible elevators with room. Ties go to configuration order. If no
      eligible elevator has room, it picks among all eligible elevators the same way; the passenger then fails and
      retries (R6). This fallback is a recorded deviation from constitution IV (plan, Complexity Tracking).
- **Rationale**: a Protocol lets feature 004's classes and test doubles conform without inheriting from anything.
  Estimating only from the contract messages keeps FCFS portable to the ESP32 (item 11 parity).
- **Alternatives**: an abstract base class (rejected: forces inheritance; not needed); letting FCFS read engine
  internals (rejected: breaks constitution III and IV).

## R8. Reading `requests.csv`

- **Decision**: `read_requests(path) -> tuple[Request, ...]` in `assignment_3.engine.requests_io`. It reads the file
  as `utf-8-sig`, so a BOM is accepted as in feature 001's JSON reader. It collects every problem as
  `RowProblem(line, request_id, message)` and raises one `RequestFileError` listing them all (FR-019). The checks:
  - the header is exactly `request_id,time_s,src,dst`;
  - each row has 4 fields;
  - the id is not empty;
  - `time_s` is a finite decimal ≥ 0;
  - `src` and `dst` are integers written without a decimal point;
  - no duplicate ids;
  - rows are sorted by `(time_s, request_id)`, with ids compared as text as in the contract §11 example;
  - reserved ids (R6) are rejected.
  Rule 6 and the too-heavy check need the building and runtime settings, so they run when the engine is built or
  reset, still before anything is simulated. To report **every** problem at once (FR-019), the loader uses an
  internal lenient parse, `parse_request_rows(path) -> (well-formed requests with their line numbers, problems)`,
  runs rule 6 and too-heavy on the well-formed rows, and raises one `RequestFileError` with both lists merged and
  sorted by line. The public `read_requests` raises on the row checks alone. A blank last line is ignored.
- **Rationale**: one pass, all problems at once, with line numbers, as feature 001 does for JSON paths.

## R9. Output files

- **Decision**:
  - `output.csv`:
    - The contract header, `\n` line endings, UTF-8 without BOM.
    - Rows are grouped per request (ASSIGN, PICKUP, DROPOFF). Requests are ordered by exact ASSIGN time, then
      `request_id` as text.
    - Times are written with `f"{t:.2f}"` and floors as integers (FR-016–FR-018).
  - `failed_requests.csv`: the CLAUDE.md header, one row per failed attempt, ordered by `fail_time_s` then
    `request_id`, with times in the same 2-decimal format (FR-014).
  - **Atomic writing**: all three files are written to temporary files in the target folder, then each is moved
    into place with `os.replace`. If any write fails, the temporary files are removed and `OutputWriteError` is
    raised, so no partial files are left (FR-025).
  - **Mid-run writing** (GUI): the files hold every event so far. A request still waiting has only its ASSIGN row
    (clarify Q4).
- **Rationale**: a fixed format and fixed sort keys give byte-identical files (FR-018, SC-001).

## R10. Metrics and `metrics.json`

- **Decision**:
  - For each delivered passenger: wait = PICKUP − original call time, ride = DROPOFF − PICKUP, total = DROPOFF −
    original call time. These use exact internal times, not the rounded file values (FR-020, spec Assumptions).
  - `avg` uses `math.fsum` / n, so the result does not depend on summation order.
  - `p95` is the nearest-rank value: the value at index `ceil(0.95·n) − 1` of the sorted list.
  - With no delivered passenger, `avg`, `max` and `p95` are `null`.
  - `metrics.json` (clarify Q5): key order as in data-model.md (MetricsSummary). Numbers are rounded to 2
    decimals, written with `json.dumps(..., indent=2)` plus a final `\n`, in UTF-8.
  - The traffic profile is `runtime.traffic.profile`, the generator setting of the run. The engine cannot check
    that the request file was really generated with it.
  - Live metrics (FR-022) are computed when a snapshot is built, by one pass over the passengers of the run. With at
    most a few hundred passengers in the system this is cheap (SC-005), and it avoids a second set of counters that
    could drift from the passenger records. The snapshot is cached until the next event (R15).
- **Rationale**: fixed key order and rounding give byte-identical files. Nearest-rank needs no interpolation and is
  easy to recompute by hand (SC-006).

## R11. GUI-facing API shape

- **Decision**:
  - One module, `assignment_3.engine.api`, holds the whole shared interface: the `EngineApi` protocol, the snapshot
    and metrics value types (frozen, slotted dataclasses holding only tuples), the enums, `OutputFiles` and the
    errors.
  - It imports only the standard library and `assignment_3.model`.
  - It is the first module implemented (tasks Phase 2) and is pushed at once, so the partner can build the GUI
    against a fake `EngineApi` before the engine exists.
  - `SimulationEngine` implements `EngineApi`; `load_engine(...)` builds one from file paths.
  - The full contract is [contracts/engine-api.md](contracts/engine-api.md).
- **Rationale**: one small, dependency-light module is easy to review, to fake and to keep stable (FR-030). A Protocol
  lets the fake and the real engine be swapped without inheritance.
- **Alternatives**: exposing the engine class only (rejected: the partner would have to wait for it or copy its
  internals); returning mutable dicts from `snapshot()` (rejected: FR-027 requires immutability, and dataclasses
  give typed fields).

## R12. Invalid dispatcher answers

- **Decision**:
  - Every `Response` is checked with `response_violations` (rule 8, plus unknown elevator and mismatched request
    id).
  - On a violation the engine stops processing at that instant. The request is not added. The engine becomes
    *failed* and raises `DispatcherAnswerError(request, response, violations)`.
  - After that, `advance`, `add_request` and `run_to_completion` raise `EngineFailedError` until `reset`.
    `snapshot` and `write_outputs` still work.
- **Rationale**: SC-008 requires that no rejected input leaves a partly changed state. Every event before the
  offending one was complete, and the offending request is not applied, so the state is consistent at one instant.
  A full roll-back of everything since the last advance would add complexity and gain nothing.

## R13. Reset

- **Decision**: `reset(config=None)` does the following:
  1. Re-validates the given (or current) configuration through `parse_simulation_config(config.to_contract())`.
     This applies schema and rules 1–5 and 7 to a configuration the GUI built in code.
  2. Re-checks every file request against the new building (rule 6, too-heavy).
  3. Only if both pass: discards all run state, sets time to 0, resets the manual counter to `M1`, places the cars
     at `initial_floor` with closed doors, and calls `dispatcher.configure(new_config)`.
  - Failures raise `ContractValidationError` (feature 001) or `RequestFileError`, and the engine keeps its previous
    state (FR-029). `reset` also clears the failed state of R12.
- **Rationale**: model objects built in code are not validated (feature 001 known limit), so validating at the reset
  boundary is required. Re-checking requests catches an elevator removal that leaves some request unservable.

## R14. "Finished" and the end time

- **Decision**: a run is finished when no file request is still to come, no passenger is waiting or riding, and
  every car is `IDLE` with closed doors. The end time is the moment that last becomes true. `run_to_completion()`
  stops there, so the end time is the same for the CLI and the GUI.
  - A manual request after that makes the run unfinished again (clarify Q4). Advancing a finished run only moves
    `t` forward, because no event is pending.
  - `metrics.json` records the end time, or the current time when written before the end, together with a
    `finished` flag.

## R15. Performance

- **Decision**:
  - For each event, the engine scans at most N cars for their next phase end and re-plans only the car that was
    assigned or reached a stop.
  - Route planning is O(k log k) for k passengers on that car.
  - Snapshots are built from per-car tuples, cached until the next event, so several snapshots between two
    events cost almost nothing.
  - Expected cost for 10,000 requests in a 4-car building: about 10 events per request, which is well under
    SC-004's 60 s. A benchmark test checks SC-004 and SC-005 (marked `slow`, run in quickstart §5).
- **Alternatives**: incremental snapshots or numpy (rejected: no measurable need; constitution VII forbids extra
  dependencies without a reason).

## R16. Test approach (item 9)

- **Decision**:
  - Unit tests per module: motion formulas, route planner cases, state machine transitions, the capacity and
    re-request flow, request-file problems, writers, metrics including nearest-rank edge cases, FCFS selection
    and ties, and the registry.
  - Hand-worked golden scenarios (SC-003) under `tests/engine/golden/`.
  - A reusable post-run invariant checker (`tests/engine/invariants.py`) that runs after every engine test
    (SC-002).
  - Step-size equivalence tests for 0.05, 0.5, 5 s and one go (SC-001), on three request files: up-peak,
    down-peak and mixed.
  - An independent metrics recomputation from the two CSV files (SC-006).
  - Contract tests for every `EngineApi` operation, run against `SimulationEngine` (SC-007).
  - CLI tests with `tmp_path`.
  - The coverage source in `pyproject.toml` grows to include `assignment_3.dispatch` and `assignment_3.engine`,
    keeping at least 80% (constitution V).
- **Rationale**: covers every mandatory test area of constitution V that this feature touches.
