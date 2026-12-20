# Implementation Plan: Request Generator

**Branch**: `002-request-generator` | **Date**: 2026-12-10 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-request-generator/spec.md` (clarify skipped by the user,
2026-12-10: the spec's defaults are accepted).

## Summary

Assignment item 7: a standalone generator that reads `config.json` (seed, building) and the `traffic` section of
`runtime_config.json`, and writes a deterministic `requests.csv` in the exact contract format (CONTRACT.md §11).
Arrivals are a homogeneous Poisson process; each call's trip comes from the profile's fixed mix of trip kinds
(from the lobby, to the lobby, between other floors) and is drawn uniformly among the floor pairs at least one
elevator serves. All randomness comes from one named sub-stream of `SimulationRandom(seed)`. A new package
`assignment_3.generator` holds a pure function (`generate_requests`), an atomic CSV writer and a CLI
(`python -m assignment_3.generator`). `assignment_3.model` is used as is and not modified.

## Technical Context

**Language/Version**: Python 3.11+ (uv-managed), as fixed in CLAUDE.md.

**Primary Dependencies**: standard library only (`random.Random` from `SimulationRandom.stream`, `argparse`,
`tempfile`, `os`); `assignment_3.model` (feature 001, merged). No new third-party dependency.

**Storage**: files: input `config.json`, optional `runtime_config.json`; output `requests.csv` (default
`data/requests.csv`).

**Testing**: pytest (TDD per task), ruff (lint + format). Coverage gate ≥ 80% (constitution V); target 100% on the
new package.

**Target Platform**: Windows 10 development laptop (PowerShell), any OS with Python 3.11+.

**Project Type**: library module + CLI inside the existing single project.

**Performance Goals**: the default one-hour file (~720 requests) in < 2 s including start-up (SC-005).

**Constraints**: byte-identical output for identical inputs (constitution II); no change to `contracts/`,
`config.json` keys, `runtime_config` keys or `assignment_3.model`; expected count ≤ 1,000,000 (FR-014).

**Scale/Scope**: buildings of tens to a few hundred floors; up to 1,000,000 requests per file. Five small source
modules and their tests.

No NEEDS CLARIFICATION items remain; the open design choices are settled in [research.md](research.md).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Status |
|---|---|---|
| I. Contract First | Reads `config.json` through `load_simulation_config` (schema + 8 rules); writes exactly §11; no contract or config key change; every row satisfies rule 6 via `Building.eligible_elevators` | PASS |
| II. Determinism | One sub-stream `SimulationRandom(seed).stream("generator.requests")`; fixed draw order per call (R2); pair lists in a fixed sorted order; times as integer hundredths; no globals, no clock, no set/dict iteration order | PASS |
| III. Separation of Layers | New `generator` layer depends only on `model`; does not import `engine` or `dispatch` | PASS |
| IV. Dispatcher strategy | Not touched | N/A |
| V. Test-First | Every task starts with a failing test; statistical tests use fixed seeds (deterministic, never flaky) | PASS |
| VI. Traceability | Item 7 cited in spec, plan, tasks and commits | PASS |
| VII. Simplicity | Standard library only; one constant rate and mix; no configuration beyond the existing `traffic` section | PASS |
| Tracks | The request generator is Track B (the user's track); touches only `src/assignment_3/generator/`, `tests/generator/`, `data/samples/`, this spec folder, and one line of `pyproject.toml` (see below) | PASS |

**Shared file note**: `pyproject.toml`'s `[tool.coverage.run] source` gains `"assignment_3.generator"`. Feature 003
edits the same line (adds `dispatch`, `engine`), so whichever merges second resolves a one-line conflict.

Post-design re-check (after Phase 1): unchanged, all PASS. No Complexity Tracking entries.

## Project Structure

### Documentation (this feature)

```text
specs/002-request-generator/
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R10
├── data-model.md        # Phase 1: entities, constants, draw order
├── quickstart.md        # Phase 1: runnable validation
├── contracts/
│   └── generator-api.md # Phase 1: Python API and CLI contract
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
src/assignment_3/generator/
├── __init__.py      # public API re-exports (contracts/generator-api.md)
├── trips.py         # TripKind, PROFILE_SHARES, lobby_floor(), TripTable (servable pairs per kind)
├── generate.py      # generate_requests(), RequestGenerationError, MAX_EXPECTED_REQUESTS, STREAM_NAME
├── csv_io.py        # requests_csv_text(), write_requests_csv() (atomic)
├── cli.py           # argument parsing, main(argv) -> exit code
└── __main__.py      # python -m assignment_3.generator

tests/generator/
├── fixtures/            # small hand-made buildings (lobby not served, no lobby metadata, single-floor cars, ...)
├── test_trips.py
├── test_generate.py
├── test_csv_io.py
├── test_cli.py
└── test_statistics.py   # profile shares, Poisson count over fixed seeds (SC-003, SC-004)

data/samples/        # one committed requests.csv per profile (example config, seed 42) + their runtime files
```

**Structure Decision**: one new package in the existing single project, matching the layer list of
constitution III (`model / generator / dispatch / engine / gui / comms`). Tests live under `tests/generator/` like
the other layers.

## Public interfaces (summary; exact text in [contracts/generator-api.md](contracts/generator-api.md))

```python
# assignment_3.generator
STREAM_NAME: Final = "generator.requests"
MAX_EXPECTED_REQUESTS: Final = 1_000_000

class TripKind(StrEnum): FROM_LOBBY; TO_LOBBY; BETWEEN; ANY
PROFILE_SHARES: Mapping[TrafficProfile, tuple[tuple[TripKind, float], ...]]

def lobby_floor(building: Building) -> int: ...
class TripTable: ...                                  # servable pairs per kind, built once per run

class RequestGenerationError(Exception): ...          # no servable pair / too many requests

def generate_requests(config: SimulationConfig, traffic: TrafficParams) -> tuple[Request, ...]: ...
def requests_csv_text(requests: Sequence[Request]) -> str: ...
def write_requests_csv(path: Path | str, requests: Sequence[Request]) -> Path: ...

# assignment_3.generator.cli
def main(argv: Sequence[str] | None = None) -> int: ...
```

Command: `python -m assignment_3.generator --config PATH [--runtime PATH] [--out PATH]` (default
`data/requests.csv`); exit 0 / 1 / 2 (FR-015, FR-016).

## Assignment item coverage

| Item | Covered by |
|---|---|
| 7 — time-based request list (time, src, target) | `requests.csv` format (FR-010–FR-012), `csv_io.py` |
| 7 — auto-generator taking the simulation JSON as input | `generate_requests`, CLI (FR-001–FR-009, FR-013–FR-017) |
| 9 — testing strategy (supporting) | fixed-seed statistical tests, determinism and format tests |
| 12 — results (supporting) | four committed sample files with documented profile shares, for feature 004 runs |

## Risks

- **Python's `random` algorithms**: `expovariate`, `random` and `randrange` have been stable for a given seed since
  Python 3.2 (R3). A future change would change files but not correctness; a golden test (fixed seed → fixed first
  rows) detects it.
- **Very tall buildings**: servable pairs are enumerated once per trip kind (R5), O(floors² × elevators). Fine for
  hundreds of floors; thousands of floors would be slow. Out of scope (tight scope).
- **Simulator acceptance (SC-001)** is checked here with the shared rule (`request_violations`) and the format
  checks; the end-to-end run through feature 003's simulator is a quickstart step once both features are on `main`.

## Complexity Tracking

None.
