# Elevators or Not to Be — Smart Elevator Dispatch Constitution

## Core Principles

Principles are listed in priority order. When two principles conflict, the lower-numbered one wins.

### I. Contract First (NON-NEGOTIABLE)

- `contracts/elevator-contract.schema.json` (JSON Schema 2020-12) is the class-wide contract and is
  FROZEN. It MUST NOT be edited, extended or reinterpreted. `docs/CONTRACT.md` documents it and
  `contracts/example.config.json` is a valid reference instance.
- `config.json` MUST contain only `seed` and `building`, and MUST validate against the schema
  (`additionalProperties: false`, snake_case keys). Every other parameter (traffic profile, arrival
  rate, duration, passenger weight distribution, dispatcher name and alpha, ESP host/port/timeout_ms,
  GUI defaults, Phase 2 fields) lives in `runtime_config.json` or CLI arguments.
- All 8 semantic validation rules of contract section 13 MUST be enforced in code, each with its
  own test.
- If a feature appears to require a contract change, work stops and the question goes to the user.

Rationale: the contract is shared by the whole class (assignment item 6); breaking it breaks
interoperability and grading.

### II. Determinism

- The simulation is single-threaded. The same seed and the same inputs MUST produce a
  byte-identical `output.csv` (and `failed_requests.csv`, `requests.csv`).
- All randomness MUST come from one seeded RNG that is created once and passed in explicitly.
  Module-level/global `random`, time-of-day, hash-order or iteration-order dependence is forbidden.
- Per-passenger random values are reproducible by construction and independent of draw order: they
  are derived from the seed, keyed on `(seed, original request_id)` (a re-request `<original>-k`
  uses its original id), never taken from a shared sequential stream. `boarding_time_s` =
  Normal(mean, std) of the serving elevator, truncated at `min`; passenger weight = Normal(mean, std)
  of the runtime weight distribution, clamped to `[min, max]`.
- Every tie-break MUST be explicit and stable (for example: the elevator listed first in `config.json`,
  then request_id). Elevator ids are never compared as text or numbers; configuration order is the
  canonical elevator order.

Rationale: reproducible runs are required for fair algorithm comparison (item 12), golden-file
tests (item 9) and ESP32 parity (item 11).

### III. Separation of Layers

- The code is organized in layers: `model` / `generator` / `dispatch` / `engine` / `gui` / `comms`.
- Layers communicate only through declared interfaces (typed classes and message types:
  SimulationConfig, ElevatorState, Request, Response). A layer MUST NOT reach into another layer's
  internals.
- GUI mode and headless mode MUST share the same engine; the GUI only observes and issues commands
  through the engine's public API. The GUI is tkinter + Canvas only.
- The engine MUST NOT know which dispatcher implementation it is using.

Rationale: items 3 and 4 require a clear high-/low-level design, and the same engine must serve
fast headless experiments and the visual demo (item 8).

### IV. Dispatcher as a Deterministic Strategy (Python ↔ ESP32 Parity)

- Every allocation algorithm implements the same `Dispatcher` interface, mirroring the contract's
  message order (SimulationConfig first, then ElevatorState and Request):
  `configure(config: SimulationConfig) -> None`, called once at the start of every run (and again
  on every simulation reset) before any other message, which (re)initializes the internal model; and
  `assign(request, elevator_states) -> Response(request_id, elevator_id)`. Calling `assign` before
  `configure` is an error. Implementations: FCFS, SCAN, CostInsertion (main), RemoteDispatcher (ESP32 with timeout and
  fallback to a local dispatcher).
- A dispatcher keeps an internal model of the elevators (contract sections 8 and 10), updated only
  from the message stream. Before every Request, the ElevatorState of every elevator is sent, and
  the engine always fills the optional `persons` and `load_kg` fields so the capacity check is
  possible.
- A dispatcher MUST only choose an elevator that stops at both `src` and `dst` and has room under
  both `max_persons` and `max_weight_kg`.
- The same message sequence (SimulationConfig, ElevatorState*, Request) MUST yield identical
  Responses in Python and in the ESP32 C++ firmware. A parity test verifies this.
- RemoteDispatcher MUST measure latency and fall back to the local dispatcher on timeout without
  stalling or desynchronizing the simulation.

Rationale: items 5 and 11 require one allocation method that runs both in the simulator and on the
microcontroller; parity proves they are the same method.

### V. Test-First (NON-NEGOTIABLE)

- No production code is written without a failing test first (Red → Green → Refactor).
- Mandatory test coverage: schema validation (including rejection of additional properties), all 8
  semantic validation rules, truncated boarding-time sampling, acceleration/deceleration physics,
  door timing, capacity enforcement including the full-elevator re-request flow, dispatcher logic
  scenarios, golden-file comparison, ESP32 parity, and timeout/fallback.
- Post-run invariants are asserted in tests: every passenger is delivered, no capacity breach, no
  floor jumps, arrival time > call time, and exactly 3 rows (ASSIGN, PICKUP, DROPOFF) per served
  request in `output.csv`.
- Line coverage target is at least 80% for the Python simulator.

Rationale: item 9 requires a defined testing strategy; determinism makes every behavior testable.

### VI. Traceability to Assignment Items 1-12

