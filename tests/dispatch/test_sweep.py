"""Tests for the stop-plan estimator (feature 004, T009; spec FR-011 to FR-014, research R2, R3).

Default test elevator: top speed 2.0, acceleration 1.0, doors 1.0 / 1.0, boarding mean 0.5.
``travel_time`` over d floors is then 2.0 (d=1), 4.0 (d=4), 4.5 (d=5), 5.0 (d=6), 6.0 (d=8) and
6.5 (d=9); every expected time below is a multiple of 1/8, so equality is exact.
"""

import pytest
from builders import elevator_spec, make_config

from assignment_3.dispatch.common import Direction
from assignment_3.dispatch.motion import travel_time
from assignment_3.dispatch.sweep import PlannedStop, StopPlan, estimate_plan
from assignment_3.model import Elevator

UP, DOWN, NONE = Direction.UP, Direction.DOWN, Direction.NONE


def _elevator(**kwargs: object) -> Elevator:
    return make_config([elevator_spec("E1", **kwargs)]).building.elevators[0]  # type: ignore[arg-type]


def _floors(plan: StopPlan) -> list[int]:
    return [stop.floor for stop in plan.stops]


def _check_invariants(
    plan: StopPlan,
    riders: list[tuple[int, int]],
    waiting: list[tuple[int, int, int]],
) -> None:
    """The data-model StopPlan invariants."""
    everyone = sorted([s for s, _ in riders] + [s for s, _, _ in waiting])
    dropped = sorted(seq for stop in plan.stops for seq in stop.alighting)
    assert dropped == everyone
    assert [seq for seq, _ in plan.dropoff_s] == everyone
    picked = sorted(seq for stop in plan.stops for seq in stop.boarding)
    assert picked == sorted(s for s, _, _ in waiting)
    moments = [m for stop in plan.stops for m in (stop.arrive_s, stop.open_s, stop.depart_s)]
    assert moments == sorted(moments)
    for stop in plan.stops:
        assert stop.alighting or stop.boarding
    pickup_floor = {s: src for s, src, _ in waiting}
    for stop in plan.stops:
        for seq in stop.boarding:
            assert stop.floor == pickup_floor[seq]
    index = {seq: i for i, stop in enumerate(plan.stops) for seq in stop.boarding}
    for i, stop in enumerate(plan.stops):
        for seq in stop.alighting:
            assert seq not in index or index[seq] < i


def test_one_rider_idle_at_rest() -> None:
    # 0 -> 4: travel 4.0 => arrive 4.0, open 5.0, dwell 0.5 => 5.5, close => depart 6.5.
    plan = estimate_plan(_elevator(), 0, NONE, 0.0, [(0, 4)], [])
    assert plan.stops == (
        PlannedStop(floor=4, arrive_s=4.0, open_s=5.0, depart_s=6.5, alighting=(0,), boarding=()),
    )
    assert plan.dropoff_s == ((0, 5.0),)


def test_empty_inputs_give_empty_plan() -> None:
    plan = estimate_plan(_elevator(), 3, UP, 7.0, [], [])
    assert plan == StopPlan(stops=(), dropoff_s=())


def test_dropoffs_ahead_served_in_sweep_order() -> None:
    # Riders (0 -> 5) and (1 -> 1), car at 0 going up: floor 1 first, then floor 5.
    # Stop 1: arrive 2.0, open 3.0, 3.5, depart 4.5.
    # Stop 5 (d=4): arrive 8.5, open 9.5, depart 11.0.
    riders = [(0, 5), (1, 1)]
    plan = estimate_plan(_elevator(), 0, UP, 0.0, riders, [])
    assert _floors(plan) == [1, 5]
    assert [(s.arrive_s, s.open_s, s.depart_s) for s in plan.stops] == [
        (2.0, 3.0, 4.5),
        (8.5, 9.5, 11.0),
    ]
    assert plan.dropoff_s == ((0, 9.5), (1, 3.0))
    _check_invariants(plan, riders, [])


