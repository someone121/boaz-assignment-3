---

description: "Task list for feature 005-gui"
---

# Tasks: Live Simulation Window (GUI)

**Input**: Design documents from `/specs/005-gui/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/gui-cli.md](contracts/gui-cli.md), [contracts/session-api.md](contracts/session-api.md),
[quickstart.md](quickstart.md)

**Assignment items**: 8, 10, 12 (and 9 for the tests). Every task cites its own item numbers as `(items …)`
(constitution VI).

**Tests**: REQUIRED (constitution V, Test-First). Every task that adds production code is a single **test-first
unit**, driven with the ECC `tdd-guide` agent:
1. **Red**: write the tests listed in the task, run them, and confirm they fail for the expected reason (a missing
   name or a wrong value, not a syntax error).
2. **Green**: write the minimal implementation that makes them pass.
3. **Refactor**: tidy up while staying green.

**Definition of done for every task** (constitution, Development Workflow):

- The whole suite is green (`uv run --no-sync pytest`).
- `uv run --no-sync ruff check .` and `uv run --no-sync ruff format --check .` are clean.
- Every public class and method has type hints and a docstring (CLAUDE.md quality bar).
- An ECC review pass has been done (`python-reviewer`; `code-reviewer` for non-Python files).
- The checkbox is ticked here, in the same commit.
- One short conventional commit (`feat:` / `test:` / `chore:` / `docs:`), its message checked by the ECC
  `commit-reviewer` agent.

Commit only once green; a task never ends with red tests. Push the branch at the end of every phase.

**Hard limits for every task**:

- No file in `src/assignment_3/engine/`, `src/assignment_3/dispatch/`, `src/assignment_3/model/`, `contracts/` or
  `specs/003-simulation-engine/` is edited. A task that seems to need it stops and asks the user (shared interfaces,
  constitution Governance).
- `src/assignment_3/gui/` imports only the public names listed in
  [session-api.md](contracts/session-api.md) "Depends on"; only `canvas_view.py`, `panel.py`, `dialogs.py` and
  `app.py` import tkinter (research R5).
- Every edit to a shared file (`pyproject.toml`, `README.md`, a new file under `config/`) is listed in
  `docs/pr-005-notes.md` in the same commit.
- Tests that need a real Tk root use the `tk_root` fixture and the `gui` marker; they skip with the research R9
  reason when Tk cannot start. Every other test runs without a display.

**Organization**: tasks are grouped by user story (spec.md US1–US7) so that each story can be implemented and tested
on its own.

## Format: `[ID] [P?] [Story] (items …) Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1–US7 from spec.md
- **(items …)**: the assignment items the task serves (constitution VI)
- Constrained fields are cited as `data-model.md Entity.field`; the constraint text lives there, not here.
- Research decisions are cited as R1–R10 ([research.md](research.md)).

## Path Conventions

Single project, `src/` layout:

- Production code: `src/assignment_3/gui/` (new layer package).
- Tests: `tests/gui/`; shared helpers in `tests/gui/conftest.py`.
- Default building: `config/demo_3cars.config.json`.

---

## Phase 1: Setup

**Purpose**: the package, test helpers and project settings every later task needs.

- [X] T001 (items 8, 9) Create the package skeleton `src/assignment_3/gui/__init__.py` (docstring naming feature 005,
  items 8/10/12, and the public modules of session-api.md), add `assignment_3.gui` to `[tool.coverage.run] source`
  and a `gui` marker ("needs a Tk root; skips when Tk cannot start") to `pyproject.toml`, and create
  `docs/pr-005-notes.md` with the sections "Shared-file edits", "Validation" and "Follow-ups" (the `pyproject.toml`
  edit is its first entry).

  Tests first, in `tests/gui/test_layering.py` (FR-004, constitution III): in a fresh interpreter
  (`subprocess.run([sys.executable, "-c", ...])`), import `assignment_3.gui` and every display-free module of the
  package that exists (`session`, `messages`, `cars`, `pace`, `layout`, `theme`, `view_model`, `cli`; discovered with
  `pkgutil`, so later tasks are covered automatically), then assert that no key of `sys.modules` starts with
  `tkinter`, and that no `assignment_3.engine.*` / `assignment_3.dispatch.*` / `assignment_3.model.*` submodule other
  than the package roots and the modules those roots import themselves was imported directly by `assignment_3.gui`
  (check with `ast` over the gui sources: every `from assignment_3.<pkg>` import names only the package root).
