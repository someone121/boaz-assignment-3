# Engine API Contract: `assignment_3.engine` (feature 003 ↔ feature 005)

This is the interface the GUI (feature 005, built by the partner) uses to drive the simulation. It is a **shared
interface** (spec FR-030; constitution, Governance). After the feature 003 pull request is merged, it changes only
through a pull request approved by both partners.

- **Assignment items**: 8 (simulation shared by GUI and headless mode), 10 (the output files the GUI can write).
- **Where it lives**: every name below is defined in `assignment_3/engine/api.py`, except `SimulationEngine` and
  `load_engine`, which are in the engine itself. All of them are re-exported from `assignment_3.engine`. Import
  only from `assignment_3.engine`; every other module is internal.
- **Dependencies of `api.py`**: the standard library and `assignment_3.model` only. It is the first module merged,
  so the GUI can be written and tested against a fake engine (see "Building against a fake engine").
- **Threading**: the engine is single-threaded and does no locking. Call it only from the tkinter thread. A reset
  or a manual request takes effect between two calls, never inside one.
- **Units**: time in seconds, positions in floors, weights in kg.

## Enums

```python
class Direction(StrEnum):
    UP = "up"
    DOWN = "down"
    NONE = "none"          # idle, or stopped with no next stop

class DoorState(StrEnum):
    CLOSED = "closed"
    OPENING = "opening"    # lasts door_open_s of that elevator
    OPEN = "open"          # passengers alight and board
    CLOSING = "closing"    # lasts door_close_s of that elevator
```

## Snapshot value types

All are `@dataclass(frozen=True, slots=True)`; collections are tuples. A snapshot is never changed after it is
returned: not by the engine, not by later `advance` calls, and not by the caller (FR-027).

```python
@dataclass(frozen=True, slots=True)
class RiderView:
    """A passenger inside a car."""
    request_id: str               # current id: "R17", "R17-2", "M3"
    original_request_id: str      # "R17" for "R17-2"
    src: int
    dst: int
    weight_kg: float

@dataclass(frozen=True, slots=True)
class WaitingView:
    """A passenger waiting at a floor for the car assigned to them."""
    request_id: str               # current id
    original_request_id: str
    src: int                      # the floor they wait on
    dst: int
    elevator_id: str              # assigned elevator
    call_time_s: float            # time of the current call (a re-request's fail time)
    original_time_s: float        # time of the original call; wait is measured from here

@dataclass(frozen=True, slots=True)
class ElevatorView:
    """One car at the snapshot instant."""
    elevator_id: str
    position: float               # exact, fractional, in floors (e.g. 3.42 while moving up from 3)
    floor: int                    # last floor passed (contract ElevatorState.floor); the floor itself when stopped
    direction: Direction
    door: DoorState
    riders: tuple[RiderView, ...]           # in boarding order
    persons: int                            # == len(riders)
    load_kg: float                          # sum of riders' weight_kg
    queue: tuple[int, ...]                  # planned stops in serving order (same as ElevatorState.queue)

@dataclass(frozen=True, slots=True)
class FloorWaiting:
    """Everyone waiting at one floor."""
    floor: int
    waiting: tuple[WaitingView, ...]        # in call order (original_time_s, then request_id)

@dataclass(frozen=True, slots=True)
class LiveMetrics:
    """Figures so far (FR-022). None means "no data yet", not zero."""
    avg_wait_s: float | None      # over passengers picked up so far
    avg_total_s: float | None     # over passengers delivered so far
    waiting: int                  # passengers waiting at floors now
    riding: int                   # passengers inside cars now
    delivered: int                # passengers delivered so far
    failed_attempts: int          # boarding attempts that failed so far

@dataclass(frozen=True, slots=True)
class Snapshot:
    """The whole run at one instant."""
    time_s: float
    elevators: tuple[ElevatorView, ...]     # in config.json order, one per configured elevator
    floors: tuple[FloorWaiting, ...]        # only floors with at least one waiting passenger, ascending
    metrics: LiveMetrics
    pending_requests: int                   # file requests whose call time has not come yet
    finished: bool                          # see "Finished runs"

    def waiting_at(self, floor: int) -> tuple[WaitingView, ...]: ...   # () when nobody waits there
```

## Final metrics and output files

