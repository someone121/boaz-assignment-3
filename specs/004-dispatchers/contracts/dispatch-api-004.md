# Dispatch API additions: `assignment_3.dispatch` (feature 004)

This document extends [003's dispatch-api.md](../../003-simulation-engine/contracts/dispatch-api.md). The `Dispatcher`
protocol, `DispatcherNotConfiguredError`, `UnknownDispatcherError`, `MotionProfile`, `plan_motion`, `travel_time` and
`stopping_distance` are **unchanged**. Everything below can be imported from `assignment_3.dispatch`, except the
blocks that start with `# module-only:`, whose names are imported from the module they name (changed after the
PR 004 review, 2026-12-20; 003's public-name test reads this file).

- **Items**: 3, 4, 5, 11.
- **Dependencies**: `assignment_3.model` and the dispatch package's own modules, plus the standard library. The
  package never imports `assignment_3.engine`.

## Registry (shared interface change SI-1: needs partner approval)

```python
class Esp32SettingsMissingError(ValueError):
    """create_dispatcher was asked for 'Remote' without esp32 settings."""

def available_dispatchers() -> tuple[DispatcherName, ...]: ...
    # (FCFS, SCAN, CostInsertion, Remote), in DispatcherName order

def create_dispatcher(params: DispatcherParams, *, esp32: Esp32Params | None = None) -> Dispatcher: ...
    # FCFS          -> FcfsDispatcher()
    # SCAN          -> ScanDispatcher()
    # CostInsertion -> CostInsertionDispatcher(alpha=params.alpha)
    # Remote        -> RemoteDispatcher(esp32, fallback=<local dispatcher named params.fallback, same alpha>)
    #                  raises Esp32SettingsMissingError if esp32 is None
    # esp32 is ignored for every name other than Remote. Each call returns a new, unconfigured instance.
```

The 003 touch points, which this feature does not edit, are:
1. the Registry section of 003's `dispatch-api.md`;
2. the `create_dispatcher(...)` call in `assignment_3.engine` (`load_engine` and the CLI), which must pass
   `esp32=runtime.esp32`.

## Common rules

```python
class Direction(StrEnum): UP = "up"; DOWN = "down"; NONE = "none"

class ElevatorStatesMismatchError(ValueError):
    """elevator_states is not exactly one state per configured elevator (unknown, missing or duplicate id)."""

NEAR_TIE_REL: Final[float] = 1e-9

@dataclass(frozen=True, slots=True)
class Decision:                  # read-only diagnostic of one assign (data-model.md "Decision"); never affects a choice
    request_id: str
    chosen: str
    scores: tuple[tuple[str, float], ...]
    best: float
    second: float | None
    relative_gap: float | None
    near_tie: bool

```

```python
# module-only: assignment_3.dispatch.common (shared by the dispatchers; not re-exported by the package)
def direction(state: ElevatorState) -> Direction: ...        # spec FR-007
def has_room(elevator: Elevator, state: ElevatorState) -> bool: ...   # spec FR-003; a missing value counts as room
def make_decision(request_id: str, chosen: str, scores: Sequence[tuple[str, float]]) -> Decision: ...
    # ValueError if scores is empty, a score is not finite, or chosen is not among them
```

## Follower protocol (owned by 004, not part of `Dispatcher`)

```python
@runtime_checkable
class Follower(Protocol):
    """A dispatcher that can be kept in step with answers it did not choose (used by RemoteDispatcher)."""
    def observe(self, request: Request, elevator_states: Sequence[ElevatorState], response: Response) -> None: ...
        # Same checks and model updates as assign(), but records `response` instead of choosing.
        # Raises DispatcherNotConfiguredError before configure, ElevatorStatesMismatchError on bad states,
        # ValueError if response.request_id != request.request_id or the elevator breaks rule 8.
```

## Local dispatchers

All three local dispatchers implement both `Dispatcher` and `Follower`. Before choosing, `assign` raises
`DispatcherNotConfiguredError` before `configure`, and `ElevatorStatesMismatchError` for bad states.

Each of them also has `last_decision() -> Decision | None`. It returns the `Decision` of the last `assign`, or
`None` after `configure` and before any `assign`; `observe` does not change it. It is not part of the `Dispatcher` or
`Follower` protocols.

```python
class FcfsDispatcher:            # replaces 003's temporary FCFS; same selection rule (spec FR-008)
    name: ClassVar[DispatcherName] = DispatcherName.FCFS
    def configure(self, config: SimulationConfig) -> None: ...
    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response: ...
    def observe(self, request: Request, elevator_states: Sequence[ElevatorState], response: Response) -> None: ...

class ScanDispatcher:            # spec FR-009
    name: ClassVar[DispatcherName] = DispatcherName.SCAN
    # configure / assign / observe as above

class CostInsertionDispatcher:   # spec FR-010 – FR-017
    name: ClassVar[DispatcherName] = DispatcherName.COST_INSERTION
    def __init__(self, *, alpha: float) -> None: ...   # no default (FR-017); ValueError if alpha < 0 or not finite
    @property
    def alpha(self) -> float: ...
    def remembered(self) -> tuple[RememberedPassenger, ...]: ...  # read-only view in seq order (for tests and debugging)
    # configure / assign / observe as above

class Phase(StrEnum):            # RememberedPassenger.phase (data-model.md)
    WAITING = "waiting"; RIDING = "riding"

@dataclass(frozen=True, slots=True)
class RememberedPassenger:       # data-model.md RememberedPassenger
    request_id: str
    src: int
    dst: int
    elevator_index: int
    seq: int
    phase: Phase = Phase.WAITING
```

## Stop-plan estimator

```python
def estimate_plan(
    elevator: Elevator,
    start_floor: int,
    start_dir: Direction,
    start_time: float,
    riders: Sequence[tuple[int, int]],              # (seq, dst), boarding order (kept)
    waiting: Sequence[tuple[int, int, int]],        # (seq, src, dst), ascending seq
) -> StopPlan: ...

@dataclass(frozen=True, slots=True)
class PlannedStop:
    floor: int
    arrive_s: float
    open_s: float                # arrive_s + door_open_s; the pickup and drop-off time of this stop
    depart_s: float
    alighting: tuple[int, ...]   # seqs, in seq order
    boarding: tuple[int, ...]    # seqs, in seq order

@dataclass(frozen=True, slots=True)
class StopPlan:
    stops: tuple[PlannedStop, ...]               # serving order
    dropoff_s: tuple[tuple[int, float], ...]     # (seq, drop-off time), ordered by seq
```

It is a pure function, with the stop order from spec FR-012 and the arithmetic from research R3. It raises
`ValueError` if a floor is not served by `elevator`.

## RemoteDispatcher

```python
class FallbackReason(StrEnum):
    NOT_CONNECTED = "not_connected"; TIMEOUT = "timeout"; DISCONNECTED = "disconnected"
    MALFORMED = "malformed"; RULE8 = "rule8"

@dataclass(frozen=True, slots=True)
class LinkStats:
    requests: int
    remote_answers: int
    fallbacks: tuple[tuple[FallbackReason, int], ...]
    stale_lines: int
    latency_min_ms: float | None
    latency_avg_ms: float | None
    latency_max_ms: float | None

class RemoteDispatcher:          # implements Dispatcher; spec FR-022 – FR-025
    name: ClassVar[DispatcherName] = DispatcherName.REMOTE
    def __init__(self, esp32: Esp32Params, *, fallback: Dispatcher) -> None: ...
        # TypeError if fallback does not also implement Follower
    def configure(self, config: SimulationConfig) -> None: ...   # never raises because of the network
    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response: ...
        # never raises because of the network; returns within about timeout_ms
    def stats(self) -> LinkStats: ...
    def close(self) -> None: ...                                 # closes the socket; idempotent
```

The wire format is in [esp32-wire.md](esp32-wire.md).

## Parity vectors

```python
@dataclass(frozen=True, slots=True)
class VectorHeader:
    parity_vector: int
    algorithm: DispatcherName
    params: Mapping[str, float]
    scenario: str
    building: Literal["parity", "custom", "example"]
    numbers: Literal["exact", "shortest"]
    near_ties: int

@dataclass(frozen=True, slots=True)
class ScoreGap:
    request_id: str
    best: float | None
    second: float | None
    relative_gap: float | None
    near_tie: bool
    @classmethod
    def from_decision(cls, decision: Decision) -> ScoreGap: ...

VectorLine = SimulationConfig | ElevatorState | Request | Response | ScoreGap

def read_vector(path: Path) -> tuple[VectorHeader, tuple[VectorLine, ...]]: ...
def vector_text(header: VectorHeader, lines: Sequence[VectorLine]) -> str: ...
    # the file's text, byte-stable as UTF-8; ValueError if numbers == "exact" and a contract-line number breaks
    # the number rule. The package writes no files: scripts/parity_files.py write_vector(path, header, lines)
    # writes this text (changed after the PR 004 review, 2026-12-20; constitution III).
class Replayable(Protocol):     # the part of a dispatcher that a replay uses
    def configure(self, config: SimulationConfig) -> None: ...
    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response: ...

class DispatcherRegistryMissingError(RuntimeError): ...   # default replay path without 003's registry

def replay_vector(
    path: Path, *, make_dispatcher: Callable[[VectorHeader], Replayable] | None = None
) -> tuple[ReplayResult, ...]: ...
    # Replayable: any object with configure(config) and assign(request, elevator_states) -> Response.
    # make_dispatcher (keyword-only) builds the dispatcher from the header; tests pass a stub.
    # None -> create_dispatcher from assignment_3.dispatch.registry (003), imported lazily; if that registry is
    # not importable, DispatcherRegistryMissingError (a RuntimeError) is raised, never a bare ImportError.

@dataclass(frozen=True, slots=True)
class InputsHeader:              # header of a soak inputs file
    parity_inputs: int
    scenario: str
    building: Literal["parity", "example"]
    source: str

InputsLine = SimulationConfig | ElevatorState | Request

def read_inputs(path: Path) -> tuple[InputsHeader, tuple[InputsLine, ...]]: ...
def inputs_text(header: InputsHeader, lines: Sequence[InputsLine]) -> str: ...
    # the file's text, byte-stable as UTF-8; ValueError if building == "parity" and a number breaks the strict
    # number rule. Written to disk by scripts/parity_files.py write_inputs(path, header, lines).

def parity_config() -> SimulationConfig: ...
    # the parity building (parity-vectors.md): example building, non-integers rounded to multiples of 1/8; the one definition

@dataclass(frozen=True, slots=True)
class ReplayResult:              # one per request
    expected: Response
    actual: Response
    recorded_gap: ScoreGap
    actual_gap: ScoreGap | None  # from the replayed dispatcher's last_decision(); None if it has none
```

The file format, the two vector sets, the near-tie rule and the C++ requirements for the firmware are in
[parity-vectors.md](parity-vectors.md). The regeneration command is
`uv run python scripts/regenerate_parity_vectors.py [--out DIR]`, and it never imports `assignment_3.engine`. The
soak inputs are captured once with `uv run python scripts/capture_soak_inputs.py`, which uses the engine.
