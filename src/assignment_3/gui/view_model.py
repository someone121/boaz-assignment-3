"""What one frame draws, computed from an engine snapshot (FR-005 - FR-010, research R5).

``frame_view`` is a pure function: the tkinter painter only copies its values onto canvas
items, so "what is shown equals the engine's report" (SC-001) is tested here without a
display. This module is display-free: it never imports tkinter.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from assignment_3.engine import Direction, DoorState, ElevatorView, RiderView, Snapshot
from assignment_3.model import SimulationConfig

from .cars import MAX_CARS, MIN_CARS
from .layout import Layout
from .pace import MAX_SPEED, MIN_SPEED
from .theme import Theme

__all__ = [
    "MAX_MARKERS",
    "CarView",
    "ControlStates",
    "FloorView",
    "FrameView",
    "InspectorView",
    "PanelView",
    "RequestRow",
    "ViewState",
    "avg_wait_text",
    "control_states",
    "frame_view",
    "inspector_view",
    "not_served_floors",
    "panel_view",
    "request_rows",
    "time_text",
]

MAX_MARKERS = 8
"""Most waiting markers drawn at one floor; the rest are shown as ``+N``."""

# RunState values (session.RunState is a StrEnum); kept as text so this module does not
# depend on the session module.
_PAUSED = "PAUSED"
_RUNNING = "RUNNING"
_FINISHED = "FINISHED"
_FAILED = "FAILED"
_STATE_TEXT = {
    _PAUSED: "Paused",
    _RUNNING: "Running",
    _FINISHED: "Finished",
    _FAILED: "Failed",
}


@dataclass(frozen=True, slots=True)
class ViewState:
    """The session values a frame needs besides the snapshot (``RunSession.view_state()``).

    Attributes:
        config: The building the window shows (car limits, served floors, car order).
        method: The dispatcher in use.
        state: The run state's value (``PAUSED``, ``RUNNING``, ``FINISHED``, ``FAILED``).
        speed_factor: The speed factor.
        speed_text: The speed as shown, for example ``×1/8``.
        inspected: Id of the inspected car, or ``None``.
    """

    config: SimulationConfig
    method: str
    state: str
    speed_factor: float
    speed_text: str
    inspected: str | None = None


@dataclass(frozen=True, slots=True)
class CarView:
    """One car as drawn (data-model.md ``CarView``).

    Attributes:
        elevator_id: The car's id.
        colour: The car's colour (``Theme.car_colours`` by config index).
        x0: Left edge of the body.
        x1: Right edge of the body.
        y_top: Top edge of the body, from the fractional position.
        y_bottom: Bottom edge of the body.
        door: Door state.
        direction: Travel direction.
        persons: Persons inside.
        max_persons: The car's person limit.
        load_kg: Load inside.
        max_weight_kg: The car's weight limit.
        persons_fraction: ``persons / max_persons`` in ``[0, 1]``.
        load_fraction: ``load_kg / max_weight_kg`` in ``[0, 1]``.
        stop_ys: The ys of the planned stops, in serving order.
    """

    elevator_id: str
    colour: str
    x0: float
    x1: float
    y_top: float
    y_bottom: float
    door: DoorState
    direction: Direction
    persons: int
    max_persons: int
    load_kg: float
    max_weight_kg: float
    persons_fraction: float
    load_fraction: float
    stop_ys: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class FloorView:
    """The waiting passengers at one floor (data-model.md ``FloorView``).

    Attributes:
        floor: The floor.
        y: The floor's centre line.
        waiting: How many wait there.
        markers: The assigned cars' colours, in waiting order, at most ``MAX_MARKERS``.
        overflow: ``waiting - len(markers)`` (shown as ``+N`` when above zero).
    """

    floor: int
    y: float
    waiting: int
    markers: tuple[str, ...]
    overflow: int


@dataclass(frozen=True, slots=True)
class ControlStates:
    """Which controls are enabled (FR-013 - FR-015, FR-028, FR-036).

    Attributes:
        run_text: The run button's text: ``Start``, ``Resume`` or ``Pause``.
        run_enabled: Whether the run button can be pressed.
        run_pauses: ``True`` when pressing the run button pauses the run.
        faster: Faster is possible (below ``MAX_SPEED``).
        slower: Slower is possible (above ``MIN_SPEED``).
        reset: Reset (always available, the only control in ``FAILED``).
        add_car: Add a car (fewer than ``MAX_CARS``).
        remove_car: Remove the last car (more than ``MIN_CARS``).
        edit_car: Edit a car's served floors.
        choose_method: Change the dispatcher.
        load_requests: Load a request file.
        save_results: Save the output files.
        add_passenger: Add a passenger by clicking a floor.
    """

    run_text: str
    run_enabled: bool
    run_pauses: bool
    faster: bool
    slower: bool
    reset: bool
    add_car: bool
    remove_car: bool
    edit_car: bool
    choose_method: bool
    load_requests: bool
    save_results: bool
    add_passenger: bool


@dataclass(frozen=True, slots=True)
class PanelView:
    """The live figures of the side panel (data-model.md ``PanelView``, FR-016, FR-017).

    Attributes:
        time_text: Simulated time as ``mm:ss`` (minutes may exceed 59).
        speed_text: The speed, for example ``×4``.
        method_text: The dispatcher in use.
        waiting: Passengers waiting at floors now.
        riding: Passengers inside cars now.
        delivered: Passengers delivered so far.
        failed_attempts: Boarding attempts that failed so far.
        pending: File requests whose call time has not come yet.
        avg_wait_text: Average wait with one decimal, or ``—`` before the first pickup.
        state_text: ``Paused``, ``Running``, ``Finished`` or ``Failed``.
    """

    time_text: str
    speed_text: str
    method_text: str
    waiting: int
    riding: int
    delivered: int
    failed_attempts: int
    pending: int
    avg_wait_text: str
    state_text: str


@dataclass(frozen=True, slots=True)
class RequestRow:
    """One line of the request list (data-model.md ``RequestRow``, FR-018).

    Attributes:
        request_id: The current id (a re-request shows ``R17-2``).
        src: Source floor.
        dst: Destination floor.
        elevator_id: The assigned car (waiting) or the car carrying them (riding).
        status: ``waiting`` or ``riding``.
    """

    request_id: str
    src: int
    dst: int
    elevator_id: str
    status: Literal["waiting", "riding"]


@dataclass(frozen=True, slots=True)
class InspectorView:
    """Everything the inspector shows about one car (data-model.md ``InspectorView``, FR-019).

    Attributes:
        elevator_id: The car's id.
        floor: Last floor passed (the floor itself when stopped).
        direction: Current or departure direction.
        door: Door state.
        persons: Persons inside.
        max_persons: The car's person limit.
        load_kg: Load inside.
        max_weight_kg: The car's weight limit.
        load_text: For example ``2/8 persons, 141.5/600.0 kg``.
        stops: Planned stops in serving order.
        riders: The passengers inside (id, source, destination, weight), boarding order.
    """

    elevator_id: str
    floor: int
    direction: Direction
    door: DoorState
    persons: int
    max_persons: int
    load_kg: float
    max_weight_kg: float
    load_text: str
    stops: tuple[int, ...]
    riders: tuple[RiderView, ...]


@dataclass(frozen=True, slots=True)
class FrameView:
    """Everything one frame draws (data-model.md ``FrameView``).

    Attributes:
        cars: One view per car, in config order.
        floors: Floors with waiting passengers, lowest first.
        controls: Which controls are enabled.
        panel: The live figures.
        requests: The request list: waiting in call order, then riders in config order.
        inspector: The inspected car, or ``None`` (none chosen, or the car is gone).
    """

    cars: tuple[CarView, ...]
    floors: tuple[FloorView, ...]
    controls: ControlStates
    panel: PanelView
    requests: tuple[RequestRow, ...]
    inspector: InspectorView | None


_ONLY_RESET = ControlStates(
    run_text="Start",
    run_enabled=False,
    run_pauses=False,
    faster=False,
    slower=False,
    reset=True,
    add_car=False,
    remove_car=False,
    edit_car=False,
    choose_method=False,
    load_requests=False,
    save_results=False,
    add_passenger=False,
)


def control_states(view_state: ViewState, car_count: int, time_s: float) -> ControlStates:
    """Return which controls are enabled for a state.

    Args:
        view_state: The session's view state.
        car_count: Number of cars in the building.
        time_s: Simulated time now (a paused run that has started shows ``Resume``).

    Returns:
        The enabled controls; in ``FAILED`` only Reset (FR-036).
    """
    state = view_state.state
    if state == _FAILED:
        return _ONLY_RESET
    pauses = state in (_RUNNING, _FINISHED)
    if pauses:
        run_text = "Pause"
    else:
        run_text = "Resume" if time_s > 0 else "Start"
    return ControlStates(
        run_text=run_text,
        run_enabled=pauses or state == _PAUSED,
        run_pauses=pauses,
        faster=view_state.speed_factor < MAX_SPEED,
        slower=view_state.speed_factor > MIN_SPEED,
        reset=True,
        add_car=car_count < MAX_CARS,
        remove_car=car_count > MIN_CARS,
        edit_car=view_state.inspected is not None,
        choose_method=True,
        load_requests=True,
        save_results=True,
        add_passenger=True,
    )


def not_served_floors(config: SimulationConfig) -> tuple[tuple[str, tuple[int, ...]], ...]:
    """Return, per car in config order, the building floors it does not stop at.

    Args:
        config: The building.

    Returns:
        ``(elevator_id, floors)`` pairs; floors ascending, empty when the car serves all.
    """
    building = config.building
    return tuple(
        (car.id, tuple(f for f in building.floors if f not in car.floors))
        for car in building.elevators
    )


def frame_view(
    snapshot: Snapshot, layout: Layout, theme: Theme, view_state: ViewState
) -> FrameView:
    """Build what one frame draws from a snapshot (pure; research R5).

    Args:
        snapshot: The engine's snapshot.
        layout: The canvas geometry.
        theme: The colours.
        view_state: The session's view state (building, method, state, speed, inspected car).

    Returns:
        The frame: cars in config order, floors with waiting passengers, enabled controls.
    """
    elevators = view_state.config.building.elevators
    colour_of = {car.id: theme.car_colours[i] for i, car in enumerate(elevators)}
    seen = {view.elevator_id: view for view in snapshot.elevators}
    cars = tuple(
        _car_view(index, limits.max_persons, limits.max_weight_kg, seen[limits.id], layout, theme)
        for index, limits in enumerate(elevators)
        if limits.id in seen
    )
    floors = tuple(
        _floor_view(
            group.floor, [colour_of.get(w.elevator_id, theme.muted) for w in group.waiting], layout
        )
        for group in sorted(snapshot.floors, key=lambda g: g.floor)
        if group.waiting
    )
    return FrameView(
        cars=cars,
        floors=floors,
        controls=control_states(view_state, len(elevators), snapshot.time_s),
        panel=panel_view(snapshot, view_state),
        requests=request_rows(snapshot),
        inspector=inspector_view(snapshot, view_state),
    )


def time_text(time_s: float) -> str:
    """Return simulated time as ``mm:ss``, whole seconds rounded down (59.9 s is ``00:59``)."""
    minutes, seconds = divmod(int(time_s), 60)
    return f"{minutes:02d}:{seconds:02d}"


def avg_wait_text(avg_wait_s: float | None) -> str:
    """Return the average wait with one decimal, or ``—`` when there is no data yet."""
    return "—" if avg_wait_s is None else f"{avg_wait_s:.1f} s"


def panel_view(snapshot: Snapshot, view_state: ViewState) -> PanelView:
    """Build the panel figures; every number is a snapshot field (FR-004, FR-016).

    Args:
        snapshot: The engine's snapshot.
        view_state: The session's view state.

    Returns:
        The panel figures.
    """
    metrics = snapshot.metrics
    return PanelView(
        time_text=time_text(snapshot.time_s),
        speed_text=view_state.speed_text,
        method_text=view_state.method,
        waiting=metrics.waiting,
        riding=metrics.riding,
        delivered=metrics.delivered,
        failed_attempts=metrics.failed_attempts,
        pending=snapshot.pending_requests,
        avg_wait_text=avg_wait_text(metrics.avg_wait_s),
        state_text=_STATE_TEXT.get(view_state.state, view_state.state.title()),
    )


def request_rows(snapshot: Snapshot) -> tuple[RequestRow, ...]:
    """Build the request list: waiting passengers in call order, then riders in config order.

    Call order across floors is the original call time; equal times keep the snapshot's
    order (floors ascending, each floor already in call order), so ids are never compared
    as text.

    Args:
        snapshot: The engine's snapshot.

    Returns:
        One row per waiting or riding passenger.
    """
    people = [w for group in snapshot.floors for w in group.waiting]
    people.sort(key=lambda w: w.original_time_s)
    waiting_rows = tuple(
        RequestRow(w.request_id, w.src, w.dst, w.elevator_id, "waiting") for w in people
    )
    riding_rows = tuple(
        RequestRow(r.request_id, r.src, r.dst, car.elevator_id, "riding")
        for car in snapshot.elevators
        for r in car.riders
    )
    return waiting_rows + riding_rows


def inspector_view(snapshot: Snapshot, view_state: ViewState) -> InspectorView | None:
    """Build the inspector of the inspected car, or ``None`` when there is none to show.

    Args:
        snapshot: The engine's snapshot.
        view_state: The session's view state (``inspected`` and the car limits).

    Returns:
        The inspector, or ``None`` when no car is inspected or it is not in the building.
    """
    wanted = view_state.inspected
    if wanted is None:
        return None
    limits = next((e for e in view_state.config.building.elevators if e.id == wanted), None)
    seen = next((e for e in snapshot.elevators if e.elevator_id == wanted), None)
    if limits is None or seen is None:
        return None
    return InspectorView(
        elevator_id=seen.elevator_id,
        floor=seen.floor,
        direction=seen.direction,
        door=seen.door,
        persons=seen.persons,
        max_persons=limits.max_persons,
        load_kg=seen.load_kg,
        max_weight_kg=limits.max_weight_kg,
        load_text=(
            f"{seen.persons}/{limits.max_persons} persons, "
            f"{seen.load_kg:.1f}/{limits.max_weight_kg:.1f} kg"
        ),
        stops=seen.queue,
        riders=seen.riders,
    )


def _fraction(value: float, limit: float) -> float:
    """Return ``value / limit`` clamped to ``[0, 1]`` (0 for a non-positive limit)."""
    if limit <= 0:
        return 0.0
    return min(1.0, max(0.0, value / limit))


def _car_view(
    index: int,
    max_persons: int,
    max_weight_kg: float,
    seen: ElevatorView,
    layout: Layout,
    theme: Theme,
) -> CarView:
    """Build the view of the car at config ``index``."""
    x0, y_top, x1, y_bottom = layout.car_rect(index, seen.position)
    return CarView(
        elevator_id=seen.elevator_id,
        colour=theme.car_colours[index],
        x0=x0,
        x1=x1,
        y_top=y_top,
        y_bottom=y_bottom,
        door=seen.door,
        direction=seen.direction,
        persons=seen.persons,
        max_persons=max_persons,
        load_kg=seen.load_kg,
        max_weight_kg=max_weight_kg,
        persons_fraction=_fraction(seen.persons, max_persons),
        load_fraction=_fraction(seen.load_kg, max_weight_kg),
        stop_ys=tuple(layout.floor_y(floor) for floor in seen.queue),
    )


def _floor_view(floor: int, colours: list[str], layout: Layout) -> FloorView:
    """Build the view of one floor's waiting passengers."""
    markers = tuple(colours[:MAX_MARKERS])
    return FloorView(
        floor=floor,
        y=layout.floor_y(floor),
        waiting=len(colours),
        markers=markers,
        overflow=len(colours) - len(markers),
    )
