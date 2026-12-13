"""What one frame draws, computed from an engine snapshot (FR-005 - FR-010, research R5).

``frame_view`` is a pure function: the tkinter painter only copies its values onto canvas
items, so "what is shown equals the engine's report" (SC-001) is tested here without a
display. This module is display-free: it never imports tkinter.
"""

from __future__ import annotations

from dataclasses import dataclass

from assignment_3.engine import Direction, DoorState, ElevatorView, Snapshot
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
    "ViewState",
    "control_states",
    "frame_view",
    "not_served_floors",
]

MAX_MARKERS = 8
"""Most waiting markers drawn at one floor; the rest are shown as ``+N``."""

# RunState values (session.RunState is a StrEnum); kept as text so this module does not
# depend on the session module.
_PAUSED = "PAUSED"
_RUNNING = "RUNNING"
_FINISHED = "FINISHED"
_FAILED = "FAILED"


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
class FrameView:
    """Everything one frame draws (data-model.md ``FrameView``; panel parts come in US3).

    Attributes:
        cars: One view per car, in config order.
        floors: Floors with waiting passengers, lowest first.
        controls: Which controls are enabled.
    """

    cars: tuple[CarView, ...]
    floors: tuple[FloorView, ...]
    controls: ControlStates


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
        edit_car=True,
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
