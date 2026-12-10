"""Tests for the car state machine and motion (T008, data-model.md Car, research R3/R4).

Elevator used throughout unless stated: floors 0-9, start at 0, a=1, vmax=2, doors 2 s / 3 s.
Trip times from rest: d >= 4 -> d/2 + 2, else 2*sqrt(d).
"""

import math
import random
from dataclasses import dataclass
from typing import Any

import pytest

from assignment_3.engine.api import Direction, DoorState
from assignment_3.engine.car import Car, CarState
from assignment_3.model import Elevator, SimulationConfig


@dataclass(frozen=True)
class _P:
    src: int
    dst: int
    weight_kg: float = 70.0


def _elevator(**overrides: Any) -> Elevator:
    data: dict[str, Any] = {
        "id": "E1",
        "floors": {"min": 0, "max": 9},
        "initial_floor": 0,
        "max_weight_kg": 800,
        "max_persons": 10,
        "door_open_s": 2.0,
        "door_close_s": 3.0,
        "max_speed_floors_per_s": 2.0,
        "acceleration_floors_per_s2": 1.0,
        "boarding_time_s": {"mean": 1.0, "std": 0.0, "min": 0.5},
    }
    data.update(overrides)
    config = SimulationConfig.from_contract(
        {
            "seed": 1,
            "building": {"name": "T", "floors": {"min": 0, "max": 9}, "elevators": [data]},
        }
    )
    return config.building.elevators[0]


def _car(**overrides: Any) -> Car:
    return Car(_elevator(**overrides), index=0)


def _moving_car_to_7_at_10() -> Car:
    car = _car()
    car.add_waiting(_P(7, 9))
    car.replan(10.0)
    return car


# --- initial state -------------------------------------------------------------------------


def test_new_car_is_idle_at_its_initial_floor_with_doors_closed() -> None:
    car = _car(initial_floor=4)
    assert car.state is CarState.IDLE
    assert car.position(0.0) == 4.0
    assert car.velocity(0.0) == 0.0
    assert car.last_floor(0.0) == 4
    assert car.door_state is DoorState.CLOSED
    assert car.direction is Direction.NONE
    assert car.phase_end_s is None
    assert (car.persons, car.load_kg) == (0, 0.0)
    assert car.elevator_id == "E1"
    assert car.index == 0


def test_idle_car_with_nothing_planned_stays_idle() -> None:
    car = _car()
    car.replan(5.0)
    assert car.state is CarState.IDLE
    assert car.position(100.0) == 0.0


# --- transitions with exact phase-end times ------------------------------------------------


def test_idle_to_moving_for_a_stop_elsewhere() -> None:
    car = _moving_car_to_7_at_10()
    assert car.state is CarState.MOVING
    assert car.direction is Direction.UP
    assert car.target == 7
    assert car.phase_end_s == pytest.approx(15.5)  # travel_time(7) = 5.5
    assert car.door_state is DoorState.CLOSED
    assert car.position(12.0) == pytest.approx(2.0)  # 0.5 * a * 2**2
    assert car.velocity(12.0) == pytest.approx(2.0)


def test_idle_to_doors_opening_for_a_stop_at_its_floor() -> None:
    car = _car(initial_floor=3)
    car.add_waiting(_P(3, 8))
    car.replan(4.0)
    assert car.state is CarState.DOORS_OPENING
    assert car.phase_end_s == 6.0
    assert car.direction is Direction.UP
    assert car.door_state is DoorState.OPENING


def test_moving_to_doors_opening_on_arrival_snaps_the_position() -> None:
    car = _moving_car_to_7_at_10()
    assert car.phase_end_s is not None
    car.finish_phase(car.phase_end_s)
    assert car.state is CarState.DOORS_OPENING
    assert car.position(15.5) == 7.0
    assert car.position(16.0) == 7.0
    assert car.velocity(16.0) == 0.0
    assert car.last_floor(16.0) == 7
    assert car.phase_end_s == pytest.approx(17.5)


def test_doors_open_then_dwell_then_closing() -> None:
    car = _moving_car_to_7_at_10()
    car.finish_phase(15.5)
    car.finish_phase(17.5)
    assert car.state is CarState.DOORS_OPEN
    assert car.door_state is DoorState.OPEN
    assert car.phase_end_s == 17.5  # zero dwell until boarding times are added
    car.extend_dwell(1.25)
    car.extend_dwell(0.75)
    assert car.dwell_end_s == car.phase_end_s == 19.5
    car.finish_phase(19.5)
    assert car.state is CarState.DOORS_CLOSING
    assert car.door_state is DoorState.CLOSING
    assert car.phase_end_s == 22.5


