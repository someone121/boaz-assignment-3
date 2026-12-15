"""The display-free view model: snapshot -> what one frame draws (T012; FR-005 - FR-010, SC-001)."""

from __future__ import annotations

from dataclasses import fields
from pathlib import Path

import pytest
from tests.gui.conftest import car_view, rider, snapshot, waiting

from assignment_3.engine import Direction, DoorState, LiveMetrics, Snapshot
from assignment_3.gui.layout import Layout
from assignment_3.gui.pace import MAX_SPEED, MIN_SPEED
from assignment_3.gui.theme import DARK
from assignment_3.gui.view_model import (
    MAX_MARKERS,
    ControlStates,
    InspectorView,
    PanelView,
    RequestRow,
    ViewState,
    avg_wait_text,
    control_states,
    frame_view,
    not_served_floors,
    time_text,
)
from assignment_3.model import SimulationConfig, load_simulation_config

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "contracts" / "example.config.json"


@pytest.fixture(scope="module")
def config() -> SimulationConfig:
    return load_simulation_config(EXAMPLE)


@pytest.fixture(scope="module")
def layout(config: SimulationConfig) -> Layout:
    return Layout.build(900, 700, config.building.floors, len(config.building.elevators))


def _state(
    config: SimulationConfig,
    *,
    state: str = "PAUSED",
    speed_factor: float = 1.0,
    inspected: str | None = None,
) -> ViewState:
    return ViewState(
        config=config,
        method="FCFS",
        state=state,
        speed_factor=speed_factor,
        speed_text="×1",
        inspected=inspected,
    )


def _check_frame(snap: Snapshot, config: SimulationConfig, layout: Layout) -> None:
    """SC-001: every drawn value equals the snapshot (or the elevator limits)."""
    frame = frame_view(snap, layout, DARK, _state(config))
    elevators = config.building.elevators
    assert [c.elevator_id for c in frame.cars] == [e.id for e in elevators]
    by_id = {e.elevator_id: e for e in snap.elevators}
    for index, (car, limits) in enumerate(zip(frame.cars, elevators, strict=True)):
        seen = by_id[limits.id]
        x0, y_top, x1, y_bottom = layout.car_rect(index, seen.position)
        assert (car.x0, car.y_top, car.x1, car.y_bottom) == (x0, y_top, x1, y_bottom)
        assert (car.door, car.direction) == (seen.door, seen.direction)
        assert (car.persons, car.load_kg) == (seen.persons, seen.load_kg)
        assert (car.max_persons, car.max_weight_kg) == (limits.max_persons, limits.max_weight_kg)
        assert car.persons_fraction == pytest.approx(min(1.0, seen.persons / limits.max_persons))
        assert car.load_fraction == pytest.approx(min(1.0, seen.load_kg / limits.max_weight_kg))
        assert car.stop_ys == tuple(layout.floor_y(f) for f in seen.queue)
        assert car.colour == DARK.car_colours[index]
    colour_of = {e.id: DARK.car_colours[i] for i, e in enumerate(elevators)}
    drawn = {f.floor: f for f in frame.floors}
    for floor_waiting in snap.floors:
        people = snap.waiting_at(floor_waiting.floor)
        view = drawn[floor_waiting.floor]
        assert view.waiting == len(people)
        assert view.y == layout.floor_y(floor_waiting.floor)
        assert view.markers == tuple(colour_of[w.elevator_id] for w in people[:MAX_MARKERS])
    assert set(drawn) == {f.floor for f in snap.floors}


def test_scripted_snapshot_matches_the_frame(config: SimulationConfig, layout: Layout) -> None:
    cars = [
        car_view(
            "E1",
            position=3.5,
            floor=3,
            direction=Direction.UP,
            riders=[rider("R1", weight_kg=80.0), rider("R2", weight_kg=70.0)],
            queue=[5, 7],
        ),
        car_view("E2", position=12.0, floor=12, door=DoorState.OPEN, queue=[0]),
    ]
    snap = snapshot(
        time_s=12.0,
        elevators=cars,
        waiting_by_floor={
            0: [waiting("R3", src=0, dst=5, elevator_id="E2")],
            4: [
                waiting("R4", src=4, dst=1, elevator_id="E1"),
                waiting("R5", src=4, dst=9, elevator_id="E2"),
            ],
        },
    )
    _check_frame(snap, config, layout)


