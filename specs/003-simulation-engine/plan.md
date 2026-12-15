# Implementation Plan: Simulation Engine

**Branch**: `003-simulation-engine` | **Date**: 2026-12-06 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-simulation-engine/spec.md`

**Assignment items covered**:

- **Main items**:
  - **8**: complete simulation of a building with elevators and time-based requests, testing the allocation method,
    with one engine shared by the headless runner and the GUI.
  - **10**: simulator output in the request-list format plus an allocation and a line per stop, with the elevator
    id.
- **Supported, not completed here**:
  - 4: low-level classes and public methods of the engine and the dispatch layer.
  - 5: the Dispatcher strategy interface and the FCFS baseline.
  - 9: post-run invariants, golden files and determinism tests.
  - 12: `metrics.json` for comparing dispatchers.

**Ownership**: the user owns features 002, 003, 004 and 006, including both new packages of this feature. The partner
owns feature 005 (GUI), which uses [contracts/engine-api.md](contracts/engine-api.md).

## Summary

Build the part that *runs*: a single-threaded, event-exact simulation engine (`assignment_3.engine`) and the
dispatch layer it plugs into (`assignment_3.dispatch`).

- **Cars**:
  - Each car follows the contract motion model: accelerate, cruise, then decelerate, with deceleration equal to
    acceleration.
  - A door cycle and a five-state machine control when it moves.
  - It serves its passengers as a collective sweep with direction-aware boarding.
- **Capacity**: both limits, persons and weight, are enforced. A passenger who does not fit re-requests
  (`R17-2`, …), and the failed attempt goes to `failed_requests.csv`.
- **Outputs**: `output.csv` (three rows per served request), `failed_requests.csv` and `metrics.json`. All are
  byte-identical for the same inputs, whatever the step sizes.
- **Interfaces**:
  - A headless command line.
  - A stable GUI interface: the `EngineApi` protocol plus immutable snapshot types in one small module that ships
    first, so the partner can build the GUI against a fake.
  - The `Dispatcher` protocol (`configure`, `assign`) with a temporary FCFS. Feature 004 adds SCAN and
    CostInsertion to the same package.

## Technical Context

**Language/Version**: Python 3.11 (`.python-version`), managed with uv

**Primary Dependencies**: no new ones. The standard library (`dataclasses`, `enum.StrEnum`, `typing.Protocol`, `csv`,
`json`, `math`, `os`, `argparse`, `pathlib`) plus `jsonschema` through `assignment_3.model` (feature 001).

**Storage**: files only.

- Inputs: `config.json`, `requests.csv`, `runtime_config.json`.
- Outputs: `output.csv`, `failed_requests.csv`, `metrics.json`, written to `--out` (default `data/`).

**Testing**: pytest + pytest-cov (≥ 80% over `assignment_3.model`, `.dispatch`, `.engine`); ruff check + format;
golden files and a post-run invariant checker; a `slow` marker for performance tests.

**Target Platform**: Windows 10 (PowerShell) development machine. Plain Python, so it also runs elsewhere.

**Project Type**: Python library packages plus a command-line entry point (`python -m assignment_3.engine`), inside
the single repository.

**Performance Goals**:

- 10,000 requests, 20 floors and 4 elevators run headless in under 60 s (SC-004).
- One GUI frame plus a snapshot takes under 10 ms for 30 floors, 8 elevators and 300 passengers (SC-005).

**Constraints**:

- The contract is frozen.
- Runs are single-threaded and byte-identical regardless of step size.
- There is no global `random`; all randomness comes from feature 001's keyed values.
- Snapshots are immutable.
- Feature 001's `model` package is used unchanged.

**Scale/Scope**: 13 new modules (4 in `dispatch`, 9 in `engine`) plus two package `__init__.py` files, about 30
public names, and one test module per source module.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Pre-design | Post-design |
|---|---|---|---|
| I. Contract first | `contracts/` is only read. `requests.csv` and `output.csv` follow §§11–12 exactly. Rule 6 is checked on every request and rule 8 on every answer, using feature 001's checks. No field is added to `config.json` | PASS | PASS ([files.md](contracts/files.md); quickstart §7 `git diff`) |
| II. Determinism | Single thread. Event-exact time with no re-basing at step boundaries (R2). Fixed order at equal times (R2.1). Keyed weight and boarding time on the original id. `fsum` for averages. Fixed number formats and sort keys. Configuration order for every tie | PASS | PASS (R2, R3, R9, R10; SC-001 test at 4 step sizes) |
| III. Separation of layers | Dependencies run `engine → dispatch → model`. The GUI only uses `assignment_3.engine` public names. The engine sees only the `Dispatcher` protocol; the name-to-class choice is in the registry | PASS | PASS (R1, R11) |
| IV. Dispatcher strategy | `configure(SimulationConfig)` is called before the first `assign` and on every reset; `assign` before `configure` raises. `ElevatorState` is sent for every elevator before each request, with `persons` and `load_kg` filled and the queue in serving order. FCFS uses only contract messages, so it can be ported (parity in feature 004) | PASS | PASS with one recorded deviation (R7; [dispatch-api.md](contracts/dispatch-api.md)). "Has room" for a contract-only dispatcher is `persons < max_persons` and `load_kg < max_weight_kg`, because a Request carries no weight (OQ-3, confirmed). When no eligible elevator has room, FCFS still has to answer: see Complexity Tracking |
| V. Test-first | Every task starts with a failing test. Covers the mandatory areas of this feature: acceleration/deceleration physics, door timing, capacity and the full re-request flow, FCFS logic, golden files, post-run invariants. Coverage ≥ 80% | PASS | PASS (R16; quickstart §1, §4, §5) |
| VI. Traceability | Items listed above; every FR maps to an item (table below) | PASS | PASS |
| VII. Simplicity | No new dependencies. No Phase 2 fields. One event loop with no framework. FCFS is a deliberate stand-in, not speculative work | PASS | PASS |

One justified deviation (Principle IV, FCFS fallback), recorded in Complexity Tracking.

### Requirement → item traceability

| Requirements | Item |
|---|---|
| FR-001 – FR-008 (motion, state machine, sweep, boarding) | 8 |
| FR-009 – FR-011 (Dispatcher interface, rule 8, temporary FCFS) | 8, 5 (baseline), 4 (Strategy classes) |
| FR-012 – FR-015 (capacity, re-requests, `failed_requests.csv`) | 8, 10 |
| FR-016 – FR-019 (`output.csv`, `requests.csv` reading) | 10, 7 (input format) |
| FR-020 – FR-022 (metrics, `metrics.json`) | 8, 12 |
| FR-023 – FR-025 (headless command line) | 8 |
| FR-026 – FR-030 (GUI-facing engine interface) | 8 |
| FR-031 – FR-032 (determinism) | 8, 9 |

## Design Overview

- **Event loop** (R2):
  - `advance(dt)` processes every pending event up to `t + dt` in time order: car phase ends, re-requests, then
    file requests. At equal times it uses the fixed order of R2.1.
  - Cars hold closed-form motion phases (R3), so positions and event times never depend on the step.
- **A car's life** (R4, data-model.md):
  - `IDLE → MOVING → DOORS_OPENING → DOORS_OPEN → DOORS_CLOSING → …`
  - At doors fully open, everything is decided at one instant: drop-offs, the departure direction, then boarding or
    failure for each waiting passenger in call order.
- **Route** (R5): one pure planner, `plan_route`, produces the collective-sweep stop order. The engine drives the
  car to its first entry, and the same list is the `ElevatorState.queue` the dispatcher sees.
- **Assignment**:
  - For every request, file, manual or re-request: build `ElevatorState` for every car (configuration order), call
    `dispatcher.assign`, check rule 8, record ASSIGN, add the passenger to the car's waiting list, and re-plan that
    car.
  - An invalid answer fails the engine at that instant (R12).
- **Capacity** (R6): checked per passenger after alighting, persons first. A failure is logged at the doors-open
  time and re-requested at once. The same-visit rule prevents a full car from failing the same passenger
  repeatedly at one instant.
- **Outputs** (R9, R10):
  - Writers sort by fixed keys and format times as `%.2f`.
  - The three files are written to temporary files and moved into place together.
  - Metrics use exact internal times.
- **Interfaces**:
  - `api.py` (the GUI contract) is built and pushed first.
  - `SimulationEngine` implements `EngineApi`.
  - `load_engine` and the command line choose the dispatcher through `create_dispatcher(runtime.dispatcher, esp32=runtime.esp32)`.

## Public classes and methods

The full signatures, types and errors are in the contracts; this is the overview.

**`assignment_3.dispatch`**: [contracts/dispatch-api.md](contracts/dispatch-api.md)

```python
class Dispatcher(Protocol):
    def configure(self, config: SimulationConfig) -> None: ...
    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response: ...