- [X] T002 (items 8, 9) Create the shared test helpers in `tests/gui/conftest.py`:
  - `FakeEngine`: satisfies `EngineApi` structurally (engine-api.md "Building against a fake engine"); holds a
    `SimulationConfig`; returns scripted `Snapshot`s; records every call (`advance` steps, `add_request`, `reset`
    configs, `write_outputs` folders); can be told to raise a given error on the next call of a given method;
  - snapshot builders `car_view(...)`, `waiting(...)`, `snapshot(...)` with sensible defaults;
  - `recorded_run` (module scope): the real engine on `contracts/example.config.json` +
    `tests/dispatch/fixtures/example.requests.csv` with `FcfsDispatcher`, snapshots taken at fixed times
    (every 5 s up to the end), returned with the config;
  - `tk_root`: creates a withdrawn `tkinter.Tk()`, destroys it after the test; on `tkinter.TclError` calls
    `pytest.skip` with the R9 reason (`TCL_LIBRARY` and the quickstart §0 fix).

  Tests first, in `tests/gui/test_conftest.py`: `isinstance(FakeEngine(config), EngineApi)`; scripted snapshots come
  back in order and the last one repeats; a scheduled error is raised once and recorded; `recorded_run` ends with
  `finished` true.

**Checkpoint**: the package imports, coverage includes it, helpers are ready.

---

## Phase 2: Foundational (blocks every story)

**Purpose**: the display-free core that every story builds on: theme, pace, layout, messages, the demo building, the
car list, building the engine, the session state machine and the command line.

- [X] T003 [P] (item 8) Implement `src/assignment_3/gui/theme.py`: `Theme` with the named colours and `car_colours`
  (`data-model.md Theme.car_colours`, 8 entries), `DARK`, and `contrast_ratio(fg, bg)` (WCAG 2.x relative luminance)
  (FR-012, research R8).

  Tests first, in `tests/gui/test_theme.py`: `contrast_ratio("#000000", "#ffffff") == 21.0` (± 0.01) and is
  symmetric; `"#777777"` on white ≈ 4.48; every text colour of `DARK` against `background` and against `panel`, and
  every car colour, `door`, `not_served`, `warning` and `error` against `background`, is ≥ 4.5 (SC-007); the 8 car
  colours are distinct.
- [X] T004 [P] (item 8) Implement `src/assignment_3/gui/pace.py`: `SpeedControl` (`data-model.md SpeedControl.factor`;
  `faster`, `slower`, `label`) with `MIN_SPEED`/`MAX_SPEED`, and `FrameClock` (`data-model.md FrameClock.now`,
  `FrameClock.max_step_s`; `tick`, `restart`) (FR-014, FR-015, research R3).

  Tests first, in `tests/gui/test_pace.py`: start factor 1.0 → `faster()` ×7 stops at 64; `slower()` ×4 stops at
  0.125; a start factor of 100 or 0.01 is clamped; labels `×1`, `×2`, `×1/8`, `×64`; `FrameClock` with a fake `now`
  returns the exact deltas, caps a 3 s gap at 0.25 s, and returns 0.0 on the first tick after `restart()`.
