# Handoff — feature 003-simulation-engine

Last updated: 2026-12-10. Branch `003-simulation-engine` (based on `001-core-model-and-config`), pushed to origin
at the commit that added this note. Read `CLAUDE.md` first; it overrides defaults (Spec Kit for planning, ECC TDD +
code review per task). Feature 001's full handoff is in `docs/pr-001.md` and the git history of this file.

## Where we are

- Phases 1–4 of `specs/003-simulation-engine/tasks.md` are done: T001–T018 ticked, each committed and pushed.
  US1 (the MVP) works: the headless simulator runs end to end (quickstart §2, §3). US2 (capacity and the
  full-elevator re-request) works: `failed_requests.csv` is filled, `output.csv` keeps 3 rows per served request.
- 2071 tests after Phase 5 (1974 after Phase 4), ruff clean, 100% line and branch coverage on every module of `assignment_3.model`,
  `assignment_3.dispatch` and `assignment_3.engine` except `engine/__main__.py` (runs only in a subprocess
  test). Run `uv run pytest` (the `slow` marker is off by default; `uv run pytest -m slow`).
- Phase 5 (US4, the GUI-facing API) is done: T019–T022, see "Phase 5 by Ron" below. Next: Phase 6 (T023).
- Feature 002 (request generator) is being specified on its own branch from `main` (user, 2026-12-10).
- Working rule for this feature (user, 2026-12-10): commit **and push after every task**, not only at phase end.
- Feature 001 is still in PR review (see "Waiting for the partner").

## Phase 5 by Ron (T019–T022)

- **Who and why**: Ron (feature 005, the GUI) implemented 003's Phase 5 on branch `003-phase5-engine-api`
  (from `003-simulation-engine`), because Liel was busy and the GUI needed the real engine for its end-to-end
  tests. Liel reviews it through the pull request into `003-simulation-engine`. Same flow as the rest of 003:
  tests first, an ECC code review per task, one commit per task.
- **Contract**: `contracts/engine-api.md` is implemented as written; no signature or type changed.
- **What was added** (all in `engine/engine.py`):
  - T019 `snapshot()`: frozen views built on demand and cached until the next event or time change; live
    metrics in one pass over the passengers. `tests/engine/invariants.py` gained `check_floor_steps` (the
    floor-jump check), used by the golden, capacity and random-run tests on a second, step-driven engine.
  - T020 `add_request(src, dst)`: `M1`, `M2`, …; rule 6 and too-heavy refusals use no id. Events due at the
    current instant are handled first (R2.1), which matters at time 0 before any `advance` and after a reset.
  - T021 `reset(config=None)`: validate, re-check the file requests, then `dispatcher.configure(config)`, and
    only then discard the run. `configure` moved out of `_start_run`, so a failing `configure` keeps the run.
  - T022 `tests/contract/test_engine_api.py`: one test per operation and documented error, the "Finished runs"
    and "Guarantees" sections, and US4 scenario 6 (uneven steps give the headless files byte for byte). It
    found no gap in the engine.
- **Notes for review**: on a failed engine `LiveMetrics.waiting` also counts a re-request whose call was
  refused (no floor shows it, since it has no elevator). SC-005's benchmark is still left to its own task.

## What is built

| Module | Task | Contents |
|---|---|---|
| `engine/api.py` | T001 | The GUI-facing interface, exactly as `contracts/engine-api.md`: `Direction`, `DoorState`, the frozen snapshot types, `TimeStats`, `MetricsSummary`, `OutputFiles`, the five errors, `EngineApi` protocol. Re-exported from `assignment_3.engine`. |
| `pyproject.toml` | T002 | `slow` marker (deselected by default), coverage over model, dispatch and engine. |
| `dispatch/motion.py` | T003 | `MotionProfile`, `plan_motion`, `travel_time`, `stopping_distance`, `STOP_TOLERANCE = 1e-9`. |
| `dispatch/base.py` | T004 | `Dispatcher` protocol (`configure`, `assign`), `DispatcherNotConfiguredError`. |
| `dispatch/fcfs.py` | T005 | `FcfsDispatcher` (TEMPORARY until feature 004). |
| `dispatch/registry.py` | T006 | `available_dispatchers`, `create_dispatcher(params, *, esp32=None)`, `UnknownDispatcherError`. `assignment_3.dispatch` exports every dispatch-api.md name. |
| `engine/route.py` | T007 | `Call`, `plan_route`, `departure_direction` (collective sweep, R5). |
| `engine/car.py` | T008 | `Car`, `CarState`, `CarPassenger` protocol: motion and door phases, `position`/`velocity`/`last_floor`, `route`, `to_state`, rider and waiting lists. |
| `tests/engine/fixtures/`, `golden/`, `invariants.py` | T009 | Hand-worked buildings and request files, six golden `output.csv` files (derivations in `golden/README.md`), the post-run invariant checker `check_run`. |
| `engine/requests_io.py` | T010 | `parse_request_rows` (lenient, line numbers), `read_requests`, `request_sequence_problems` (the same checks for in-code requests, T011). |
| `engine/engine.py` | T011–T013, T015 | `SimulationEngine` (`config`, `advance`, `run_to_completion`, `write_outputs`), `load_engine`. |
| `engine/records.py` | T012 | Internal `PassengerRun`, `PassengerStatus`, `EventKind`, `FailReason`, `EventRecord`, `FailedAttempt`, `EventLog`. |
| `engine/metrics.py` | T014 | `Journey`, `time_stats` (fsum average, max, integer nearest-rank p95), `build_summary`. |
| `engine/writers.py` | T015 | The three output files; all-or-nothing replacement through a per-call backup folder. |
| `engine/cli.py`, `__main__.py` | T016 | `python -m assignment_3.engine --config --requests [--runtime] [--out data/]`, exit codes 0/1/2, summary. |
| `tests/engine/fixtures/` (capacity) | T017 | `one_person`/`light_car` configs, `capacity.runtime.json` (fixed 75 kg), five request files (full persons, full weight, double failure, alight-then-board, full joiner). |
| `engine/engine.py`, `car.py`, `records.py` | T018 | Capacity (persons, then weight, after alighting), `EventLog.fail`, re-request queue, `Car.hold`/`is_held`. Tests: `test_capacity.py`. |