class DispatcherNotConfiguredError(RuntimeError): ...
class UnknownDispatcherError(ValueError): name: DispatcherName; available: tuple[DispatcherName, ...]
def available_dispatchers() -> tuple[DispatcherName, ...]: ...
def create_dispatcher(params: DispatcherParams, *, esp32: Esp32Params | None = None) -> Dispatcher: ...
class FcfsDispatcher:                                   # TEMPORARY until feature 004
    def configure(self, config: SimulationConfig) -> None: ...
    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response: ...
@dataclass(frozen=True, slots=True)
class MotionProfile: ...                                # duration_s, distance_at(t), speed_at(t)
def plan_motion(distance: float, v0: float, max_speed: float, acceleration: float) -> MotionProfile: ...
def travel_time(distance: float, max_speed: float, acceleration: float) -> float: ...
def stopping_distance(speed: float, acceleration: float) -> float: ...
```

**`assignment_3.engine`**: [contracts/engine-api.md](contracts/engine-api.md) (shared with feature 005) and
[contracts/files.md](contracts/files.md)

```python
class Direction(StrEnum): UP; DOWN; NONE
class DoorState(StrEnum): CLOSED; OPENING; OPEN; CLOSING
RiderView, WaitingView, ElevatorView, FloorWaiting, LiveMetrics, Snapshot   # frozen snapshot types
TimeStats, MetricsSummary, OutputFiles                                      # final metrics / written files
EngineError, RowProblem, RequestFileError, RequestRejectedError,
DispatcherAnswerError, EngineFailedError, OutputWriteError                  # errors

