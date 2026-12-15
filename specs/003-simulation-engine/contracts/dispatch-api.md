# Dispatch API Contract: `assignment_3.dispatch` (feature 003 → feature 004)

This package holds the allocation strategies (constitution IV). Feature 003 creates it with the `Dispatcher`
interface, the registry, the motion helpers and a **temporary** FCFS. Feature 004 adds SCAN, CostInsertion and
RemoteDispatcher here and may replace FCFS. Everything below is importable from `assignment_3.dispatch`.

- **Assignment items**: 3, 4 (the Strategy interface and its classes), 5 (FCFS is the baseline the main method is
  compared with), 8 (the engine plugs into it).
- **Shared interface**: the `Dispatcher` protocol is listed in the constitution's Governance section, so changing
  it needs a pull request approved by both partners.
- **Dependencies**: standard library and `assignment_3.model` only. It never imports `assignment_3.engine`.

## The interface

```python
@runtime_checkable
class Dispatcher(Protocol):
    """Allocation strategy (constitution IV). The engine only ever sees this protocol."""

    def configure(self, config: SimulationConfig) -> None: ...
        # Called once before the first request of a run and again on every reset. (Re)initializes the
        # dispatcher's internal model of the elevators from the configuration.

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response: ...
        # elevator_states: one per elevator, in config.json order, taken at request.time_s, with
        # persons and load_kg always filled and queue = planned stops in serving order.
        # Must return Response(request.request_id, <id of an elevator that stops at src and dst>).
        # Raises DispatcherNotConfiguredError if called before configure.

class DispatcherNotConfiguredError(RuntimeError):
    """assign() was called before configure()."""
```

Message order is the same as the contract's: `SimulationConfig` first, then for each request the `ElevatorState` of
every elevator, then the `Request` (contract §§4, 8–10). The engine checks every answer with rule 8 and stops with an
error on a bad one. It never silently reassigns.

## Registry

```python
class UnknownDispatcherError(ValueError):
    """The requested dispatcher has no implementation yet."""
    name: DispatcherName
    available: tuple[DispatcherName, ...]
    # str(error) == "dispatcher 'SCAN' is not available yet; available: FCFS"

def available_dispatchers() -> tuple[DispatcherName, ...]: ...      # feature 003: (DispatcherName.FCFS,)
def create_dispatcher(
    params: DispatcherParams, *, esp32: Esp32Params | None = None
) -> Dispatcher: ...                                                # a new, unconfigured instance
```

`create_dispatcher` is called by `load_engine` and the command line with
`create_dispatcher(runtime.dispatcher, esp32=runtime.esp32)`. `esp32` is keyword-only and optional; it is used only
by the Remote dispatcher (feature 004), and every other dispatcher ignores it. Feature 004 adds its
classes to the same registry; `params.alpha` and `params.fallback` are passed to dispatchers that use them.

## Temporary FCFS

```python
class FcfsDispatcher:                       # implements Dispatcher. TEMPORARY until feature 004.
    """First-come-first-served: the eligible elevator expected to become free first."""
    name: ClassVar[DispatcherName] = DispatcherName.FCFS
    def configure(self, config: SimulationConfig) -> None: ...
    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response: ...
```

Selection rule (spec FR-011, clarify Q2, research R7):

1. **Eligible**: `building.eligible_elevators(request.src, request.dst)`, in configuration order.
2. **Free time** of each eligible elevator, using only its `ElevatorState`:
   `state.time_s + Σ over consecutive stops (state.floor → queue[0] → queue[1] → …) of
   [travel_time(|Δ|, max_speed, acceleration) + door_open_s + door_close_s]`.
   An empty queue gives `state.time_s`. Boarding times are not counted.
3. **Room**: `persons < max_persons` and `load_kg < max_weight_kg`.
4. Pick the eligible elevator with room that has the smallest free time. Ties go to the one listed first in
   `config.json`, and ids are never compared. If none has room, apply the same rule to all eligible elevators
   (a recorded deviation from constitution IV; see plan.md, Complexity Tracking).

## Motion helpers (shared by the engine and every dispatcher)

```python
@dataclass(frozen=True, slots=True)
class MotionProfile:
    """Closed-form trip toward a floor at distance `distance` (> 0) starting at speed `v0` (>= 0)."""
    distance: float
    v0: float
    peak_speed: float
    accel_time_s: float
    cruise_time_s: float
    decel_time_s: float
    acceleration: float

    @property
    def duration_s(self) -> float: ...                         # accel + cruise + decel
    def distance_at(self, elapsed_s: float) -> float: ...      # floors covered after elapsed_s (clamped to [0, duration])
    def speed_at(self, elapsed_s: float) -> float: ...

def stopping_distance(speed: float, acceleration: float) -> float: ...      # speed**2 / (2 * acceleration)

def plan_motion(
    distance: float, v0: float, max_speed: float, acceleration: float
) -> MotionProfile: ...
    # ValueError if distance <= 0, or distance < stopping_distance(v0, acceleration) - 1e-9 (cannot stop there)

def travel_time(distance: float, max_speed: float, acceleration: float) -> float: ...
    # from rest to rest; 0.0 for distance == 0.
    # distance/max_speed + max_speed/acceleration  if distance >= max_speed**2/acceleration
    # 2*sqrt(distance/acceleration)                otherwise
```

These follow the contract's motion model: constant acceleration, cruise at top speed, and deceleration equal to the
acceleration (contract §7, research R3).