## Decisions and reasons (made during implementation, all after an ECC review)

**Interfaces (shared with the partner)**
- `engine-api.md` (T001): `RequestFileError` and `RequestRejectedError` need at least one problem/reason; every
  error survives pickling with its attributes.
- `create_dispatcher` gained an optional keyword-only `esp32: Esp32Params | None = None` (user decision,
  2026-12-10). Only the future Remote dispatcher uses it; FCFS ignores it. `dispatch-api.md`, `plan.md` and
  `research.md` were amended in the T006 commit. The change is additive.

**Motion (T003)**
- `travel_time` stays the closed form (portable as is to the ESP32); `plan_motion(d, 0, ...)` picks the same
  cruise branch and agrees to rounding. A trip that never reaches top speed has exactly zero cruise time.
- Non-finite inputs are rejected; `distance_at` is clamped to `[0, distance]` in every phase.

**FCFS (T005)**
- Its free-time helper is private (`_free_time`), so the public surface is exactly the contract's.
- Duplicate `ElevatorState`s for one elevator raise `ValueError`; states of elevators not in the building are
  ignored; a missing `persons`/`load_kg` counts as 0. Ties: `min()` keeps the first, i.e. configuration order.

**Route planner (T007)** — recorded in research R5 and the T007 task text
- A waiting passenger at the current floor going the current direction counts as "a stop ahead" when the departure
  direction is fixed. Otherwise a car could stop for someone and leave the other way without them.
- A moving car must have a stop at or beyond its nearest reachable floor; `plan_route` raises `ValueError`
  otherwise, so it never offers a floor the car cannot stop at (R3). The engine never produces that input.
- The returned queue never repeats a floor twice in a row (by construction; property-tested).

**Car (T008)**
- The car is mechanical only. The engine (T012/T013) decides alighting, boarding and capacity, and calls
  `finish_phase(t)` exactly at `phase_end_s` (any other `t` raises) and `replan(t)` after any passenger change.
- Doors reach fully open with a zero dwell; the engine must alight/board and call `extend_dwell` in the same
  instant, before it ends the open phase.
- A car that started moving from rest at this very instant has not left its floor: a call there in the same
  instant reopens the doors. Any later (even 1e-12 s), the floor just left is not offered; the call waits for the
  next pass.
- Position and velocity snap to the target exactly at the arrival time (no off-by-one-ulp `last_floor`).
- Doors that reopen (from closing) recompute the departure direction, so a call the other way is served.
- Waiting passengers are removed by identity (the same object), so equal-looking passengers are kept apart.

**Loading (T011)**
- `SimulationEngine.__init__` re-validates an in-code configuration and checks in-code requests with the same row
  checks as a file; their line numbers are "as if in a file" (index + 2). `load_engine` reports format and
  building problems together, sorted by line, with the file's own line numbers, and creates the runtime's
  dispatcher only after everything is valid (so a bad file never touches the dispatcher).
- The default runtime names CostInsertion (feature 004), so `load_engine` without a runtime raises
  `UnknownDispatcherError` listing `FCFS` (user decision, 2026-12-10). Tests and quickstart §2–§4 pass
  `--runtime tests/engine/fixtures/fcfs.runtime.json`.

**Event loop (T012)**
- `_process_instant` handles **one event at a time, most urgent first**: the first car in configuration order
  whose phase ends now, then (T018) re-requests, then the next file request. An event created at the same instant
  (zero door time, a re-plan) is therefore handled before lower-priority ones (review HIGH).
