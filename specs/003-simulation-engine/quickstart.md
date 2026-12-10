# Quickstart: Simulation Engine (feature 003)

Validation guide that shows the feature works end to end. Run every command from the repository root in PowerShell.
It is used as the final task of `tasks.md`, as T030 was for feature 001.

**Prerequisites**: Python 3.11 and uv installed, branch `003-simulation-engine` checked out, and `uv sync` done.
Test fixtures (small configurations and request files) live in `tests/engine/fixtures/`.

## §1 Tests, coverage, lint

```powershell
uv run pytest
uv run pytest --cov --cov-report=term-missing
uv run ruff check .
uv run ruff format --check .
```

**Expected**: all tests pass. Coverage of `assignment_3.model`, `assignment_3.dispatch` and `assignment_3.engine` is
at least 80% (constitution V; coverage source extended in `pyproject.toml`). ruff is clean.

## §2 Headless run (US1, FR-023)

`--runtime tests/engine/fixtures/fcfs.runtime.json` selects FCFS. The default runtime names CostInsertion, which
arrives with feature 004; until then a run without `--runtime` stops with exit status 1 and an
`UnknownDispatcherError` that lists the available dispatchers (`FCFS`).

```powershell
uv run python -m assignment_3.engine --config contracts/example.config.json `
  --requests tests/engine/fixtures/small_requests.csv `
  --runtime tests/engine/fixtures/fcfs.runtime.json --out $env:TEMP/sim-out
Get-Content $env:TEMP/sim-out/output.csv -TotalCount 4
```

**Expected**:

- Exit status 0, and the summary is printed ([contracts/files.md](contracts/files.md), "Command line").
- `output.csv` starts with the header `request_id,time_s,src,dst,elevator_id,event,floor`.
- Every request has exactly ASSIGN, PICKUP and DROPOFF rows.
- `failed_requests.csv` and `metrics.json` exist.

## §3 Invalid inputs leave nothing behind (FR-019, FR-025, SC-008)

```powershell
uv run python -m assignment_3.engine --config contracts/example.config.json `
  --requests tests/engine/fixtures/bad_requests.csv `
  --runtime tests/engine/fixtures/fcfs.runtime.json --out $env:TEMP/sim-bad
$LASTEXITCODE
Test-Path $env:TEMP/sim-bad/output.csv
```

**Expected**: exit status 1. stderr lists every bad row with its line number: a malformed number, `src == dst`, a
floor nobody serves, a duplicate id, a reserved `M<n>` id. `Test-Path` prints `False`.

## §4 Reproducibility (US5, SC-001)

```powershell
uv run pytest tests/engine/test_determinism.py -v
```

**Expected**: for the up-peak, down-peak and mixed fixtures, two headless runs and runs advanced in steps of
0.05 s, 0.5 s and 5 s produce byte-identical `output.csv`, `failed_requests.csv` and `metrics.json`.

To check by hand, run §2 twice into two folders and compare the files:

```powershell
uv run python -m assignment_3.engine --config contracts/example.config.json `
  --requests tests/engine/fixtures/small_requests.csv `
  --runtime tests/engine/fixtures/fcfs.runtime.json --out $env:TEMP/sim-out2
(Get-FileHash $env:TEMP/sim-out/output.csv).Hash -eq (Get-FileHash $env:TEMP/sim-out2/output.csv).Hash
```

**Expected**: `True`.

## §5 Capacity, metrics and performance (US2, US3, SC-002–SC-006)

```powershell
uv run pytest tests/engine/test_capacity.py tests/engine/test_metrics_recompute.py -v
uv run pytest -m slow tests/engine/test_performance.py -v
```

**Expected**:

- The re-request chain `R17 → R17-2 → R17-3` appears in `failed_requests.csv`, and only `R17-3` appears in
  `output.csv`.
- Metrics recomputed from the two CSV files match `metrics.json` within 0.01 s.
- 10,000 requests, 20 floors and 4 elevators run in under 60 s.
- One frame plus a snapshot takes under 10 ms (30 floors, 8 elevators, 300 passengers).

## §6 GUI-facing interface (US4, SC-007)

```powershell
uv run pytest tests/contract/test_engine_api.py -v
uv run python -c "from assignment_3.engine import EngineApi, SimulationEngine, Snapshot; print('api ok')"
```

**Expected**: one passing contract test per operation in [contracts/engine-api.md](contracts/engine-api.md):
advance, snapshot immutability, manual ids `M1`/`M2`, a refused manual request, reset with a different elevator
list, a refused reset, a manual request after the run finished, and `write_outputs`. The import prints `api ok`.

## §7 Frozen contract untouched (constitution I)

```powershell
git diff --exit-code main -- contracts/
```

**Expected**: no output and exit code 0.
