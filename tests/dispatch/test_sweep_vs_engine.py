"""Cross-check of the dispatch stop estimator against the engine route planner (T013, SC-004).

Each scenario is plain data (stopped or idle car) fed to both ``estimate_plan`` and
``plan_route``; the estimator's stop floors must equal the engine's planned queue. Riders are
given in boarding order to both; waiting passengers in seq order, the engine's call order.
The engine is imported only here, so the dispatch package itself stays free of engine imports
(see test_layering).
"""

from dataclasses import dataclass

import pytest
from builders import elevator_spec, make_config

from assignment_3.dispatch.common import Direction
from assignment_3.dispatch.sweep import estimate_plan
from assignment_3.model import Elevator

route = pytest.importorskip(
    "assignment_3.engine.route",
    reason="engine route planner (Track A) is not importable",
    exc_type=ImportError,
)
engine_api = pytest.importorskip(
    "assignment_3.engine.api",
    reason="engine api (Track A) is not importable",
    exc_type=ImportError,
)


@dataclass(frozen=True)
class Scenario:
    """A car at rest: floor, direction, riders ``(seq, dst)``, waiting ``(seq, src, dst)``."""

    name: str
    floor: int
    direction: str  # "up", "down" or "none"
    riders: tuple[tuple[int, int], ...] = ()
    waiting: tuple[tuple[int, int, int], ...] = ()
    floors: tuple[int, int] | list[int] = (0, 10)


def _elevator(floors: tuple[int, int] | list[int]) -> Elevator:
    config = make_config([elevator_spec("E1", floors)])
    return config.building.elevators[0]


def _estimator_stops(scenario: Scenario) -> tuple[int, ...]:
    plan = estimate_plan(
        _elevator(scenario.floors),
        scenario.floor,
        Direction(scenario.direction),
        0.0,
        scenario.riders,
        sorted(scenario.waiting),
    )
    return tuple(stop.floor for stop in plan.stops)


def _engine_stops(scenario: Scenario) -> tuple[int, ...]:
    riders = [dst for _, dst in scenario.riders]  # boarding order, as given
    calls = [route.Call(src, dst) for _, src, dst in sorted(scenario.waiting)]
    return route.plan_route(
        float(scenario.floor), engine_api.Direction(scenario.direction), riders, calls
    )


AGREEING = [
    Scenario("one rider", 0, "up", riders=((0, 5),)),
    Scenario("riders ahead in sweep order", 0, "up", riders=((0, 7), (1, 3), (2, 5))),
    Scenario("reversal when nothing ahead", 5, "up", riders=((0, 2), (1, 3))),
    Scenario("same-direction pickup ahead", 0, "up", riders=((0, 8),), waiting=((1, 3, 6),)),
    Scenario("farthest opposite turning point", 0, "up", waiting=((0, 4, 2), (1, 7, 1), (2, 5, 0))),
    Scenario("opposite pickup passed", 6, "up", riders=((0, 9),), waiting=((1, 3, 1),)),
    Scenario("idle nearest stop first", 5, "none", riders=((0, 8), (1, 4))),
    Scenario("idle nearest waiting source", 5, "none", waiting=((0, 2, 8), (1, 7, 3))),
    Scenario("idle with waiting passengers here", 5, "none", waiting=((0, 5, 2), (1, 5, 9))),
    Scenario("src equals start floor going up", 3, "up", waiting=((0, 3, 7),)),
    Scenario("src equals start floor going down", 6, "down", waiting=((0, 6, 2),)),
    Scenario(
        "subset of floors",
        0,
        "up",
        riders=((0, 6),),
        waiting=((1, 2, 8), (2, 4, 0)),
        floors=[0, 2, 4, 6, 8],
    ),
    Scenario(
        "passengers sharing floors",
        0,
        "up",
        riders=((0, 5), (1, 5)),
        waiting=((2, 5, 9), (3, 2, 5)),
    ),
    # Idle ties (both stops 4 floors away): riders first, then waiting, each in seq order.
    Scenario("idle tie rider beats waiting", 5, "none", riders=((1, 9),), waiting=((0, 1, 0),)),
    Scenario("idle tie between riders", 5, "none", riders=((0, 1), (1, 9))),
    Scenario("idle tie riders in boarding order", 5, "none", riders=((1, 9), (0, 1))),
    Scenario("idle tie between waiting", 5, "none", waiting=((0, 9, 10), (1, 1, 0))),
    Scenario(
        "idle tie later rider beats earlier waiting",
        5,
        "none",
        riders=((2, 1),),
        waiting=((0, 9, 10), (1, 1, 0)),
    ),
]


def test_scenario_count_meets_requirement() -> None:
    """At least ten agreeing scenarios are covered."""
    assert len(AGREEING) >= 10


@pytest.mark.parametrize("scenario", AGREEING, ids=lambda s: s.name)
def test_estimator_stops_equal_engine_queue(scenario: Scenario) -> None:
    """The estimator's stop floors equal the engine's planned queue."""
    expected = _engine_stops(scenario)
    assert expected  # a scenario with no stops would prove nothing
    assert _estimator_stops(scenario) == expected
