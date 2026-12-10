---

description: "Task list for feature 003-simulation-engine"
---

# Tasks: Simulation Engine

**Input**: Design documents from `/specs/003-simulation-engine/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/engine-api.md](contracts/engine-api.md), [contracts/dispatch-api.md](contracts/dispatch-api.md),
[contracts/files.md](contracts/files.md), [quickstart.md](quickstart.md)

**Assignment items**: 8, 10 (main); 4, 5, 9, 12 (supported). See the traceability table in plan.md.

**Tests**: REQUIRED (constitution V, Test-First). Every task that adds production code is a single
**test-first unit**:
1. **Red**: write the tests listed in the task, run them, and confirm they fail for the expected reason
   (a missing name or a wrong value, not a syntax error).
2. **Green**: write the minimal implementation that makes them pass.
3. **Refactor**: tidy up while staying green.

**Definition of done for every task** (constitution, Development Workflow):

- The whole suite is green.
- `uv run ruff check .` and `uv run ruff format --check .` are clean.
- A code-review pass has been done (ECC python-reviewer / code-reviewer).
- The checkbox is ticked here.
- A short conventional commit is made (`feat:` / `test:` / `chore:` / `docs:`).

Commit only once green; a task never ends with red tests. Push at the end of every phase. T001 is also pushed on
its own as soon as it is committed.

**Organization**: tasks are grouped by user story (spec.md US1–US5) so that each story can be implemented and tested
on its own. US4 (GUI interface) comes before US3 (metrics checks), although both are P2: the partner is waiting for
US4 (plan OQ-1).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1–US5 from spec.md
- Constrained fields are cited as `data-model.md Entity.field`; the constraint text lives there, not here.
- Research decisions are cited as R1–R16 ([research.md](research.md)).

## Path Conventions

Single project, `src/` layout:

- New packages: `src/assignment_3/dispatch/` and `src/assignment_3/engine/`.
- Tests: `tests/dispatch/`, `tests/engine/` and `tests/contract/`.
- Fixtures: `tests/engine/fixtures/`. Golden outputs: `tests/engine/golden/`.
- `src/assignment_3/model/` (feature 001) and `contracts/` are not changed by any task.

---

## Phase 1: Setup — the GUI interface first

**Purpose**: deliver the shared engine interface before anything else, so the partner can build feature 005 against
a fake engine (plan OQ-1, research R11). Then prepare the test configuration.

- [X] T001 Implement the GUI-facing interface module `src/assignment_3/engine/api.py`, exactly as
  [contracts/engine-api.md](contracts/engine-api.md) defines it (everything except `SimulationEngine` and
  `load_engine`):
  - the enums `Direction` and `DoorState`;
  - the frozen views `RiderView`, `WaitingView`, `ElevatorView`, `FloorWaiting`, `LiveMetrics`, `Snapshot` (with
    `waiting_at`);
  - `TimeStats`, `MetricsSummary` (with `to_dict`), `OutputFiles`;
  - the errors `EngineError`, `RowProblem`, `RequestFileError`, `RequestRejectedError`, `DispatcherAnswerError`,
    `EngineFailedError`, `OutputWriteError`;
  - the runtime-checkable `EngineApi` protocol.

  Re-export these names from `src/assignment_3/engine/__init__.py`.

  Tests first, in `tests/engine/test_api.py`:
  - every view and value type is frozen: assigning raises, and its collections are tuples;
  - the enum string values;
  - `Snapshot.waiting_at` returns `()` for a floor with nobody waiting;
  - `MetricsSummary.to_dict()` key order equals the [files.md](contracts/files.md) example, numbers are rounded to
    2 decimals, and the time stats are `None`/`null` with no data;
  - each error exposes its documented attributes, and its `str()` names the offending item;
  - the contract's `FakeEngine` sketch passes `isinstance(..., EngineApi)`, and a class missing one member fails it;
  - an AST scan shows `api.py` imports only the standard library and `assignment_3.model`.

  After the commit, **push the branch at once** and tell the user the partner can start (research R11).
- [X] T002 Update `pyproject.toml`:
  - extend `[tool.coverage.run] source` to `assignment_3.model`, `assignment_3.dispatch` and `assignment_3.engine`;
  - register a `slow` pytest marker and exclude it by default (`addopts` gains `-m "not slow"`, so
    `uv run pytest -m slow …` runs only those tests);
  - create an empty `src/assignment_3/dispatch/__init__.py`.

  Check: `uv run pytest --cov` lists the new packages, and the suite stays green (chore).

**Checkpoint**: `from assignment_3.engine import EngineApi, Snapshot` works. The partner can write a fake engine and
start feature 005.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: the dispatch layer, the motion model, the route planner and the car. Every user story needs them.

**⚠️ CRITICAL**: no user story work can begin until this phase is complete.

- [X] T003 [P] Implement the motion helpers in `src/assignment_3/dispatch/motion.py`: `MotionProfile`,
  `plan_motion`, `travel_time`, `stopping_distance` ([dispatch-api.md](contracts/dispatch-api.md), research R3).

  Tests first, in `tests/dispatch/test_motion.py`:
  - `travel_time` on both branches (no-cruise `2·sqrt(d/a)`, and cruise), including the worked example
    `a=1, vmax=2, d=7 → 5.5 s`, and `0.0` for distance 0;
  - `plan_motion` from rest equals `travel_time`;
  - `plan_motion` from `v0 > 0` (re-accelerating to a farther floor, and a short stop);
  - `ValueError` when the floor is inside the stopping distance (with the `1e-9` tolerance) or `distance <= 0`;
  - `distance_at` and `speed_at` are continuous at phase boundaries, clamped outside `[0, duration]`, and reach
    exactly `distance` and `0.0` at the end.
- [X] T004 [P] Implement the `Dispatcher` protocol and `DispatcherNotConfiguredError` in
  `src/assignment_3/dispatch/base.py` ([dispatch-api.md](contracts/dispatch-api.md), research R7).

  Tests first, in `tests/dispatch/test_protocol.py`:
  - a class with `configure` and `assign` satisfies `isinstance(x, Dispatcher)`, and one without `configure` does
    not;
  - the error is a `RuntimeError`.
- [X] T005 Implement the temporary `FcfsDispatcher` in `src/assignment_3/dispatch/fcfs.py`, following the
  selection rule in [dispatch-api.md](contracts/dispatch-api.md) (research R7; OQ-3 confirmed). Mark it TEMPORARY in
  its docstring. Depends on T003 and T004.

  Tests first, in `tests/dispatch/test_fcfs.py`:
  - `assign` before `configure` raises `DispatcherNotConfiguredError`;
  - only elevators that stop at both `src` and `dst` are picked;
  - the free time is computed from `ElevatorState.queue` (hand-worked: travel plus door times per stop, no boarding);
  - an empty queue means free at `time_s`;
  - "has room" means `persons < max_persons` and `load_kg < max_weight_kg`;
  - when nobody has room, it falls back to all eligible elevators;
  - ties go to configuration order even when the ids sort the other way (`"E10"` listed before `"E2"`);
  - a second `configure` with a different building replaces the internal model;
  - the response's `request_id` echoes the request.
- [X] T006 Implement the registry in `src/assignment_3/dispatch/registry.py`: `available_dispatchers`,
  `create_dispatcher`, `UnknownDispatcherError`. Export every [dispatch-api.md](contracts/dispatch-api.md) name from
  `src/assignment_3/dispatch/__init__.py` (FR-024).

  Tests first, in `tests/dispatch/test_registry.py`:
  - `available_dispatchers() == (DispatcherName.FCFS,)`;
  - `create_dispatcher` returns a new, unconfigured `FcfsDispatcher` on each call;
  - `create_dispatcher(params, esp32=...)` is accepted and FCFS ignores it; `esp32` is keyword-only;
  - `SCAN`, `CostInsertion` and `Remote` each raise `UnknownDispatcherError` with `name` and `available` set, and the
    message `dispatcher 'SCAN' is not available yet; available: FCFS`.
- [X] T007 [P] Implement the collective-sweep planner `plan_route` and the departure-direction rule in
  `src/assignment_3/engine/route.py` (FR-006, FR-007, FR-008; research R5).

  Tests first, in `tests/engine/test_route.py`:
  - drop-offs ahead are served in sweep order;
  - a same-direction pickup ahead is a stop on this pass;
  - an opposite-direction pickup is passed and becomes the turning point only if it is the farthest stop;
  - the car reverses only when nothing is ahead;
  - an idle car goes to its nearest stop, and on a tie to the stop of the passenger assigned first;
  - an idle car at the floor takes the direction of the first waiting passenger;
  - a floor inside the stopping distance is not offered while moving (it comes back on a later pass);
  - the returned queue never has the same floor twice in a row;
  - a moving car with no stop at or beyond its reachable floor is rejected;
  - the result is a pure function: same inputs, same list.
- [X] T008 Implement `Car` and `CarState` in `src/assignment_3/engine/car.py`: motion and door phases, `position(t)`,
  `velocity(t)`, `last_floor(t)`, `door_state`, `persons` and `load_kg`, and `to_state(t) -> ElevatorState`. Follow
  the state machine and transitions in data-model.md (`data-model.md Car.state`, `Car.phase_end_s`, `Car.motion`,
  `Car.dwell_end_s`, `Car.origin`, `Car.target`, `Car.direction`, `Car.elevator`, `Car.phase_start_s`; research R3,
  R4). Depends on T003 and T007.

  Tests first, in `tests/engine/test_car.py`:
  - every transition of the data-model.md table, with exact phase-end times;
  - the car never moves with doors not closed;
  - re-targeting while moving starts from the current position and speed;
  - the position is snapped to the floor on arrival;
  - `last_floor` uses floor when going up and ceil when going down, and changes by exactly one floor at a time;
  - `to_state` always fills `persons` and `load_kg` and gives the planned queue;
  - zero door times give zero-length phases.

**Checkpoint**: the dispatch layer and the car work in isolation. User stories can begin.

---

## Phase 3: User Story 1 - Run a headless simulation and get output.csv (Priority: P1) 🎯 MVP

**Goal**: one command simulates a request list and writes `output.csv` (three rows per request), plus
`failed_requests.csv` and `metrics.json`.

**Independent Test**: run the command on a small hand-worked building and request list, and compare `output.csv`
with a golden file (quickstart §2, §3).

- [X] T009 [P] [US1] Create the hand-worked test data:
  - **Configurations** in `tests/engine/fixtures/`:
    - `one_car.config.json`: one elevator, floors 0–9, `a=1`, `vmax=2`, doors 2 s / 2 s, boarding `std=0`;
    - `two_cars_subsets.config.json`: two elevators serving different floor subsets;
    - `zero_doors.config.json`.
  - **Request files**: a short trip with no cruise, a long trip with cruise, a request at the idle car's own floor,
    and an empty file (header only). Also `small_requests.csv`, about 10 valid requests for
    `contracts/example.config.json`, used by quickstart §2 and §4.
  - **Golden outputs**: the expected `output.csv` for each scenario in `tests/engine/golden/`, with the derivation
    of every time written out in `tests/engine/golden/README.md` (SC-003).
  - **Post-run invariant checker**: `tests/engine/invariants.py` (SC-002, constitution V). It works from the written
    files and the run's inputs only, so it is usable before `snapshot()` exists:
    - every passenger is delivered;
    - exactly 3 rows per served request;
    - no capacity breach: persons and load per elevator are rebuilt from PICKUP/DROPOFF rows, with weights from
      `passenger_weight` keyed on the original id;
    - DROPOFF after the original call.
    The floor-jump check needs positions over time, so T019 adds it from snapshots. Until then, FR-005 is covered at
    the car level by T008. Its own tests are in `tests/engine/test_invariants.py`: each invariant is reported when
    broken on hand-made bad data.
- [ ] T010 [P] [US1] Implement the internal lenient parser `parse_request_rows(path)` and the public
  `read_requests(path)` in `src/assignment_3/engine/requests_io.py` (research R8). The parser returns the
  well-formed requests with their line numbers plus every row problem. `read_requests` raises one
  `RequestFileError` if there is any problem. Together they apply every row check of the
  [files.md](contracts/files.md) table except rule 6 and too-heavy, which need the building and run in T011. That
  includes the reserved `M<digits>` ids and the `<id>-<k>` re-request clashes (FR-019, research R6, R8).

  Tests first, in `tests/engine/test_requests_io.py`, using `tests/engine/fixtures/bad_requests.csv` plus small
  `tmp_path` files:
  - each check reports its line number, its request id and the message from the table;
  - all problems are reported in one `RequestFileError`;
  - a BOM and a blank last line are accepted;
  - a valid file gives `Request`s in file order;
  - `parse_request_rows` on a file with bad and good rows returns the good rows with their line numbers and the
    problems of the bad ones.
- [ ] T011 [US1] Implement loading in `src/assignment_3/engine/engine.py`: `SimulationEngine.__init__`, `load_engine`
  and the `config` property. Before anything is simulated, they check every request against the building (rule 6
  through `request_violations`) and reject passengers too heavy for every serving elevator. They create
  `SimulationRandom(config.seed)` once, build the cars at `initial_floor` with doors closed, and call
  `dispatcher.configure(config)` once (`data-model.md Engine run.config`, `Engine run.runtime`,
  `Engine run.dispatcher`, `Engine run.rng`, `Engine run.requests`, `Engine run.cars`, `Car.index`; FR-001, FR-009;
  research R6). Re-export `SimulationEngine` and `load_engine` from `src/assignment_3/engine/__init__.py`.

  Tests first, in `tests/engine/test_engine_load.py`:
  - a valid load leaves time at 0, every car idle at its initial floor, and `configure` called exactly once before
    any `assign` (a recording stub dispatcher);
  - rule-6 and too-heavy rows are reported in one `RequestFileError` with line numbers;
  - a file with both row-format errors and rule-6 errors reports **all** of them in one `RequestFileError`, sorted
    by line (`load_engine` uses `parse_request_rows`, then checks rule 6 and too-heavy on the well-formed rows;
    FR-019, quickstart §3);
  - `load_engine` with no runtime path uses the defaults, and with `dispatcher=None` creates the runtime's
    dispatcher;
  - an unknown dispatcher name raises `UnknownDispatcherError`.
- [ ] T012 [US1] Implement the event loop and assignment in `src/assignment_3/engine/engine.py`.
  - `advance(dt_s)` follows research R2 and the order at one instant of R2.1. It raises `ValueError` for `dt_s <= 0`,
    NaN or infinity, with nothing changed.
  - For each request: build the `ElevatorState` of every car in configuration order, call `assign`, check the
    answer with `response_violations` (rule 8), record ASSIGN, add the passenger to the car's waiting list, and
    re-plan that car.
  - An invalid answer raises `DispatcherAnswerError` and sets the failed state. After that, `advance` raises
    `EngineFailedError` (`data-model.md Engine run.time_s`, `Engine run.next_request`, `Engine run.failed`,
    `Engine run.passengers`, `Engine run.events`, `Car.assigned_waiting`, `PassengerRun.elevator_id`,
    `EventRecord.event`; FR-002,
    FR-008, FR-009, FR-010; research R12).

  Tests first, in `tests/engine/test_engine_assign.py`:
  - the stub dispatcher receives, before each request, one `ElevatorState` per elevator in configuration order,
    with `persons` and `load_kg` filled and the queue in serving order;
  - a request at `t` is assigned exactly at `t`, even inside a large step;
  - a bad answer (unknown elevator, or one that does not serve both floors) raises with the request and the answer
    named, and later `advance` raises `EngineFailedError`;
  - the `dt_s` validation.
- [ ] T013 [US1] Implement stops, boarding and the end of the run in `src/assignment_3/engine/engine.py`, without
  capacity limits yet (US2 adds them).
  - At doors fully open: drop-offs (DROPOFF), the departure direction, then direction-aware boarding in call order
    (PICKUP). The dwell is the sum of keyed boarding times for alighting and boarding (`boarding_time` with the
    serving elevator's parameters).
  - Joining open doors (PICKUP at the call time, dwell extended), and re-opening when the next stop is the current
    floor after the doors close.
  - Finished and end time (research R14). `run_to_completion()` returns `None` here; T015 makes it return the
    `MetricsSummary`.
  - Fields: `data-model.md Car.dwell_end_s`, `Car.riders`, `Car.direction`, `EventRecord.event`,
    `PassengerRun.status`, `PassengerRun.pickup_s`,
    `PassengerRun.dropoff_s`, `Engine run.end_time_s`. Requirements: FR-003–FR-007, FR-017; research R4, R5, R14.

  Tests first, in `tests/engine/test_engine_run.py`, each followed by the invariant checker:
  - the golden scenarios of T009 match to 0.01 s (SC-003);
  - US1 scenarios 1, 2, 3 and 5;
  - spec edge cases: request at the car's floor, doors already open, doors closing, a passenger going the other
    way is not picked up on this pass, zero door times, no requests (end time 0), requests after the last call;
  - an idle car stays where it is;
  - `finished` becomes true only when every car is idle with doors closed.
- [ ] T014 [P] [US1] Implement final metrics in `src/assignment_3/engine/metrics.py`: wait, ride and total per
  delivered passenger, `TimeStats` (`math.fsum` average, max, nearest-rank `p95`, `None` with no data) and the
  `MetricsSummary` builder (dispatcher, seed, traffic profile, finished, end time, counts). This task touches only
  `metrics.py`; T015 wires it into the engine (FR-020, FR-021; research R10).

  Tests first, in `tests/engine/test_metrics.py`:
  - nearest rank for n = 1, 19, 20, 21 and 100;
  - the average does not depend on order;
  - an empty run gives all `None`;
  - wait and total are measured from the original call time;
  - the counts.
- [ ] T015 [US1] Implement the writers in `src/assignment_3/engine/writers.py` and `SimulationEngine.write_outputs`,
  and make `run_to_completion()` return the T014 `MetricsSummary`. Depends on T013 and T014. Follow
  [files.md](contracts/files.md) and research R9:
  - `output.csv` rows grouped per request, sorted by exact ASSIGN time then id, times as `%.2f`;
  - `failed_requests.csv` header and rows (`data-model.md FailedAttempt.reason`), sorted by fail time then id;
  - `metrics.json` via `MetricsSummary.to_dict()` with `indent=2` and a final newline;
  - UTF-8 without BOM and `\n` line endings;
  - atomic writing of the three files (temporary files, then `os.replace`). On failure, the temporary files are
    removed and `OutputWriteError` is raised (FR-014, FR-016, FR-018, FR-021, FR-025).

  Tests first, in `tests/engine/test_writers.py`:
  - the exact bytes of each file for a small run;
  - a header-only `failed_requests.csv`;
  - mid-run writing gives ASSIGN-only rows for a waiting passenger;
  - the folder is created if missing;
  - a failing `os.replace` (monkeypatched) leaves no new or partial file and keeps the existing files unchanged.
- [ ] T016 [US1] Implement the command line in `src/assignment_3/engine/cli.py` (`main(argv) -> int`, argparse,
  summary printing) and `src/assignment_3/engine/__main__.py`, following [files.md](contracts/files.md): the options,
  `--out` default `data/`, exit codes 0/1/2, and the stderr message listing every problem (FR-023, FR-024, FR-025).

  Tests first, in `tests/engine/test_cli.py` (with `tmp_path` and `monkeypatch.chdir`):
  - success writes three files, prints the summary in the documented layout and returns 0;
  - the default `--out` is `data/`;
  - a bad request file returns 1, prints every line number to stderr, and creates no output;
  - an unknown dispatcher returns 1 and lists `FCFS`;
  - a missing required option exits with 2;
  - `no data` rows for an empty request file;
  - `python -m assignment_3.engine --help` runs (subprocess).

**Checkpoint**: US1 works on its own. The headless simulator runs (quickstart §2, §3). Push the branch.

---

## Phase 4: User Story 2 - Capacity limits and the full-elevator re-request (Priority: P1)

**Goal**: both capacity limits are enforced. A passenger who does not fit re-requests (`R17-2`, …), and the failed
attempt moves from `output.csv` to `failed_requests.csv`.

**Independent Test**: a one-person elevator with two passengers at the same floor gives the re-request chain in both
files (quickstart §5).

- [ ] T017 [P] [US2] Create the capacity test data in `tests/engine/fixtures/`:
  - `one_person.config.json` (`max_persons=1`);
  - `light_car.config.json` (room for persons but a low `max_weight_kg`);
  - a runtime file with `passenger_weight_kg.std = 0`, so every weight equals the mean and the hand calculation is
    exact;
  - request files for each US2 scenario, including the double failure `R17 → R17-2 → R17-3`.
- [ ] T018 [US2] Implement capacity and re-requests in `src/assignment_3/engine/engine.py` (FR-012–FR-015;
  research R6).
  - The per-passenger check runs after alighting, in call order: persons first (`FULL_PERSONS`), then weight
    (`FULL_WEIGHT`). Passengers who fit board, so boarding can be partial.
  - Each failure creates a `FailedAttempt` at the doors-open time, and the passenger's ASSIGN record is removed
    from the `output.csv` rows.
  - The re-request is `passenger.retry()`, called and assigned at the same instant.
  - The same-visit rule applies (`data-model.md Car.no_retry_this_visit`).
  - A joiner who does not fit fails at the call time.
  - Fields: `data-model.md FailedAttempt.reason`, `PassengerRun.call_time_s`, `PassengerRun.passenger`.

  Tests first, in `tests/engine/test_capacity.py`, each followed by the invariant checker:
  - US2 scenarios 1–5;
  - partial boarding;
  - a passenger breaking both limits gets `FULL_PERSONS`;
  - the fit check uses the load after alighting;
  - a re-request assigned back to the same full car does not loop at one instant;
  - the re-request's weight and boarding time equal the original's;
  - `failed_requests.csv` rows and `output.csv` rows match [files.md](contracts/files.md).

**Checkpoint**: US1 and US2 both work. Push the branch.

---

## Phase 5: User Story 4 - Drive the engine from the GUI (Priority: P2)

**Goal**: the full [engine-api.md](contracts/engine-api.md) contract works on the real engine: snapshot, manual
requests, reset and finished-run behaviour.

**Independent Test**: drive the engine through `EngineApi` only and compare with the headless run of the same inputs
(quickstart §6).

- [ ] T019 [US4] Implement `SimulationEngine.snapshot()` in `src/assignment_3/engine/engine.py` (FR-022, FR-027;
  research R10, R15).
  - It builds the frozen views of [engine-api.md](contracts/engine-api.md): fractional position, last floor,
    direction, door state, riders in boarding order, persons and load, queue; waiting passengers per floor in call
    order (only floors with someone waiting, ascending); `LiveMetrics` computed in one pass over the passengers;
    `pending_requests`; `finished`.
  - It is cached until the next event or time change.
  - Extend `tests/engine/invariants.py` with the floor-jump check: run in small steps, take a snapshot each step, and
    check each car's `floor` changes by at most 1. Turn it on in the earlier engine tests (T013, T018).

  Tests first, in `tests/engine/test_snapshot.py`:
  - a snapshot during a move shows a fractional position and the last-passed floor;
  - snapshots taken earlier are unchanged after later `advance` calls;
  - taking a snapshot does not change the state: two consecutive snapshots are equal, and the outputs are identical
    with or without snapshots;
  - live metrics are `None` before any pickup or delivery, and their averages and counts match a hand-worked run;
  - `waiting_at`;
  - `snapshot` works on a failed engine.
- [ ] T020 [US4] Implement `add_request(src, dst)` in `src/assignment_3/engine/engine.py` (FR-028; clarify Q3, Q4).
  - Ids are `M1`, `M2`, …, from `data-model.md Engine run.manual_counter`. The passenger is marked
    `data-model.md PassengerRun.manual`.
  - The request is checked with rule 6 and too-heavy. A refused request raises `RequestRejectedError` with its
    reasons and uses no id.
  - The request is assigned at the current time, after the file requests of that instant (R2.1).
  - It is allowed after the run has finished, and makes the run unfinished until that passenger is delivered.
  - Re-requests are `M3-2`.
  - It raises `EngineFailedError` on a failed engine.

  Tests first, in `tests/engine/test_manual_requests.py`, covering every point above, plus `manual_requests` in the
  summary.
- [ ] T021 [US4] Implement `reset(config=None)` in `src/assignment_3/engine/engine.py` (FR-029; research R13).
  - It validates through `parse_simulation_config(config.to_contract())` and re-checks the file requests against
    the new building.
  - Only then it discards the run state, sets time to 0, restarts `M1`, places the cars at `initial_floor` with
    doors closed, and calls `configure(config)` again.
  - On refusal (`ContractValidationError` / `RequestFileError`) the state is unchanged.
  - It clears the failed state.

  Tests first, in `tests/engine/test_reset.py`:
  - reset with an elevator removed or added;
  - `configure` is called again with the new configuration;
  - an invalid configuration built in code with `dataclasses.replace` (for example a duplicate id) is refused and
    the snapshot is unchanged;
  - a building that no longer serves some request is refused;
  - the counter restarts;
  - a reset after a `DispatcherAnswerError` recovers;
  - the run after a reset equals a fresh run.
- [ ] T022 [US4] Write the contract tests in `tests/contract/test_engine_api.py`: one test per `EngineApi` operation
  and per documented error, run against `SimulationEngine` (SC-007).
  - `isinstance(engine, EngineApi)`.
  - The contract's fake-engine sketch passes as `EngineApi`.
  - US4 scenario 6: advancing in small, uneven steps and taking snapshots gives a byte-identical `output.csv` to the
    headless run.
  - Advancing a finished run only moves time.
  - The "Guarantees" section of the contract (one view per elevator in order, no movement with doors not closed,
    capacity never exceeded).

  Fix any gap found in `src/assignment_3/engine/engine.py`.

**Checkpoint**: the partner can switch the GUI from the fake to `load_engine(...)`. Push the branch and tell the user.

---

## Phase 6: User Story 3 - Metrics for comparing dispatchers (Priority: P2)

**Goal**: the reported metrics are correct, count each passenger once, and can be recomputed from the output files
alone.

**Independent Test**: recompute the figures from `output.csv` and `failed_requests.csv` and compare them with
`metrics.json` (quickstart §5).

- [ ] T023 [US3] Write an independent recomputation in `tests/engine/test_metrics_recompute.py`. A small parser in
  the test links each served id back to its original through `failed_requests.csv`, then computes wait, ride and
  total, their averages, maxima and nearest-rank p95.
  - Compare with `metrics.json` within 0.01 s on the T009, T017 and US5 fixtures (SC-006).
  - US3 scenarios 1–3 (definitions, recomputation, re-requests counted once under the original call time).

  Fix any discrepancy in `src/assignment_3/engine/metrics.py`.

**Checkpoint**: metrics are trustworthy for item 12. Push the branch.

---

## Phase 7: User Story 5 - Reproducible runs (Priority: P2)

**Goal**: the same inputs give byte-identical files, whatever the machine or the step sizes.

**Independent Test**: run the same inputs twice and with several step sizes, and compare the files byte for byte
(quickstart §4).

- [ ] T024 [P] [US5] Create three traffic fixtures in `tests/engine/fixtures/`: `up_peak_requests.csv`,
  `down_peak_requests.csv` and `mixed_requests.csv`, each about 200 requests, plus the building they run in,
  `tests/engine/fixtures/four_cars.config.json` (20 floors, 4 elevators, one serving only part of the floors).
  - Generate them once with the small committed script `tests/engine/fixtures/make_traffic.py`, which uses
    `SimulationRandom(seed).stream("fixtures")` and no global `random`.
  - Include at least two requests at the same `time_s` and a pair of cars due to arrive together.
  - Commit the generated files. Tests read them and never regenerate them.
- [ ] T025 [US5] Write the determinism tests in `tests/engine/test_determinism.py` (FR-031, FR-032, SC-001):
  - for each traffic fixture, two runs, and runs advanced in steps of 0.05 s, 0.5 s, 5 s and in one go, give
    byte-identical `output.csv`, `failed_requests.csv` and `metrics.json`;
  - simultaneous events follow research R2.1 (two requests at one instant are assigned in file order; two cars
    arriving together are processed in configuration order);
  - a fresh process gives the same file hashes (subprocess run of the command line).

  Fix any ordering bug in `src/assignment_3/engine/engine.py`.

**Checkpoint**: every user story works. Push the branch.

---

## Phase 8: Polish & Cross-Cutting Concerns

- [ ] T026 [P] Write the performance tests in `tests/engine/test_performance.py`, marked `slow`:
  - SC-004: 10,000 requests, 20 floors, 4 elevators, headless, under 60 s;
  - SC-005: one 1/30 s `advance` plus `snapshot()` under 10 ms with 30 floors, 8 elevators and 300 passengers in
    the system.

  The inputs are generated in the test with `SimulationRandom(...).stream(...)`. Optimize
  `src/assignment_3/engine/engine.py` only if a target is missed (research R15).
- [ ] T027 [P] Write the layering and side-effect guards in `tests/engine/test_layering.py`, as AST scans
  (constitution III; research R1):
  - `assignment_3.dispatch` never imports `assignment_3.engine`;
  - `engine/api.py` imports only the standard library and `assignment_3.model`;
  - no module of `dispatch` or `engine` except `engine/writers.py` opens files for writing or calls `os.replace`.
- [ ] T028 [P] Write the public-name tests in `tests/engine/test_public_names.py`: `assignment_3.engine.__all__`
  and `assignment_3.dispatch.__all__` equal exactly the names in [engine-api.md](contracts/engine-api.md),
  [dispatch-api.md](contracts/dispatch-api.md) and the plan's public list (`read_requests`, `main`), checked in both
  directions. Every public class and function has a docstring and full type hints (constitution, Technical
  Constraints).
- [ ] T029 Update the documentation:
  - `README.md`: how to run the headless simulator and where the outputs go;
  - `docs/HANDOFF.md`: state of feature 003, the decisions with their reasons (R1–R16, OQ-1–OQ-3), and the
    test count and coverage;
  - a short "engine for the GUI" section in `README.md` that points to
    `specs/003-simulation-engine/contracts/engine-api.md`.

  Commit as `docs:`.
- [ ] T030 Run the full [quickstart.md](quickstart.md) §1–§7, including `git diff --exit-code main -- contracts/`.
  Record the results (test count, coverage, the §5 timings) in `docs/HANDOFF.md`, tick this task, commit and push.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: T001 first, with no dependency. T002 after it.
- **Phase 2 (Foundational)**: after Phase 1. Blocks every user story.
- **Phase 3 (US1)**: after Phase 2. The MVP.
- **Phase 4 (US2)**: after US1, because it extends the stop logic of T013.
- **Phase 5 (US4)**: after US1. Independent of US2 in code, but run it after US2 so snapshots show re-requests.
- **Phase 6 (US3)**: after US2 (re-request chains) and US1 (metrics.py).
- **Phase 7 (US5)**: after US1, US2 and US4 (it uses step-wise advancing).
- **Phase 8 (Polish)**: after every story. T030 is last.

### User Story Dependencies

- **US1 (P1)**: needs only Phase 2.
- **US2 (P1)**: needs US1 (engine stop logic).
- **US4 (P2)**: needs US1. The interface types already exist from T001.
- **US3 (P2)**: needs US1 and US2.
- **US5 (P2)**: needs US1, US2 and US4.

### Within Each Story

- Tests are written first and fail before the implementation (Red → Green → Refactor).
- Fixtures before the engine tasks that use them.
- `engine.py` tasks run in order (T011 → T012 → T013 → T015 → T018 → T019 → T020 → T021), because they all edit one file.

### Parallel Opportunities

- Phase 2: T003, T004 and T007 are in different files with no dependency between them. T005 waits for T003 and T004;
  T008 waits for T003 and T007.
- Phase 3: T009, T010 and T014 can run alongside T011–T013.
- Phase 4: T017 alongside the end of Phase 3.
- Phase 7: T024 alongside Phase 6.
- Phase 8: T026, T027 and T028 together.

## Parallel Example: Phase 2

```text
Task: "T003 Implement motion helpers in src/assignment_3/dispatch/motion.py"
Task: "T004 Implement the Dispatcher protocol in src/assignment_3/dispatch/base.py"
Task: "T007 Implement plan_route in src/assignment_3/engine/route.py"
```

## Parallel Example: User Story 1

```text
Task: "T009 Create hand-worked fixtures, golden files and tests/engine/invariants.py"
Task: "T010 Implement read_requests in src/assignment_3/engine/requests_io.py"
Task: "T014 Implement final metrics in src/assignment_3/engine/metrics.py"
```

## Implementation Strategy

### Interface first (T001)

`engine/api.py` is merged into the branch and pushed before any engine code, so the partner's GUI work (feature 005)
is never blocked. Any change to it after that goes through the partner (FR-030).

### MVP First (User Story 1)

1. Phase 1 (interface, configuration) and Phase 2 (dispatch layer, route, car).
2. Phase 3: the headless simulator writes correct files for hand-worked scenarios.
3. **Stop and validate** with quickstart §2 and §3, then push.

### Incremental Delivery

1. US1: the simulator works (items 8, 10).
2. US2: capacity and re-requests, the full output format (items 8, 10).
3. US4: the GUI can use the real engine (item 8).
4. US3: metrics are verified (item 12).
5. US5: reproducibility is proven (item 9).
6. Polish: performance, guards, docs, the full quickstart.

## Notes

- Tasks marked [P] touch different files and do not depend on incomplete tasks.
- No task edits `contracts/` or `src/assignment_3/model/`. If one seems to need it, stop and ask (CLAUDE.md).
- Commit after every task and push at the end of every phase (and right after T001).
