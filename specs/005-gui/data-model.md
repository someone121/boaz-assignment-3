# Data Model: Live Simulation Window (GUI) — feature 005

Every type below is new, lives in `src/assignment_3/gui/`, and is display-free (no tkinter import) unless marked
**[Tk]**. Value types are `@dataclass(frozen=True, slots=True)` with tuple collections (constitution: prefer
immutable data). Engine types (`Snapshot`, `ElevatorView`, …) come from `assignment_3.engine` and are not repeated
here; see [engine-api.md](../003-simulation-engine/contracts/engine-api.md).

## RunSource — where a run comes from

| Field | Type | Constraints |
|---|---|---|
| `config_path` | `Path` | Required. The `--config` file, or `config/demo_3cars.config.json` when none is given (FR-002). |
| `requests_path` | `Path \| None` | `None` = no file requests (FR-002). Replaced by Load requests (FR-033). |
| `runtime_path` | `Path \| None` | `None` = runtime defaults. |

## CarList — the window's building

| Field | Type | Constraints |
|---|---|---|
| `document` | `Mapping` (parsed `config.json`) | Always passes `parse_simulation_config` (class schema + 001 rules). Never written over the user's files (FR-032); only `build_engine` writes it, to a temporary `config.json` deleted after use (research R1). |
| `file_document` | `Mapping` | The document as loaded from `RunSource.config_path`; unchanged for the whole session. |
| `config` | `SimulationConfig` | `parse_simulation_config(document)`; config order = drawing order. |
| `edited` | `bool` (derived) | `document != file_document`; decides whether `build_engine` needs the temporary file. |
| `count` | `int` (derived) | `MIN_CARS = 1 <= count <= MAX_CARS = 8` (FR-028). |

Operations (each returns a new `CarList` or raises `CarEditRefused` with readable reasons; the old value is kept):

- `add(served_floors | None)`: copy of the FIRST elevator object, `id = next_car_id(...)`, appended; optional served
  floors as in `with_floors` (FR-026).
- `with_floors(elevator_id, served_floors)`: served floors written as `{"min", "max"}` when contiguous in the
  building's floors, else as a sorted explicit list (FR-027, research R2).
- `remove_last()`: refused when `count == MIN_CARS` (FR-026, FR-028).

### CarDraft — what the add/edit dialog edits

| Field | Type | Constraints |
|---|---|---|
| `elevator_id` | `str` | New car: `next_car_id` = `E<n>` with the smallest `n >= 1` not used by any car; edited car: unchanged. |
| `served_floors` | `tuple[int, ...]` | Non-empty, sorted, every floor a building floor; the starting floor must stay included (rule 3), else refused with the rule. |
| `template_id` | `str` | The FIRST car for Add; the edited car for Edit. Other parameters are copied unchanged. |

## SpeedControl

| Field | Type | Constraints |
|---|---|---|
| `factor` | `float` | `MIN_SPEED = 0.125 <= factor <= MAX_SPEED = 64.0`. Starts at `gui.speed_factor` clamped into the range (FR-014). |

Operations: `faster()` = `min(factor * 2, MAX_SPEED)`; `slower()` = `max(factor / 2, MIN_SPEED)`; `label` such as
`×1`, `×1/8`, `×64`.

## FrameClock

| Field | Type | Constraints |
|---|---|---|
| `now` | `Callable[[], float]` | Monotonic seconds; injectable for tests (default `time.perf_counter`). |
| `max_step_s` | `float` | `0.25`: largest real time counted for one frame (research R3). |

Operations: `tick() -> float` real seconds since the previous tick, capped at `max_step_s`; `restart()` after a
pause or rebuild so that paused time is not counted.

## RunState and RunSession — the control logic

`RunState` (`StrEnum`): `PAUSED`, `RUNNING`, `FINISHED`, `FAILED`.

| From | Event | To |
|---|---|---|
| any build / reset / car change / method change / new requests | — | `PAUSED` at time 0 (FR-013, FR-024, FR-026, FR-031, FR-033) |
| `PAUSED` | Start / Resume | `RUNNING` |
| `RUNNING` | Pause | `PAUSED` |
| `RUNNING` | snapshot `finished` | `FINISHED` (no more advancing; FR-018) |
| `FINISHED` | accepted manual passenger | `RUNNING` (FINISHED is only reached while running; FR-020) |
| `FINISHED` | Pause | `PAUSED` (Start later goes to `RUNNING`, and the next advance returns to `FINISHED` if still finished) |
| `PAUSED`, `RUNNING`, `FINISHED` | `DispatcherAnswerError` or `EngineFailedError` | `FAILED` (FR-036) |
| `FAILED` | Reset | `PAUSED` at time 0; every other command is refused |
| `RUNNING` | an `OSError` (ESP32 link) or any other exception from the engine during `advance` (or its snapshot) | `FAILED` too: the engine may be half-advanced, so only Reset is accepted; an exception that is neither an `EngineError` nor an `OSError` is a bug and its traceback is logged |