```python
@dataclass(frozen=True, slots=True)
class TimeStats:
    avg: float | None             # None when no passenger was delivered
    max: float | None
    p95: float | None             # nearest rank: sorted value at index ceil(0.95 * n) - 1

@dataclass(frozen=True, slots=True)
class MetricsSummary:
    """The figures written to metrics.json (FR-021); field order = key order in the file."""
    dispatcher: str               # DispatcherName value, e.g. "FCFS"
    seed: int
    traffic_profile: str          # runtime_config traffic.profile, e.g. "up_peak"
    finished: bool
    end_time_s: float             # end of the run if finished, else the current time
    requests: int                 # rows in requests.csv
    manual_requests: int          # manual requests added (M1..Mn)
    delivered: int
    failed_attempts: int
    wait: TimeStats               # PICKUP − original call time
    ride: TimeStats               # DROPOFF − PICKUP
    total: TimeStats              # DROPOFF − original call time

    def to_dict(self) -> dict[str, Any]: ...    # the exact metrics.json object, numbers rounded to 2 decimals

@dataclass(frozen=True, slots=True)
class OutputFiles:
    output_csv: Path
    failed_requests_csv: Path
    metrics_json: Path
```

## Errors

All are raised by the engine and defined in `api.py`. `Violation`, `Request`, `Response` and
`ContractValidationError` come from `assignment_3.model`.

```python
class EngineError(Exception):
    """Base class of every engine error."""

@dataclass(frozen=True, slots=True)
class RowProblem:
    line: int                     # 1-based line in requests.csv (header = line 1); 0 = not tied to a line
    request_id: str | None
    message: str

class RequestFileError(EngineError):
    """requests.csv is invalid, or a request cannot be served by the (new) building. Lists every problem."""
    path: Path | None
    problems: tuple[RowProblem, ...]

class RequestRejectedError(EngineError):
    """A manual request was refused; nothing changed."""
    src: int
    dst: int
    reasons: tuple[str, ...]      # readable, one per broken rule (rule 6, too heavy)

class DispatcherAnswerError(EngineError):
    """The dispatcher answered with an elevator that breaks rule 8 (or is unknown). The engine is now failed."""
    request: Request
    response: Response
    violations: tuple[Violation, ...]

# RequestFileError and RequestRejectedError need at least one problem / reason (ValueError otherwise).
# Every error survives pickling with its attributes.

class EngineFailedError(EngineError):
    """advance/add_request/run_to_completion after a DispatcherAnswerError; call reset() first."""

class OutputWriteError(EngineError):
    """An output file could not be written; no partial files were left."""
    folder: Path
```

## The engine protocol

```python
@runtime_checkable
class EngineApi(Protocol):
    """What the GUI may call. SimulationEngine implements it; a fake may too."""

    @property
    def config(self) -> SimulationConfig: ...
        # The configuration of the current run (read-only). The GUI draws the building from it:
        # config.building.floors, config.building.elevators (config order = snapshot order).

    def advance(self, dt_s: float) -> None: ...
    def snapshot(self) -> Snapshot: ...
    def add_request(self, src: int, dst: int) -> str: ...
    def reset(self, config: SimulationConfig | None = None) -> None: ...
    def run_to_completion(self) -> MetricsSummary: ...
    def write_outputs(self, folder: Path | str) -> OutputFiles: ...
```

### Loading a run

```python
class SimulationEngine:                                   # implements EngineApi
    def __init__(
        self,
        config: SimulationConfig,
        requests: Sequence[Request],
        runtime: RuntimeConfig,
        dispatcher: Dispatcher,                           # from assignment_3.dispatch
    ) -> None: ...

def load_engine(
    config_path: Path | str,
    requests_path: Path | str,
    runtime_path: Path | str | None = None,
    *,
    dispatcher: Dispatcher | None = None,                 # None: create the one named in runtime_config.json
) -> SimulationEngine: ...
```

- Both validate everything before simulating: the configuration (feature 001), every request row, rule 6, reserved
  ids and too-heavy passengers, all against this building.
- They call `dispatcher.configure(config)` once, then leave the engine at time 0 with every car at its
  `initial_floor`, doors closed.
- **Raises**: `ConfigFileError` / `ContractValidationError` / `RuntimeConfigError` (feature 001), `RequestFileError`,
  `UnknownDispatcherError` (from `assignment_3.dispatch`, when the runtime names a dispatcher that does not exist
  yet; the message lists the available ones).

### `advance(dt_s)`

- Moves simulated time forward by exactly `dt_s` (> 0, finite). Every event due up to and including the new time
  has happened. The result does not depend on how time is split into calls (FR-002, FR-032).
- Pause: do not call it. Speed: call it with larger or smaller `dt_s`, for example
  `dt_s = frame_seconds * runtime.gui.speed_factor`.
- **Raises**: `ValueError` for `dt_s <= 0`, NaN or infinity (nothing changes). `DispatcherAnswerError` (the engine
  is failed from that instant on). `EngineFailedError` if already failed.

### `snapshot()`

