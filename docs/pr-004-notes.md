# Feature 004: dispatchers – PR notes

Branch `004-dispatchers`, based on `origin/003-simulation-engine`. Track B, assignment items 3, 4, 5, 11, 12.
These notes are kept up to date during implementation and go straight into the PR description.

## Edits to 003-owned files (need partner approval)

Every change 004 makes to a file that feature 003 (Track A) created. Commit ids are those on `004-dispatchers`
after its latest rebase onto `origin/003-simulation-engine`; a later rebase changes them, so this table is
updated after each one.

| File | Commit | What changed | Why |
|---|---|---|---|
| `src/assignment_3/dispatch/__init__.py` | `efc99f3` (T014) | Added the 14 parity-vector names to the imports and `__all__`. Nothing removed or reordered. | dispatch-api-004.md: every 004 name can be imported from `assignment_3.dispatch`. |
| `src/assignment_3/dispatch/__init__.py` | `fba7a61` (T007) | Added `Decision`, `Direction`, `ElevatorStatesMismatchError`, `Esp32SettingsMissingError`, `Follower`, `NEAR_TIE_REL`, `ScanDispatcher`. Nothing removed or reordered. | Same. |
| `src/assignment_3/dispatch/fcfs.py` | `bad5b46` (T005) | Replaced 003's temporary FCFS with the final one. Same class name, import path and selection rule. It now uses the common rules (`common.py`), adds the free time in the research R3 order (doors added one at a time), and adds `observe()` and `last_decision()`. | FR-008 (planned replacement, plan SI-2): one shared rule set for every dispatcher, and bit-exact parity with the ESP32. |
| `src/assignment_3/dispatch/registry.py` | `fba7a61` (T007) | Registered `SCAN`; added `Esp32SettingsMissingError`, raised when `Remote` is requested without `esp32` settings. Nothing removed. | **Shared-interface change SI-1** (FR-018, FR-019, research R10). |
| `tests/dispatch/test_registry.py` | `aae8d1e` | `test_package_exports_every_contract_name`: `__all__` must *contain* 003's names (was: *equal* them). The sorted-order check is kept. | Any 004 re-export broke the exact check. 004's `tests/dispatch/test_exports_004.py` checks the exact set instead. |
| `tests/dispatch/test_registry.py` | `fba7a61` (T007) | `available_dispatchers()` is now `(FCFS, SCAN)`; SCAN removed from the "not available yet" cases; the listed names in the `UnknownDispatcherError` message updated. | Plan SI-2 "known conflict": registering SCAN makes these 003 assertions false. T012 and T023 will update the same assertions for CostInsertion and Remote. |
| `src/assignment_3/dispatch/__init__.py` | `64a5aab` (T012) | Added `CostInsertionDispatcher`, `Phase`, `PlannedStop`, `RememberedPassenger`, `StopPlan`, `estimate_plan`. Nothing removed or reordered. | dispatch-api-004.md. |
| `src/assignment_3/dispatch/registry.py` | `64a5aab` (T012) | Registered `CostInsertion` (`CostInsertionDispatcher(alpha=params.alpha)`). | SI-1 (FR-017, FR-018, research R10). |
| `tests/dispatch/test_registry.py` | `64a5aab` (T012) | `available_dispatchers()` is now `(FCFS, SCAN, CostInsertion)`; CostInsertion removed from the "not available yet" cases; the listed names in the error message updated. | Plan SI-2 "known conflict", as for SCAN. |
| `tests/engine/test_cli.py` | `64a5aab` (T012) | `test_an_unknown_dispatcher_returns_1_and_lists_fcfs` became `test_the_default_dispatcher_cost_insertion_runs`: with no runtime file the CLI returns 0, writes its outputs, and `metrics.json` names `CostInsertion`. | The default runtime names CostInsertion, which 004 registers, so the old "unknown" error no longer happens. Once Remote is registered (T023) no dispatcher name is unknown at all. User decision, 2026-12-10. |
| `tests/engine/test_engine_load.py` | `64a5aab` (T012) | `test_no_runtime_path_uses_the_defaults_and_its_unknown_dispatcher` became `test_no_runtime_path_uses_the_defaults_and_builds_cost_insertion`. | Same. |
| `src/assignment_3/dispatch/__init__.py` | `aac1f23` (T023) | Added `FallbackReason`, `LinkStats`, `RemoteDispatcher`. Nothing removed or reordered. | dispatch-api-004.md. |
| `src/assignment_3/dispatch/registry.py` | `aac1f23` (T023) | Registered `Remote`: `RemoteDispatcher(esp32, fallback=<local dispatcher named params.fallback, same alpha>)`. Local factories are kept in their own table, which the fallback is built from. | SI-1 (FR-018, FR-019, research R10). |
| `tests/dispatch/test_registry.py` | `aac1f23` (T023) | `available_dispatchers()` is now all four names; `test_every_created_dispatcher_is_unconfigured` passes `esp32` (Remote needs it); `test_unimplemented_dispatcher_raises` now removes `Remote` from the registry with `monkeypatch` before asking for it, and expects the "not available yet" error listing FCFS, SCAN, CostInsertion. | Plan SI-2 "known conflict": with every `DispatcherName` registered, `create_dispatcher` cannot raise `UnknownDispatcherError` otherwise. |
| `tests/dispatch/test_fcfs.py` | `bad5b46` (T005) | `test_state_of_an_unknown_elevator_is_ignored` became `test_state_of_an_unknown_elevator_is_an_error` (expects `ElevatorStatesMismatchError` naming the id). | FR-006: every dispatcher rejects a state whose elevator id is not in the configuration, and never guesses. |