`RunSession` fields:

| Field | Type | Constraints |
|---|---|---|
| `source` | `RunSource` | See above. |
| `runtime` | `RuntimeConfig` | Loaded once at launch; never changed by the window. |
| `cars` | `CarList` | See above. |
| `method` | `DispatcherName` | One of `FCFS`, `SCAN`, `CostInsertion`, `Remote`; starts as `runtime.dispatcher.name` (FR-023). |
| `engine` | `EngineApi` | Built by `build_engine` (research R1); a stand-in in tests. |
| `state` | `RunState` | See transitions. |
| `speed` | `SpeedControl` | See above. |
| `inspected` | `str \| None` | Id of the inspected car; cleared when that car no longer exists (FR-019). |
| `message` | `UiMessage \| None` | Last message to show. |

Commands (each returns `CommandResult`): `start()`, `pause()`, `resume()`, `faster()`, `slower()`,
`advance(real_dt)`, `add_passenger(src, dst)`, `choose_method(name, confirmed=False)`,
`add_car(draft, confirmed=False)`, `edit_car(draft, confirmed=False)`, `remove_car(confirmed=False)`, `reset()`,
`load_requests(path, confirmed=False)`, `save_results(folder)`, `inspect(elevator_id | None)`, `close()`.
Queries: `snapshot()` (the engine's) and `view_state()` (a `ViewState`: the building shown, method, state, speed factor and label, inspected car), the inputs of
`frame_view` besides the snapshot.
A command that restarts a started run (time > 0) with `confirmed=False` returns `needs_confirmation=True` and changes
nothing (FR-025, FR-029, FR-033).

### CommandResult

| Field | Type | Constraints |
|---|---|---|
| `ok` | `bool` | `False` for a refusal or an error; state unchanged then (except moving to `FAILED`). |
| `needs_confirmation` | `bool` | Only for restarting commands on a started run. |
| `message` | `UiMessage \| None` | Shown in the window. |
| `value` | `str \| None` | For example the new manual id `M3` or the save folder. |

### UiMessage

| Field | Type | Constraints |
|---|---|---|
| `level` | `Literal["info", "warning", "error"]` | `error` for engine/loader errors. |
| `title` | `str` | Short, for example "Passenger refused". |
| `lines` | `tuple[str, ...]` | Readable reasons, one per problem (engine `reasons`, `RowProblem`s with line numbers, contract `Violation`s); never a traceback (FR-035). |

## FrameView — what one frame draws (output of the view model)

| Type | Fields |
|---|---|
| `CarView` | `elevator_id`, `colour`, `x0`, `x1`, `y_top`, `y_bottom` (from the fractional position), `door` (`DoorState`), `direction` (`Direction`), `persons`, `max_persons`, `load_kg`, `max_weight_kg`, `persons_fraction`, `load_fraction` (both in `[0, 1]`), `stop_ys` (planned stops, serving order) |
| `FloorView` | `floor`, `y`, `waiting` (count), `markers` (car colours, at most `MAX_MARKERS = 8`), `overflow` (`waiting - len(markers)`, `>= 0`) |
| `PanelView` | `time_text` (`mm:ss`), `speed_text`, `method_text`, `waiting`, `riding`, `delivered`, `failed_attempts`, `pending`, `avg_wait_text` ("—" when `avg_wait_s is None`), `state_text` (Paused/Running/Finished/Failed) |
| `RequestRow` | `request_id`, `src`, `dst`, `elevator_id`, `status` (`waiting` \| `riding`); waiting rows in call order, then riders in config order |
| `InspectorView` | `elevator_id`, `floor`, `direction`, `door`, `load_text`, `stops` (serving order), `riders` (`request_id`, `src`, `dst`, `weight_kg`) |
| `FrameView` | `cars`, `floors`, `panel`, `requests`, `inspector \| None`, `controls` (`ControlStates`) |

`ControlStates` says which controls are enabled: in `FAILED` only Reset (FR-036); Add disabled at 8 cars, Remove at
1 (FR-028).

## Layout and Theme

| Type | Fields / constraints |
|---|---|
| `Layout` | `width`, `height` (canvas pixels, `> 0`); `floor_y(floor)` (lowest floor at the bottom; all building floors fit for up to 30 floors, FR-011); `shaft_x(index)`; `position_y(position)` for fractional positions; rebuilt on resize. |
| `Theme` | Named colours (`background`, `panel`, `text`, `muted`, `floor_line`, `not_served`, `door`, `warning`, `error`) and `car_colours` (8 entries); every text and marker colour has contrast `>= 4.5` against its background (SC-007, research R8). |

## Tk layer **[Tk]**

`CanvasView` (static layer once per run and on resize; dynamic items created once and moved), `ControlPanel`,
`CarDialog`, `PassengerDialog`, `InspectorPanel`, `App` (root window, `after()` loop: `clock.tick()` →
`session.advance()` → `frame_view()` → paint). They hold no rules; they call `RunSession` and draw `FrameView`.
