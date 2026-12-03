# Implementation Plan: Core Domain Model and Configuration

**Branch**: `001-core-model-and-config` | **Date**: 2026-12-03 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-core-model-and-config/spec.md`

**Assignment items covered**: **2** (optimization problem definition), **4** (low-level design: main
classes, public methods and parameters), **6** (simulation parameters in the agreed JSON format, plus
the project's runtime parameters). Supporting, not completing: 7 and 8 (keyed randomness and the
`stream()` API they will use), 9 (first part of the testing strategy: validation and determinism tests).

## Summary

Build the `assignment_3.model` package: immutable domain classes (Floors, Building, Elevator, Request,
Passenger, Stop, ElevatorState, Response, SimulationConfig), a loader for `config.json` that validates
against the frozen class contract (JSON Schema 2020-12) and then the six config-level semantic rules,
per-message checks for rules 6 and 8, a loader for the project-owned `runtime_config.json` (defaults
from a committed file), and order-independent keyed randomness (boarding time, passenger weight)
derived from the seed. There is no simulation loop, CSV input/output, dispatcher, GUI or networking.

## Technical Context

**Language/Version**: Python 3.11 (`.python-version`), managed with uv

**Primary Dependencies**: `jsonschema` 4.26 (already in `pyproject.toml`); standard library only
otherwise (`dataclasses`, `enum.StrEnum`, `hashlib`, `statistics.NormalDist`, `json`, `pathlib`, `random.Random`
for named sub-streams only)

**Storage**: Files: `contracts/elevator-contract.schema.json` (read-only), `config/runtime_config.schema.json`
and `config/runtime_config.default.json` (new, project-owned)

**Testing**: pytest + pytest-cov (≥ 80% line coverage of `assignment_3.model`), ruff check + format

**Target Platform**: Windows 10 (PowerShell) development machine; it is plain Python, so it also runs on other OSes

**Project Type**: Python library package (`src/` layout) inside a single repository that will later hold a
simulator, a GUI and ESP32 firmware

**Performance Goals**: load + validate 100 elevators × 200 floors in < 1 s (SC-006); keyed draw
cost is negligible (one SHA-256 per value)

**Constraints**: contract frozen (never edited or copied); deterministic and order-independent randomness;
no global `random`; immutable configuration objects; no new runtime dependencies

**Scale/Scope**: ~10 modules, ~15 public classes, ~12 public functions; one test module per source module

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Pre-design | Post-design |
|---|---|---|---|
| I. Contract first | Schema loaded read-only from `contracts/`, never copied or edited; `config.json` holds only `seed` + `building`; all 8 rules implemented, each with its own test; runtime values live in `runtime_config.json` | PASS | PASS (R5, R6; FR-016: SHA-256 pin test on `contracts/` (tasks T008) + `git diff` check in quickstart §6) |
| II. Determinism | One `SimulationRandom(seed)` passed explicitly; keyed values with SHA-256 (no `hash()`); no global `random` (source-scan test); stable ordering of elevators (config order) and violations | PASS | PASS (R7 matches constitution 1.1.0 Principle II wording; tie-break order is config order) |
| III. Separation of layers | All code in the `model` layer; no dependency on engine, gui or comms; message classes match the contract | PASS | PASS (R1) |
| IV. Dispatcher strategy / parity | Not implemented here; `Building.eligible_elevators` and `index_of` give dispatchers the canonical, config-ordered candidate set they need for parity | N/A | PASS (`configure(SimulationConfig)` added to the Dispatcher interface by amendment 1.1.0, see OQ-3; implemented by the dispatch feature, this feature provides the `SimulationConfig` value it receives) |
| V. Test-first | Every task starts with a failing test; catalogue of invalid configs; statistical and timing tests; ≥ 80% coverage | PASS | PASS (R11, quickstart §1) |
| VI. Traceability | Items 2, 4, 6 declared above; every FR maps to an item (table below) | PASS | PASS |
| VII. Simplicity | No new dependencies; no Phase 2 fields; stdlib dataclasses instead of pydantic | PASS | PASS |

No violations, so Complexity Tracking is empty.

### Requirement → item traceability

| Requirements | Item |
|---|---|
| FR-001 (problem definition, metric definitions) | 2 |
| FR-002 – FR-009 (domain classes) | 4 |
| FR-010 – FR-016 (contract loading, schema, 8 rules) | 6 |
| FR-017 – FR-020 (runtime configuration) | 6 |
| FR-021 – FR-024 (keyed randomness) | 6 (parameters), used by 7 and 8 |
| FR-025 (scope) | – |

## Design Overview

- **Load pipeline** (`load_simulation_config`): read bytes as `utf-8-sig` → strict JSON parse (duplicate
  keys and NaN are rejected) → schema validation of the whole document (all errors) → rules 1–5, 7 on the raw dict
  (all violations) → build frozen model objects. Any failure raises a `ConfigError` subclass carrying
  every `Violation`; a model is returned only when everything has passed.
- **Messages**: `Request`/`Response`/`ElevatorState` validate their contract dict against the matching
  `$defs` entry in `from_contract`, and `to_contract` returns the exact contract shape. Rules 6 and 8 are separate
  functions (`request_violations`, `response_violations`) because they need a `Building`.
- **Ordering**: `Building.elevators` keeps the order of `config.json`; `index_of` and `eligible_elevators` expose it
  as the canonical tie-break order (constitution 1.0.1, clarification Q2).
- **Randomness**: `SimulationRandom(seed).keyed_normal(purpose, key)`, a pure function of
  (seed, purpose, key). `boarding_time` and `passenger_weight` apply truncation and clamping. `stream(name)`
  gives later features independent sequential generators.
- **Runtime config**: optional user file overlaid on `config/runtime_config.default.json` one section at a time, then
  validated by `config/runtime_config.schema.json` and the cross-field checks; `RuntimeConfig.to_dict()`
  returns the resolved values, which later features record next to each run's outputs.

Public signatures: [contracts/python-api.md](contracts/python-api.md). Entities and fields:
[data-model.md](data-model.md). Runtime file format: [contracts/runtime_config.schema.json](contracts/runtime_config.schema.json).
Decisions and alternatives: [research.md](research.md). Validation guide: [quickstart.md](quickstart.md).

## Contracts this feature exposes to other features

| Contract | Consumers | Stability |
|---|---|---|
| `assignment_3.model` public API ([python-api.md](contracts/python-api.md)) | all later features, both tracks | shared interface: changes need PR approval from both partners |
| `runtime_config.json` format ([schema](contracts/runtime_config.schema.json), defaults table in [data-model.md](data-model.md)) | generator (traffic), dispatchers (name, alpha, fallback), comms (esp32), GUI (gui), engine (weights) | shared interface: new sections or keys are added by the feature that needs them, with approval from both partners |
| Keyed randomness guarantees (same `(seed, purpose, key)` → same value) | engine, generator | shared interface |
| Violation and error types | CLI, GUI (for showing errors) | shared interface |
| Class contract `elevator-contract.schema.json` | everyone | frozen and unchanged by this feature |

## Project Structure

### Documentation (this feature)

```text
specs/001-core-model-and-config/
├── spec.md
├── plan.md              # this file
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/
│   ├── python-api.md                # public API signatures
│   └── runtime_config.schema.json   # runtime file format (copied to config/ in implementation)
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
config/
├── runtime_config.schema.json    # NEW, project-owned (from contracts/ draft above)
└── runtime_config.default.json   # NEW, complete defaults

