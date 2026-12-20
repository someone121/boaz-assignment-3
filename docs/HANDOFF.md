# Handoff: all features together

Last updated: 2026-12-20. Branch `008-submission` joins features 001 to 007 and adds `docs/SUBMISSION.md` and
`docs/RESULTS.md`. Notes per feature: `docs/pr-001.md` to `docs/pr-004.md`, `docs/pr-005-notes.md`,
`docs/pr-006-notes.md`, `docs/pr-007-notes.md`. Feature 003's handoff follows.

# Handoff — feature 003-simulation-engine

Last updated: 2026-12-20 (PR 004 merged and fixed). Branch `003-simulation-engine` (based on `001-core-model-and-config`), pushed to origin
at the commit that added this note. Read `CLAUDE.md` first; it overrides defaults (Spec Kit for planning, ECC TDD +
code review per task). Feature 001's full handoff is in `docs/pr-001.md` and the git history of this file.

## Where we are

- **All 30 tasks of `specs/003-simulation-engine/tasks.md` are done** (T001–T030 ticked, each committed and pushed
  after an ECC code review). Every user story works: US1 headless run, US2 capacity and re-requests, US3 metrics,
  US4 the GUI-facing API, US5 determinism. The quickstart §1–§7 results are below.
- **PR 004 (`004-dispatchers`) is merged into this branch** with the review fixes (section "PR 004 merged
  into this branch and fixed").
- Tests: 10,287 passed (`uv run pytest`, about 7 minutes); the 31 `slow` tests (003's performance tests and 004's
  soak and parity tests) pass with `uv run pytest -m slow`. One `slow` run had 2 failures while another test
  process was still running; the next three runs passed (about 64 s each). Ruff check and format are clean.
- Coverage (line and branch) over `assignment_3.model`, `assignment_3.dispatch` and `assignment_3.engine`:
  99.2% (2955 statements, 19 missed; 768 branches, 10 partial). Below 100%: `dispatch/parity.py` 97%,
  `dispatch/remote.py` 97%, `dispatch/registry.py` 96% (004's code), `engine/__main__.py` (runs only in a
  subprocess test) and one line of `engine/engine.py` (a defensive `RuntimeError` that cannot happen).
- Next: open the feature 003 pull request when the user asks (it is based on 001, still in review).
- Feature 002 (request generator) is done on its own branch `002-request-generator`; its PR text is
  `docs/pr-002.md` on that branch. Its SC-001 check (the sample files through this simulator) can run once both are merged.
- Working rule for this feature (user, 2026-12-10): commit **and push after every task**.

## Phase 5 (T019–T022), written by Ron and adopted

- **Who and why**: Ron (feature 005, the GUI) implemented 003's Phase 5 on branch `003-phase5-engine-api`
  (from `003-simulation-engine`), because the GUI needed the real engine for its end-to-end tests.
- **Adoption (user decision, 2026-12-19)**: an ECC code review of the four commits found no CRITICAL or HIGH
  issue, so `003-simulation-engine` was fast-forwarded to that branch and pushed unchanged.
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
    and "Guarantees" sections, and US4 scenario 6 (uneven steps give the headless files byte for byte).
- **Review findings not fixed** (MEDIUM/LOW; the user asked for CRITICAL/HIGH only), listed under "Open findings".

## Phases 6–8 (T023–T030)

| Task | Commit | What |
|---|---|---|
| T023 | `86e3b82` | `tests/engine/test_metrics_recompute.py`: recomputes `metrics.json` from the three output files with its own code (original-id chain through `failed_requests.csv`, manual ids from their ASSIGN row) on the golden, capacity, example and traffic runs, within 0.01 s. No discrepancy; `metrics.py` unchanged. |
| T024 | `50116e0` | `four_cars.config.json` (20 floors, 4 cars, E4 serves 0–9) and three ~200-request traffic files from the committed `fixtures/make_traffic.py` (`SimulationRandom(seed).stream("fixtures")`). R1 and R2 share a time and are reached by E1 and E2 at one instant. A test regenerates them into a temp folder and compares bytes. |
| T025 | `9922629` | `tests/engine/test_determinism.py`: byte-identical files for two runs, steps of 0.05/0.5/5 s and one go, and a fresh process under two `PYTHONHASHSEED`s. R2.1: same-instant rows in file order (`R10` before `R9`), cars in configuration order (shown by reversing the car list, scripted dispatcher). No engine bug found. |
| T026 | `165a1f5`, `807d226` | `tests/engine/test_performance.py` (`slow`): SC-004 10,000 requests in about 2.5–2.8 s (target 60 s); SC-005 about 5–6 ms a frame at the median (target 10 ms). SC-005 measures up to three rounds (one transient failure during T030 did not reproduce in 11 reruns). No engine optimization. |
| T027 | `3760a55` | `tests/engine/test_layering.py`: AST guards — dispatch never imports the engine (also `from assignment_3 import engine`), `api.py` imports only stdlib and model, only `writers.py` writes/moves/deletes files (aliases, `io.open`, `Path.replace` resolved). Planted snippets test the checkers. |
| T028 | `32d23ac` | `tests/engine/test_public_names.py`: `__all__` of engine and dispatch equals the contract names both ways. `assignment_3.engine` now also exports `read_requests` and `main` (the plan's public list; `engine-api.md` unchanged). Own docstrings and full hints on every public class, method and `__init__`. |
| T029 | `9e24b54` | README: headless simulator, outputs, "engine for the GUI"; this handoff. |
| T030 | `2039c0d` | Quickstart §1–§7 run in PowerShell; results below. |

## PR 004 merged into this branch and fixed (2026-12-20)

The user decided to make the PR 004 review fixes on this branch instead of the partner. Each fix was written test
first and reviewed by ECC (no CRITICAL or HIGH findings).

| Commit | What |
|---|---|
| `0fbbcec` | Merge of `origin/004-dispatchers` (a merge commit). The only conflict was `README.md`: both sections were kept, and the note "Until feature 004 adds CostInsertion…" was dropped. |
| `8355f36` | `dispatch/remote.py`: any parser error in a reply (`ValueError`, `RecursionError`, contract errors) gives a `malformed` fallback instead of escaping `assign()`; a reply line is capped at `MAX_LINE_BYTES` = 4096 (longer drops the link and falls back); every `configure` opens a new connection, so a late reply from before a reset can never answer a new request; the engine calls the dispatcher's optional `close()` at the end of `run_to_completion`; `advance` (the GUI) keeps the link. Tests: `tests/dispatch/test_remote_hardening.py`, `tests/engine/test_dispatcher_close.py`. `esp32-wire.md`, 004's spec FR-022, data model and tasks were updated to match. |
| `e11d672` | `dispatch/parity.py` returns the file text (`vector_text`, `inputs_text`); the new `scripts/parity_files.py` writes it (`write_vector`, `write_inputs`). The dispatch package writes no files again, so the T027 guard passes. `pytest` now has `pythonpath = ["tests/engine", "scripts"]`. Regenerated vectors are byte-identical. |
| `d2c903c` | T028 (`tests/engine/test_public_names.py`) expects 003's `dispatch-api.md` names plus `dispatch-api-004.md`'s, including top-level bindings (`NEAR_TIE_REL`, `VectorLine`, `InputsLine`), and skips blocks that start with `# module-only:`. `dispatch-api-004.md` now documents `RememberedPassenger`, `PlannedStop`, `StopPlan`, `Replayable` and `DispatcherRegistryMissingError`, and puts `direction`/`has_room`/`make_decision` in a module-only block (`assignment_3.dispatch.common`). |
| (this commit) | README and this file: FCFS is no longer temporary, unknown elevator ids raise, the default runtime runs CostInsertion. |

Not changed, as the user asked: `specs/003-simulation-engine/contracts/engine-api.md`, `tests/dispatch/test_registry.py`,
`tests/dispatch/test_fcfs.py`, `contracts/` and `src/assignment_3/model/`.

## Quickstart results (T030, 2026-12-19, Windows PowerShell)

| § | Result |
|---|---|
| §1 | `uv run pytest`: 2157 passed, 2 deselected (`slow`) in about 2 min. Coverage 99.76% (5 of 2045 statements, 1 of 492 branches; see "Where we are"). `ruff check .` clean, `ruff format --check .` 94 files formatted. |
| §2 | Example building + `small_requests.csv` + FCFS: exit 0, summary printed (10 delivered, avg wait 35.54 s, end 134.66 s); `output.csv` starts with the contract header and has 3 rows per request; all three files written. |
| §3 | `bad_requests.csv`: exit 1, ten problems listed with their line numbers (bad number, src == dst, unserved floor, duplicate id, reserved `M2`, non-integer floor, order, re-request id clash, field count, empty id); `Test-Path output.csv` is `False`. |
| §4 | Two runs give the same `output.csv` hash (`True`); `test_determinism.py`: 7 passed. |
| §5 | `test_capacity.py` + `test_metrics_recompute.py`: 73 passed. `-m slow`: SC-004 10,000 requests in 2.8 s; SC-005 median about 5–6 ms a frame. One SC-005 run failed in the first pass and did not reproduce in 11 reruns, so the test now measures up to three rounds (`807d226`). |
| §6 | `test_engine_api.py`: 43 passed; the import prints `api ok`. |
| §7 | `git diff --exit-code main -- contracts/`: no output, exit 0. |

## What is built

| Module | Task | Contents |
|---|---|---|
| `engine/api.py` | T001 | The GUI-facing interface, exactly as `contracts/engine-api.md`: `Direction`, `DoorState`, the frozen snapshot types, `TimeStats`, `MetricsSummary`, `OutputFiles`, the five errors, `EngineApi` protocol. Re-exported from `assignment_3.engine`. |
| `pyproject.toml` | T002 | `slow` marker (deselected by default), coverage over model, dispatch and engine. |
| `dispatch/motion.py` | T003 | `MotionProfile`, `plan_motion`, `travel_time`, `stopping_distance`, `STOP_TOLERANCE = 1e-9`. |
| `dispatch/base.py` | T004 | `Dispatcher` protocol (`configure`, `assign`), `DispatcherNotConfiguredError`. |
| `dispatch/fcfs.py` | T005 | `FcfsDispatcher`; replaced by feature 004's version (same selection rule) in the merge of `004-dispatchers`. |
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

## Design decisions (research.md R1–R16, plan OQ-1–OQ-3)

Full reasons and rejected alternatives are in `specs/003-simulation-engine/research.md`; in short:

- **R1 Packages**: `assignment_3.dispatch` (interface, registry, motion, FCFS) and `assignment_3.engine`
  (simulation, I/O, metrics, GUI API); dependencies run engine → dispatch → model (user, 2026-12-06), guarded by
  T027.
- **R2 Time**: event-driven inside caller-chosen steps; events have exact times, so the step size never changes
  the output (FR-032). **R2.1** fixes the order at one instant: car phase ends in configuration order, then
  re-requests, then file requests in file order, then manual requests.
- **R3 Motion**: one closed-form trapezoid/triangle profile in `dispatch.motion`, shared by the engine and every
  dispatcher (portable to the ESP32); a floor closer than the stopping distance is not reachable.
- **R4 Car**: states IDLE, MOVING, DOORS_OPENING, DOORS_OPEN, DOORS_CLOSING; the car is mechanical, the engine
  decides boarding.
- **R5 Route**: pure collective-sweep planner `plan_route`; its output is `ElevatorState.queue`.
- **R6 Capacity**: persons then weight, after alighting; a failure writes `failed_requests.csv` and re-requests
  `"<original>-k"`; metrics count from the original call.
- **R7 Dispatchers**: `Dispatcher` protocol (`configure`, `assign`), a name registry, and FCFS. FCFS was a
  temporary placeholder until feature 004, which replaced it and added SCAN, CostInsertion and Remote.
- **R8 Input**: strict `requests.csv` reader that reports every bad row with its line number.
- **R9 Output**: three files written all-or-nothing (temporary files, backup folder, rollback).
- **R10 Metrics**: fsum average, max, integer nearest-rank p95 of wait/ride/total.
- **R11 GUI API**: one module, `engine/api.py`, standard library and model only; frozen snapshots.
- **R12 Invalid answers**: a dispatcher answer that breaks rule 8 stops the run with `DispatcherAnswerError`.
- **R13 Reset**: validate first, then `configure`, then discard the run; a refused reset keeps the old run.
- **R14 Finished**: no request to come, nobody waiting or riding, every car idle and closed; a manual request
  reopens the run.
- **R15 Performance**: scan the cars for the next event (no global heap); targets met (T026).
- **R16 Tests**: unit tests per module, hand-worked golden files, invariant checks, contract tests, determinism.
- **OQ-1** (partner review of `engine-api.md`): done through Ron's Phase 5 implementation; no change requested.
- **OQ-2** (constitution tracks by feature): still open; a PATCH amendment can restate it later with both
  partners.
- **OQ-3** (confirmed 2026-12-06): "has room" for a contract-only dispatcher is `persons < max_persons` and
  `load_kg < max_weight_kg`; with no room anywhere FCFS still answers and the passenger may fail and retry.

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
- Since the merge of `004-dispatchers` (FR-006): `elevator_states` must hold exactly one state per configured
  elevator; an unknown, missing or duplicate id raises `ElevatorStatesMismatchError` (a `ValueError`). The 003
  note that unknown ids were ignored no longer holds; the engine always sends exactly the configured elevators,
  so a run never hits this. A missing `persons`/`load_kg` counts as room. Ties: configuration order.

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
- The default runtime names CostInsertion. Before feature 004 that raised `UnknownDispatcherError` (user
  decision, 2026-12-10); since the merge of `004-dispatchers`, `load_engine` without a runtime runs CostInsertion
  (`alpha` = 1). Tests and quickstart §2–§4 still pass `--runtime tests/engine/fixtures/fcfs.runtime.json`.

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
- Phase 5 review (MEDIUM): `check_floor_steps` checks floor steps but not position continuity between snapshots;
  if `dispatcher.configure(new)` raises inside `reset`, the dispatcher may hold the new building while the engine
  keeps the old run (restoring with `configure(old)` would wipe the dispatcher's learned state, so it is left
  documented). LOW: no cache-invalidation tests for `add_request`/`reset`; the manual-request determinism test is
  thin.
- T023 review (MEDIUM): metrics recomputation is checked only on finished runs; a mid-run `write_outputs`
  needs a relaxed recomputation (only fully delivered ids).
- Performance: SC-005 has a 2× margin. 87% of a snapshot is `Car.route` re-running `plan_route` for every car's
  `queue`; caching it per car until its passengers or reachable floor change is the obvious optimization if the
  GUI ever needs it (R15).
- T002 review: CI should run `uv run pytest -m slow` explicitly.
- mypy is not installed in the uv environment; type hints are checked by review and by T028.
- Tests read engine internals (`_events`, `_passengers`, `_cars`, `_time_s`); they can move to `snapshot()`.
- T018 review (MEDIUM/LOW): a held entry for a passenger re-assigned to another car stays in the old car's list
  until it arrives elsewhere (harmless, documented in `Car.hold`); `call_order` compares ids as text (only inside
  one `original_time_s`).
- FCFS gives long waits on the example building (avg wait 35.5 s for 10 requests); expected for its simple rule.
- PR 004 fixes, LOW, not fixed: a third-party dispatcher's `close()` that raises propagates out of the engine;
  one remote test asserts `waited_ms < TIMEOUT_MS`, which could be tight on a slow machine; `test_parity_io.py`
  needs `pytest`'s `pythonpath` to import `scripts/parity_files.py`; 004's historical research and tasks text
  still names the old `parity.write_*` (amended notes point to the new place).

## Waiting for the partner

1. **Feature 001 PR** (still open): OQ-1 runtime_config layout, constitution 1.0.1/1.1.0, shared [S] model files
   (details in `docs/pr-001.md`).
2. **Feature 003**: the GUI builds against `contracts/engine-api.md` with a fake engine (pushed in T001). The
   `esp32=` addition to `create_dispatcher` is additive; mention it in the feature 003 PR.
3. **Feature 004** (partner's PR, now merged here): tell the partner about the four PR 004 review fixes above
   (new connection per `configure`, `close()` at the end of `run_to_completion`, `vector_text`/`inputs_text` replacing
   `parity.write_*`, module-only common helpers) before they push more to `004-dispatchers`.

## Working rules (from CLAUDE.md and the user)

Tests first (ECC TDD), ECC code review on each diff, commit after every task, push after every task (this feature).
PR only on request. Never edit `contracts/`. Do not modify `src/assignment_3/model/` (feature 001, shared) or the
partner's GUI (feature 005). Windows/PowerShell.

## Prompt to continue

```text
Features 003 (T001–T030) and 004 (merged from the partner's PR, with the review fixes) are on
003-simulation-engine. Read docs/HANDOFF.md and CLAUDE.md first. Next steps, only when the user asks: tell the
partner about the PR 004 fixes; write the feature 003 PR description (docs/pr-003.md: what was built, tests and
coverage, the esp32= addition to create_dispatcher, read_requests/main exports, the 004 merge and fixes, open
findings, expected merge conflicts in pyproject.toml coverage and docs/HANDOFF.md with 002) and give the
compare link into main.
```