def test_reverses_only_when_nothing_ahead() -> None:
    # At 5 going up with riders for 9 and 1: 9 first (d=4), then 1 (d=8).
    # Stop 9: arrive 4.0, open 5.0, depart 6.5. Stop 1: arrive 12.5, open 13.5, depart 15.0.
    riders = [(0, 9), (1, 1)]
    plan = estimate_plan(_elevator(), 5, UP, 0.0, riders, [])
    assert _floors(plan) == [9, 1]
    assert [(s.arrive_s, s.open_s, s.depart_s) for s in plan.stops] == [
        (4.0, 5.0, 6.5),
        (12.5, 13.5, 15.0),
    ]
    _check_invariants(plan, riders, [])


def test_reverses_when_nothing_lies_ahead_at_all() -> None:
    # Going up at 5 with only a rider for 1: reverse, d=4 => arrive 4.0, open 5.0, depart 6.5.
    plan = estimate_plan(_elevator(), 5, UP, 0.0, [(0, 1)], [])
    assert _floors(plan) == [1]
    assert plan.stops[0].depart_s == 6.5


def test_same_direction_pickup_ahead_is_a_stop_on_this_pass() -> None:
    # Rider 0 -> 5; waiting seq 1 at 1 going up to 5. Car at 0 going up.
    # Stop 1: arrive 2.0, open 3.0, one boards: 3.5, depart 4.5.
    # Stop 5 (d=4): arrive 8.5, open 9.5, two alight: 10.5, depart 11.5.
    riders, waiting = [(0, 5)], [(1, 1, 5)]
    plan = estimate_plan(_elevator(), 0, UP, 0.0, riders, waiting)
    assert _floors(plan) == [1, 5]
    assert plan.stops[0].boarding == (1,)
    assert plan.stops[1].alighting == (0, 1)
    assert [(s.arrive_s, s.open_s, s.depart_s) for s in plan.stops] == [
        (2.0, 3.0, 4.5),
        (8.5, 9.5, 11.5),
    ]
    assert plan.dropoff_s == ((0, 9.5), (1, 9.5))
    _check_invariants(plan, riders, waiting)


def test_opposite_direction_pickup_is_passed() -> None:
    # Rider 0 -> 5; waiting seq 1 at 1 going down to 0. Car at 0 going up.
    # Stop 5 (d=5): arrive 4.5, open 5.5, depart 7.0. Stop 1 (d=4): arrive 11.0, open 12.0,
    # depart 13.5 (boards). Stop 0 (d=1): arrive 15.5, open 16.5, depart 18.0.
    riders, waiting = [(0, 5)], [(1, 1, 0)]
    plan = estimate_plan(_elevator(), 0, UP, 0.0, riders, waiting)
    assert _floors(plan) == [5, 1, 0]
    assert [(s.arrive_s, s.open_s, s.depart_s) for s in plan.stops] == [
        (4.5, 5.5, 7.0),
        (11.0, 12.0, 13.5),
        (15.5, 16.5, 18.0),
    ]
    assert plan.dropoff_s == ((0, 5.5), (1, 16.5))
    _check_invariants(plan, riders, waiting)


def test_opposite_direction_pickup_is_the_turning_point_only_when_farthest() -> None:
    # Waiting seq 0: 1 -> 0 and seq 1: 5 -> 1, both down. Car at 0 going up, nothing else.
    # The farthest turning point 5 comes first (d=5): arrive 4.5, open 5.5, depart 7.0.
    # Floor 1 (d=4): seq 1 alights and seq 0 boards: arrive 11.0, open 12.0, 13.0, depart 14.0.
    # Floor 0 (d=1): arrive 16.0, open 17.0, 17.5, depart 18.5.
    waiting = [(0, 1, 0), (1, 5, 1)]
    plan = estimate_plan(_elevator(), 0, UP, 0.0, [], waiting)
    assert _floors(plan) == [5, 1, 0]
    assert [(s.arrive_s, s.open_s, s.depart_s) for s in plan.stops] == [
        (4.5, 5.5, 7.0),
        (11.0, 12.0, 14.0),
        (16.0, 17.0, 18.5),
    ]
    assert plan.stops[1].alighting == (1,)
    assert plan.stops[1].boarding == (0,)
    assert plan.dropoff_s == ((0, 17.0), (1, 12.0))
    _check_invariants(plan, [], waiting)


