# Implementation Plan: Live Simulation Window (GUI)

**Branch**: `005-gui` | **Date**: 2026-12-13 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/005-gui/spec.md`

**Assignment items**: 8 (GUI sharing the engine, control panel), 10 (save the output files from the window),
12 (live method comparison); 9 for the display-free tests.

## Summary

A tkinter + Canvas window that drives feature 003's engine through its public interface and draws each
`Snapshot`: floors, shafts, cars at their fractional position, doors, planned stops, capacity bars, waiting
passengers, a live panel, a car inspector, and controls for pace, manual passengers (panel or click a floor), the
allocation method, the car list, request files, reset and saving. All rules live in a display-free core
(`RunSession`, `CarList`, `SpeedControl`, `FrameClock`, `Layout`, `Theme`, `frame_view`) tested without Tk; the Tk
layer only paints `FrameView` values and forwards clicks. Runs are (re)built with `load_engine`; an edited building is passed
through a temporary `config.json` that is validated first and deleted after use (research R1); edited cars go through feature 001's `parse_simulation_config` (R2); the frame loop is a
delta-time `after()` loop (R3); static drawing is done once per run (R4).

## Technical Context

**Language/Version**: Python 3.11 (uv).

**Primary Dependencies**: standard-library `tkinter` (Tk 8.6) for the window, Canvas only for the building
(constitution III); existing project packages `assignment_3.engine`, `assignment_3.dispatch`, `assignment_3.model`
(public names only). No new third-party dependency.

**Storage**: files only: reads `config.json`, `requests.csv`, `runtime_config.json`; writes `output.csv`,
`failed_requests.csv`, `metrics.json` through the engine on Save results. Adds `config/demo_3cars.config.json`.

**Testing**: pytest (+ pytest-cov), ruff. Logic tests need no display; `gui`-marked smoke tests open a hidden Tk
root and skip when Tk cannot start (R9).

**Target Platform**: Windows 11 development machine (PowerShell); the code is portable wherever Tk 8.6 runs.

**Project Type**: desktop GUI module inside the existing single Python project.

**Performance Goals**: ≥ 25 frames per second (target ~60) on the example and demo buildings at every speed (SC-002);
a manual passenger visible within one frame (SC-004). Engine snapshot < 10 ms is given by 003 (SC-005 there).

**Constraints**: single thread (tkinter event loop); no simulation logic in the GUI (FR-004); no contract or
`config.json` change; no new `runtime_config.json` field (FR-014); no import of engine/dispatch internals; WCAG
contrast ≥ 4.5:1 (SC-007).

**Scale/Scope**: up to 30 floors and 8 cars on screen (FR-011, FR-028); hundreds of waiting passengers shown as
counts plus at most 8 markers per floor.

No item is left as NEEDS CLARIFICATION; the open technical points are resolved in [research.md](research.md).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Status |
|---|---|---|
| I. Contract First | No edit to `contracts/` or the schema; `config.json` stays `seed` + `building`; edited buildings are validated by 001's schema + 8 rules before use and are never written over the user's files; only a temporary copy for `load_engine` is written and deleted (FR-027, FR-032, research R1); the demo config is a contract-valid file with a test. | PASS |
| II. Determinism | The GUI adds no randomness. Wall-clock frame times only change advance step sizes, which the engine guarantees do not affect results; SC-003 tests a window-driven run against headless byte for byte. | PASS |
| III. Separation of Layers | New layer `gui`; uses only the engine's public API (load, advance, snapshot, add_request, reset, write_outputs), the dispatch registry and model loaders. GUI and headless share the engine. tkinter + Canvas only. The engine never learns which dispatcher it has (the GUI passes one in). | PASS |
| IV. Dispatcher Strategy | Not changed. Method switching uses `create_dispatcher`; Remote keeps its timeout and fallback (004). | PASS |
| V. Test-First | Every task starts with a failing test; core modules are display-free so all rules are unit-tested; coverage ≥ 80% on `assignment_3.gui` (SC-006). | PASS |
| VI. Traceability | Spec, plan and contracts cite items 8, 10, 12 (and 9 for tests). | PASS |
| VII. Simplicity | Standard library only; one session object, one view-model function; no threads, no plugin layer. Edited buildings reach `load_engine` through a temporary file instead of a new shared API (R1). | PASS |
| Workflow: tracks | GUI moved to Track B by agreement (spec, Ownership). Shared files touched (`pyproject.toml` coverage source and marker, `README.md` section, new `config/` file) are listed in `docs/pr-005-notes.md`; no edit to `model/`, `engine/`, `dispatch/` source. | PASS |

**Post-design re-check (after Phase 1)**: unchanged — PASS. The design adds no shared-interface change: the engine
API, Dispatcher protocol, message types, CSV formats and runtime structure are used as they are.

## Project Structure

### Documentation (this feature)

```text
specs/005-gui/
├── spec.md
├── plan.md              # this file
├── research.md          # R1–R10
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── gui-cli.md       # the command
│   └── session-api.md   # the display-free core used by the Tk layer
├── checklists/requirements.md
└── tasks.md             # /speckit-tasks (not created here)
```

### Source Code (repository root)

```text
config/
└── demo_3cars.config.json      # NEW: default 3-car building (R7)