def test_recorded_run_matches_every_frame(
    recorded_run: tuple[SimulationConfig, tuple[Snapshot, ...]],
) -> None:
    run_config, snaps = recorded_run
    run_layout = Layout.build(
        900, 700, run_config.building.floors, len(run_config.building.elevators)
    )
    for snap in snaps:
        _check_frame(snap, run_config, run_layout)


def test_full_car_fractions_are_capped_at_one(config: SimulationConfig, layout: Layout) -> None:
    limit = config.building.elevators[0]
    snap = snapshot(
        elevators=[
            car_view("E1", persons=limit.max_persons + 3, load_kg=limit.max_weight_kg * 2),
            car_view("E2"),
        ]
    )
    frame = frame_view(snap, layout, DARK, _state(config))
    assert (frame.cars[0].persons_fraction, frame.cars[0].load_fraction) == (1.0, 1.0)
    assert (frame.cars[1].persons_fraction, frame.cars[1].load_fraction) == (0.0, 0.0)


def test_many_waiting_show_eight_markers_and_the_overflow(
    config: SimulationConfig, layout: Layout
) -> None:
    people = [waiting(f"R{i}", src=2, dst=6, elevator_id="E1") for i in range(12)]
    snap = snapshot(elevators=[car_view("E1"), car_view("E2")], waiting_by_floor={2: people})
    (floor,) = frame_view(snap, layout, DARK, _state(config)).floors
    assert (floor.floor, floor.waiting) == (2, 12)
    assert len(floor.markers) == MAX_MARKERS == 8
    assert floor.overflow == 4


def test_floor_without_waiting_has_no_floor_view(config: SimulationConfig, layout: Layout) -> None:
    snap = snapshot(elevators=[car_view("E1"), car_view("E2")])
    assert frame_view(snap, layout, DARK, _state(config)).floors == ()


def test_unknown_assigned_car_uses_the_muted_colour(
    config: SimulationConfig, layout: Layout
) -> None:
    snap = snapshot(
        elevators=[car_view("E1"), car_view("E2")],
        waiting_by_floor={1: [waiting("R1", src=1, dst=0, elevator_id="GHOST")]},
    )
    (floor,) = frame_view(snap, layout, DARK, _state(config)).floors
    assert floor.markers == (DARK.muted,)


def test_frame_view_is_pure(config: SimulationConfig, layout: Layout) -> None:
    snap = snapshot(
        elevators=[car_view("E1", queue=[4]), car_view("E2")],
        waiting_by_floor={3: [waiting("R1", src=3, dst=0, elevator_id="E2")]},
    )
    state = _state(config)
    assert frame_view(snap, layout, DARK, state) == frame_view(snap, layout, DARK, state)


def test_not_served_floors_come_from_the_config(config: SimulationConfig) -> None:
    served = dict(not_served_floors(config))
    assert served["E1"] == ()
    assert served["E2"] == (-2, -1, 1, 2, 3, 4, 5, 6, 7, 8, 9)
    assert [car_id for car_id, _ in not_served_floors(config)] == ["E1", "E2"]


@pytest.mark.parametrize(
    ("state", "time_s", "text", "run_enabled", "pauses"),
    [
        ("PAUSED", 0.0, "Start", True, False),
        ("PAUSED", 5.0, "Resume", True, False),
        ("RUNNING", 5.0, "Pause", True, True),
        ("FINISHED", 50.0, "Pause", True, True),
        ("FAILED", 5.0, "Start", False, False),
    ],
)
def test_run_button_follows_the_state(
    config: SimulationConfig,
    state: str,
    time_s: float,
    text: str,
    run_enabled: bool,
    pauses: bool,
) -> None:
    controls = control_states(_state(config, state=state), car_count=2, time_s=time_s)
    assert (controls.run_text, controls.run_enabled, controls.run_pauses) == (
        text,
        run_enabled,
        pauses,
    )


def test_failed_allows_only_reset(config: SimulationConfig) -> None:
    controls = control_states(_state(config, state="FAILED"), car_count=2, time_s=3.0)
    enabled = {f.name for f in fields(controls) if getattr(controls, f.name) is True}
    assert enabled == {"reset"}


