# Research: Live Simulation Window (GUI) — feature 005

All decisions below resolve the open points of [plan.md](plan.md) Technical Context. Each traces to the spec's
requirements and to assignment items 8, 10 and 12.

## R1. How a run is built and rebuilt (method change, edited cars, request files)

The user's answer 4 says a method change "rebuilds the engine with `load_engine`". `load_engine(config_path,
requests_path, runtime_path, *, dispatcher)` reads the building from a file and needs a request file, while the
window's edited car list is never written to disk (FR-032) and a run may have no request file (FR-002).

- **Decision**: every (re)build goes through one function, `build_engine(source, building, method)`:
  1. `dispatcher = create_dispatcher(DispatcherParams(method, runtime.dispatcher.alpha, runtime.dispatcher.fallback),
     esp32=runtime.esp32)` (feature 004's registry; Remote gets the ESP32 settings and the runtime fallback).
  2. With a request file: `engine = load_engine(source.config_path, source.requests_path, source.runtime_path,
     dispatcher=dispatcher)`; then, if the window's current building differs from the file's, `engine.reset(building)`,
     which re-validates the building and checks every file request against it (engine-api.md `reset`).
  3. Without a request file: `engine = SimulationEngine(building, (), runtime, dispatcher)` (public constructor).
  4. The previous engine's dispatcher is closed when it has a `close()` (RemoteDispatcher's socket).
- **Rationale**: honours "rebuild with `load_engine`" (a fresh engine and a fresh dispatcher on every method
  change), keeps the line-numbered request errors of `load_engine`, uses only names exported by
  `assignment_3.engine`, `assignment_3.dispatch` and `assignment_3.model`, and never writes a configuration file.
  `reset` already restores the same requests and runtime settings, so Reset, Add/Edit/Remove reuse the current
  engine and only a method change or a new request file builds a new one.
- **Known limit**: a request file loaded from the window (FR-033) is first checked by `load_engine` against the
  building of the configuration file, then against the current building by `reset`. A file that only the edited
  building can serve (a pair of floors no original car serves together) is refused with a correct, but stricter,
  reason. This needs the edit dialog to add floors to a car; it is recorded in `docs/pr-005-notes.md`. Removing the
  limit needs a public request reader in `assignment_3.engine` (an additive change to a shared interface, so a
  question for the partner, not part of this feature).
- **Alternatives considered**:
  - *Write the edited building to a temporary `config.json` and call `load_engine` on it*: breaks the spirit of
    FR-032 and needs a configuration serialiser that `assignment_3.model` does not have.
  - *A switchable dispatcher wrapper inside one engine (swap the inner dispatcher, then `reset`)*: no rebuild, but
    contradicts the user's "rebuild" answer and hides the method behind an extra layer.
  - *Import `engine.requests_io.read_requests`*: an internal module; engine-api.md allows only
    `assignment_3.engine` imports (constitution III).

## R2. Editing the car list under feature 001's rules (FR-026, FR-027)

- **Decision**: the window keeps the configuration as the parsed JSON document (`dict`) next to its
  `SimulationConfig`. Add copies the FIRST elevator object, sets `id` to the smallest free `E<n>`, and appends it;
  Edit replaces one elevator's `floors`; Remove drops the last object. The new document is turned into a
  `SimulationConfig` with `parse_simulation_config(document)`, which runs the class schema and the semantic rules
  (001). A `ContractValidationError` lists every broken rule; nothing changes. Served floors chosen in the dialog
  are written as `{"min", "max"}` when they form a contiguous run of building floors, else as an explicit sorted list
  (both are contract forms).
- **Rationale**: the contract checks stay exactly feature 001's; no new validation code, no serialiser.
- **Alternatives considered**: `dataclasses.replace` on `Elevator` objects (engine-api.md mentions it) skips the
  schema check and still needs the rules on a document; validating in the dialog by hand duplicates rules 1–3.

## R3. Frame loop and pace (FR-013–FR-015, SC-002)

- **Decision**: a `FrameClock` (pure, with an injectable monotonic time source) measures real time between frames;
  the tkinter `after()` callback asks the session for `advance(real_dt)`, which advances the engine by
  `min(real_dt, 0.25 s) × speed` when running, not finished and not failed. Target period 16 ms (about 60 frames per
  second; the requirement is at least 25). Speed starts at `gui.speed_factor` clamped to ×1/8–×64; Faster/Slower
  double/halve and clamp. Pause stops calling `advance`; Resume resets the clock so the pause is not counted.
- **Rationale**: delta-time keeps simulated speed independent of frame rate; the engine's results do not depend on
  step sizes (engine-api.md guarantee), so pauses and speed changes cannot change the output (SC-003). The 0.25 s cap
  only limits how far one frame jumps after a stall (window drag, a slow Remote answer); simulated time is still
  exact.
- **Alternatives considered**: fixed simulated step per frame (speed then depends on the machine); a thread
  driving the engine (forbidden: the engine is single-threaded and tkinter is not thread-safe).

## R4. Drawing: static layer once, dynamic items moved (FR-005–FR-012, SC-002)

- **Decision**: a pure `Layout` maps floors and cars to canvas coordinates from the canvas size and the building.
  The static layer (floor lines and labels, shafts, ids, not-served marks) is drawn once per run and on resize. Per
  car, the dynamic items (body, doors, direction arrow, capacity bars, planned-stop marks) are created once and
  updated each frame with `coords`/`itemconfigure`; waiting markers per floor are drawn up to 8, then "+N".
- **Rationale**: re-creating items every frame is the main cost of a Canvas; moving existing items keeps a frame well
  under the 40 ms budget of 25 frames per second, on top of the engine's < 10 ms snapshot (003 SC-005).
- **Alternatives considered**: delete-and-redraw everything per frame (simple, too slow for 30 floors × 8 cars);
  images/sprites (no value for rectangles and text).

## R5. Display-free view model (FR-037, SC-001, SC-006)

- **Decision**: `view_model.frame_view(snapshot, layout, theme) -> FrameView`, a frozen value with everything to draw:
  per car (y position, door state, direction, persons/max, load/max, planned-stop ys, colour), per floor (waiting
  count, markers with car colours), panel figures (formatted strings), request rows, inspector rows. The tkinter
  painter only copies `FrameView` values onto items. No module except `canvas_view`, `panel`, `dialogs` and `app`
  imports tkinter.
- **Rationale**: SC-001 ("what is shown equals the engine's report") is then a pure test of `frame_view` against
  snapshots of real runs; the tkinter layer is thin enough for smoke tests.
- **Alternatives considered**: testing through the widgets (needs a display and is slow); putting formatting in the
  painter (untestable without Tk).

## R6. Session state machine and commands (FR-016–FR-036)

- **Decision**: a `RunSession` (pure) owns the engine, the source files, the configuration document, the method,
  the speed and the state `PAUSED | RUNNING | FINISHED | FAILED`. Commands return a `CommandResult` (`ok`, message,
  `needs_confirmation`) instead of opening dialogs, so the tkinter layer asks for confirmation and repeats the command
  with `confirmed=True`. Every engine and loader exception is caught at the session boundary and turned into a
  readable `UiMessage` (FR-035); `DispatcherAnswerError` moves to `FAILED`, where only `reset()` is accepted (FR-036).
- **Rationale**: confirmation, refusal and failure rules become plain unit tests against a stand-in engine.
- **Alternatives considered**: logic inside tkinter callbacks (untestable without a display).

## R7. Default demonstration building (FR-002)

- **Decision**: commit `config/demo_3cars.config.json`, a contract-valid building with floors -1..15 and three cars
  copied from the example's first car: E1 and E2 serve every floor; E3 serves 0 and 8–15 (shows not-served marks and
  a sky lobby). Its validity is a test (schema and the 8 rules through feature 001).
- **Rationale**: item 8's "3 elevators by default" without touching `config.json` or the runtime structure.
- **Alternatives considered**: building the demo in code (not inspectable, not loadable headless).

## R8. Dark theme contrast (FR-012, SC-007)

- **Decision**: one `Theme` value with named colours (background, panel, text, muted text, floor line, car colours,
  door, not-served hatch, warning, error). A test computes the WCAG 2.x contrast ratio of every text and marker
  colour against its background and requires ≥ 4.5:1. Car colours are a fixed palette of 8 (one per possible car),
  each ≥ 4.5:1 against the background.
- **Rationale**: "clear contrast" becomes a number; 4.5:1 is the WCAG AA level for normal text.

## R9. tkinter on the development machine

- **Finding**: on this machine a user-level `TCL_LIBRARY` points to the Python 3.13 installation, so Python 3.11's
  `tkinter.Tk()` fails with "Can't find a usable init.tcl". With the variable unset, Python 3.11 finds its own Tcl/Tk
  8.6 and works (checked 2026-12-13).
- **Decision**: the project does not change the user's environment. The quickstart tells how to fix or unset the
  variable. Tests that need a real Tk root use a fixture that skips with that reason when `tkinter.Tk()` fails; all
  logic tests (view model, session, layout, editor, clock, theme) need no Tk at all.
- **Alternatives considered**: popping `TCL_LIBRARY` inside the launcher (hides a broken machine setting and could
  break a correct custom Tcl).

## R10. Coverage, layout and shared files

- **Decision**: new package `src/assignment_3/gui/`; tests in `tests/gui/`. `pyproject.toml` gains
  `assignment_3.gui` in the coverage source and a `gui` marker for tests that need Tk (they skip without Tk). The
  window starts with `uv run python -m assignment_3.gui`. Edits to shared files (`pyproject.toml`, `README.md`, the
  new file under `config/`) are listed in `docs/pr-005-notes.md`, as feature 004 did.
- **Rationale**: same structure as `engine` (`__main__`, `cli`); no new dependency (tkinter is in the standard
  library).