src/assignment_3/gui/           # NEW package (Track B)
├── __init__.py
├── __main__.py                 # python -m assignment_3.gui
├── cli.py                      # argument parsing, exit statuses (gui-cli.md)
├── session.py                  # RunSource, RunState, RunSession, CommandResult, build_engine, open_session
├── messages.py                 # UiMessage, message_for(error)
├── cars.py                     # CarList, CarDraft, next_car_id, MIN_CARS/MAX_CARS
├── pace.py                     # SpeedControl, FrameClock
├── layout.py                   # Layout (floor/shaft/position → pixels)
├── theme.py                    # Theme, DARK, contrast_ratio
├── view_model.py               # frame_view → FrameView (pure)
├── canvas_view.py              # [Tk] static layer once, dynamic items moved
├── panel.py                    # [Tk] control panel, live figures, request list, method selector
├── dialogs.py                  # [Tk] car add/edit, passenger (from a floor or the panel), inspector
└── app.py                      # [Tk] root window, after() delta-time loop

tests/gui/                      # NEW
├── conftest.py                 # stand-in engine, recorded snapshots, tk_root fixture (skips without Tk)
├── test_conftest.py            # the helpers themselves
├── test_layering.py            # no tkinter / no internal imports in the core (FR-004)
├── test_messages.py            # readable messages for every error (FR-035)
├── test_error_paths.py         # every command × every error (SC-008)
├── test_frame_time.py          # gui + slow: frame time under 40 ms (SC-002)
├── test_cars.py
├── test_pace.py
├── test_layout.py
├── test_theme.py
├── test_view_model.py          # SC-001 on real recorded runs
├── test_session.py             # commands, confirmations, refusals, FAILED, errors (SC-008)
├── test_session_engine.py      # with the real engine: build/rebuild, method switch, load requests
│                               #   R1: edited-only requests load; temp dir removed (success and error);
│                               #   invalid edit refused before load_engine; unedited uses the original path
├── test_window_vs_headless.py  # SC-003
├── test_cli.py                 # exit statuses, demo default, example config
├── test_demo_config.py         # FR-002
└── test_tk_smoke.py            # gui marker: window builds, paints a frame, controls wired
```

**Structure Decision**: one new layer package `src/assignment_3/gui/` next to `engine` and `dispatch`, mirroring
`engine`'s `__main__`/`cli` layout. Display-free modules hold all rules; only `canvas_view`, `panel`, `dialogs` and
`app` import tkinter. Tests mirror the package in `tests/gui/`.

## Phases (outline for /speckit-tasks)

1. **Setup**: package skeleton, `tests/gui/conftest.py` (stand-in engine, `tk_root` fixture), `pyproject.toml`
   coverage source and `gui` marker, `docs/pr-005-notes.md`.
2. **Foundational** (blocks every story): `theme`, `layout`, `pace`, `messages`, `session` core (build, state
   machine, advance), `frame_view` for cars and floors, demo config, CLI with exit statuses.
3. **US1 Watch a run (P1)**: canvas static layer + dynamic cars/doors/stops/bars/waiting markers; `app` loop.
4. **US2 Pace (P1)**: Start/Pause/Resume/Faster/Slower; SC-003 window-vs-headless test.
5. **US3 Numbers and inspector (P2)**: panel figures, request list, inspector.
6. **US4 Manual passengers (P2)**: panel pickers and click-a-floor dialog.
7. **US5 Method selector (P2)**: rebuild via R1, confirmation, Remote closing.
8. **US6 Cars (P3)**: car list operations, add/edit dialog, remove, reset.
9. **US7 Requests and saving (P3)**: load requests, save results.
10. **Polish**: README section, quickstart run on Windows, coverage, notes for the partner.

## Complexity Tracking

No constitution violations to justify.