- [X] T005 [P] (item 8) Implement `src/assignment_3/gui/layout.py`: `Layout` (`data-model.md Layout.width`,
  `Layout.height`) built from the canvas size, the building floors and the number of cars, with `floor_y`,
  `shaft_x`, `position_y`, and the hit tests `floor_at(y)` and `car_at(x, y, positions)` used by clicks (FR-011,
  research R4).

  Tests first, in `tests/gui/test_layout.py`: the lowest floor is at the bottom and the highest at the top; a
  building of 30 floors (and the example's -2..20) fits inside `height` with all floor ys distinct; `position_y(3.5)`
  is halfway between floors 3 and 4, also across a gap in an explicit floor list; shafts are in config order and do
  not overlap for 8 cars; `floor_at` returns the floor whose band contains `y` and `None` outside; `car_at` finds a
  car by its drawn rectangle; a new size gives a new layout and old values are unchanged (frozen).
- [X] T006 [P] (items 8, 10) Implement `src/assignment_3/gui/messages.py`: `UiMessage` (`data-model.md
  UiMessage.level`, `UiMessage.title`, `UiMessage.lines`) and `message_for(error)` (FR-035, research R6).

  Tests first, in `tests/gui/test_messages.py`, one case per error: `RequestRejectedError` → its `reasons`;
  `RequestFileError` → one line per `RowProblem` with "line N" and the request id; `ContractValidationError` → one
  line per violation with its path; `ConfigFileError`, `RuntimeConfigError`, `DispatcherAnswerError` (names the
  request and the elevator), `EngineFailedError`, `OutputWriteError` (names the folder), `UnknownDispatcherError`,
  `Esp32SettingsMissingError`, `OSError`; level is `error`; no line contains `Traceback` or `File "`; an unknown
  exception type still gives a readable message with its type name.
- [X] T007 [P] (item 8) Add the default building `config/demo_3cars.config.json` (research R7: floors -1..15; E1 and
  E2 serve every floor, E3 serves 0 and 8–15; car parameters copied from the example's first car; a seed and
  building name of our choice) and list it in `docs/pr-005-notes.md` (FR-002).

  Tests first, in `tests/gui/test_demo_config.py`: the file loads with `load_simulation_config` (schema and the 8
  rules); it has exactly 3 elevators `E1`, `E2`, `E3` in that order; E3 does not serve floors 1–7; the file has only
  `seed` and `building` at the top level.
- [X] T008 (items 8, 12) Implement `src/assignment_3/gui/cars.py`: `CarList` (`data-model.md CarList.document`,
  `CarList.file_document`, `CarList.config`, `CarList.edited`, `CarList.count`), `CarDraft` (`data-model.md
  CarDraft.elevator_id`, `CarDraft.served_floors`, `CarDraft.template_id`), `next_car_id`, `MIN_CARS`/`MAX_CARS`,
  `CarEditRefused` (with readable `lines`), and the operations `add`, `with_floors`, `remove_last`, `draft_for_add`,
  `draft_for_edit` (FR-026 – FR-028, FR-032, research R2).

  Tests first, in `tests/gui/test_cars.py`:
  - on the example building, `draft_for_add()` copies E1 (every parameter and served floors), not E2, with id `E3`;
    with ids `E1, E3` the next id is `E2`; ids are never compared as numbers or text order beyond the `E<n>` rule;
  - `add` appends at the end, `edited` becomes true, the original document is unchanged (immutability);
  - `with_floors` writes `{"min", "max"}` for a contiguous run of building floors (for example 3..9) and a sorted
    explicit list otherwise (for example E2's `[0, 10, …, 20]`), and keeps every other field;
  - refusals, each with the broken rule in `lines` and the old `CarList` unchanged: a floor outside the building;
    served floors without the car's `initial_floor` (rule 3); an empty set; `add` at 8 cars; `remove_last` at 1 car;
  - `remove_last` drops the last car; removing back to the file's building makes `edited` false again;
  - every resulting `config` equals `parse_simulation_config(document)`.
- [X] T009 (items 8, 12) Implement `RunSource` (`data-model.md RunSource.config_path`, `RunSource.requests_path`,
  `RunSource.runtime_path`), `build_engine(source, cars, method, runtime)` and `open_session(source)` in
  `src/assignment_3/gui/session.py`, exactly as research R1 and session-api.md `build_engine` (FR-001, FR-002,
  FR-024, FR-032, FR-033).

  Tests first, in `tests/gui/test_session_engine.py` (real engine):
  - **R1 (a)** a request file that only the edited building can serve loads: start from a building where no car serves
    floors 1 and 2 together, edit a car to serve both, write a one-row request `R1,0.000,1,2`; `build_engine` succeeds
    and the run delivers `R1`; with the unedited building the same file raises `RequestFileError`;
  - **R1 (b)** the temporary directory is removed: patch `tempfile.TemporaryDirectory` with a recording subclass,
    check its path does not exist after a successful build and after a build whose `load_engine` raises
    `RequestFileError`;
  - **R1 (c)** an invalid edited building is refused before `load_engine`: an edit that breaks rule 3 raises
    `CarEditRefused` from `CarList`, and a spy standing in for `load_engine` (monkeypatched in `session`) was never
    called;
  - **R1 (d)** an unedited building calls `load_engine` with `source.config_path` itself and creates no temporary
    directory;
  - without a request file the engine is a `SimulationEngine` with no requests (snapshot `pending_requests == 0`);
  - the method is honoured: building with `FCFS`, `SCAN`, `CostInsertion` gives metrics named after it; `Remote`
    uses `runtime.esp32` and the runtime fallback (an unreachable port with a short timeout still runs);
  - `open_session` with no `--config` uses `config/demo_3cars.config.json`; invalid files raise the loaders' errors
    unchanged.
- [X] T010 (items 8, 9) Implement the `RunSession` core in `src/assignment_3/gui/session.py`: `RunState`,
  `CommandResult` (`data-model.md CommandResult.ok`, `CommandResult.needs_confirmation`, `CommandResult.message`,
  `CommandResult.value`), the session fields (`data-model.md RunSession.source`, `RunSession.runtime`,
  `RunSession.cars`, `RunSession.method`, `RunSession.engine`, `RunSession.state`, `RunSession.speed`,
  `RunSession.inspected`, `RunSession.message`), `snapshot()`, `start`, `pause`, `resume`, `advance(real_dt)` and
  `close()`; the state table of data-model.md "RunState and RunSession" (FR-013, FR-015, FR-018, FR-035, FR-036,
  research R3, R6).

  Tests first, in `tests/gui/test_session.py` (with `FakeEngine`):
  - a new session is `PAUSED` at time 0; `advance` while paused calls nothing on the engine;
  - `start` → `RUNNING`; `advance(0.1)` at speed ×2 calls `engine.advance(0.2)`; a 3 s real gap is capped (R3);
  - a snapshot with `finished` → `FINISHED`, and later `advance` calls do not advance the engine (FR-018);
  - `DispatcherAnswerError` or `EngineFailedError` from `advance` → `FAILED` with an error message; no exception
    leaves the session; in `FAILED` every command but `reset` returns `ok=False` (FR-036);
  - `close()` calls the dispatcher's `close()` when it has one and is safe to call twice.
- [X] T011 (items 8, 10) Implement the command line in `src/assignment_3/gui/cli.py` and
  `src/assignment_3/gui/__main__.py` exactly as [gui-cli.md](contracts/gui-cli.md); the window is started through an
  injectable `launch(session)` so tests need no Tk (FR-001 – FR-003).

  Tests first, in `tests/gui/test_cli.py`: `--help` exits 0; no arguments opens the demo building (the injected
  launcher receives a session with 3 cars); `--config contracts/example.config.json --requests
  tests/dispatch/fixtures/example.requests.csv` opens normally; a missing or invalid request file, an invalid
  config and an invalid runtime file each print every problem to standard error (file name, line numbers for rows),
  never call the launcher, and return 2; a launcher raising `tkinter.TclError` returns 3 with the R9 hint;
  `python -m assignment_3.gui --help` in a subprocess exits 0.

**Checkpoint**: the core works without a window: a session can be opened, advanced, failed and closed.

---

## Phase 3: User Story 1 - Watch a run live (Priority: P1) 🎯 MVP

**Goal**: the window shows the building and the run moving smoothly (spec US1).

**Independent Test**: open the example building with its request file and let it play; what is drawn matches the
engine's snapshots and the run ends with everyone delivered.

- [X] T012 [US1] (items 8, 9) Implement the building part of `src/assignment_3/gui/view_model.py`: `CarView`
  (`data-model.md CarView.persons_fraction`, `CarView.load_fraction`, `CarView.stop_ys`, plus the plain fields listed
  there), `FloorView` (`data-model.md FloorView.markers`, `FloorView.overflow`), `MAX_MARKERS`, `ControlStates`,
  `FrameView`, and `frame_view(snapshot, layout, theme, view_state)` for cars and floors (`view_state` = the
  session's method, state, speed and inspected car) (FR-005 – FR-010, research R5).

  Tests first, in `tests/gui/test_view_model.py`:
  - **SC-001** on every snapshot of `recorded_run`: one `CarView` per elevator in config order; `y_top`/`y_bottom`
    follow `layout.position_y(position)`; `door`, `direction`, `persons`, `load_kg` and the fractions equal the
    snapshot and the elevator's limits; `stop_ys` follow `queue` in order; each floor's `waiting` equals
    `len(snapshot.waiting_at(floor))`; markers use the assigned car's colour;
  - 12 waiting at a floor → 8 markers and `overflow == 4`; nobody waiting → no `FloorView` for that floor;
  - each car colour is `theme.car_colours[index]`; `frame_view` is pure (two calls give equal values);
  - not-served floors per car are derived from `config` (E2 of the example: -2, -1 and 1–9).
- [X] T013 [US1] (item 8) Implement `src/assignment_3/gui/canvas_view.py` **[Tk]**: `CanvasView.draw_static(layout,
  config, theme)` once per run and on resize (floor lines and labels, shafts, ids, not-served marks) and
  `CanvasView.paint(frame)` that creates each car's items once and then only moves and reconfigures them (bodies,
  doors, direction arrows, capacity bars, planned-stop marks, waiting markers and "+N") (FR-005 – FR-011,
  research R4).

  Tests first, in `tests/gui/test_tk_smoke.py` (`gui` marker, `tk_root`): after `draw_static` and 50 `paint` calls
  with changing frames, the number of canvas items is the same as after the first `paint` (nothing re-created);
  each car body's `coords` equal its `CarView` rectangle; the number of not-served marks equals the count from the
  config; `draw_static` after a resize replaces the static items (old ids gone, count unchanged).
- [X] T014 [US1] (items 8, 9) Implement `src/assignment_3/gui/app.py` **[Tk]**: `App(root, session, clock, theme)`
  builds the window (canvas and an empty panel frame), runs the `after()` loop (`clock.tick()` →
  `session.advance()` → `frame_view()` → `canvas.paint()`, period 16 ms), redraws the static layer on `<Configure>`
  and on every rebuild, shows the session's message, applies the dark theme to every widget (a `ttk.Style` built
  from `Theme`; canvas background from `Theme`), and closes cleanly (`session.close()`, loop cancelled); wire it as
  the CLI's real launcher (FR-006, FR-011, FR-012, FR-015, research R3).

  Tests first, in `tests/gui/test_tk_smoke.py` (`gui` marker): with a fake clock and `FakeEngine`, three loop
  iterations call `engine.advance` with the clock's deltas × speed while running and never while paused; closing
  the window cancels the pending `after` and calls `session.close()` once; a `<Configure>` event redraws the static
  layer; the canvas background and the ttk style's background and foreground are the `DARK` colours.

**Checkpoint**: `python -m assignment_3.gui` shows the demo building; with a request file the cars move (Start comes
in US2; until then the smoke test starts the session directly).

---

## Phase 4: User Story 2 - Control the pace (Priority: P1)

**Goal**: Start, Pause/Resume, Faster and Slower (spec US2).

**Independent Test**: start, pause (time stands still), resume, change the speed; the finished run equals headless.

- [X] T015 [US2] (item 8) Add `faster()`/`slower()` to `RunSession` and the pace controls to
  `src/assignment_3/gui/panel.py` **[Tk]** (Start, Pause/Resume toggle, Faster, Slower, speed label from
  `SpeedControl.label`; enabled per `ControlStates`) (FR-013, FR-014, FR-015).

  Tests first: in `tests/gui/test_session.py`, `faster`/`slower` change `RunSession.speed` within the limits in
  every state but `FAILED`, and `resume` restarts the clock so paused time is not counted (fake clock); in
  `tests/gui/test_tk_smoke.py` (`gui` marker), invoking the Start button makes the session `RUNNING` and the
  button reads "Pause"; Faster updates the speed label.
- [X] T016 [US2] (items 8, 10, 12) Add the window-versus-headless test `tests/gui/test_window_vs_headless.py`
  (SC-003): for each of FCFS, SCAN and CostInsertion, drive a `RunSession` on the example building and
  `example.requests.csv` with irregular real frame times (a seeded list of deltas between 1 ms and 0.25 s), two
  pauses and speed changes up to ×64 until `FINISHED`, write the outputs through the engine, and compare
  `output.csv` and `failed_requests.csv` byte for byte with `load_engine(...).run_to_completion()` +
  `write_outputs()` of the same inputs. No production code expected; if it fails, fix the session, not the test.

**Checkpoint**: US1 + US2 make a demonstrable MVP.

---

## Phase 5: User Story 3 - Follow the numbers live and inspect a car (Priority: P2)

**Goal**: live figures, request list, method name, inspector (spec US3).

**Independent Test**: every number in the panel and the inspector equals the engine's figures at that moment.

- [X] T017 [US3] (items 8, 9) Add `PanelView` (`data-model.md PanelView.time_text`, `PanelView.avg_wait_text`,
  `PanelView.state_text`), `RequestRow` (`data-model.md RequestRow.status`) and `InspectorView` (`data-model.md
  InspectorView.stops`, `InspectorView.riders`, plus the plain fields listed there) to `view_model.py`, and
  `inspect(elevator_id | None)` to `RunSession` (FR-016 – FR-019).

  Tests first, in `tests/gui/test_view_model.py` and `tests/gui/test_session.py`:
  - `time_text` is `mm:ss` (59.9 s → `00:59`, 3600 s → `60:00`); `avg_wait_text` is "—" when `avg_wait_s is None`
    and has one decimal otherwise; counts equal `LiveMetrics` and `pending_requests`; `method_text` is the session's
    method; `state_text` follows `RunSession.state`;
  - request rows: waiting rows in the snapshot's call order, then riders in config order; a re-request shows its
    current id (`R17-2`);
  - **SC-001** for the inspector on `recorded_run` snapshots: floor, direction, door, load, stops in serving order,
    riders with id/src/dst/weight;
  - `inspect("E9")` for a missing car is refused; the inspector is cleared when its car disappears after a rebuild.
- [X] T018 [US3] (item 8) Show the live figures, the request list (a `ttk.Treeview` filled from `RequestRow`s) and
  the method name in `panel.py` **[Tk]**, and the inspector in `src/assignment_3/gui/dialogs.py` **[Tk]**
  (`InspectorPanel`, opened by clicking a car via `Layout.car_at`, updated every frame, closed with its car)
  (FR-016 – FR-019).

  Tests first, in `tests/gui/test_tk_smoke.py` (`gui` marker): after one frame the labels show the `PanelView`
  texts; the request list has one row per `RequestRow`; a simulated click on a car's rectangle opens the inspector
  with that car's id; a rebuild without that car closes it.

---

## Phase 6: User Story 4 - Add a passenger by hand (Priority: P2)

**Goal**: manual passengers from the panel or by clicking a floor (spec US4).

**Independent Test**: click floor 3, choose 9 → `M1` appears and is delivered; 3 → 3 is refused with the reason.

- [X] T019 [US4] (items 8, 9) Add `add_passenger(src, dst)` to `RunSession` (session-api.md table) (FR-020 –
  FR-022, SC-004).

  Tests first, in `tests/gui/test_session.py` (`FakeEngine`) and `tests/gui/test_session_engine.py` (real engine):
  accepted → `ok`, `value == "M1"`, then `M2`; the next `frame_view` already shows the passenger at the source floor
  (SC-004); `RequestRejectedError` → `ok=False` with the engine's reasons and the engine state unchanged; in
  `FINISHED` an accepted passenger returns the session to `RUNNING`; in `PAUSED` (also over a finished snapshot) it
  stays `PAUSED`; `pause()` in `FINISHED` moves to `PAUSED`; refused in `FAILED`.
- [X] T020 [US4] (item 8) Add the passenger controls **[Tk]**: source and destination pickers in `panel.py` (only
  building floors, from `config`), and `PassengerDialog` in `dialogs.py` opened by clicking a floor
  (`Layout.floor_at`) with that floor as the source; both call `add_passenger` and show the new id or the refusal
  lines (FR-020 – FR-022).

  Tests first, in `tests/gui/test_tk_smoke.py` (`gui` marker): the pickers list exactly the building floors; a
  click on floor 3's band opens the dialog with source 3; confirming 3 → 9 adds `M1`; confirming 3 → 3 shows the
  refusal text and adds nothing.

---

## Phase 7: User Story 5 - Compare the allocation methods live (Priority: P2)

**Goal**: method selector that rebuilds the run (spec US5).

**Independent Test**: switch FCFS → CostInsertion after starting; confirm; restart at 0:00 with the same building and
requests; the panel names CostInsertion.

- [X] T021 [US5] (items 8, 12) Add `choose_method(name, confirmed=False)` to `RunSession` (session-api.md table,
  research R1) (FR-023 – FR-025).

  Tests first, in `tests/gui/test_session.py` and `tests/gui/test_session_engine.py`:
  - the same method is a no-op; at time 0 the run is rebuilt at once; after time 0 without `confirmed` →
    `needs_confirmation` and nothing changes; confirmed → new engine, `PAUSED` at 0, `RunSession.method` updated,
    the current `CarList` kept (an edited building stays edited);
  - the old dispatcher's `close()` is called only after the new build succeeded; a build error (for example
    `Esp32SettingsMissingError` from a stubbed registry) → refused, old engine and method kept;
  - Remote with an unreachable ESP32 (short timeout) runs to the end on fallback answers and the panel's method is
    still Remote;
  - the four selectable names are FCFS, SCAN, CostInsertion and Remote, in that order.