The second 003 touch point of SI-1 needs no change: 003's engine already calls
`create_dispatcher(runtime.dispatcher, esp32=runtime.esp32)` (`src/assignment_3/engine/engine.py`).

## Other notes for the PR

- **Maximum `request_id` length for the firmware: 63 bytes (decided).** The frozen contract gives `request_id` no
  maximum length. `specs/004-dispatchers/contracts/parity-vectors.md` (C++ requirement 9) fixes a 64-byte buffer (at
  most 63 bytes), so a UUID plus a re-request suffix fits. A longer id gets no answer from the ESP32, so
  `RemoteDispatcher` falls back to the local dispatcher. `costins_a1_edge` carries ids of 40 and 63 bytes.

- The commit `chore: base 004 on 003 9eb69f3 (T001)` names the 003 commit 004 was first based on. 004 has since
  been rebased onto a newer 003 (`7b4cf9e`, after T018: capacity and re-requests); the full suite passed on
  that base, and the soak inputs re-captured on it are byte-identical.

## Validation

- Coverage (T026, SC-007): `uv run pytest tests/dispatch --cov=assignment_3.dispatch --cov-report=term-missing`
  gives 98% (line and branch) over the dispatch package; every module is at 96% or more (`parity.py` 97%,
  `registry.py` 96%, `remote.py` 97%, all others 100%). The 14 uncovered statements are defensive branches: a
  failed `setsockopt` or `close` on the socket, a JSON reply that is not an object, the registry's
  type-checker guard and some parity-file error messages. No test was added.
- Quickstart (T028): every step of `specs/004-dispatchers/quickstart.md` §1–§7 passes in Windows PowerShell. The
  full suite (default run) passes, and so do the 29 `slow` tests of `tests/dispatch/test_full_runs.py`. §7 shows
  `src/assignment_3/engine`, `specs/003-simulation-engine` and `contracts` unchanged against
  `origin/003-simulation-engine`.

## Follow-ups

- Rerun T024 (`tests/dispatch/test_full_runs.py`) on a `requests.csv` generated by 002 once 002's CLI exists. Until
  then the full runs use 004's own seeded fixtures (`tests/dispatch/fixtures/*.requests.csv`, made by
  `tests/dispatch/make_full_run_fixtures.py`) and 003's engine fixtures.

## Performance findings (for item 12)

- Speed (T025, `tests/dispatch/test_full_runs.py`, marked `slow`; measured 3 times on the Windows development
  machine): 003's SC-004 benchmark (10,000 requests, 20 floors, 4 elevators) with CostInsertion runs in 11.7–12.2 s
  (limit 60 s; engine run only, setup not timed); an `assign`-only replay of every `assign` call recorded in that
  run (10,000 requests plus any re-requests) through a fresh CostInsertion takes 7.5–7.9 s (limit 10 s,
  research R12) and gives the same answers. No optimisation was needed, so `sweep.py` and the R3 order are
  unchanged. A cProfile of the replay shows most of the time in `sweep.py`'s stop ordering (`_order_stops`,
  `visit`): each `assign` builds 2 plans per car, 80,000 plans in all. 003 has not written its own SC-004 test yet (its T026), so 004's test builds the
  same benchmark from `tests/dispatch/make_full_run_fixtures.py`.
- CostInsertion beats FCFS by 12–33% on average total time in a 4-car building, and the gain grows with load.
- On the example building it is about level with FCFS: 70% of requests have only one eligible car with room (E2
  serves only 0 and 10–20), and at 0.33 req/s both cars are saturated.
- alpha = 1 stays the default: alpha = 0 ignores the delay caused to assigned passengers and loses to FCFS at 0.1
  and 0.33 req/s on the example building.