class EngineApi(Protocol):
    @property
    def config(self) -> SimulationConfig: ...
    def advance(self, dt_s: float) -> None: ...
    def snapshot(self) -> Snapshot: ...
    def add_request(self, src: int, dst: int) -> str: ...                   # "M1", "M2", ...
    def reset(self, config: SimulationConfig | None = None) -> None: ...
    def run_to_completion(self) -> MetricsSummary: ...
    def write_outputs(self, folder: Path | str) -> OutputFiles: ...

class SimulationEngine:                                                     # implements EngineApi
    def __init__(self, config: SimulationConfig, requests: Sequence[Request],
                 runtime: RuntimeConfig, dispatcher: Dispatcher) -> None: ...
def load_engine(config_path: Path | str, requests_path: Path | str,
                runtime_path: Path | str | None = None, *,
                dispatcher: Dispatcher | None = None) -> SimulationEngine: ...
def read_requests(path: Path | str) -> tuple[Request, ...]: ...             # raises RequestFileError
def main(argv: Sequence[str] | None = None) -> int: ...                     # command line; python -m assignment_3.engine
```

Internal (not part of any contract): `Car`, `CarState`, `PassengerRun`, `PassengerStatus`, `EventLog`,
`EventRecord`, `FailedAttempt`, `plan_route`, `parse_request_rows`; see [data-model.md](data-model.md).

## Project Structure

### Documentation (this feature)

```text
specs/003-simulation-engine/
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R16
├── data-model.md        # Phase 1: run, car state machine, passenger lifecycle, records
├── quickstart.md        # Phase 1: validation guide (§1–§7)
├── contracts/
│   ├── engine-api.md    # GUI-facing engine interface (shared with feature 005)
│   ├── dispatch-api.md  # Dispatcher protocol, registry, FCFS, motion helpers (used by feature 004)
│   └── files.md         # requests.csv checks, output.csv, failed_requests.csv, metrics.json, command line
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
src/assignment_3/
├── model/                    # feature 001, unchanged
├── dispatch/                 # NEW (feature 003; extended by 004)
│   ├── __init__.py           # public names of dispatch-api.md
│   ├── base.py               # Dispatcher protocol, DispatcherNotConfiguredError
│   ├── motion.py             # MotionProfile, plan_motion, travel_time, stopping_distance
│   ├── fcfs.py               # FcfsDispatcher (temporary)
│   └── registry.py           # create_dispatcher, available_dispatchers, UnknownDispatcherError
└── engine/                   # NEW
    ├── __init__.py           # public names of engine-api.md
    ├── __main__.py           # python -m assignment_3.engine -> cli.main
    ├── api.py                # EngineApi, snapshot/metrics types, errors (ships first)
    ├── requests_io.py        # read_requests, row checks
    ├── route.py              # plan_route (collective sweep), departure direction
    ├── car.py                # Car, CarState, motion and door phases
    ├── engine.py             # SimulationEngine, load_engine, event loop, assignment, capacity
    ├── metrics.py            # TimeStats/MetricsSummary and LiveMetrics building, nearest rank
    ├── writers.py            # output.csv, failed_requests.csv, metrics.json; atomic write
    └── cli.py                # argparse front end, summary printing, exit codes