- [X] T022 [US5] (items 8, 12) Add the method selector **[Tk]** to `panel.py` (a read-only `ttk.Combobox` with the four
  names, the session's method selected) and the restart confirmation (a `messagebox.askyesno` wrapper injected for
  tests) (FR-023, FR-025).

  Tests first, in `tests/gui/test_tk_smoke.py` (`gui` marker): selecting CostInsertion at time 0 rebuilds without
  asking; after advancing, selecting FCFS asks; answering no restores the previous selection and keeps the run.

---

## Phase 8: User Story 6 - Change the elevators (Priority: P3)

**Goal**: add, edit and remove cars, and reset (spec US6).

**Independent Test**: 3-car building → remove → 2 shafts at 0:00; add → a copy of the first car with a new id; an
invalid floor edit is refused with the rule.

- [X] T023 [US6] (items 8, 9) Add `add_car(draft, confirmed)`, `edit_car(draft, confirmed)`, `remove_car(confirmed)`
  and `reset()` to `RunSession` (session-api.md table; uses `CarList` from T008 and `engine.reset`) (FR-026,
  FR-028 – FR-031).

  Tests first, in `tests/gui/test_session.py` and `tests/gui/test_session_engine.py`:
  - after time 0 each change without `confirmed` → `needs_confirmation`, nothing changed;
  - `CarEditRefused` → `ok=False` with its lines, the old `CarList` and engine kept;
  - `engine.reset` raising `RequestFileError` (a removal that leaves a request unserved) → refused with the rows,
    old cars kept (real engine);
  - success → `engine.reset(new config)` called, `PAUSED` at 0, manual ids restart at `M1`;
  - `ControlStates`: Add disabled at 8 cars, Remove at 1; in `FAILED` only Reset enabled;
  - `reset()` works in `FAILED` and returns to `PAUSED`; the inspector is cleared when its car is removed.
