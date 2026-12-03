# Quickstart / Validation Guide: Core Domain Model and Configuration (001)

How to prove feature 001 works end-to-end on the Windows development machine (PowerShell). API details
are in [contracts/python-api.md](contracts/python-api.md); entities in [data-model.md](data-model.md).

## Prerequisites

- Python 3.11+ and `uv` installed; run from the repository root.
- `uv sync` (installs jsonschema, pytest, pytest-cov, ruff from `uv.lock`).

## 1. Full test suite, lint, coverage

```powershell
uv run pytest
uv run pytest --cov=assignment_3.model --cov-report=term-missing
uv run ruff check .
uv run ruff format --check .
```

Expected: all tests green; coverage of `assignment_3.model` ≥ 80%; ruff reports no issues.

## 2. Load the contract example (User Story 1, SC-001)

```powershell
uv run python -c "from assignment_3.model import load_simulation_config as L; c = L('contracts/example.config.json'); print(c.seed, c.building.name, [e.id for e in c.building.eligible_elevators(0, 15)], [e.id for e in c.building.eligible_elevators(0, 5)])"
```

Expected: `42 Ariel Tower ['E1', 'E2'] ['E1']`.

## 3. Rejection with all violations reported (User Story 1, FR-014)

Copy `contracts/example.config.json` to a scratch file, set both elevator ids to `"E1"` and change E1's
`initial_floor` to `25`, then load it as in step 2. Expected: a `ContractValidationError` listing
rule 1 (`/building/elevators/1/id`) and rule 3 (`/building/elevators/0/initial_floor`) together; no
model returned. Adding a key such as `"color"` under `building` instead gives a schema violation naming
`color` at `/building`.

## 4. Runtime configuration defaults (User Story 4)

```powershell
uv run python -c "from assignment_3.model import load_runtime_config as R; import json; print(json.dumps(R().to_dict(), indent=2))"
```

Expected: exactly the content of `config/runtime_config.default.json` (all five sections, every key).

## 5. Determinism of keyed values (User Story 5, SC-003)

```powershell
uv run python -c "from assignment_3.model import *; r=SimulationRandom(42); c=load_simulation_config('contracts/example.config.json'); w=load_runtime_config().passenger_weight_kg; print(boarding_time(r,'R17',c.building.elevator('E1').boarding_time_s), passenger_weight(r,'R17',w))"
```

Run it twice (separate processes): the two printed numbers are identical each time; with seed 43 they differ.

## 6. Contract untouched (FR-016)

```powershell
git diff --exit-code main -- contracts/
```

Expected: no output, exit code 0.
