# Contract: the display-free GUI core — feature 005

The tkinter layer (`canvas_view`, `panel`, `dialogs`, `app`) talks only to the names below. None of these modules
imports tkinter, so every rule is tested without a display (FR-037, SC-006). Types and fields:
[data-model.md](../data-model.md).

- **Assignment items**: 8 (controls and live view), 10 (save results), 12 (method switch).
- **Depends on** (public names only): `assignment_3.engine` (`load_engine`, `SimulationEngine`, `EngineApi`,
  `Snapshot` and its views, the engine errors), `assignment_3.dispatch` (`create_dispatcher`,
  `available_dispatchers`, `UnknownDispatcherError`, `Esp32SettingsMissingError`), `assignment_3.model`
  (`load_simulation_config`, `parse_simulation_config`, `load_runtime_config`, `DispatcherName`,
  `DispatcherParams`, `SimulationConfig`, the config errors). No other module of those packages is imported.

## Modules

| Module | Public names |
|---|---|
| `gui/session.py` | `RunSource`, `RunState`, `RunSession`, `CommandResult`, `UiMessage`, `build_engine`, `build_engine_and_dispatcher`, `BuiltEngine`, `open_session` |
| `gui/cars.py` | `CarList`, `CarDraft`, `CarEditRefused`, `next_car_id`, `MIN_CARS`, `MAX_CARS` |
| `gui/pace.py` | `SpeedControl`, `FrameClock`, `MIN_SPEED`, `MAX_SPEED` |
| `gui/layout.py` | `Layout` |
| `gui/theme.py` | `Theme`, `DARK`, `contrast_ratio` |
| `gui/view_model.py` | `frame_view`, `FrameView`, `CarView`, `FloorView`, `PanelView`, `RequestRow`, `InspectorView`, `ControlStates`, `MAX_MARKERS` |
| `gui/messages.py` | `message_for(error) -> UiMessage` |
| `gui/cli.py` | `main(argv) -> int` |

## `open_session(source) -> RunSession`

Loads the runtime, the configuration document and its `SimulationConfig`, and builds the first engine with the
runtime's method. Raises the loaders' errors unchanged (the CLI prints them, exit status 2).

## `build_engine(source, cars, method, runtime) -> EngineApi`

As research R1:

1. `dispatcher = create_dispatcher(DispatcherParams(method, alpha, fallback), esp32=runtime.esp32)`.
2. Request file, `cars.edited` is false: `load_engine(source.config_path, source.requests_path, source.runtime_path,
   dispatcher=dispatcher)`.
3. Request file, `cars.edited` is true: `cars.document` (already valid under 001's rules) is written with `json.dump`
   to `config.json` in a `tempfile.TemporaryDirectory()`; `load_engine(<that path>, source.requests_path,
   source.runtime_path, dispatcher=dispatcher)`; the directory is deleted when the call returns or raises.
4. No request file: `SimulationEngine(cars.config, (), runtime, dispatcher)`.

Raises the loaders' and the registry's errors unchanged; the session turns them into messages. Writes no file
outside the temporary directory.

## `build_engine_and_dispatcher(source, cars, method, runtime) -> BuiltEngine`

Same steps as `build_engine`, which wraps it; returns `BuiltEngine(engine, dispatcher)`, the engine and the dispatcher
the session owns and closes (`RunSession.close()`). On any failure the dispatcher is closed before the error is raised.

## `RunSession` commands

All return `CommandResult` and never raise for a user-caused or engine-reported problem: every engine and loader
exception is turned into a `UiMessage` by `message_for` (FR-035). A refused command leaves the session unchanged.

| Command | Accepted in | Effect |
|---|---|---|
| `start()` / `resume()` | `PAUSED` | → `RUNNING`; restarts the frame clock. |
| `pause()` | `RUNNING`, `FINISHED` | → `PAUSED`. |
| `faster()` / `slower()` | any but `FAILED` | Double / halve the speed within ×1/8–×64. |
| `advance(real_dt)` | `RUNNING` | `engine.advance(real_dt × speed)`; → `FINISHED` when the snapshot says finished; → `FAILED` on `DispatcherAnswerError`/`EngineFailedError` (any `EngineError`) or an `OSError` from the ESP32 link; any other exception is a bug: → `FAILED` as well (the engine may be half-advanced) and its traceback is logged. In `FAILED`, `snapshot()` returns the last good snapshot without asking the engine. No-op in other states. |
| `add_passenger(src, dst)` | `PAUSED`, `RUNNING`, `FINISHED` | `engine.add_request`; `value` = new id (`M<n>`); `RequestRejectedError` → refused with its `reasons`. `FINISHED` → `RUNNING`; `PAUSED` stays `PAUSED`. |
| `choose_method(name, confirmed)` | any but `FAILED` | Same method: no-op. Started run and not confirmed: `needs_confirmation`. Else `build_engine(...)` with `name` and the current `CarList`; on success closes the old dispatcher → `PAUSED` at 0. Build errors: refused, old engine kept. |
| `add_car(draft, confirmed)` / `edit_car(draft, confirmed)` | any but `FAILED` | Confirmation as above. New `CarList` (refusal: contract violations) → `engine.reset(new config)` (refusal: `RequestFileError` rows) → `PAUSED` at 0. |
| `remove_car(confirmed)` | any but `FAILED`, cars > 1 | As `add_car`, removing the last car. |
| `reset()` | any (the only command in `FAILED`) | `engine.reset(CarList.config)` → `PAUSED` at 0; manual ids restart at `M1`. |
| `load_requests(path, confirmed)` | any but `FAILED` | Confirmation as above. `build_engine` with the new path and the current `CarList` (the requests are checked against the building the window shows, edited or not); on any error the old source and engine are kept. |
| `save_results(folder)` | any but `FAILED` | `engine.write_outputs(folder)`; `value` = folder; `OutputWriteError` → error message, run unaffected. |
| `inspect(elevator_id \| None)` | any | Sets or clears the inspected car. |
| `close()` | any | Closes the dispatcher if it has `close()`. |

`snapshot()` on the session returns the engine's snapshot; `frame_view(session.snapshot(), layout, theme,
session.view_state())` builds what to draw (`view_state` = a `ViewState`: the building shown, method, state, speed and inspected car).

## Guarantees

- The session never computes movement, assignment, boarding or metrics (FR-004); every number shown comes from a
  `Snapshot` field or a formatting of one.
- `frame_view` is a pure function of its inputs: the same snapshot, layout and session view state give an equal
  `FrameView`.
- The same inputs, method and sequence of manual passengers at the same simulated times give the same engine output
  whatever the frame timing (from engine-api.md), so a run played in the window and saved when finished equals the
  headless run (SC-003).