- [X] T024 [US6] (item 8) Add `CarDialog` **[Tk]** to `dialogs.py` (one checkbox per building floor, prefilled from
  `CarDraft.served_floors`; shows `CarEditRefused` lines without closing) and the Add / Edit / Remove / Reset
  buttons to `panel.py`, enabled per `ControlStates` (Edit edits the inspected car and is disabled while no car is
  inspected, spec US6 scenario 2), with the restart confirmation (FR-026 – FR-031).

  Tests first, in `tests/gui/test_tk_smoke.py` (`gui` marker): Add opens the dialog with the first car's floors
  ticked and the new id in the title; confirming adds a shaft; unticking the starting floor and confirming shows the
  rule-3 line and keeps the dialog open; Remove is disabled with one car.

---

## Phase 9: User Story 7 - Load requests and save results (Priority: P3)

**Goal**: load a request file and save the outputs from the window (spec US7).

**Independent Test**: load a file → restart at 0:00 with it; save → the three files, `output.csv` equal to headless
when finished.

- [X] T025 [US7] (items 8, 10) Add `load_requests(path, confirmed=False)` and `save_results(folder)` to `RunSession`
  (session-api.md table, research R1) (FR-033, FR-034).

  Tests first, in `tests/gui/test_session.py` and `tests/gui/test_session_engine.py`:
  - a valid file after time 0 needs confirmation; confirmed → `RunSession.source` updated, new engine, `PAUSED` at
    0; with an edited building the file is checked against the edited building (reuses the R1 (a) scenario);
  - an invalid file (bad header, unknown floor) → refused with every row problem, old source and engine kept;
  - `save_results` writes `output.csv`, `failed_requests.csv`, `metrics.json` and returns the folder in `value`;
    `OutputWriteError` (a read-only or invalid folder) → error message, the run unaffected; refused in `FAILED`.