contracts/                        # UNCHANGED (frozen class contract)

src/assignment_3/
├── __init__.py                   # unchanged
└── model/
    ├── __init__.py               # re-exports the public API listed in python-api.md
    ├── floors.py                 # Floors, FloorsForm
    ├── building.py               # BoardingTimeParams, Elevator, BuildingType, BuildingMetadata, Building, SimulationConfig
    ├── messages.py               # Request, Response, ElevatorState
    ├── passenger.py              # Passenger, Stop
    ├── errors.py                 # Violation, ConfigError and subclasses
    ├── jsonio.py                 # strict JSON reading (BOM, duplicate keys, NaN)
    ├── contract.py               # schema loading, MessageKind, schema_violations, validate_message
    ├── rules.py                  # rules 1-5, 7 (raw dict) and 6, 8 (model objects)
    ├── config_loader.py          # load_simulation_config, parse_simulation_config
    ├── runtime_config.py         # RuntimeConfig + section classes, enums, loaders
    └── rng.py                    # SimulationRandom, boarding_time, passenger_weight

tests/
├── conftest.py                   # example-config fixture, building fixtures, mutate() helper
├── contract/
│   ├── test_schema_access.py         # schema loading, MessageKind, single-message + CSV-row validation
│   ├── test_schema_validation.py     # unknown keys at every level, types, oneOf Floors
│   ├── test_semantic_rules.py        # one test class per rule 1-8 (trigger + compliant)
│   └── test_contract_untouched.py    # schema file hash pinned (FR-016)
└── unit/model/
    ├── test_errors.py                # Violation, ConfigError formatting
    ├── test_floors.py
    ├── test_building.py
    ├── test_messages.py              # round-trip, optional fields
    ├── test_passenger.py
    ├── test_jsonio.py
    ├── test_config_loader.py         # pipeline, all-violations, file errors, SC-006 timing
    ├── test_runtime_config.py        # defaults, merge, unknown keys, ranges, round-trip
    ├── test_rng.py                   # determinism, order independence, truncation, statistics
    ├── test_no_global_random.py      # scans src/ for global random usage
    ├── test_no_file_writes.py        # scans model/ for file-writing calls (FR-016)
    └── test_public_api.py            # every python-api.md name importable, documented, typed
