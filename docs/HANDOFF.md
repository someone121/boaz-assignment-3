# Handoff — feature 003-simulation-engine

Last updated: 2026-12-10. Branch `003-simulation-engine` (based on `001-core-model-and-config`), pushed to origin
at the commit that added this note. Read `CLAUDE.md` first; it overrides defaults (Spec Kit for planning, ECC TDD +
code review per task). Feature 001's full handoff is in `docs/pr-001.md` and the git history of this file.

## Where we are

- Phases 1 and 2 of `specs/003-simulation-engine/tasks.md` are done: T001–T008 ticked, each committed and pushed.
- 1710 tests, ruff clean, 100% line and branch coverage on `assignment_3.model`, `assignment_3.dispatch` and
  `assignment_3.engine`. Run `uv run pytest` (the `slow` marker is off by default; `uv run pytest -m slow`).
- Next: Phase 3 (US1, the MVP): T009 test data and invariant checker, T010 request parsing, T011 loading,
  T012 event loop and assignment, T013 stops and boarding, T014 metrics, T015 writers, T016 command line.
- Working rule for this feature (user, 2026-12-10): commit **and push after every task**, not only at phase end.
- Feature 001 is still in PR review (see "Waiting for the partner").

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

## Open findings (MEDIUM/LOW, not blocking)

- From `/speckit-analyze`: M2 (joiner fail time vs FR-013 wording), M3/OQ-2 (constitution track wording),
  L1 (duplicate fake-engine test planned in T022), L3 (`config` property vs FR-026 "exactly").
- T002 review: CI should run `uv run pytest -m slow` explicitly.
- mypy is not installed in the uv environment; type hints are checked by review only.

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
/speckit-implement Continue feature 003-simulation-engine with Phase 3 (T009-T016). Read docs/HANDOFF.md and
CLAUDE.md first. For each task: write the failing test first (ECC TDD), implement, run `uv run pytest` and
`uv run ruff check` / `ruff format --check`, run the ECC code-review agent on the diff and fix its findings,
tick the task in tasks.md, commit (conventional commits) and push. Stop at the end of Phase 3 and summarize.
```