def _closing_at_7() -> Car:
    car = _moving_car_to_7_at_10()
    car.finish_phase(15.5)
    car.finish_phase(17.5)
    waiting = car.assigned_waiting[0]
    car.remove_waiting(waiting)
    car.board(waiting)
    car.finish_phase(17.5)
    return car  # closing until 20.5, one rider for 9


def test_doors_closing_to_moving_for_a_stop_elsewhere() -> None:
    car = _closing_at_7()
    car.finish_phase(20.5)
    assert car.state is CarState.MOVING
    assert car.target == 9
    assert car.phase_end_s == pytest.approx(20.5 + 2 * math.sqrt(2))


def test_doors_closing_to_idle_with_nothing_planned() -> None:
    car = _closing_at_7()
    car.alight_all_for(9)  # nobody for 7; makes nothing planned
    assert car.riders == []
    car.finish_phase(20.5)
    assert car.state is CarState.IDLE
    assert car.direction is Direction.NONE
    assert car.phase_end_s is None
    assert car.position(30.0) == 7.0


def test_doors_closing_to_doors_opening_for_a_stop_here() -> None:
    car = _closing_at_7()
    car.add_waiting(_P(7, 8))  # same direction as the departure, arrives while closing
    car.finish_phase(20.5)
    assert car.state is CarState.DOORS_OPENING
    assert car.phase_end_s == 22.5


def test_finish_phase_without_a_pending_phase_is_an_error() -> None:
    with pytest.raises(RuntimeError):
        _car().finish_phase(1.0)


# --- doors and motion ----------------------------------------------------------------------


def test_car_never_moves_while_doors_are_not_closed() -> None:
    car = _moving_car_to_7_at_10()
    car.finish_phase(15.5)  # opening until 17.5
    car.add_waiting(_P(2, 0))
    for t, state in ((16.0, CarState.DOORS_OPENING),):
        car.replan(t)
        assert (car.state, car.position(t), car.phase_end_s) == (state, 7.0, 17.5)
    car.finish_phase(17.5)
    car.extend_dwell(2.0)  # open until 19.5
    car.replan(18.0)
    assert (car.state, car.position(18.5), car.phase_end_s) == (CarState.DOORS_OPEN, 7.0, 19.5)
    car.finish_phase(19.5)  # closing until 22.5
    car.replan(21.0)
    assert (car.state, car.position(22.0), car.phase_end_s) == (
        CarState.DOORS_CLOSING,
        7.0,
        22.5,
    )
    assert car.velocity(22.0) == 0.0


def test_retarget_to_a_nearer_stop_starts_from_current_position_and_speed() -> None:
    car = _car()
    car.add_waiting(_P(9, 0))
    car.replan(0.0)
    assert car.phase_end_s == pytest.approx(6.5)
    # At t=2: position 2, speed 2, stopping distance 2 -> can still stop at 4 or beyond.
    car.add_waiting(_P(7, 8))
    car.replan(2.0)
    assert car.target == 7
    assert car.position(2.0) == pytest.approx(2.0)
    assert car.velocity(2.0) == pytest.approx(2.0)
    # From 2 at speed 2 over 5 floors: cruise 3 floors (1.5 s), then brake 2 s.
    assert car.phase_end_s == pytest.approx(5.5)
    car.finish_phase(5.5)
    assert car.position(5.5) == 7.0


def test_stop_inside_the_stopping_distance_is_not_a_new_target() -> None:
    car = _car()
    car.add_waiting(_P(9, 0))
    car.replan(0.0)
    car.add_waiting(_P(3, 8))  # inside the stopping distance at t=2
    car.replan(2.0)
    assert car.target == 9
    assert car.phase_end_s == pytest.approx(6.5)


def test_retarget_to_a_farther_turning_point() -> None:
    car = _car()
    car.add_waiting(_P(5, 0))
    car.replan(0.0)
    car.add_waiting(_P(9, 1))  # farther down-call: the turning point moves up
    car.replan(1.0)
    assert car.target == 9
    assert car.position(1.0) == pytest.approx(0.5)


@pytest.mark.parametrize(("start", "dst"), [(0, 9), (9, 0), (2, 3), (5, 1)])
def test_last_floor_changes_by_exactly_one_floor_at_a_time(start: int, dst: int) -> None:
    car = _car(initial_floor=start)
    car.add_waiting(_P(dst, 0 if dst > 0 else 9))
    car.replan(0.0)
    end = car.phase_end_s
    assert end is not None
    floors = [car.last_floor(end * i / 2000) for i in range(2001)]
    assert floors[0] == start
    assert floors[-1] == dst
    assert all(abs(b - a) <= 1 for a, b in zip(floors, floors[1:], strict=False))
    step = 1 if dst > start else -1
    assert all(step * (b - a) >= 0 for a, b in zip(floors, floors[1:], strict=False))