```

**Structure Decision**: single Python package with `src/` layout (already scaffolded). This feature
adds only the `model` sub-package plus the two runtime config files. Test folders split contract-level
tests from unit tests, so the constitution-mandated rule tests are easy to find.

## Open Questions and Decisions (shared interfaces)

No earlier feature has defined interfaces in code yet. The points below touch shared interfaces fixed in
CLAUDE.md or the constitution. Decisions taken 2026-12-03 were applied as constitution amendment
**1.1.0** and the same wording in CLAUDE.md. Your partner approves them in the feature 001 PR.

- **OQ-1 (OPEN, awaiting partner approval in the PR): `runtime_config.json` structure is a new shared
  interface.** The five-section layout and key names in
  [runtime_config.schema.json](contracts/runtime_config.schema.json) need approval from both partners.
  Later features that need more parameters (e.g. per-profile traffic shapes) add keys through their own PRs.
- **OQ-2 (DECIDED, applied): randomness wording.** The constitution (Principle II) and CLAUDE.md now say
  per-passenger values are keyed on (seed, original request_id), independent of draw order, never from a
  shared sequential stream. This matches clarification Q1 and research R7. No design change.
- **OQ-3 (DECIDED, applied): Dispatcher gains `configure(config: SimulationConfig) -> None`.** This
  mirrors the contract's message order: SimulationConfig first, then ElevatorState and Request. It is called
  once per run and on every reset, before any other message; it (re)initializes the internal model;
  `assign` before `configure` is an error. Recorded in constitution Principle IV and CLAUDE.md. The dispatch
  feature implements it. For this feature it only means `SimulationConfig` must be a self-contained value
  that can be handed to a dispatcher, and `SimulationConfig.to_contract()` must return the exact contract
  message that RemoteDispatcher will send to the ESP32. Both are already in the API (see
  [python-api.md](contracts/python-api.md)).
- **OQ-4 (DECIDED, applied): the engine always fills `ElevatorState.persons` and `load_kg`.** Recorded in
  constitution Principle IV and CLAUDE.md. Here, `ElevatorState` keeps both fields optional (they are
  optional in the frozen contract, and the ESP32 or other class simulators may omit them), so the
  model accepts their absence; filling them is the engine's duty in a later feature.

## Complexity Tracking

No constitution violations to justify.
