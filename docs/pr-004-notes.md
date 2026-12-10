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
| `tests/dispatch/test_fcfs.py` | `77fcf99` (T005) | `test_state_of_an_unknown_elevator_is_ignored` became `test_state_of_an_unknown_elevator_is_an_error` (expects `ElevatorStatesMismatchError` naming the id). | FR-006: every dispatcher rejects a state whose elevator id is not in the configuration, and never guesses. |

The second 003 touch point of SI-1 needs no change: 003's engine already calls
`create_dispatcher(runtime.dispatcher, esp32=runtime.esp32)` (`src/assignment_3/engine/engine.py`).

## Other notes for the PR

- The commit `chore: base 004 on 003 9eb69f3 (T001)` names the 003 commit 004 was first based on. 004 has since
  been rebased onto a newer 003 (`1cf5179`, T017); every commit was re-tested on that base.
