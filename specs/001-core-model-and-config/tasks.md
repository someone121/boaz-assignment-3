---

description: "Task list for feature 001-core-model-and-config"
---

# Tasks: Core Domain Model and Configuration

**Input**: Design documents from `/specs/001-core-model-and-config/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/python-api.md](contracts/python-api.md), [contracts/runtime_config.schema.json](contracts/runtime_config.schema.json),
[quickstart.md](quickstart.md)

**Assignment items**: 2, 4, 6 (see plan.md traceability table).

**Tests**: REQUIRED (constitution V, Test-First). Every task that adds production code is a single
**test-first unit**:
1. **Red**: write the tests listed in the task, run them, and confirm they fail for the expected reason
   (a missing name or a wrong value, not a syntax error).
2. **Green**: write the minimal implementation that makes them pass.
3. **Refactor**: tidy up while staying green.

**Definition of done for every task** (constitution, Development Workflow): the whole suite is green,
`uv run ruff check .` and `uv run ruff format --check .` are clean, a code-review pass has been done
(ECC python-reviewer / code-reviewer), the checkbox is ticked here, and a short conventional commit is made
(`feat:` / `test:` / `chore:` / `docs:`). Commit only once green; a task never ends with red tests.

**Organization**: tasks are grouped by user story (spec.md US1–US5) so that each story can be implemented and tested on its own.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1–US5 from spec.md
- Constrained fields are cited as `data-model.md Entity.field`; the constraint text lives there, not here.

## Path Conventions

Single project, `src/` layout: package `src/assignment_3/model/`, tests in `tests/contract/` and
`tests/unit/model/`, runtime config files in `config/`. The class contract in `contracts/` is read-only.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: package skeleton and tooling configuration.

- [X] T001 Create the package and test folders: `src/assignment_3/model/__init__.py` (module docstring only), `tests/contract/`, `tests/unit/model/` (no `__init__.py` files in tests; pytest uses importlib mode)
- [X] T002 Configure tooling in `pyproject.toml`: `[tool.pytest.ini_options]` (testpaths `tests`, `addopts = "--import-mode=importlib"`), `[tool.coverage.run]` (source `assignment_3.model`, branch = true), `[tool.ruff]` (target-version `py311`, line-length 100) with lint rules `E,F,W,I,B,UP,D` and pydocstyle convention `google` (D rules ignored under `tests/`); run `uv sync` and confirm that `uv run pytest` and `uv run ruff check .` both run (empty suite)
- [X] T003 [P] Add shared fixtures in `tests/conftest.py`: `example_config_dict` (loads `contracts/example.config.json` as a fresh deep copy each time), `mutate(data, path, value)` and `delete(data, path)` helpers that take a JSON-pointer-like path and return a modified deep copy, and `repo_root` (Path)

**Checkpoint**: `uv run pytest` runs (0 tests), ruff clean.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: error types, strict JSON reading, contract schema access, Floors, and the two guard tests. Every user story depends on these.

**⚠️ CRITICAL**: no user story work starts before this phase is complete.

- [X] T004 [P] Test-first: error model. Tests in `tests/unit/model/test_errors.py`:
  - `Violation` is frozen and equal by value.
  - `ConfigError.violations` is a tuple.
  - `str(error)` lists every violation, one per line, as `[source rule N] path: message`, in the order given.
  - The three subclasses derive from `ConfigError`.

  `Violation` deliberately has **no** dataclass ordering (`rule` may be `None`); callers sort with explicit keys. Implementation in `src/assignment_3/model/errors.py`: `Violation` (data-model.md Violation.source, Violation.rule, Violation.path, Violation.message), `ConfigError`, `ConfigFileError`, `ContractValidationError`, `RuntimeConfigError` (research.md R10).
- [X] T005 [P] Test-first: strict JSON reading. Tests in `tests/unit/model/test_jsonio.py`:
  - A UTF-8 BOM is accepted.
  - A duplicate key anywhere → `ConfigFileError` naming the key.
  - `NaN`/`Infinity` are rejected.
  - A missing file, or invalid JSON (reported with line and column) → `ConfigFileError`.
  - Success returns plain dict/list values.

  Implementation in `src/assignment_3/model/jsonio.py`: `read_json(path) -> Any` and `parse_json_text(text, source) -> Any`, which open files read-only with encoding `utf-8-sig`, an `object_pairs_hook` and a `parse_constant` (research.md R4).
- [X] T006 Test-first: contract schema access. Tests in `tests/contract/test_schema_access.py`:
  - The schema loads from `contracts/elevator-contract.schema.json`, and from an explicit `schema_path`.
  - `MessageKind` has the six members.
  - `schema_violations(SIMULATION_CONFIG, example)` is empty.
  - Violations come back sorted by explicit key (path, message).
  - A `oneOf` Floors failure caused by an extra key in a range reports that key via the best-matching sub-error.
  - Single-message checks (FR-015), each with a valid case and failing cases:
    - `REQUESTS_CSV_ROW`: an extra key, a negative `time_s`, a missing field.
    - `OUTPUT_CSV_ROW`: an unknown `event` such as `"ARRIVE"`, an extra key, a negative `time_s`.
    - `ELEVATOR_STATE`, `REQUEST` and `RESPONSE`: an extra key.

  Implementation in `src/assignment_3/model/contract.py`: `MessageKind`, cached per-definition validators (wrapper schema `$defs` + `$ref`), `schema_violations` and `validate_message`. The schema file is opened read-only (research.md R5). Depends on T004.
- [X] T007 [P] Test-first: Floors. Tests in `tests/unit/model/test_floors.py`:
  - Range and list construction.
  - Membership of -2, 0, 20 and 21 in `{-2..20}`.
  - An unsorted list is exposed in ascending order.
  - `max == min` is accepted.
  - `from_range` with max < min raises `ValueError`, and so does `from_list` with an empty or duplicated list.
  - `issubset` and `missing_from`.
  - `to_contract` preserves the original form.
  - `len` and `iter`.
  - A huge range (±10⁹) keeps O(1) membership without being expanded.

  Implementation in `src/assignment_3/model/floors.py`: `FloorsForm` and `Floors` (data-model.md Floors.form, Floors.lowest, Floors.highest, Floors.values).
- [X] T008 [P] Contract-untouched guard in `tests/contract/test_contract_untouched.py`: the SHA-256 of `contracts/elevator-contract.schema.json` and `contracts/example.config.json` must equal values pinned in the test. This is stable because `.gitattributes` forces LF (FR-016). It passes immediately; it is a guard, not a red→green unit.
- [X] T009 [P] Global-random guard in `tests/unit/model/test_no_global_random.py`: scan `src/assignment_3/**/*.py` with `ast`. Fail on `from random import …` (except `Random`), and on calls such as `random.random()`, `random.seed()` or `random.gauss()` on the module; allow `random.Random(...)` (FR-021, constitution II). It is a guard, so it passes immediately.

**Checkpoint**: foundation ready; US1, US4 can start (US2 after US1, US3 after US2, US5 after US1 + US4).

---

## Phase 3: User Story 1 - Load and validate a building configuration (Priority: P1) 🎯 MVP

**Goal**: `load_simulation_config(path)` returns a frozen `SimulationConfig` for a valid contract file, and otherwise
raises with every schema or semantic violation (rules 1–5, 7), each with its rule number and path.

**Independent Test**: the contract example loads with the exact values; every case in the invalid catalogue is
rejected with the right rule or key (SC-001); quickstart §2–§3.

- [X] T010 [P] [US1] Test-first: configuration classes. Tests in `tests/unit/model/test_building.py`:
  - `Elevator.stops_at` and `Elevator.serves`.
  - `Building.elevator(id)`, which raises KeyError for an unknown id; `has_elevator`.
  - `lobby_floor` is `None` when metadata or the lobby is absent; metadata fields are `None` when absent.
  - Whole-number floats in integer fields become `int`.
  - Every class is frozen.

  Implementation in `src/assignment_3/model/building.py`: `BoardingTimeParams`, `Elevator`, `BuildingType`, `BuildingMetadata`, `Building` (without `index_of`/`eligible_elevators`) and `SimulationConfig.from_contract`. Fields per data-model.md:
  - BoardingTimeParams.mean, BoardingTimeParams.std, BoardingTimeParams.min
  - Elevator.id, Elevator.floors, Elevator.initial_floor, Elevator.max_weight_kg, Elevator.max_persons, Elevator.door_open_s, Elevator.door_close_s, Elevator.max_speed_floors_per_s, Elevator.acceleration_floors_per_s2, Elevator.boarding_time_s
  - BuildingMetadata.building_type, BuildingMetadata.lobby_floor, BuildingMetadata.occupants, BuildingMetadata.timezone, BuildingMetadata.notes
  - Building.name, Building.address, Building.floors, Building.metadata, Building.elevators
  - SimulationConfig.seed

  The contract schema enforces the structural constraints before construction; T011 enforces the semantic ones.
- [X] T011 [P] [US1] Test-first: rules 1–5 and 7. Tests in `tests/contract/test_semantic_rules.py`, one test class per rule, each with a triggering case and a compliant case (SC-002), built with the `mutate` helper:
  - Rule 1: duplicate elevator ids.
  - Rule 2: elevator floors not in the building, both partly and fully outside, with the offending floors listed.
  - Rule 3: `initial_floor` outside the elevator's floors but inside the building.
  - Rule 4: max < min in the building's range and in an elevator's range; max == min accepted.
  - Rule 5: `boarding_time_s.min > mean`; `min == mean` accepted.
  - Rule 7: `lobby_floor` absent accepted; present and outside the building rejected.
  - Follow-on errors are skipped per research.md R6.
  - Several violations are reported together, sorted by rule and then path.

  Implementation in `src/assignment_3/model/rules.py`: `config_rule_violations(data)` on the raw dict, covering data-model.md Elevator.id uniqueness, Elevator.floors ⊆ Building.floors, Elevator.initial_floor, Floors.lowest ≤ Floors.highest, BoardingTimeParams.min ≤ BoardingTimeParams.mean and BuildingMetadata.lobby_floor.
- [X] T012 [US1] Test-first: config loader. Schema tests in `tests/contract/test_schema_validation.py`:
  - The example is valid.
  - An unknown key is rejected and named at each level: root, `building`, `building.metadata`, `building.elevators[i]`, `boarding_time_s`, a floor-range object.
  - Wrong types are rejected: `initial_floor: 1.5`, a boolean where an integer is expected, an empty `name`, `elevators: []`, an unknown `building_type`, a negative `occupants`.
  - `door_open_s: 2` is accepted.

  Loader tests in `tests/unit/model/test_config_loader.py`:
  - The example loads with seed 42, "Ariel Tower", floors -2..20, and E1/E2 with their exact parameters (E2 floors `[0, 10..20]`).
  - `parse_simulation_config` accepts a dict.
  - A missing file, bad JSON or a duplicate key → `ConfigFileError`.
  - A schema failure → `ContractValidationError` without semantic checks (FR-013).
  - All semantic violations are reported together, and a partial model is never returned.
  - Negative and very large seeds load.
  - Write safety (FR-016, US4 scenario 4): loading leaves the input file byte-identical (SHA-256 before and after).
  - No-write guard in `tests/unit/model/test_no_file_writes.py`: scan `src/assignment_3/model/**/*.py` with `ast` and fail on any `open(...)` whose mode contains `w`, `a`, `x` or `+`, and on any call to `write_text`, `write_bytes`, `json.dump` or `os.replace`/`shutil` copy/move functions. The model never writes files; `RuntimeConfig.to_dict()` and `SimulationConfig.to_contract()` return dicts only.
  - SC-006: build a config with 100 elevators and 200 floors, call the validator once to warm it up, then time only the `parse_simulation_config` call with `time.perf_counter`; it must take < 1 s.

  Implementation in `src/assignment_3/model/config_loader.py`: `load_simulation_config` and `parse_simulation_config` (read → schema → rules → model, raising with all violations). Depends on T005, T006, T010, T011.
- [X] T013 [US1] Export the US1 public API from `src/assignment_3/model/__init__.py`. Then run quickstart §3, and a reduced §2 that prints only `c.seed`, `c.building.name` and `[e.id for e in c.building.elevators]` and expects `42 Ariel Tower ['E1', 'E2']`; the full §2 needs `eligible_elevators` and runs in T017. The exports are Floors, FloorsForm, BoardingTimeParams, Elevator, BuildingType, BuildingMetadata, Building, SimulationConfig, Violation, the error classes, MessageKind, schema_violations, validate_message, config_rule_violations, load_simulation_config and parse_simulation_config.

**Checkpoint**: MVP: a validated building model can be loaded; US1 tests are green.

---

## Phase 4: User Story 2 - Shared domain model for both tracks (Priority: P1)

**Goal**: the remaining domain concepts and queries: canonical elevator order, messages with lossless conversion to and from the contract, Passenger and Stop.

**Independent Test**: membership and eligible-elevator queries; round trip of every message type and of the example config (SC-005).

- [X] T014 [US2] Test-first: elevator order and config round trip. Tests added to `tests/unit/model/test_building.py`:
  - `eligible_elevators(0, 15)` → (E1, E2) and `(0, 5)` → (E1,).
  - For a config listing E10 then E2, with both eligible: order E10, E2, and `index_of("E10") == 0` (clarification Q2).
  - `SimulationConfig.to_contract()` of the example equals the input dict, validates against the schema, and keeps both the range and list forms.

  Implementation in `src/assignment_3/model/building.py`: `Building.index_of` and `Building.eligible_elevators` (config order, with an id→index map built once in `__post_init__`; data-model.md Building.elevators ordering), plus `Elevator.to_contract` and `SimulationConfig.to_contract`.
- [X] T015 [P] [US2] Test-first: messages. Tests in `tests/unit/model/test_messages.py`:
  - `from_contract` → `to_contract` round-trips Request, Response and ElevatorState unchanged, with the optional `persons`/`load_kg` both present and absent.
  - Absent optionals are `None` and are omitted from the output.
  - `is_idle` is true for an empty queue.
  - Invalid dicts raise `ContractValidationError`.
  - `queue` is a tuple; every class is frozen.

  Implementation in `src/assignment_3/model/messages.py`: `Request`, `Response` and `ElevatorState`, with `from_contract` (validated via `validate_message`) and `to_contract`. Fields per data-model.md: Request.request_id, Request.time_s, Request.src, Request.dst, Response.request_id, Response.elevator_id, ElevatorState.elevator_id, ElevatorState.time_s, ElevatorState.floor, ElevatorState.queue, ElevatorState.persons, ElevatorState.load_kg.
- [X] T016 [P] [US2] Test-first: Passenger and Stop. Tests in `tests/unit/model/test_passenger.py`:
  - `current_request_id` is "R17" for attempt 1, then "R17-2" and "R17-3" after `retry()`.
  - `retry` keeps src, dst, weight and original time.
  - `to_request(t)` builds a Request with the current id and time t.
  - "A-3" is never parsed: `retry` gives "A-3-2".
  - `attempt < 1` raises `ValueError`.
  - Stop defaults to empty tuples; both classes are frozen.

  Implementation in `src/assignment_3/model/passenger.py`: `Passenger` and `Stop`. Fields per data-model.md: Passenger.original_request_id, Passenger.original_time_s, Passenger.src, Passenger.dst, Passenger.weight_kg, Passenger.attempt, Passenger.current_request_id, Stop.floor, Stop.boarding, Stop.alighting.
- [X] T017 [US2] Export Request, Response, ElevatorState, Passenger and Stop from `src/assignment_3/model/__init__.py`, then run the full quickstart §2 (expects `42 Ariel Tower ['E1', 'E2'] ['E1']`).

**Checkpoint**: both tracks can build on the full model; US1 and US2 tests are green.

---

## Phase 5: User Story 3 - Validate requests and responses against the building (Priority: P2)

**Goal**: per-message checks for rules 6 and 8. **Depends on US2** (needs Request and Response).

**Independent Test**: the example building checked against valid and invalid requests and responses (spec US3 scenarios).

- [X] T018 [US3] Test-first: rules 6 and 8. Test classes added to `tests/contract/test_semantic_rules.py`, each case asserting the rule number and path:
  - Rule 6 rejects: 3→3; a destination that no elevator serves (25); a building floor that no elevator stops at. 0→15 is accepted.
  - Rule 8: response E2 for 0→5 is rejected and E1 is accepted.
  - An unknown elevator id is rejected.
  - A response whose `request_id` differs from its request's is rejected.

  Implementation in `src/assignment_3/model/rules.py`: `request_violations(request, building)` and `response_violations(response, request, building)` (data-model.md Request.src, Request.dst, Response.elevator_id), using `Building.eligible_elevators` and `Elevator.serves`.
- [X] T019 [US3] Export `request_violations` and `response_violations` from `src/assignment_3/model/__init__.py`.

**Checkpoint**: all 8 contract rules are enforced, each with its own tests (constitution I).

---

## Phase 6: User Story 4 - Load runtime parameters (Priority: P2)

**Goal**: `load_runtime_config()` merges the optional user file over the committed defaults, validates it, and returns the full resolved set.
Can run in parallel with US1–US3 after Phase 2.

**Independent Test**: no file / empty file / partial / complete / broken files (spec US4 scenarios 1–6); quickstart §4.

- [X] T020 [P] [US4] Create `config/runtime_config.schema.json`, a copy of `specs/001-core-model-and-config/contracts/runtime_config.schema.json`, and the complete `config/runtime_config.default.json`. Its values come from data-model.md Runtime configuration:
  - `traffic.profile`, `traffic.arrival_rate_per_s`, `traffic.duration_s`
  - `passenger_weight_kg.mean`, `passenger_weight_kg.std`, `passenger_weight_kg.min`, `passenger_weight_kg.max`
  - `dispatcher.name`, `dispatcher.alpha`, `dispatcher.fallback`
  - `esp32.host`, `esp32.port`, `esp32.timeout_ms`
  - `gui.speed_factor`
- [X] T021 [US4] Test-first: runtime config. Tests in `tests/unit/model/test_runtime_config.py`:
  - No path, and `{}`, both give values equal to `config/runtime_config.default.json`, and the default file is itself complete and valid.
  - A partial file overrides only the keys it gives, inside a section.
  - Unknown top-level and in-section keys are rejected and named.
  - Out-of-range or wrong-type values are rejected, naming the field: a negative arrival rate, an unknown profile, an unknown dispatcher, `fallback: "Remote"`, port 0 and 70000, `timeout_ms: 0`, `speed_factor: 0`.
  - A weight distribution with `min > mean` or `mean > max` is rejected.
  - `to_dict()` → write to a tmp file → load gives an equal `RuntimeConfig`.
  - Duplicate keys or bad JSON → `ConfigFileError`.
  - Loading leaves the input file byte-identical.

  Implementation in `src/assignment_3/model/runtime_config.py`:
  - `TrafficProfile`, `DispatcherName`, `TrafficParams`, `WeightDistribution`, `DispatcherParams`, `Esp32Params`, `GuiParams`, `RuntimeConfig` (+ `to_dict`), `load_runtime_config` and `parse_runtime_config`.
  - Merge per research.md R9, then schema validation.
  - Cross-field checks on data-model.md Runtime configuration `passenger_weight_kg.min`/`mean`/`max` and `dispatcher.fallback`.
  - Errors are raised as `RuntimeConfigError`.

  Depends on T005, T020.
- [X] T022 [P] [US4] Document the runtime file (FR-020, SC-007) in `docs/runtime-config.md`:
  - every key, with its meaning, type and range, default, and the feature that consumes it;
  - how defaults and overrides work;
  - that `runtime_config.py` is a shared [S] module;
  - that the layout awaits partner approval (plan OQ-1).
- [X] T023 [US4] Export the runtime config API from `src/assignment_3/model/__init__.py` and run quickstart §4.

**Checkpoint**: runtime parameters are available with documented defaults.

---

## Phase 7: User Story 5 - Reproducible random values (Priority: P2)

**Goal**: `SimulationRandom` with keyed, order-independent boarding times and weights, plus named sub-streams.
**Depends on US1** (`BoardingTimeParams`) **and US4** (`WeightDistribution`).

**Independent Test**: spec US5 scenarios 1–7, SC-003, SC-004; quickstart §5.

- [X] T024 [US5] Test-first: keyed randomness. Tests in `tests/unit/model/test_rng.py`:
  - **Same value regardless of order and process:** `keyed_normal` gives the same value for the same (seed, purpose, key) whether computed forward or in reverse order over 10,000 keys, and in a separate process started with `subprocess.run([sys.executable, "-c", …])`.
  - **Seeds:** a different seed gives a different sequence; negative and very large seeds work.
  - **Boarding time** with (mean 1.2, std 0.3, min 0.3) over 10,000 passengers: the minimum is ≥ 0.3, and the sample mean is within 0.05 s of E[max(min, X)], X ~ N(mean, std). Values below `min` are replaced by `min`, not redrawn; the test computes this expected value in closed form with `statistics.NormalDist` (cdf/pdf).
  - **Boarding time, edge cases:** std = 0 returns exactly the mean; one passenger with two elevators uses the same z (max(min, mean + std·z) holds for both).
  - **Weights:** they always stay inside [min, max]; weight and boarding z are nearly uncorrelated (|r| < 0.05 over 10,000 passengers).
  - **Re-requests:** a passenger with attempt 2 gets its weight through `original_request_id`, so it equals the original's weight.
  - **Sub-streams:** `stream("x")` gives the same sequence on every call, and `stream("x") != stream("y")`.

  Implementation in `src/assignment_3/model/rng.py`:
  - `SimulationRandom`: `seed`; `keyed_normal` per research.md R7 (SHA-256 → 53-bit uniform → `NormalDist().inv_cdf`); `stream(name)`.
  - `boarding_time` (data-model.md BoardingTimeParams.mean, BoardingTimeParams.std, BoardingTimeParams.min).
  - `passenger_weight` (data-model.md Runtime configuration `passenger_weight_kg.mean`/`std`/`min`/`max`).
- [X] T025 [US5] Export `SimulationRandom`, `boarding_time` and `passenger_weight` from `src/assignment_3/model/__init__.py`, then run quickstart §5 twice and confirm the output is identical.

**Checkpoint**: all five user stories complete.

---

## Phase 8: Polish & Cross-Cutting Concerns

- [X] T026 [P] Add a test in `tests/unit/model/test_public_api.py` that checks, for every name in `specs/001-core-model-and-config/contracts/python-api.md`:
  - it can be imported from `assignment_3.model` and has a docstring;
  - every public function and method has complete type hints (`inspect.signature` / `typing.get_type_hints`).
- [X] T027 [P] Update `README.md` with:
  - a short overview of the `assignment_3.model` package;
  - links to the Problem Definition in `specs/001-core-model-and-config/spec.md` (FR-001, item 2) and to `docs/runtime-config.md`;
  - the quickstart commands.
- [ ] T028 Run coverage with `uv run pytest --cov=assignment_3.model --cov-report=term-missing`. Add missing tests in `tests/unit/model/` or `tests/contract/` until line coverage of `src/assignment_3/model/` is ≥ 80% (constitution V).
- [ ] T029 Final review pass over `src/assignment_3/model/` with the ECC python-reviewer and code-reviewer agents:
  - fix CRITICAL and HIGH findings;
  - confirm no module exceeds 800 lines and no function exceeds 50 lines.
- [ ] T030 Run the full `quickstart.md` validation (§1–§6), including `git diff --exit-code main -- contracts/`, and record the results in the PR description.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)** → **Foundational (Phase 2)** → user stories → **Polish (Phase 8)**.

### User Story Dependencies

```text
Phase 2 ──► US1 (P1) ──► US2 (P1) ──► US3 (P2)
   │           │
   └──► US4 (P2)
               └──────────► US5 (P2)  (needs US1 BoardingTimeParams + US4 WeightDistribution)