def test_idle_start_goes_to_nearest_stop_first() -> None:
    # At 5 idle, riders 0 -> 0 (d=5) and 1 -> 6 (d=1). Floor 6 first: arrive 2.0, open 3.0,
    # depart 4.5. Then reverse to 0 (d=6, 5.0): arrive 9.5, open 10.5, depart 12.0.
    riders = [(0, 0), (1, 6)]
    plan = estimate_plan(_elevator(), 5, NONE, 0.0, riders, [])
    assert _floors(plan) == [6, 0]
    assert [(s.arrive_s, s.open_s, s.depart_s) for s in plan.stops] == [
        (2.0, 3.0, 4.5),
        (9.5, 10.5, 12.0),
    ]
    _check_invariants(plan, riders, [])


@pytest.mark.parametrize(
    ("riders", "expected"),
    [([(0, 9), (1, 1)], [9, 1]), ([(0, 1), (1, 9)], [1, 9])],
)
def test_idle_tie_between_riders_goes_to_lowest_seq(
    riders: list[tuple[int, int]], expected: list[int]
) -> None:
    # At 5 both 9 and 1 are 4 floors away; the lower-seq rider decides the direction.
    plan = estimate_plan(_elevator(), 5, NONE, 0.0, riders, [])
    assert _floors(plan) == expected
    _check_invariants(plan, riders, [])


def test_idle_tie_between_riders_keeps_the_given_boarding_order() -> None:
    # Riders are taken in the order given (boarding order, as the engine), not re-sorted by seq:
    # seq 1 (for 9) boarded before seq 0 (for 1), so the tie goes up to 9 first.
    riders = [(1, 9), (0, 1)]
    plan = estimate_plan(_elevator(), 5, NONE, 0.0, riders, [])
    assert _floors(plan) == [9, 1]
    assert plan.dropoff_s[0][0] == 0  # drop-offs are still listed by seq
    _check_invariants(plan, riders, [])


def test_idle_tie_between_waiting_passengers_goes_to_lowest_seq() -> None:
    # At 5 waiting seq 0 at 9 (going to 10) and seq 1 at 1 (going to 0) are both 4 away.
    waiting = [(0, 9, 10), (1, 1, 0)]
    plan = estimate_plan(_elevator(), 5, NONE, 0.0, [], waiting)
    assert _floors(plan) == [9, 10, 1, 0]
    _check_invariants(plan, [], waiting)


def test_idle_tie_between_waiting_and_rider_goes_to_the_rider() -> None:
    # At 5 idle: waiting seq 0 at floor 1 (d=4, going down) ties with rider seq 1 for 9 (d=4).
    # Riders come before waiting passengers (as engine/route.py), so the car goes up first.
    # Stop 9 (d=4, 4.0): arrive 4.0, open 5.0, 5.5, depart 6.5.
    # Stop 1 (d=8, 6.0): arrive 12.5, open 13.5, 14.0, depart 15.0.
    # Stop 0 (d=1, 2.0): arrive 17.0, open 18.0, 18.5, depart 19.5.
    riders, waiting = [(1, 9)], [(0, 1, 0)]
    plan = estimate_plan(_elevator(), 5, NONE, 0.0, riders, waiting)
    assert _floors(plan) == [9, 1, 0]
    assert [(s.arrive_s, s.open_s, s.depart_s) for s in plan.stops] == [
        (4.0, 5.0, 6.5),
        (12.5, 13.5, 15.0),
        (17.0, 18.0, 19.5),
    ]
    _check_invariants(plan, riders, waiting)