- Returns the `Snapshot` at the current time. It does not change the engine state, and it can be called any
  number of times (FR-027). It also works on a failed engine.

### `add_request(src, dst) -> str`

- Adds a passenger at the current simulated time, assigns them at once through the dispatcher, and returns their
  id.
- **Id format**: `M1`, `M2`, `M3`, … in creation order. The counter restarts at `M1` on every `reset`. A request
  file may not contain ids of the form `M<digits>`, so manual ids never clash with file ids. A manual passenger's
  re-requests are `M3-2`, `M3-3`, … (FR-028, clarify Q3).
- A manual request counts like any other: it appears in later snapshots, in `output.csv`, and in the metrics.
- Allowed after the run has finished. The run is then unfinished until that passenger is delivered.
- **Raises**: `RequestRejectedError` when `src == dst`, no elevator stops at both floors, or the passenger is
  heavier than every elevator that serves both. No id is used up and nothing changes.
  `DispatcherAnswerError` / `EngineFailedError` as for `advance`.

### `reset(config=None)`

- Restarts the run from time 0 with `config`, or with the current configuration when `None`. `config` may have a
  different list of elevators, for example one the GUI built with `dataclasses.replace(...)` (FR-029).
- Steps:
  1. Validates `config` (schema and rules through feature 001).
  2. Checks every file request against the new building.
  3. Only then: discards all passengers, events and outputs, puts each car at its `initial_floor` with closed
     doors, restarts the manual counter at `M1`, and calls `dispatcher.configure(config)`. The same request list
     and runtime settings are used again.
- Clears a failed engine.
- **Raises**: `ContractValidationError` (invalid configuration) or `RequestFileError` (a file request that no
  elevator of the new building can serve). In both cases the previous state is kept unchanged.

### `run_to_completion() -> MetricsSummary`

- Advances until the run is finished, then returns the final metrics. The current time is then the end time.
  Calling it on a finished run returns the same summary without advancing.
- **Raises**: `DispatcherAnswerError`, `EngineFailedError`.

### `write_outputs(folder) -> OutputFiles`

- Writes `output.csv`, `failed_requests.csv` and `metrics.json` into `folder`, creating the folder if needed.
  Formats: [files.md](files.md).
- Can be called at any time. Before the run is finished, the files hold everything so far, and a waiting request
  has only its ASSIGN row. All three files are replaced together, or none is (FR-025).
- **Raises**: `OutputWriteError`.

## Finished runs

- `finished` is `True` when no file request is still to come, nobody is waiting or riding, and every car is idle
  with closed doors.
- Advancing a finished run is allowed and only moves time forward. A later manual request makes it `False` again
  until that passenger is delivered (clarify Q4).

## Guarantees the GUI can rely on

- `snapshot().elevators` always has one entry per elevator of `config`, in configuration order.
- `position` changes continuously. `floor` changes by exactly 1 at a time. A car with `door != CLOSED` is not
  moving.
- `persons <= max_persons` and `load_kg <= max_weight_kg` of that elevator in every snapshot.
- The same inputs and the same `(time, src, dst)` sequence of manual requests give the same snapshots at the same
  times, whatever the `advance` step sizes.
- `snapshot()` costs under 10 ms after advancing one frame, for 30 floors, 8 elevators and 300 passengers (SC-005).

## Building against a fake engine

`api.py` has no engine code, so the GUI can be developed and tested with a hand-written fake before the engine
exists. The value types have plain constructors:

```python
from assignment_3.engine import (
    Direction, DoorState, ElevatorView, EngineApi, LiveMetrics, Snapshot,
)

class FakeEngine:                       # satisfies EngineApi structurally; no base class needed
    def __init__(self, config): self._config, self._t = config, 0.0
    @property
    def config(self): return self._config
    def advance(self, dt_s): self._t += dt_s
    def snapshot(self):
        cars = tuple(
            ElevatorView(e.id, float(e.initial_floor), e.initial_floor, Direction.NONE,
                         DoorState.CLOSED, (), 0, 0.0, ())
            for e in self._config.building.elevators
        )
        return Snapshot(self._t, cars, (), LiveMetrics(None, None, 0, 0, 0, 0), 0, False)
    def add_request(self, src, dst): return "M1"          # or raise RequestRejectedError(...)
    def reset(self, config=None): self._t = 0.0
    def run_to_completion(self): raise NotImplementedError  # return a MetricsSummary if a test needs it
    def write_outputs(self, folder): raise NotImplementedError

assert isinstance(FakeEngine(config), EngineApi)   # needs all six members plus `config`
```

Each operation above has a contract test in feature 003 that runs against `SimulationEngine` (SC-007). The GUI's
own tests can run the same scenarios against the fake.