def test_speed_buttons_stop_at_the_limits(config: SimulationConfig) -> None:
    fast = control_states(_state(config, speed_factor=MAX_SPEED), car_count=2, time_s=0.0)
    slow = control_states(_state(config, speed_factor=MIN_SPEED), car_count=2, time_s=0.0)
    assert (fast.faster, fast.slower) == (False, True)
    assert (slow.faster, slow.slower) == (True, False)


def test_car_buttons_respect_one_to_eight_cars(config: SimulationConfig) -> None:
    one = control_states(_state(config), car_count=1, time_s=0.0)
    eight = control_states(_state(config), car_count=8, time_s=0.0)
    assert (one.add_car, one.remove_car) == (True, False)
    assert (eight.add_car, eight.remove_car) == (False, True)


def test_edit_needs_an_inspected_car(config: SimulationConfig) -> None:
    none = control_states(_state(config), car_count=2, time_s=0.0)
    some = control_states(_state(config, inspected="E1"), car_count=2, time_s=0.0)
    assert (none.edit_car, some.edit_car) == (False, True)


def test_frame_carries_the_controls(config: SimulationConfig, layout: Layout) -> None:
    snap = snapshot(time_s=4.0, elevators=[car_view("E1"), car_view("E2")])
    state = _state(config, state="RUNNING")
    frame = frame_view(snap, layout, DARK, state)
    assert frame.controls == control_states(state, car_count=2, time_s=4.0)
    assert isinstance(frame.controls, ControlStates)


# --- T017: panel figures, request list and inspector (FR-016 - FR-019) ---------------------


@pytest.mark.parametrize(
    ("time_s", "text"),
    [(0.0, "00:00"), (59.9, "00:59"), (61.0, "01:01"), (3600.0, "60:00"), (6000.5, "100:00")],
)
def test_time_text_is_minutes_and_seconds(time_s: float, text: str) -> None:
    assert time_text(time_s) == text


@pytest.mark.parametrize(
    ("avg", "text"), [(None, "—"), (0.0, "0.0 s"), (12.345, "12.3 s"), (7.26, "7.3 s")]
)
def test_avg_wait_text(avg: float | None, text: str) -> None:
    assert avg_wait_text(avg) == text


@pytest.mark.parametrize(
    ("state", "text"),
    [("PAUSED", "Paused"), ("RUNNING", "Running"), ("FINISHED", "Finished"), ("FAILED", "Failed")],
)
def test_panel_state_text_follows_the_state(
    config: SimulationConfig, layout: Layout, state: str, text: str
) -> None:
    snap = snapshot(elevators=[car_view("E1"), car_view("E2")])
    assert frame_view(snap, layout, DARK, _state(config, state=state)).panel.state_text == text


def test_panel_counts_come_from_the_snapshot(config: SimulationConfig, layout: Layout) -> None:
    metrics = LiveMetrics(
        avg_wait_s=4.56, avg_total_s=9.0, waiting=3, riding=2, delivered=7, failed_attempts=1
    )
    snap = snapshot(
        time_s=75.2,
        elevators=[car_view("E1"), car_view("E2")],
        metrics=metrics,
        pending_requests=11,
    )
    panel = frame_view(snap, layout, DARK, _state(config)).panel
    assert panel == PanelView(
        time_text="01:15",
        speed_text="×1",
        method_text="FCFS",
        waiting=3,
        riding=2,
        delivered=7,
        failed_attempts=1,
        pending=11,
        avg_wait_text="4.6 s",
        state_text="Paused",
    )


def test_request_rows_list_waiting_then_riders(config: SimulationConfig, layout: Layout) -> None:
    snap = snapshot(
        elevators=[
            car_view("E1", riders=[rider("R2", src=0, dst=5), rider("R9", src=1, dst=7)]),
            car_view("E2", riders=[rider("R1", src=12, dst=0)]),
        ],
        waiting_by_floor={
            3: [waiting("R5", src=3, dst=0, elevator_id="E2", call_time_s=9.0)],
            6: [
                waiting(
                    "R17-2",
                    src=6,
                    dst=1,
                    elevator_id="E1",
                    call_time_s=20.0,
                    original_request_id="R17",
                    original_time_s=4.0,
                )
            ],
        },
    )
    rows = frame_view(snap, layout, DARK, _state(config)).requests
    assert rows == (
        RequestRow("R17-2", 6, 1, "E1", "waiting"),
        RequestRow("R5", 3, 0, "E2", "waiting"),
        RequestRow("R2", 0, 5, "E1", "riding"),
        RequestRow("R9", 1, 7, "E1", "riding"),
        RequestRow("R1", 12, 0, "E2", "riding"),
    )