- A file request is consumed only after `_call` succeeds, so a dispatcher that crashes does not lose it.
- A guard (`_MAX_STEPS_PER_INSTANT`) turns a runaway instant (a bug) into `RuntimeError`.

**Stops (T013)**
- At doors fully open: drop-offs, `fix_departure_direction`, boarding of the waiting passengers going that way in
  call order `(original_time_s, request_id)`; dwell = `fsum` of keyed boarding times (alighters and boarders).
- A joiner is added to the car's waiting list, then boards at once (PICKUP at the call time), the departure
  direction is fixed, then the dwell is extended. T018 must add capacity and `no_retry_this_visit` to `_can_join`.
- `_undelivered` counts waiting or riding passengers, so the finished check is O(cars). It grows only for a new
  original id, never for a re-request.

**Capacity (T018)** — recorded in research R6 and data-model.md
- Capacity is checked after alighting: persons first (`FULL_PERSONS`), then weight (`FULL_WEIGHT`). A failure
  removes the ASSIGN row, records a `FailedAttempt`, and queues the re-request `"<original>-k"` at the failure
  time; it is handled before the next file request at that instant (priority 2 in `_process_instant`).
- A full joiner (open doors) fails at its call time.
- Same-visit rule: the car holds a passenger who failed (`Car.hold`) out of its plan until it **arrives at
  another floor**. Clearing on departure livelocked with `door_close_s = 0` (review HIGH: a zero-time departure is
  undone at the same instant and the doors reopen); clearing at dwell end looped with a full car. Both have
  regression tests.
- Known limitation: dispatchers cannot see passenger weights (not in the contract messages). A passenger too heavy
  for the chosen car, when that car is otherwise empty, leaves it idle with the passenger held; `advance()` stops
  making progress for them and `run_to_completion` raises `RuntimeError` ("... too light"). The building check
  (T011) rejects a passenger heavier than *every* eligible car, so this needs a mixed fleet and a bad assignment.

**Outputs (T014–T016)**
- p95 uses integer arithmetic `(19n + 19) // 20 - 1`, never a float `ceil`.
- `metrics.json` names the dispatcher object's own `name` when it has one, else the runtime's.
- Writers: temporary files, previous versions moved into a fresh `.backup-*` folder, rolled back on any failure;
  a file that cannot be restored is named in the error with the folder that keeps it.
- CLI: any failure (including unexpected exceptions) is one `error: ...` line on stderr and exit 1, with nothing
  written; stdout/stderr use `errors="backslashreplace"` so a cp1252 console cannot crash on `→`.
- With no deliveries the summary rows read `wait    no data` (right-aligned under avg; files.md only says
  "no data").

## Open findings (MEDIUM/LOW, not blocking)

- From `/speckit-analyze`: M2 (joiner fail time vs FR-013 wording), M3/OQ-2 (constitution track wording),
  L1 (the fake-engine sketch is tested both in `tests/engine/test_api.py` and in T022's contract tests), L3 (`config` property vs FR-026 "exactly").
- T002 review: CI should run `uv run pytest -m slow` explicitly.
- mypy is not installed in the uv environment; type hints are checked by review only.
- Tests read engine internals (`_events`, `_passengers`, `_cars`, `_time_s`); `snapshot()` exists now (T019), so
  they can move to it.
- T018 review (MEDIUM/LOW): a held entry for a passenger re-assigned to another car stays in the old car's list
  until it arrives elsewhere (harmless, documented in `Car.hold`); `call_order` compares ids as text (only inside
  one `original_time_s`).
- FCFS gives long waits on the example building (avg wait 35.5 s for 10 requests); expected for a placeholder.

## Waiting for the partner

1. **Feature 001 PR** (still open): OQ-1 runtime_config layout, constitution 1.0.1/1.1.0, shared [S] model files
   (details in `docs/pr-001.md`).
2. **Feature 003**: the GUI builds against `contracts/engine-api.md` with a fake engine (pushed in T001). The
   `esp32=` addition to `create_dispatcher` is additive; mention it in the feature 003 PR.

## Working rules (from CLAUDE.md and the user)

Tests first (ECC TDD), ECC code review on each diff, commit after every task, push after every task (this feature).
PR only on request. Never edit `contracts/`. Do not modify `src/assignment_3/model/` (feature 001, shared) or the
partner's GUI (feature 005). Windows/PowerShell.

## Prompt to continue

```text
/speckit-implement Continue feature 003-simulation-engine with Phase 5 (T019 onward). Read docs/HANDOFF.md and
CLAUDE.md first. For each task: write the failing test first (ECC TDD), implement, run `uv run pytest` and
`uv run ruff check` / `ruff format --check`, run the ECC code-review agent on the diff and fix its findings,
tick the task in tasks.md, commit (conventional commits) and push. Stop at the end of Phase 5 and summarize.
```