```

- **US1**: after Phase 2; no story dependency.
- **US2**: after US1 (extends `building.py`; round trip needs the loader).
- **US3**: after US2 (needs `Request`, `Response`).
- **US4**: after Phase 2; independent of US1–US3.
- **US5**: after US1 and US4.

### Within Each Story

Test-first units first, then the export to `__init__.py`, then the story checkpoint. Tasks touching the
same file (`building.py`, `rules.py`, `test_semantic_rules.py`, `test_building.py`, `__init__.py`) run sequentially.

### Parallel Opportunities

- **Phase 1:** T003 runs alongside T002.
- **Phase 2:** T004, T005, T007, T008 and T009 can run together; T006 waits for T004.
- **US1:** T010 and T011 run together; T012 comes after both.
- **US2:** T015 and T016 run together; T014 runs alone, because it edits `building.py`.
- **US4:** it can run on the other partner's side while US1–US3 proceed. Inside US4, T020 and T022 run in parallel.

## Parallel Example: User Story 1

```text
Task: "Test-first: configuration classes (test_building.py + building.py)"   (T010)
Task: "Test-first: rules 1-5 and 7 (test_semantic_rules.py + rules.py)"      (T011)
# then
Task: "Test-first: config loader (test_schema_validation.py, test_config_loader.py + config_loader.py)"  (T012)
```

## Implementation Strategy

### MVP First (User Story 1)

1. Phase 1 + Phase 2.
2. Phase 3 (US1): validated config loading.
3. **STOP and VALIDATE** with quickstart §2–§3 and SC-001/SC-002 (rules 1–5, 7).

### Incremental Delivery

1. US1 → US2 (shared model complete; both tracks can start their features).
2. US3 (rules 6, 8) → all 8 rules done.
3. US4 (runtime config; can be done by the second partner in parallel).
4. US5 (randomness) → Polish → PR for feature 001 (partner approves OQ-1 and constitution 1.1.0).

### Track split suggestion

Ownership in `src/assignment_3/model/` (see [python-api.md](contracts/python-api.md) legend):
- **Track A [A]:** `passenger.py`.
- **Shared foundation [S], editable by both tracks:** `floors.py`, `building.py`, `messages.py`, `errors.py`, `jsonio.py`, `contract.py`, `rules.py`, `config_loader.py`, `runtime_config.py`, `rng.py`.

Suggested split:
- Partner A does US1 → US2 → US3.
- Partner B does US4, then US5 once US1 is on the branch.
- Both meet for Phase 8.

Changes to [S] files after merge need approval from both partners (constitution, Governance).

## Notes

- Red → Green → Refactor inside each test-first task; commit only when green.
- Never edit `contracts/`; T008 fails if anyone does.
- Avoid vague tasks and same-file conflicts between parallel tasks.
