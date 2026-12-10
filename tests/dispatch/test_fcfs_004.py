"""Tests for the final FCFS dispatcher (feature 004, T005, FR-008, research R3 and R4).

Builders use speed 2, acceleration 1 and doors of 1 s each, so a trip of d floors takes
``d / 2 + 2`` when d >= 4 and ``2 * sqrt(d)`` otherwise.
"""

import pytest
from builders import elevator_spec, make_config, request, state

from assignment_3.dispatch.base import Dispatcher, DispatcherNotConfiguredError
from assignment_3.dispatch.common import ElevatorStatesMismatchError
from assignment_3.dispatch.fcfs import FcfsDispatcher
from assignment_3.dispatch.follower import Follower
from assignment_3.dispatch.motion import travel_time
from assignment_3.model import ElevatorState, Response


def _configured(*ids: str) -> FcfsDispatcher:
    """A configured dispatcher whose elevators (all floors 0..10) are listed in ``ids`` order."""
    dispatcher = FcfsDispatcher()
    dispatcher.configure(make_config([elevator_spec(i, (0, 10)) for i in ids]))
    return dispatcher


def test_idle_elevator_beats_one_with_a_planned_stop() -> None:
    dispatcher = _configured("E1", "E2")
    states = [state("E1", 0, queue=[5], time_s=10.0), state("E2", 0, time_s=10.0)]
    response = dispatcher.assign(request("r1", 10.0, 3, 7), states)
    assert response == Response("r1", "E2")
    decision = dispatcher.last_decision()
    assert decision is not None
    assert decision.chosen == "E2"
    assert dict(decision.scores)["E2"] == 10.0
    assert not decision.near_tie


def test_equal_free_times_go_to_config_order_and_flag_a_near_tie() -> None:
    dispatcher = _configured("E10", "E2")
    states = [state("E2", 0), state("E10", 0)]
    assert dispatcher.assign(request("r1", 0.0, 3, 7), states).elevator_id == "E10"
    decision = dispatcher.last_decision()
    assert decision is not None
    assert decision.near_tie
    assert [eid for eid, _ in decision.scores] == ["E10", "E2"]


def test_free_time_accumulates_step_by_step_in_r3_order() -> None:
    dispatcher = _configured("E1")
    dispatcher.assign(request("r1", 10.0, 3, 7), [state("E1", 0, queue=[4, 9], time_s=10.0)])
    decision = dispatcher.last_decision()
    assert decision is not None
    expected = 10.0
    for a, b in ((0, 4), (4, 9)):
        expected = expected + travel_time(float(abs(b - a)), 2.0, 1.0)
        expected = expected + 1.0
        expected = expected + 1.0
    assert decision.scores == (("E1", expected),)
    # Hand worked: 0->4 is 4/2+2 = 4, doors 2 -> 16; 4->9 is 5/2+2 = 4.5, doors 2 -> 22.5.
    assert expected == pytest.approx(22.5)


def test_free_time_order_is_bit_exact_for_inexact_numbers() -> None:
    # With these values, adding the doors first (trip + (open + close)) gives a different
    # double (14.7718954248366), so this pins the R3 order for the C++ port.
    dispatcher = FcfsDispatcher()
    dispatcher.configure(
        make_config(
            [
                elevator_spec(
                    "E1", (0, 10), speed=1.7, acceleration=0.9, door_open=0.3, door_close=0.9
                )
            ]
        )
    )
    dispatcher.assign(request("r1", 3.3, 3, 7), [state("E1", 0, queue=[4, 9], time_s=3.3)])
    decision = dispatcher.last_decision()
    assert decision is not None
    assert decision.scores == (("E1", 14.771895424836602),)


def test_scores_list_every_candidate_in_config_order() -> None:
    dispatcher = _configured("A", "B", "C")
    states = [state("C", 0), state("B", 0, queue=[2]), state("A", 0, queue=[1])]
    dispatcher.assign(request("r1", 0.0, 3, 7), states)
    decision = dispatcher.last_decision()
    assert decision is not None
    assert [eid for eid, _ in decision.scores] == ["A", "B", "C"]
    assert decision.chosen == "C"