- [X] T026 [US7] (items 8, 10) Add Load requests and Save results buttons **[Tk]** to `panel.py`, using
  `filedialog.askopenfilename` / `askdirectory` wrappers injected for tests (FR-033, FR-034).

  Tests first, in `tests/gui/test_tk_smoke.py` (`gui` marker): with the wrappers returning a fixture path, Load
  requests rebuilds the run; with a temporary folder, Save results writes the three files and shows the folder;
  cancelling either dialog changes nothing.

---

## Phase 10: Polish & Cross-Cutting Concerns

- [X] T027 (items 8, 9) Add the error-path sweep `tests/gui/test_error_paths.py` (FR-035, FR-036, SC-008): for every
  `RunSession` command and every error the engine or loaders can raise for it (from `FakeEngine` schedules), the
  command returns a `CommandResult` with an `error` message, no exception escapes, and the state is unchanged or
  `FAILED` (dispatcher errors only); in `FAILED` only `reset` is accepted. Fix any gap in `session.py`.
- [X] T028 (item 8) Add the frame-time check `tests/gui/test_frame_time.py` (`gui` and `slow` markers, SC-002): on the
  example building and on the demo building, at ×1 and ×64, 200 loop iterations of `advance` + `frame_view` +
  `paint` take a median under 40 ms per frame on the development machine; record the measured median in
  `docs/pr-005-notes.md` "Validation".
