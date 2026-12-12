"""Rule-8 sweep for the baseline dispatchers (feature 004, T008, SC-001, research R11).

For every ordered floor pair served by at least one elevator of the example building, every
baseline algorithm, and three fleet situations, the answer must name an elevator that stops at
both ``src`` and ``dst`` and must echo the request id.
"""

from collections.abc import Callable
from itertools import product

import pytest
from builders import example_config, request, state

from assignment_3.dispatch import CostInsertionDispatcher, Dispatcher, FcfsDispatcher
from assignment_3.dispatch.scan import ScanDispatcher
from assignment_3.model import Building, Elevator, ElevatorState
from assignment_3.model.rules import response_violations

# One line per algorithm (CostInsertion added by T012).
ALGORITHMS: tuple[tuple[str, Callable[[], Dispatcher]], ...] = (
    ("fcfs", FcfsDispatcher),
    ("scan", ScanDispatcher),
    ("cost", lambda: CostInsertionDispatcher(alpha=1.0)),
)

# The three situations of T008, plus two from its review: "crossing" moves even-indexed
# elevators down from their top floor and odd ones up from their bottom floor (SCAN's DOWN arm
# and the "already passed src" case), and "half_full" fills only the first elevator (the room
# filter drops it while another has room).
VARIANTS = ("idle", "moving", "full", "crossing", "half_full")

_CONFIG = example_config()
_BUILDING: Building = _CONFIG.building


def _pairs() -> tuple[tuple[int, int], ...]:
    """Every ordered floor pair (src != dst) that at least one elevator serves."""
    floors = range(_BUILDING.floors.lowest, _BUILDING.floors.highest + 1)
    return tuple(
        (src, dst)
        for src, dst in product(floors, floors)
        if src != dst and _BUILDING.eligible_elevators(src, dst)
    )


PAIRS = _pairs()


def _moving_queue(index: int, served: tuple[int, ...]) -> tuple[int, ...]:
    """A deterministic queue of served floors; odd-indexed elevators stay idle."""
    if index % 2 == 1:
        return ()
    first = served[(2 + 3 * index) % len(served)]
    second = served[(5 + 7 * index) % len(served)]
    return (first,) if first == second else (first, second)


def _one_state(variant: str, index: int, elevator: Elevator) -> ElevatorState:
    """The state of one elevator in the given fleet situation."""
    served = elevator.floors.values
    if variant == "idle":
        return state(elevator.id, elevator.initial_floor, persons=0, load_kg=0.0)
    if variant == "moving":
        floor = served[(index * 4) % len(served)]
        queue = _moving_queue(index, served)
        return state(elevator.id, floor, queue, persons=1, load_kg=70.0)
    if variant == "crossing":
        top, bottom = served[-1], served[0]
        if index % 2 == 0:
            return state(elevator.id, top, (bottom,), persons=1, load_kg=70.0)
        return state(elevator.id, bottom, (top,), persons=1, load_kg=70.0)
    if variant == "half_full" and index != 0:
        return state(elevator.id, elevator.initial_floor, persons=0, load_kg=0.0)
    return state(
        elevator.id,
        elevator.initial_floor,
        persons=elevator.max_persons,
        load_kg=elevator.max_weight_kg,
    )


def _states(variant: str) -> list[ElevatorState]:
    """One state per configured elevator, in config order."""
    return [_one_state(variant, i, e) for i, e in enumerate(_BUILDING.elevators)]


CASES = [
    pytest.param(factory, variant, src, dst, id=f"{name}-{variant}-{src}-{dst}")
    for (name, factory), variant, (src, dst) in product(ALGORITHMS, VARIANTS, PAIRS)
]


@pytest.mark.parametrize(("factory", "variant", "src", "dst"), CASES)
def test_answer_satisfies_rule_8(
    factory: Callable[[], Dispatcher], variant: str, src: int, dst: int
) -> None:
    """The chosen elevator exists, stops at src and dst, and the request id is echoed."""
    dispatcher = factory()
    dispatcher.configure(_CONFIG)
    asked = request("R1", 10.0, src, dst)
    response = dispatcher.assign(asked, _states(variant))
    assert response_violations(response, asked, _BUILDING) == ()
    assert response.request_id == asked.request_id


def test_sweep_exercises_rule_8() -> None:
    """The pair list is non-empty and includes pairs served by only a subset of elevators."""
    assert PAIRS
    counts = {len(_BUILDING.eligible_elevators(s, d)) for s, d in PAIRS}
    assert min(counts) < len(_BUILDING.elevators)
    assert max(counts) == len(_BUILDING.elevators)


@pytest.mark.parametrize("variant", VARIANTS)
def test_states_are_valid(variant: str) -> None:
    """Each variant lists every elevator once, in config order, on served floors, within limits."""
    states = _states(variant)
    assert [s.elevator_id for s in states] == [e.id for e in _BUILDING.elevators]
    for s, e in zip(states, _BUILDING.elevators, strict=True):
        assert s.persons is not None and s.load_kg is not None
        assert s.persons <= e.max_persons and s.load_kg <= e.max_weight_kg
        assert s.floor in e.floors
        assert all(f in e.floors for f in s.queue)


def test_variants_reach_the_intended_branches() -> None:
    """Moving and crossing fleets have queues; half_full has one full and one empty elevator."""
    assert any(s.queue for s in _states("moving"))
    crossing = _states("crossing")
    assert crossing[0].queue[0] < crossing[0].floor  # moving down
    assert crossing[1].queue[0] > crossing[1].floor  # moving up
    half = _states("half_full")
    assert half[0].persons == _BUILDING.elevators[0].max_persons
    assert half[1].persons == 0