def test_full_elevator_is_left_out_of_the_scores() -> None:
    dispatcher = _configured("A", "B")
    dispatcher.assign(
        request("r1", 0.0, 3, 7), [state("A", 0, persons=8), state("B", 0, queue=[9])]
    )
    decision = dispatcher.last_decision()
    assert decision is not None
    assert [eid for eid, _ in decision.scores] == ["B"]


@pytest.mark.parametrize(
    "states",
    [
        [state("A", 0), state("B", 0), state("Z", 0)],
        [state("A", 0), state("A", 0), state("B", 0)],
        [state("A", 0)],
    ],
    ids=["unknown", "duplicate", "missing"],
)
def test_bad_states_raise_a_mismatch_error(states: list[ElevatorState]) -> None:
    dispatcher = _configured("A", "B")
    with pytest.raises(ElevatorStatesMismatchError):
        dispatcher.assign(request("r1", 0.0, 3, 7), states)
    with pytest.raises(ElevatorStatesMismatchError):
        dispatcher.observe(request("r1", 0.0, 3, 7), states, Response("r1", "A"))


def test_no_eligible_elevator_names_request_and_floors() -> None:
    dispatcher = FcfsDispatcher()
    dispatcher.configure(make_config([elevator_spec("A", [0, 10])], floors=(0, 10)))
    with pytest.raises(ValueError, match=r"(?=.*r1)(?=.*\b3\b)(?=.*\b7\b)"):
        dispatcher.assign(request("r1", 0.0, 3, 7), [state("A", 0)])


def test_assign_before_configure_raises() -> None:
    with pytest.raises(DispatcherNotConfiguredError):
        FcfsDispatcher().assign(request("r1", 0.0, 3, 7), [state("A", 0)])


def test_observe_before_configure_raises() -> None:
    with pytest.raises(DispatcherNotConfiguredError):
        FcfsDispatcher().observe(request("r1", 0.0, 3, 7), [state("A", 0)], Response("r1", "A"))


def test_observe_rejects_a_response_for_another_request() -> None:
    dispatcher = _configured("A")
    with pytest.raises(ValueError, match="r1"):
        dispatcher.observe(request("r1", 0.0, 3, 7), [state("A", 0)], Response("r2", "A"))


def test_observe_rejects_an_elevator_that_breaks_rule_8() -> None:
    dispatcher = FcfsDispatcher()
    dispatcher.configure(
        make_config([elevator_spec("A", (0, 10)), elevator_spec("B", [0, 10])], floors=(0, 10))
    )
    states = [state("A", 0), state("B", 0)]
    with pytest.raises(ValueError, match="B"):
        dispatcher.observe(request("r1", 0.0, 3, 7), states, Response("r1", "B"))


def test_observe_rejects_an_unknown_elevator() -> None:
    dispatcher = _configured("A")
    with pytest.raises(ValueError, match="Z"):
        dispatcher.observe(request("r1", 0.0, 3, 7), [state("A", 0)], Response("r1", "Z"))


def test_observe_accepts_a_valid_response_and_keeps_last_decision() -> None:
    dispatcher = _configured("A", "B")
    states = [state("A", 0), state("B", 0)]
    assert dispatcher.last_decision() is None
    dispatcher.observe(request("r1", 0.0, 3, 7), states, Response("r1", "B"))
    assert dispatcher.last_decision() is None
    dispatcher.assign(request("r2", 1.0, 3, 7), states)
    before = dispatcher.last_decision()
    assert before is not None
    dispatcher.observe(request("r3", 2.0, 3, 7), states, Response("r3", "B"))
    assert dispatcher.last_decision() is before


def test_configure_resets_last_decision() -> None:
    dispatcher = _configured("A")
    dispatcher.assign(request("r1", 0.0, 3, 7), [state("A", 0)])
    assert dispatcher.last_decision() is not None
    dispatcher.configure(make_config([elevator_spec("A", (0, 10))]))
    assert dispatcher.last_decision() is None


def test_is_a_follower_and_a_dispatcher() -> None:
    assert isinstance(FcfsDispatcher(), Follower)
    assert isinstance(FcfsDispatcher(), Dispatcher)