def test_request_rows_keep_floor_call_order_for_equal_times(
    config: SimulationConfig, layout: Layout
) -> None:
    snap = snapshot(
        elevators=[car_view("E1"), car_view("E2")],
        waiting_by_floor={
            2: [waiting("R10", src=2, dst=0, call_time_s=5.0)],
            1: [waiting("R9", src=1, dst=0), waiting("R11", src=1, dst=4, call_time_s=5.0)],
        },
    )
    ids = [row.request_id for row in frame_view(snap, layout, DARK, _state(config)).requests]
    assert ids == ["R9", "R11", "R10"]


def test_no_inspector_without_an_inspected_car(config: SimulationConfig, layout: Layout) -> None:
    snap = snapshot(elevators=[car_view("E1"), car_view("E2")])
    assert frame_view(snap, layout, DARK, _state(config)).inspector is None


def test_inspector_is_none_when_its_car_is_gone(config: SimulationConfig, layout: Layout) -> None:
    snap = snapshot(elevators=[car_view("E1"), car_view("E2")])
    assert frame_view(snap, layout, DARK, _state(config, inspected="E7")).inspector is None


def test_inspector_shows_the_car(config: SimulationConfig, layout: Layout) -> None:
    riders = [rider("R3", src=0, dst=8, weight_kg=81.5), rider("M1", src=2, dst=9, weight_kg=60.0)]
    snap = snapshot(
        elevators=[
            car_view("E1"),
            car_view(
                "E2",
                position=4.4,
                floor=4,
                direction=Direction.UP,
                riders=riders,
                queue=[8, 9],
            ),
        ]
    )
    inspector = frame_view(snap, layout, DARK, _state(config, inspected="E2")).inspector
    limits = config.building.elevators[1]
    assert inspector == InspectorView(
        elevator_id="E2",
        floor=4,
        direction=Direction.UP,
        door=DoorState.CLOSED,
        persons=2,
        max_persons=limits.max_persons,
        load_kg=141.5,
        max_weight_kg=limits.max_weight_kg,
        load_text=f"2/{limits.max_persons} persons, 141.5/{limits.max_weight_kg:.1f} kg",
        stops=(8, 9),
        riders=tuple(riders),
    )


def test_recorded_run_inspector_matches_every_car(
    recorded_run: tuple[SimulationConfig, tuple[Snapshot, ...]],
) -> None:
    """SC-001 for the inspector: every field equals the engine's view of that car."""
    run_config, snaps = recorded_run
    run_layout = Layout.build(
        900, 700, run_config.building.floors, len(run_config.building.elevators)
    )
    for snap in snaps:
        for seen in snap.elevators:
            state = _state(run_config, inspected=seen.elevator_id)
            inspector = frame_view(snap, run_layout, DARK, state).inspector
            assert inspector is not None
            assert (inspector.elevator_id, inspector.floor) == (seen.elevator_id, seen.floor)
            assert (inspector.direction, inspector.door) == (seen.direction, seen.door)
            assert (inspector.persons, inspector.load_kg) == (seen.persons, seen.load_kg)
            assert inspector.stops == seen.queue
            assert [(r.request_id, r.src, r.dst, r.weight_kg) for r in inspector.riders] == [
                (r.request_id, r.src, r.dst, r.weight_kg) for r in seen.riders
            ]


def test_recorded_run_request_rows_match_the_counts(
    recorded_run: tuple[SimulationConfig, tuple[Snapshot, ...]],
) -> None:
    run_config, snaps = recorded_run
    run_layout = Layout.build(
        900, 700, run_config.building.floors, len(run_config.building.elevators)
    )
    for snap in snaps:
        frame = frame_view(snap, run_layout, DARK, _state(run_config))
        statuses = [row.status for row in frame.requests]
        assert statuses.count("waiting") == snap.metrics.waiting == frame.panel.waiting
        assert statuses.count("riding") == snap.metrics.riding == frame.panel.riding
        assert frame.panel.pending == snap.pending_requests