def test_last_floor_uses_floor_going_up_and_ceil_going_down() -> None:
    up = _car(initial_floor=0)
    up.add_waiting(_P(9, 0))
    up.replan(0.0)
    assert 0 < up.position(1.0) < 1
    assert up.last_floor(1.0) == 0
    down = _car(initial_floor=9)
    down.add_waiting(_P(0, 9))
    down.replan(0.0)
    assert 8 < down.position(1.0) < 9
    assert down.last_floor(1.0) == 9


# --- riders, waiting and to_state ----------------------------------------------------------


def test_to_state_fills_persons_load_and_queue() -> None:
    car = _car(initial_floor=3)
    car.board(_P(3, 8, 70.5))
    car.board(_P(3, 6, 80.25))
    car.add_waiting(_P(5, 1))
    car.replan(1.0)
    state = car.to_state(1.0)
    assert state.elevator_id == "E1"
    assert state.time_s == 1.0
    assert state.floor == 3
    assert state.persons == 2
    assert state.load_kg == 150.75
    assert state.queue == (6, 8, 5, 1)
    assert car.route(1.0) == state.queue


def test_moving_car_route_starts_at_its_target() -> None:
    car = _moving_car_to_7_at_10()
    assert car.route(12.0)[0] == 7


def test_alight_removes_riders_for_the_floor_in_boarding_order() -> None:
    car = _car()
    first, second, third = _P(0, 5), _P(0, 7), _P(0, 5)
    for rider in (first, second, third):
        car.board(rider)
    assert car.alight_all_for(5) == [first, third]
    assert car.riders == [second]


def test_fix_departure_direction_uses_the_route_rule() -> None:
    car = _closing_at_7()  # rider for 9, arrived going up
    car.add_waiting(_P(7, 2))
    car.fix_departure_direction()
    assert car.direction is Direction.UP


def test_remove_missing_waiting_is_an_error() -> None:
    with pytest.raises(ValueError):
        _car().remove_waiting(_P(1, 2))


def test_zero_door_times_give_zero_length_phases() -> None:
    car = _car(door_open_s=0.0, door_close_s=0.0)
    car.add_waiting(_P(7, 9))
    car.replan(10.0)
    car.finish_phase(15.5)
    assert car.state is CarState.DOORS_OPENING
    assert car.phase_end_s == 15.5
    car.finish_phase(15.5)
    assert car.phase_end_s == 15.5
    car.finish_phase(15.5)
    assert car.state is CarState.DOORS_CLOSING
    assert car.phase_end_s == 15.5


def test_call_at_the_floor_in_the_instant_the_car_departs_reopens_the_doors() -> None:
    car = _car(initial_floor=3)
    car.add_waiting(_P(6, 9))
    car.replan(1.0)
    assert car.state is CarState.MOVING
    car.add_waiting(_P(3, 8))  # same instant: the car has not left floor 3 yet
    car.replan(1.0)
    assert car.state is CarState.DOORS_OPENING
    assert car.position(1.5) == 3.0
    assert car.phase_end_s == 3.0


def test_call_at_the_floor_just_after_departure_waits_for_the_next_pass() -> None:
    car = _car(initial_floor=3)
    car.add_waiting(_P(6, 9))
    car.replan(1.0)
    car.add_waiting(_P(3, 8))
    car.replan(1.5)
    assert car.state is CarState.MOVING
    assert car.target == 6


def test_moving_down_route_uses_the_downward_reachable_floor() -> None:
    car = _car(initial_floor=9)
    car.add_waiting(_P(0, 5))
    car.replan(0.0)
    # At t=2: position 7, speed 2, stopping distance 2 -> can still stop at 5 or below.
    car.add_waiting(_P(6, 1))  # inside the stopping distance: next pass
    car.add_waiting(_P(4, 2))  # reachable, same direction: new first stop
    assert car.route(2.0) == (4, 2, 0, 5, 6, 1)
    assert car.to_state(2.0).floor == 7


def test_route_of_a_stopped_car_starts_at_its_floor() -> None:
    car = _car(initial_floor=3)
    car.add_waiting(_P(3, 8))
    car.replan(0.0)
    assert car.route(1.0) == (3, 8)


def test_remove_waiting_finds_the_same_object_anywhere_in_the_list() -> None:
    car = _car()
    first, second = _P(1, 2), _P(1, 2)
    car.add_waiting(first)
    car.add_waiting(second)
    car.remove_waiting(second)
    assert car.assigned_waiting == [first]
    assert car.assigned_waiting[0] is first


