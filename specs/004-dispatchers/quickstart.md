# Quickstart / Validation Guide: Dispatchers (004)

This guide proves feature 004 works on the Windows development machine (PowerShell), from the repository root. The
API is in [contracts/dispatch-api-004.md](contracts/dispatch-api-004.md), and the entities are in
[data-model.md](data-model.md).

## Prerequisites

- Run `uv sync`.
- Feature 003's dispatch package and engine are present on this branch (plan OQ-1).

## 1. Tests, lint, coverage (SC-007)

```powershell
uv run pytest tests/dispatch
uv run pytest tests/dispatch --cov=assignment_3.dispatch --cov-report=term-missing
uv run ruff check .
uv run ruff format --check .
```

Expected:
- all tests are green, including 003's FCFS tests against the replaced class. The one exception, until the partner
  resolves it, is the 003 registry assertions that only FCFS is available (plan SI-2, "Known conflict");
- `tests/dispatch/test_layering.py` shows that importing the dispatch package never loads `assignment_3.engine`;
- coverage of the new dispatch modules is at least 80%;
- ruff is clean.

## 2. Each algorithm through the registry (US1, US2, FR-018)

```powershell
uv run python -c "from assignment_3.dispatch import available_dispatchers as A; print([str(n) for n in A()])"
```

Expected: `['FCFS', 'SCAN', 'CostInsertion', 'Remote']`.

Creating `Remote` without ESP32 settings must fail with `Esp32SettingsMissingError`. That is covered in
`tests/dispatch/test_registry_004.py`.

## 3. Rule 8 for every floor pair, and the hand-worked scenarios (SC-001, SC-002)

```powershell
uv run pytest tests/dispatch/test_rule8_all_pairs.py tests/dispatch/test_scan.py tests/dispatch/test_cost_insertion.py -v
```

Expected: every pair passes for all algorithms. The test names show these cases passing:
- the E10/E2 tie;
- the full-elevator cases;
- the SCAN idle-elevator case;
- alpha 0 versus alpha 1.

## 4. Parity vectors (US3, SC-003)

```powershell
uv run pytest tests/dispatch/test_parity_vectors.py -v
uv run python scripts/regenerate_parity_vectors.py --out $env:TEMP\vectors
git diff --no-index --exit-code parity/vectors $env:TEMP\vectors
```

Expected:
- all 15 vectors (11 strict, 4 real) replay with 100% matching answers, both in-process and in a fresh interpreter;
- each recorded `score_gap` line equals the replayed dispatcher's `last_decision()`, and each header's `near_ties`
  equals the number of flagged requests;
- every number in every contract line of every strict file passes the exact-number check
  ([contracts/parity-vectors.md](contracts/parity-vectors.md), "Numbers");
- the regenerated files are byte-identical to the committed ones, so `git diff` prints nothing and exits with 0.
  Regeneration reads `parity/inputs/*.jsonl` and does not import the engine.

## 5. RemoteDispatcher against the fake server (US4, SC-006)

```powershell
uv run pytest tests/dispatch/test_remote.py -v
```

Expected:
- correct answers are used;
- a silent server is answered by the fallback within `timeout_ms + 50 ms`;
- a late reply is discarded;
- garbage and rule-8 answers fall back with their reason;
- after a disconnect, no request waits;
- an unreachable server at `configure` does not raise;
- the fallback's model matches the final answers.

## 6. Full runs with the engine (SC-004, SC-005)

```powershell
uv run pytest tests/dispatch/test_sweep_vs_engine.py -v
uv run pytest -m slow tests/dispatch/test_full_runs.py -v
```

Expected:
- at least 10 cross-checks show the estimator's stop order equal to the engine's planned queue;
- every passenger is delivered with each algorithm, and the 003 post-run invariants hold. This includes Remote against
  a server that times out on some requests and against one that never answers;
- the 10,000-request CostInsertion benchmark finishes in under 60 s.

## 7. Track A and the contract untouched

```powershell
git diff --exit-code origin/003-simulation-engine -- src/assignment_3/engine specs/003-simulation-engine contracts
```

Expected: no output, and exit code 0.