def test_idle_at_floor_with_waiting_takes_direction_of_the_first() -> None:
    # Idle at 5; waiting seq 0: 5 -> 4 (down) and seq 1: 5 -> 6 (up). Seq 0 decides: down.
    # Stop 5 (d=0): arrive 0.0, open 1.0, 1.5, depart 2.5 (seq 0 boards).
    # Stop 4: arrive 4.5, open 5.5, depart 7.0 (seq 0 alights), then up.
    # Stop 5 again (d=1): arrive 9.0, open 10.0, 10.5, depart 11.5 (seq 1 boards).
    # Stop 6: arrive 13.5, open 14.5, depart 16.0.
    waiting = [(0, 5, 4), (1, 5, 6)]
    plan = estimate_plan(_elevator(), 5, NONE, 0.0, [], waiting)
    assert _floors(plan) == [5, 4, 5, 6]
    assert [(s.arrive_s, s.open_s, s.depart_s) for s in plan.stops] == [
        (0.0, 1.0, 2.5),
        (2.5 + 2.0, 2.5 + 2.0 + 1.0, 7.0),
        (9.0, 10.0, 11.5),
        (13.5, 14.5, 16.0),
    ]
    assert plan.stops[0].boarding == (0,)
    assert plan.stops[2].boarding == (1,)
    _check_invariants(plan, [], waiting)


def test_passenger_at_start_floor_boards_at_first_stop_with_zero_travel() -> None:
    # Start time 2.0, waiting 0 -> 4 at the start floor, car going up.
    # Stop 0: arrive 2.0, open 3.0, 3.5, depart 4.5. Stop 4: arrive 8.5, open 9.5, depart 11.0.
    waiting = [(0, 0, 4)]
    plan = estimate_plan(_elevator(), 0, UP, 2.0, [], waiting)
    assert _floors(plan) == [0, 4]
    assert plan.stops[0] == PlannedStop(
        floor=0, arrive_s=2.0, open_s=3.0, depart_s=4.5, alighting=(), boarding=(0,)
    )
    assert plan.stops[1].depart_s == 11.0
    assert plan.dropoff_s == ((0, 9.5),)
    _check_invariants(plan, [], waiting)


@pytest.mark.parametrize("direction", [UP, NONE])
def test_rider_for_the_start_floor_alights_at_first_stop(direction: Direction) -> None:
    plan = estimate_plan(_elevator(), 3, direction, 0.0, [(0, 3)], [])
    assert plan.stops == (
        PlannedStop(floor=3, arrive_s=0.0, open_s=1.0, depart_s=2.5, alighting=(0,), boarding=()),
    )


def test_dwell_is_mean_times_alighting_plus_boarding() -> None:
    # Three alight at 4: arrive 4.0, open 5.0, dwell 1.5 => 6.5, close => depart 7.5.
    riders = [(0, 4), (1, 4), (2, 4)]
    plan = estimate_plan(_elevator(), 0, UP, 0.0, riders, [])
    assert len(plan.stops) == 1
    assert plan.stops[0].alighting == (0, 1, 2)
    assert plan.stops[0].depart_s == 7.5
    assert plan.dropoff_s == ((0, 5.0), (1, 5.0), (2, 5.0))


def test_dropoff_s_is_ordered_by_seq_even_if_inputs_are_not() -> None:
    plan = estimate_plan(_elevator(), 0, UP, 0.0, [(7, 1), (2, 5)], [])
    assert [seq for seq, _ in plan.dropoff_s] == [2, 7]


@pytest.mark.parametrize(
    ("start", "riders", "waiting"),
    [
        (0, [(0, 3)], []),  # dst 3 is not served
        (0, [], [(0, 3, 4)]),  # src not served
        (0, [], [(0, 2, 3)]),  # dst not served
    ],
)
def test_unserved_floor_raises(
    start: int, riders: list[tuple[int, int]], waiting: list[tuple[int, int, int]]
) -> None:
    elevator = _elevator(floors=[0, 2, 4])
    with pytest.raises(ValueError, match="not served"):
        estimate_plan(elevator, start, NONE, 0.0, riders, waiting)


def test_start_floor_may_be_one_the_elevator_does_not_serve() -> None:
    # ElevatorState.floor is the last floor passed: an express car serving 0, 2, 4 can report 1.
    # Up from 1 to 2 is one floor: travel_time(1) = 2 * sqrt(1 / 1) = 2, doors 1 + 1, dwell 0.
    plan = estimate_plan(_elevator(floors=[0, 2, 4]), 1, UP, 0.0, [(0, 2)], [])
    assert _floors(plan) == [2]
    assert plan.dropoff_s == ((0, 3.0),)


