"""Tests for ScanDispatcher (feature 004, T006, FR-009)."""

import pytest
from builders import elevator_spec, make_config, request, state

from assignment_3.dispatch.base import Dispatcher, DispatcherNotConfiguredError
from assignment_3.dispatch.common import ElevatorStatesMismatchError
from assignment_3.dispatch.follower import Follower
from assignment_3.dispatch.scan import ScanDispatcher
from assignment_3.model import DispatcherName, ElevatorState, Response


def _two(ids: tuple[str, str] = ("E1", "E2")) -> ScanDispatcher:
    """A configured dispatcher with two elevators serving 0..10."""
    d = ScanDispatcher()
    d.configure(make_config([elevator_spec(ids[0]), elevator_spec(ids[1])]))
    return d


def test_name_and_protocols() -> None:
    d = ScanDispatcher()
    assert ScanDispatcher.name is DispatcherName.SCAN
    assert isinstance(d, Dispatcher)
    assert isinstance(d, Follower)
    assert d.last_decision() is None


@pytest.mark.parametrize("dst", [8, 1])
def test_moving_toward_src_beats_nearer_idle(dst: int) -> None:
    d = _two()
    states = [state("E1", 2, [9]), state("E2", 4)]
    assert d.assign(request("r1", 0.0, 5, dst), states).elevator_id == "E1"
    decision = d.last_decision()
    assert decision is not None
    assert decision.scores == (("E1", 3.0),)


def test_idle_at_src_loses_to_moving_toward() -> None:
    d = _two()
    states = [state("E1", 5), state("E2", 0, [9])]
    assert d.assign(request("r1", 0.0, 5, 7), states).elevator_id == "E2"


def test_nobody_moving_nearest_wins() -> None:
    d = _two()
    states = [state("E1", 0), state("E2", 4)]
    assert d.assign(request("r1", 0.0, 5, 7), states).elevator_id == "E2"
    decision = d.last_decision()
    assert decision is not None
    assert decision.scores == (("E1", 5.0), ("E2", 1.0))


def test_tie_goes_to_config_order_not_text_order() -> None:
    d = ScanDispatcher()
    d.configure(make_config([elevator_spec("E10"), elevator_spec("E2")]))
    states = [state("E10", 3), state("E2", 7)]
    assert d.assign(request("r1", 0.0, 5, 8), states).elevator_id == "E10"


def test_tie_among_moving_goes_to_config_order() -> None:
    d = _two()
    states = [state("E1", 3, [9]), state("E2", 7, [1])]
    assert d.assign(request("r1", 0.0, 5, 8), states).elevator_id == "E1"


def test_up_at_src_is_not_moving_toward_src() -> None:
    d = _two()
    states = [state("E1", 5, [9]), state("E2", 3)]
    # nobody moving toward 5: nearest is E1 at distance 0
    assert d.assign(request("r1", 0.0, 5, 8), states).elevator_id == "E1"
    decision = d.last_decision()
    assert decision is not None
    assert decision.scores == (("E1", 0.0), ("E2", 2.0))


def test_down_moving_counts_only_when_src_below() -> None:
    d = _two()
    far_down = state("E1", 9, [0])
    idle = state("E2", 4)
    assert d.assign(request("r1", 0.0, 5, 7), [far_down, idle]).elevator_id == "E1"
    # src above the down-moving elevator: not moving toward src
    low_down = state("E1", 3, [0])
    assert d.assign(request("r2", 0.0, 9, 7), [low_down, state("E2", 8)]).elevator_id == "E2"


def test_full_elevators_skipped_then_all_full_fallback() -> None:
    d = ScanDispatcher()
    d.configure(make_config([elevator_spec("E1", max_persons=2), elevator_spec("E2")]))
    full = state("E1", 5, persons=2)
    assert d.assign(request("r1", 0.0, 5, 7), [full, state("E2", 0)]).elevator_id == "E2"
    d.configure(
        make_config([elevator_spec("E1", max_persons=2), elevator_spec("E2", max_persons=1)])
    )
    both = [state("E1", 5, persons=2), state("E2", 0, [9], persons=1)]
    assert d.assign(request("r2", 0.0, 5, 7), both).elevator_id == "E2"


def test_full_elevator_moving_toward_src_loses_to_one_with_room() -> None:
    d = ScanDispatcher()
    d.configure(make_config([elevator_spec("E1", max_persons=2), elevator_spec("E2")]))
    states = [state("E1", 2, [9], persons=2), state("E2", 0)]
    assert d.assign(request("r1", 0.0, 5, 7), states).elevator_id == "E2"


def test_nearest_moving_elevator_wins_over_config_order() -> None:
    d = _two()
    states = [state("E1", 1, [9]), state("E2", 3, [9])]
    assert d.assign(request("r1", 0.0, 5, 8), states).elevator_id == "E2"
    decision = d.last_decision()
    assert decision is not None
    assert decision.scores == (("E1", 4.0), ("E2", 2.0))


def test_no_eligible_elevator_raises() -> None:
    d = ScanDispatcher()
    d.configure(
        make_config([elevator_spec("E1", (0, 4)), elevator_spec("E2", [0, 1, 2])], floors=(0, 10))
    )
    with pytest.raises(ValueError, match=r"r9.*7.*8"):
        d.assign(request("r9", 0.0, 7, 8), [state("E1", 0), state("E2", 0)])


def test_assign_before_configure() -> None:
    with pytest.raises(DispatcherNotConfiguredError):
        ScanDispatcher().assign(request("r1", 0.0, 1, 2), [])


@pytest.mark.parametrize(
    "states",
    [
        [state("E1", 0), state("X", 0)],
        [state("E1", 0), state("E1", 0)],
        [state("E1", 0)],
    ],
)
def test_bad_states(states: list[ElevatorState]) -> None:
    d = _two()
    with pytest.raises(ElevatorStatesMismatchError):
        d.assign(request("r1", 0.0, 1, 2), states)
    with pytest.raises(ElevatorStatesMismatchError):
        d.observe(request("r1", 0.0, 1, 2), states, Response("r1", "E1"))


def test_observe_before_configure() -> None:
    with pytest.raises(DispatcherNotConfiguredError):
        ScanDispatcher().observe(request("r1", 0.0, 1, 2), [], Response("r1", "E1"))


def test_observe_checks_and_keeps_last_decision() -> None:
    d = ScanDispatcher()
    d.configure(make_config([elevator_spec("E1"), elevator_spec("E2", (0, 4))], floors=(0, 10)))
    states = [state("E1", 0), state("E2", 0)]
    d.assign(request("r1", 0.0, 1, 2), states)
    before = d.last_decision()
    with pytest.raises(ValueError, match="request"):
        d.observe(request("r2", 0.0, 1, 2), states, Response("other", "E1"))
    with pytest.raises(ValueError):
        d.observe(request("r2", 0.0, 6, 8), states, Response("r2", "E2"))
    d.observe(request("r2", 0.0, 6, 8), states, Response("r2", "E1"))
    assert d.last_decision() is before


def test_configure_resets_last_decision() -> None:
    d = _two()
    d.assign(request("r1", 0.0, 1, 2), [state("E1", 0), state("E2", 0)])
    assert d.last_decision() is not None
    d.configure(make_config())
    assert d.last_decision() is None