- Every spec, plan, task and pull request MUST cite the assignment item number(s) (1-12 in
  `docs/assignment.pdf`) it serves.
- A requirement or task that cannot be traced to an item is either Phase 2 (see Principle VII) or
  removed.

Rationale: grading follows the 12 items; traceability proves coverage and exposes gaps early.

### VII. Simplicity and Scope Discipline

- All required items 1-12 MUST be complete, tested and green before any Phase 2 bonus work starts.
  Phase 2 is currently limited to keycard-restricted floors (`has_keycard`), stored outside
  `config.json`.
- Prefer the simplest design that satisfies the item; no speculative abstraction, no extra
  dependencies beyond the fixed stack without a written justification in the plan.

Rationale: a finished, correct core is worth more than a partially built bonus.

## Technical Constraints & Formats

- **Simulator**: Python 3.11+, managed with uv; pytest; ruff for lint and format; jsonschema for
  validation. Every public class and method has type hints and a docstring.
- **Firmware**: ESP32, PlatformIO, Arduino framework, C++, ArduinoJson v7, WiFi TCP, one JSON object
  per line.
- **Units**: floors, floors/s, floors/s² (acceleration == deceleration), seconds.
- **requests.csv**: header `request_id,time_s,src,dst`; UTF-8, comma separator, `.` decimal; sorted
  by `time_s` then `request_id`.
- **output.csv**: header `request_id,time_s,src,dst,elevator_id,event,floor`; events `ASSIGN`,
  `PICKUP`, `DROPOFF`; ASSIGN is logged at the request's `time_s`. Metrics: wait = PICKUP − ASSIGN,
  ride = DROPOFF − PICKUP, total = DROPOFF − ASSIGN.
- **Capacity failures**: a passenger who finds the assigned elevator full at `src` re-requests with
  id `<original>-2`, `<original>-3`, …; metrics are measured from the ORIGINAL `time_s`. The failed
  request is removed from `output.csv` and written to `data/failed_requests.csv` with header
  `request_id,time_s,src,dst,elevator_id,fail_time_s,reason,new_request_id`
  (reason `FULL_PERSONS` or `FULL_WEIGHT`).
- **Baseline rules**: FCFS picks the elevator that becomes free first (tie: the elevator listed first in `config.json`). SCAN picks an
  elevator already moving toward `src` that has not passed it, otherwise the nearest one.
- The development machine is Windows (PowerShell); scripts and instructions MUST work there.

## Development Workflow & Quality Gates

- Planning goes only through Spec Kit: constitution → specify → clarify → plan → tasks → analyze →
  implement. Implementation follows TDD, then a code-review pass before a task is marked done.
- One feature = one branch = one `specs/NNN-name` folder. Features are merged to `main` through a
  pull request. The only exception is initial project setup (scaffold and this constitution),
  which is committed directly to `main`.
- Work is split into two tracks: Track A "the world" (model, engine, OutputWriter, metrics, GUI) and
  Track B "the brain and hardware" (RequestGenerator, dispatchers, ESP32 firmware,
  RemoteDispatcher). A task that touches files owned by the other track requires asking first.
- Definition of done for every task: tests green, ruff clean, the `tasks.md` checkbox ticked, and a
  short conventional-commit message (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`).

## Governance

- This constitution supersedes other practices in this repository. `CLAUDE.md` gives runtime
  guidance and MUST stay consistent with it; on conflict, this document wins and `CLAUDE.md` is
  corrected.
- **Shared interfaces**: any change to a shared interface — the Dispatcher interface, the message
  types (SimulationConfig, ElevatorState, Request, Response), the model classes used by both tracks,
  the CSV formats, or the `runtime_config.json` structure — MUST be made in a pull request and
  approved by both partners before merge.
- **Amendments**: changes to this constitution are proposed in a pull request with a rationale,
  approved by both partners, and recorded with a version bump.
- **Versioning** (semantic): MAJOR for removing or redefining a principle; MINOR for adding a
  principle or section or materially expanding guidance; PATCH for clarifications and wording.
- **Compliance**: every `/speckit-plan` runs a Constitution Check against these principles, and every
  pull request review verifies compliance. Any justified deviation is recorded in the plan's
  Complexity Tracking section.

**Version**: 1.1.0 | **Ratified**: 2026-12-03 | **Last Amended**: 2026-12-03

<!-- Amendment log
1.1.0 (2026-12-03, MINOR): Principle II wording: per-passenger random values keyed on
(seed, original request_id), independent of draw order (PATCH-level clarification, plan 001 OQ-2).
Principle IV: Dispatcher interface gains configure(config: SimulationConfig) before assign(...),
matching the contract message order (plan 001 OQ-3, interface expansion => MINOR); the engine always
sends ElevatorState.persons and load_kg (plan 001 OQ-4). Source: specs/001-core-model-and-config/plan.md.
To be approved by both partners in the feature 001 pull request.
1.0.1 (2026-12-03, PATCH): clarified that "lowest elevator id" in tie-breaks means the elevator listed
first in config.json (ids are never compared as text or numbers). Source: specs/001-core-model-and-config
clarification. To be approved by both partners in the feature 001 pull request.
-->

