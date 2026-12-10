# Feature 004: dispatchers – PR notes

Branch `004-dispatchers`, based on `origin/003-simulation-engine`. Track B, assignment items 3, 4, 5, 11, 12.
These notes are kept up to date during implementation and go straight into the PR description.

## Edits to 003-owned files (need partner approval)

Every change 004 makes to a file that feature 003 (Track A) created. Commit ids are those on `004-dispatchers`
after its latest rebase onto `origin/003-simulation-engine`; a later rebase changes them, so this table is
updated after each one.

| File | Commit | What changed | Why |
|---|---|---|---|
| `src/assignment_3/dispatch/__init__.py` | `97f6127` (T014) | Added the 14 parity-vector names to the imports and `__all__`. Nothing removed or reordered. | dispatch-api-004.md: every 004 name can be imported from `assignment_3.dispatch`. |
| `src/assignment_3/dispatch/__init__.py` | `174c30a` (T007) | Added `Decision`, `Direction`, `ElevatorStatesMismatchError`, `Esp32SettingsMissingError`, `Follower`, `NEAR_TIE_REL`, `ScanDispatcher`. Nothing removed or reordered. | Same. |
| `src/assignment_3/dispatch/fcfs.py` | `77fcf99` (T005) | Replaced 003's temporary FCFS with the final one. Same class name, import path and selection rule. It now uses the common rules (`common.py`), adds the free time in the research R3 order (doors added one at a time), and adds `observe()` and `last_decision()`. | FR-008 (planned replacement, plan SI-2): one shared rule set for every dispatcher, and bit-exact parity with the ESP32. |
| `src/assignment_3/dispatch/registry.py` | `174c30a` (T007) | Registered `SCAN`; added `Esp32SettingsMissingError`, raised when `Remote` is requested without `esp32` settings. Nothing removed. | **Shared-interface change SI-1** (FR-018, FR-019, research R10). |
| `tests/dispatch/test_registry.py` | `a7c45a7` | `test_package_exports_every_contract_name`: `__all__` must *contain* 003's names (was: *equal* them). The sorted-order check is kept. | Any 004 re-export broke the exact check. 004's `tests/dispatch/test_exports_004.py` checks the exact set instead. |
| `tests/dispatch/test_registry.py` | `174c30a` (T007) | `available_dispatchers()` is now `(FCFS, SCAN)`; SCAN removed from the "not available yet" cases; the listed names in the `UnknownDispatcherError` message updated. | Plan SI-2 "known conflict": registering SCAN makes these 003 assertions false. T012 and T023 will update the same assertions for CostInsertion and Remote. |
| `src/assignment_3/dispatch/__init__.py` | `d9892c2` (T012) | Added `CostInsertionDispatcher`, `Phase`, `PlannedStop`, `RememberedPassenger`, `StopPlan`, `estimate_plan`. Nothing removed or reordered. | dispatch-api-004.md. |
| `src/assignment_3/dispatch/registry.py` | `d9892c2` (T012) | Registered `CostInsertion` (`CostInsertionDispatcher(alpha=params.alpha)`). | SI-1 (FR-017, FR-018, research R10). |
| `tests/dispatch/test_registry.py` | `d9892c2` (T012) | `available_dispatchers()` is now `(FCFS, SCAN, CostInsertion)`; CostInsertion removed from the "not available yet" cases; the listed names in the error message updated. | Plan SI-2 "known conflict", as for SCAN. |
| `tests/engine/test_cli.py` | `d9892c2` (T012) | `test_an_unknown_dispatcher_returns_1_and_lists_fcfs` became `test_the_default_dispatcher_cost_insertion_runs`: with no runtime file the CLI returns 0, writes its outputs, and `metrics.json` names `CostInsertion`. | The default runtime names CostInsertion, which 004 registers, so the old "unknown" error no longer happens. Once Remote is registered (T023) no dispatcher name is unknown at all. User decision, 2026-12-10. |
| `tests/engine/test_engine_load.py` | `d9892c2` (T012) | `test_no_runtime_path_uses_the_defaults_and_its_unknown_dispatcher` became `test_no_runtime_path_uses_the_defaults_and_builds_cost_insertion`. | Same. |
| `tests/dispatch/test_fcfs.py` | `77fcf99` (T005) | `test_state_of_an_unknown_elevator_is_ignored` became `test_state_of_an_unknown_elevator_is_an_error` (expects `ElevatorStatesMismatchError` naming the id). | FR-006: every dispatcher rejects a state whose elevator id is not in the configuration, and never guesses. |

The second 003 touch point of SI-1 needs no change: 003's engine already calls
`create_dispatcher(runtime.dispatcher, esp32=runtime.esp32)` (`src/assignment_3/engine/engine.py`).

## Other notes for the PR

- **Engine vs estimator, idle tie-break (Track A decision).** When an idle car has two stops at the same distance in
  opposite directions, 004's estimator (`dispatch/sweep.py`) goes to the stop of the passenger assigned first, as
  spec FR-012 says. 003's `engine/route.py` (`_idle_direction`) takes riders before waiting passengers. Example:
  idle at 5, waiting passenger (seq 0) at floor 1, rider (seq 1) for floor 9: the estimator plans `1, 0, 9`, the
  engine `9, 1, 0`. The two only differ in this tie. `tests/dispatch/test_sweep_vs_engine.py` pins both sides and
  has a strict xfail that will flag when the engine changes. Partner: keep the engine as it is (then FR-012 should
  say riders first and the estimator follows), or change `_idle_direction`.

- The commit `chore: base 004 on 003 9eb69f3 (T001)` names the 003 commit 004 was first based on. 004 has since
  been rebased onto a newer 003 (`1cf5179`, T017); every commit was re-tested on that base.