def test_extend_dwell_needs_open_doors_and_a_non_negative_time() -> None:
    car = _moving_car_to_7_at_10()
    with pytest.raises(RuntimeError):
        car.extend_dwell(1.0)
    car.finish_phase(15.5)
    car.finish_phase(17.5)
    with pytest.raises(ValueError):
        car.extend_dwell(-0.5)


def test_replan_just_after_departure_does_not_offer_the_floor_just_left() -> None:
    for delay in (1e-12, 1e-9, 1e-7):
        car = _car(initial_floor=3)
        car.add_waiting(_P(6, 9))
        car.replan(1.0)
        car.add_waiting(_P(3, 8))
        car.replan(1.0 + delay)
        assert car.state is CarState.MOVING
        assert car.target == 6


def test_double_retarget_in_the_same_instant_while_moving() -> None:
    car = _car()
    car.add_waiting(_P(9, 0))
    car.replan(0.0)
    car.add_waiting(_P(7, 8))
    car.replan(2.0)
    car.add_waiting(_P(5, 6))
    car.replan(2.0)  # same instant, now with speed 2: stopping distance 2 -> 4 or beyond
    assert car.target == 5
    assert car.position(2.0) == pytest.approx(2.0)


def test_retarget_from_a_fractional_origin_arrives_exactly() -> None:
    car = _car()
    car.add_waiting(_P(9, 0))
    car.replan(0.0)
    car.add_waiting(_P(5, 6))
    car.replan(1.3)  # position 0.845, a fractional origin
    end = car.phase_end_s
    assert end is not None
    assert car.position(end) == 5.0
    assert car.velocity(end) == 0.0
    assert car.last_floor(end) == 5


def test_reopening_for_an_opposite_call_turns_the_departure_direction() -> None:
    car = _closing_at_7()  # leaving up with a rider for 9
    car.alight_all_for(9)
    car.add_waiting(_P(7, 2))
    car.finish_phase(20.5)
    assert car.state is CarState.DOORS_OPENING
    assert car.direction is Direction.DOWN


def test_finish_phase_at_another_time_is_an_error() -> None:
    car = _moving_car_to_7_at_10()
    with pytest.raises(ValueError):
        car.finish_phase(15.0)


@pytest.mark.parametrize("seed", range(150))
def test_random_replans_never_fail_and_always_target_a_reachable_floor(seed: int) -> None:
    rng = random.Random(seed)
    car = _car(
        initial_floor=rng.randint(0, 9),
        max_speed_floors_per_s=rng.choice([0.8, 1.0, 2.0, 3.0]),
        acceleration_floors_per_s2=rng.choice([0.3, 0.5, 1.0, 1.5]),
    )
    t = 0.0
    for _ in range(25):
        src, dst = rng.sample(range(10), 2)
        car.add_waiting(_P(src, dst))
        car.replan(t)
        if car.state is CarState.MOVING:
            assert car.phase_end_s is not None
            # Re-plan somewhere inside the trip, sometimes a hair after it began.
            t = rng.choice(
                [car.phase_start_s + 1e-12, rng.uniform(car.phase_start_s, car.phase_end_s)]
            )
            car.replan(t)
            assert car.state is CarState.MOVING
            assert car.route(t)[0] == car.target  # the target is the first planned stop
            assert abs(car.position(car.phase_end_s) - car.target) == 0.0
            car.finish_phase(car.phase_end_s)
            t = car.phase_end_s or t
        # Serve the floor so the lists stay small: everyone here alights or boards.
        while car.state is not CarState.IDLE and car.phase_end_s is not None:
            t = car.phase_end_s
            car.finish_phase(t)
            if car.state is CarState.DOORS_OPEN:
                car.alight_all_for(car.target)
                car.fix_departure_direction()
                for waiting in [w for w in car.assigned_waiting if w.src == car.target]:
                    car.remove_waiting(waiting)
                    car.board(waiting)
            if car.state is CarState.MOVING:
                break


def test_same_inputs_give_the_same_states() -> None:
    def run() -> list[tuple[object, ...]]:
        car = _car()
        out = []
        for t, call in ((0.0, _P(9, 0)), (2.0, _P(7, 8)), (2.5, _P(3, 1))):
            car.add_waiting(call)
            car.replan(t)
            out.append(tuple(car.to_state(t + 0.25).to_contract().items()))
        return out

    assert run() == run()


def test_holding_a_passenger_twice_keeps_one_entry() -> None:
    car = Car(_elevator(), 0)
    passenger = _P(0, 5)
    car.add_waiting(passenger)
    car.hold(passenger)
    car.hold(passenger)
    assert car.no_retry_this_visit == [passenger]
    assert car.route(0.0) == ()  # a held passenger does not make the car stop here