Load sweep: Poisson arrivals for 900 s, 4 seeds per row (mean over seeds); 40% up from the lobby, 35% down to it,
25% between floors; no full-car re-requests in any run. "four-car" is a temporary building (floors 0–19, four
copies of the example's E1). Times in seconds.

| Building | Rate (req/s) | Dispatcher | Avg total | p95 total | Avg wait |
|---|---|---|---|---|---|
| example | 0.05 | FCFS | 45.7 | 86.9 | 25.6 |
| example | 0.05 | CostInsertion α=0 | 40.9 | 83.7 | 21.1 |
| example | 0.05 | CostInsertion α=0.5 | 40.6 | 79.1 | 20.8 |
| example | 0.05 | CostInsertion α=1 | 40.6 | 79.1 | 20.8 |
| example | 0.1 | FCFS | 73.8 | 153.9 | 47.2 |
| example | 0.1 | CostInsertion α=0 | 75.2 | 167.4 | 48.7 |
| example | 0.1 | CostInsertion α=0.5 | 73.5 | 159.5 | 47.7 |
| example | 0.1 | CostInsertion α=1 | 71.3 | 154.8 | 45.6 |
| example | 0.2 | FCFS | 151.1 | 331.3 | 105.8 |
| example | 0.2 | CostInsertion α=0 | 150.9 | 341.6 | 105.0 |
| example | 0.2 | CostInsertion α=0.5 | 147.9 | 325.4 | 102.3 |
| example | 0.2 | CostInsertion α=1 | 146.4 | 322.4 | 101.1 |
| example | 0.33 | FCFS | 214.0 | 478.3 | 149.7 |
| example | 0.33 | CostInsertion α=0 | 219.6 | 507.3 | 155.4 |
| example | 0.33 | CostInsertion α=0.5 | 210.7 | 479.9 | 147.5 |
| example | 0.33 | CostInsertion α=1 | 212.2 | 484.8 | 148.3 |
| four-car | 0.05 | FCFS | 33.1 | 52.1 | 13.7 |
| four-car | 0.05 | CostInsertion α=0 | 29.3 | 50.0 | 9.3 |
| four-car | 0.05 | CostInsertion α=0.5 | 28.2 | 44.8 | 8.6 |
| four-car | 0.05 | CostInsertion α=1 | 28.2 | 44.8 | 8.6 |
| four-car | 0.1 | FCFS | 46.6 | 81.5 | 23.8 |
| four-car | 0.1 | CostInsertion α=0 | 38.5 | 76.9 | 15.0 |
| four-car | 0.1 | CostInsertion α=0.5 | 38.6 | 76.3 | 15.8 |
| four-car | 0.1 | CostInsertion α=1 | 38.0 | 70.1 | 15.8 |
| four-car | 0.2 | FCFS | 82.8 | 141.3 | 50.7 |
| four-car | 0.2 | CostInsertion α=0 | 66.1 | 134.6 | 34.6 |
| four-car | 0.2 | CostInsertion α=0.5 | 63.0 | 120.2 | 33.9 |
| four-car | 0.2 | CostInsertion α=1 | 59.0 | 108.4 | 30.7 |
| four-car | 0.33 | FCFS | 124.5 | 229.9 | 77.1 |
| four-car | 0.33 | CostInsertion α=0 | 99.7 | 194.9 | 55.0 |
| four-car | 0.33 | CostInsertion α=0.5 | 83.1 | 160.2 | 43.8 |
| four-car | 0.33 | CostInsertion α=1 | 83.6 | 155.2 | 47.2 |

Estimate accuracy at 0.33 req/s (estimated minus real drop-off time; for FCFS a shadow CostInsertion follows its
answers). Estimates are mostly early because passengers assigned later to the same car delay the earlier ones,
which no insertion estimate can foresee; for undisturbed passengers in the 4-car building the error is 3–7 s.

| Building / dispatcher | Mean error | Mean abs. error | p95 abs. error | Over-estimated |
|---|---|---|---|---|
| example / FCFS | −32.7 | 40.9 | 137.6 | 24% |
| example / CostInsertion α=0 | −37.0 | 45.7 | 165.7 | 19% |
| example / CostInsertion α=1 | −33.7 | 41.5 | 141.9 | 21% |
| four-car / FCFS | −26.9 | 27.7 | 81.6 | 13% |
| four-car / CostInsertion α=0 | −31.0 | 31.5 | 99.7 | 12% |
| four-car / CostInsertion α=1 | −16.2 | 17.0 | 59.3 | 19% |

The measurements were run on the code before the 64-per-elevator hard cap (FR-016); with the cap, average total
time changes by at most +0.7%, and only in the saturated example building (research R2). The scripts are kept
outside the repo.
