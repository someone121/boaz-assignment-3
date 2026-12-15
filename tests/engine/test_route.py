"""Tests for the collective-sweep route planner (T007, FR-006 to FR-008, research R5)."""

import math
import random

import pytest

from assignment_3.engine.api import Direction
from assignment_3.engine.route import Call, departure_direction, plan_route

UP, DOWN, NONE = Direction.UP, Direction.DOWN, Direction.NONE


# --- Call -----------------------------------------------------------------------------------


def test_call_direction() -> None:
    assert Call(2, 7).direction is UP
    assert Call(7, 2).direction is DOWN


def test_call_with_equal_floors_is_rejected() -> None:
    with pytest.raises(ValueError):
        Call(3, 3)


# --- plan_route: sweeps ---------------------------------------------------------------------


def test_empty_plan_is_empty() -> None:
    assert plan_route(4, NONE, (), ()) == ()


def test_drop_offs_ahead_are_served_in_sweep_order() -> None:
    assert plan_route(0, UP, (7, 3, 5), ()) == (3, 5, 7)
    assert plan_route(9, DOWN, (2, 6, 4), ()) == (6, 4, 2)


def test_same_direction_pickup_ahead_is_a_stop_on_this_pass() -> None:
    assert plan_route(0, UP, (8,), (Call(4, 6),)) == (4, 6, 8)


def test_opposite_pickup_is_passed_and_served_on_the_way_back() -> None:
    assert plan_route(0, UP, (8,), (Call(5, 2),)) == (8, 5, 2)


def test_farthest_opposite_pickup_is_the_turning_point() -> None:
    # Nothing else lies beyond 9, so the car goes up to 9 and turns there.
    assert plan_route(0, UP, (8,), (Call(5, 2), Call(9, 1))) == (8, 9, 5, 2, 1)


def test_car_reverses_only_when_nothing_is_ahead() -> None:
    assert plan_route(5, UP, (8,), (Call(2, 0),)) == (8, 2, 0)
    # A same-direction call behind the car waits for the next upward pass.
    assert plan_route(5, UP, (8,), (Call(3, 6),)) == (8, 3, 6)


def test_idle_car_goes_to_its_nearest_stop() -> None:
    assert plan_route(5, NONE, (), (Call(3, 1), Call(8, 9))) == (3, 1, 8, 9)


def test_idle_car_tie_goes_to_the_passenger_assigned_first() -> None:
    assert plan_route(5, NONE, (), (Call(7, 9), Call(3, 1))) == (7, 9, 3, 1)
    assert plan_route(5, NONE, (), (Call(3, 1), Call(7, 9))) == (3, 1, 7, 9)


def test_idle_car_at_the_floor_takes_the_first_waiting_passenger_s_direction() -> None:
    assert plan_route(5, NONE, (), (Call(5, 2), Call(5, 9))) == (5, 2, 5, 9)
    assert plan_route(5, NONE, (), (Call(5, 9), Call(5, 2))) == (5, 9, 5, 2)


def test_stopped_car_reopens_for_a_same_direction_call_at_its_floor() -> None:
    # Doors closing at 5, leaving up: a new up-call at 5 is the first stop.
    assert plan_route(5, UP, (8,), (Call(5, 7),)) == (5, 7, 8)


def test_stopped_car_serves_an_opposite_call_at_its_floor_after_turning() -> None:
    assert plan_route(5, UP, (), (Call(5, 2),)) == (5, 2)
    assert plan_route(5, UP, (8,), (Call(5, 2),)) == (8, 5, 2)


def test_rider_for_the_current_floor_is_a_stop_here() -> None:
    assert plan_route(4, UP, (4, 6), ()) == (4, 6)
    assert plan_route(5, NONE, (5,), ()) == (5,)


def test_duplicate_calls_board_together() -> None:
    assert plan_route(0, NONE, (), (Call(3, 6), Call(3, 6))) == (3, 6)


def test_up_call_here_boards_before_an_earlier_down_call_here_when_leaving_up() -> None:
    # Doors open at 5, leaving up: the down-call (assigned first) waits for the return.
    assert plan_route(5, UP, (), (Call(5, 1), Call(5, 9))) == (5, 9, 5, 1)


# --- plan_route: moving cars and the stopping distance --------------------------------------


def test_floor_inside_the_stopping_distance_is_not_offered_while_moving() -> None:
    # Moving up at 3.6 and cannot stop before 5: the up-call at 4 waits for the next pass.
    assert plan_route(3.6, UP, (9,), (Call(4, 8),), reachable=5) == (9, 4, 8)


def test_the_reachable_floor_itself_is_offered() -> None:
    assert plan_route(3.6, UP, (9,), (Call(5, 8),), reachable=5) == (5, 8, 9)


def test_moving_down_uses_the_reachable_floor_too() -> None:
    # The down-call at 6 is already behind the car, so it is served after the next turn.
    assert plan_route(6.4, DOWN, (0,), (Call(6, 2), Call(4, 1)), reachable=4) == (4, 1, 0, 6, 2)