- [X] T029 (items 8, 10, 12) Documentation: a "GUI (feature 005)" section in `README.md` (command, controls, the
  method selector, the `TCL_LIBRARY` note, link to the quickstart), listed in `docs/pr-005-notes.md`; record in the
  notes the Track A → Track B ownership note and every shared-file edit with its commit.
- [X] T030 (items 8, 9) Coverage: run `uv run --no-sync pytest --cov=assignment_3.gui --cov-report=term-missing
  tests/gui -m "not slow"`; reach ≥ 80% line coverage on `assignment_3.gui` (SC-006), adding tests for any uncovered
  branch with behaviour; record the figure per module in `docs/pr-005-notes.md`.
- [X] T031 (items 8, 10, 12) Run [quickstart.md](quickstart.md) §0–§2 in PowerShell and record the results in
  `docs/pr-005-notes.md`; list §3 (the manual demo checklist, SC-005) for the user to walk through, and note its
  outcome once done.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (T001–T002)**: none.
- **Foundational (T003–T011)**: after Setup. T003–T007 are independent of each other. T008 before T009; T009 before
  T010; T011 after T010. Blocks every story.
- **US1 (T012–T014)**: after Foundational. T012 → T013 → T014.
- **US2 (T015–T016)**: after T014 (the panel frame and loop exist).
- **US3 (T017–T018)**, **US4 (T019–T020)**, **US5 (T021–T022)**, **US6 (T023–T024)**, **US7 (T025–T026)**: each after
  US1 and T015 (the panel file); within each story the session task comes before its Tk task. Stories touch the
  same `session.py` / `panel.py` / `dialogs.py`, so run them one after another in priority order.