tests/
├── contract/test_engine_api.py     # one test per EngineApi operation (SC-007)
├── dispatch/                       # test_motion.py, test_fcfs.py, test_registry.py, test_protocol.py
└── engine/
    ├── fixtures/                   # small configs and request files (hand-worked, up-peak, down-peak, mixed, bad)
    ├── golden/                     # expected output files for hand-worked scenarios (SC-003)
    ├── invariants.py               # post-run invariant checker (SC-002)
    └── test_*.py                   # requests_io, route, car, engine, capacity, metrics, writers, cli,
                                    # determinism, metrics_recompute, performance (slow)
```

**Structure Decision**:

- Two new packages under the existing `src/` layout, as decided by the user: `dispatch` for strategies, `engine`
  for the world.
- `pyproject.toml` gets the coverage source extended to both packages and a registered `slow` pytest marker.
- No other configuration changes. No changes to `assignment_3.model` or `contracts/`.

## Open Questions (for the user or the partner; none blocks the tasks)

- **OQ-1 (partner, before the engine is built)**: please review [contracts/engine-api.md](contracts/engine-api.md).
  It becomes a shared interface (FR-030). `api.py` is implemented and pushed in the first phase of `tasks.md`, so
  the partner can start the GUI against a fake right away. Changes after that need a joint PR.
- **OQ-2 (user, governance)**: constitution "Development Workflow" assigns dispatchers to Track B and the GUI to
  Track A. The actual split is by feature: the user owns 002, 003, 004 and 006, and the partner owns 005. This
  feature does not conflict with either reading, because the user owns both new packages. A PATCH amendment
  (1.1.1) could restate the tracks by feature in a later PR, approved by both partners.
- **OQ-3 (confirmed by the user on 2026-12-06)**: a contract-only dispatcher cannot know the new passenger's
  weight, so "has room" (constitution IV) is defined as `persons < max_persons` and `load_kg < max_weight_kg`. If
  nobody has room, FCFS picks among all eligible elevators and the passenger may fail and retry.
- **Risk**: this branch is based on `001-core-model-and-config`, which is still in review. If review changes
  `assignment_3.model`, rebase this branch before implementation starts.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Principle IV ("only choose an elevator that … has room under both limits"): when **no** eligible elevator has room, FCFS picks among all eligible elevators (OQ-3, confirmed by the user on 2026-12-06) | The contract (§10) requires a `Response` naming an elevator for every `Request`; there is no "no elevator" answer, and a dispatcher only knows `persons`/`load_kg` at assignment time, not the load when the car arrives. The engine stays safe: capacity is enforced at boarding (FR-012), the passenger fails, re-requests and is reassigned later (FR-013), so no limit is ever exceeded (SC-002) | Holding the request inside the dispatcher until a car has room needs a "retry later" message the frozen contract does not have; raising an error would stop the run although the situation is normal at peak traffic |