@pytest.mark.parametrize(
    ("position", "riders", "calls", "reachable"),
    [(1.3, (1,), (), 2), (3.6, (), (Call(4, 8),), 5), (6.4, (7,), (), 5)],
)
def test_moving_car_needs_a_stop_at_or_beyond_its_reachable_floor(
    position: float, riders: tuple[int, ...], calls: tuple[Call, ...], reachable: int
) -> None:
    # The car is always heading to a reachable planned stop; anything else is a caller bug.
    direction = UP if reachable > position else DOWN
    with pytest.raises(ValueError, match="reachable"):
        plan_route(position, direction, riders, calls, reachable=reachable)


@pytest.mark.parametrize("position", [math.inf, math.nan])
def test_non_finite_position_is_rejected(position: float) -> None:
    with pytest.raises(ValueError):
        plan_route(position, UP, (9,), ())


def test_moving_car_needs_a_direction() -> None:
    with pytest.raises(ValueError):
        plan_route(3.5, NONE, (9,), (), reachable=5)


def test_stopped_car_must_be_at_a_floor() -> None:
    with pytest.raises(ValueError):
        plan_route(3.5, UP, (9,), ())


def test_reachable_floor_must_lie_ahead() -> None:
    with pytest.raises(ValueError):
        plan_route(3.6, UP, (9,), (), reachable=3)


# --- departure_direction --------------------------------------------------------------------


def test_departure_keeps_direction_while_stops_lie_ahead() -> None:
    assert departure_direction(5, UP, (8,), (Call(2, 0),)) is UP


def test_departure_counts_a_same_direction_call_here_as_ahead() -> None:
    assert departure_direction(5, UP, (), (Call(5, 9), Call(2, 0))) is UP


def test_departure_reverses_when_only_stops_behind() -> None:
    assert departure_direction(5, UP, (2,), ()) is DOWN
    assert departure_direction(5, UP, (), (Call(5, 1),)) is DOWN


def test_departure_is_none_with_nothing_planned() -> None:
    assert departure_direction(5, UP, (), ()) is NONE
    assert departure_direction(5, NONE, (), ()) is NONE


def test_idle_departure_uses_first_waiting_here_then_nearest_stop() -> None:
    assert departure_direction(5, NONE, (), (Call(5, 1), Call(5, 9))) is DOWN
    assert departure_direction(5, NONE, (), (Call(7, 9), Call(4, 9))) is DOWN


# --- properties -----------------------------------------------------------------------------


def _random_case(rng: random.Random) -> tuple[int, Direction, tuple[int, ...], tuple[Call, ...]]:
    floor = rng.randint(0, 12)
    direction = rng.choice([UP, DOWN, NONE])
    riders = tuple(rng.randint(0, 12) for _ in range(rng.randint(0, 4)))
    calls = []
    for _ in range(rng.randint(0, 5)):
        src, dst = rng.sample(range(13), 2)
        calls.append(Call(src, dst))
    return floor, direction, riders, tuple(calls)


def _sign(value: float) -> int:
    return (value > 0) - (value < 0)


def _assert_sweep_invariants(
    route: tuple[int, ...], riders: tuple[int, ...], calls: tuple[Call, ...]
) -> None:
    assert all(a != b for a, b in zip(route, route[1:], strict=False))
    for rider in riders:
        assert rider in route
    for call in calls:
        # Some visit to the source leaves in the passenger's direction (FR-006), and the
        # destination is visited after it.
        want = 1 if call.direction is UP else -1
        boardings = [
            i
            for i, floor in enumerate(route[:-1])
            if floor == call.src and _sign(route[i + 1] - floor) == want
        ]
        assert boardings, (route, call)
        assert call.dst in route[boardings[0] + 1 :], (route, call)


@pytest.mark.parametrize("seed", range(300))
def test_stopped_car_route_serves_everyone_in_their_direction(seed: int) -> None:
    floor, direction, riders, calls = _random_case(random.Random(seed))
    route = plan_route(floor, direction, riders, calls)
    _assert_sweep_invariants(route, riders, calls)
    assert plan_route(floor, direction, riders, calls) == route  # pure: same inputs, same list


@pytest.mark.parametrize("seed", range(300))
def test_moving_car_route_starts_reachable_and_serves_everyone(seed: int) -> None:
    rng = random.Random(seed)
    _, _, riders, calls = _random_case(rng)
    direction = rng.choice([UP, DOWN])
    position = rng.uniform(1.0, 11.0)
    step = 1 if direction is UP else -1
    nearest = math.ceil(position) if direction is UP else math.floor(position)
    reachable = nearest + step * rng.randint(0, 2)
    ahead = [f for f in [*riders, *(c.src for c in calls)] if step * (f - reachable) >= 0]
    if not ahead:
        with pytest.raises(ValueError):
            plan_route(position, direction, riders, calls, reachable=reachable)
        return
    route = plan_route(position, direction, riders, calls, reachable=reachable)
    assert step * (route[0] - reachable) >= 0  # the first stop is one the car can still make
    _assert_sweep_invariants(route, riders, calls)


def test_inputs_are_not_mutated() -> None:
    riders = [7, 3]
    calls = [Call(4, 6)]
    plan_route(0, UP, riders, calls)
    assert riders == [7, 3]
    assert calls == [Call(4, 6)]