- **Polish (T027–T031)**: after the stories it covers; T030 and T031 last.

### User Story Dependencies

- US1 (P1): foundation only. US2 (P1): US1. US3–US7: US1 + T015; independent of each other in behaviour, sequential
  in files.

### Within Each Task

- Red (tests fail for the expected reason) → Green → Refactor → review → commit with the checkbox ticked.

### Parallel Opportunities

- T003, T004, T005, T006, T007 (different files, no shared dependency).
- Within a story nothing is parallel (session task then Tk task in shared files).

---

## Parallel Example: Phase 2

```text
Task: "T003 theme.py + tests/gui/test_theme.py"
Task: "T004 pace.py + tests/gui/test_pace.py"
Task: "T005 layout.py + tests/gui/test_layout.py"
Task: "T006 messages.py + tests/gui/test_messages.py"
Task: "T007 config/demo_3cars.config.json + tests/gui/test_demo_config.py"
```

---

## Implementation Strategy

### MVP First (US1 + US2)

1. Setup (T001–T002) and Foundational (T003–T011).
2. US1 (T012–T014): the building moves on screen.
3. US2 (T015–T016): pace controls and the window-equals-headless proof.
4. **Stop and validate**: quickstart §2 and the first three steps of §3.

### Incremental Delivery

US3 (numbers, inspector) → US4 (manual passengers) → US5 (method selector, item 12) → US6 (cars) → US7 (requests,
saving) → Polish. Push at the end of every phase.

---

## Notes

- One task = one green commit with its checkbox ticked; push at each phase end.
- Tk tests are smoke tests; every rule is tested in the display-free core.
- If a task seems to need a change in `engine/`, `dispatch/`, `model/` or `contracts/`, stop and ask.