def test_waiting_passenger_must_change_floor() -> None:
    with pytest.raises(ValueError, match="src"):
        estimate_plan(_elevator(), 0, NONE, 0.0, [], [(0, 2, 2)])


def test_same_inputs_give_equal_plans_and_inputs_are_not_changed() -> None:
    riders, waiting = [(0, 7), (3, 2)], [(1, 4, 0), (2, 6, 9)]
    before = (list(riders), list(waiting))
    first = estimate_plan(_elevator(), 3, UP, 1.0, riders, waiting)
    second = estimate_plan(_elevator(), 3, UP, 1.0, riders, waiting)
    assert first == second
    assert (riders, waiting) == before
    _check_invariants(first, riders, waiting)


def test_plan_uses_tuples_and_is_frozen() -> None:
    plan = estimate_plan(_elevator(), 0, UP, 0.0, [(0, 4)], [])
    assert isinstance(plan.stops, tuple)
    assert isinstance(plan.dropoff_s, tuple)
    assert isinstance(plan.stops[0].alighting, tuple)
    assert isinstance(plan.stops[0].boarding, tuple)
    with pytest.raises(AttributeError):
        plan.stops = ()  # type: ignore[misc]


def test_mixed_plans_keep_the_invariants() -> None:
    elevator = _elevator()
    cases: list[tuple[int, Direction, list[tuple[int, int]], list[tuple[int, int, int]]]] = [
        (4, DOWN, [(0, 1), (1, 8)], [(2, 6, 2), (3, 0, 9), (4, 4, 5)]),
        (0, NONE, [], [(0, 3, 7), (1, 7, 3), (2, 3, 0)]),
        (10, UP, [(0, 10), (1, 2)], [(2, 10, 0), (3, 5, 6)]),
        (6, DOWN, [(5, 6)], [(1, 6, 7), (2, 6, 3)]),
    ]
    for start, direction, riders, waiting in cases:
        plan = estimate_plan(elevator, start, direction, 1.0, riders, waiting)
        _check_invariants(plan, riders, waiting)
        assert plan.stops[0].arrive_s >= 1.0


def test_arithmetic_order_with_inexact_numbers() -> None:
    # Pins research R3: t accumulates step by step; open = t + door_open;
    # t = open + mean * float(n); t = t + door_close.
    # With t0 = 7.7, adding the dwell and door_close in any other order, e.g.
    # open + (mean * n + door_close) or (open + door_close) + mean * n, gives other doubles,
    # so the literal values below catch a reordering (they are not a copy of the code).
    v, acc, d_open, d_close, mean, t0 = 1.7, 0.9, 0.3, 0.9, 0.3, 7.7
    elevator = _elevator(speed=v, acceleration=acc, door_open=d_open, door_close=d_close,
                         boarding_mean=mean)  # fmt: skip
    # Car at 0 going up; rider 0 -> 3; waiting seq 1 at 1 going to 3.
    # Stops: 1 (board), 3 (two alight).
    plan = estimate_plan(elevator, 0, UP, t0, [(0, 3)], [(1, 1, 3)])

    t = t0
    t = t + travel_time(float(abs(1 - 0)), v, acc)
    arrive1 = t
    open1 = t + d_open
    t = open1 + mean * float(0 + 1)
    t = t + d_close
    depart1 = t
    t = t + travel_time(float(abs(3 - 1)), v, acc)
    arrive2 = t
    open2 = t + d_open
    t = open2 + mean * float(2 + 0)
    t = t + d_close
    depart2 = t

    assert _floors(plan) == [1, 3]
    assert (plan.stops[0].arrive_s, plan.stops[0].open_s, plan.stops[0].depart_s) == (
        arrive1,
        open1,
        depart1,
    )
    assert (plan.stops[1].arrive_s, plan.stops[1].open_s, plan.stops[1].depart_s) == (
        arrive2,
        open2,
        depart2,
    )
    assert plan.dropoff_s == ((0, open2), (1, open2))
    assert (open1, depart1) == (10.10818510677892, 11.308185106778922)
    assert (open2, depart2) == (14.589609076778641, 16.08960907677864)
