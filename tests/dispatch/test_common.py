"""Tests for the common dispatch rules (feature 004, T003; FR-002 to FR-007, research R4)."""

import dataclasses
import math

import pytest
from builders import elevator_spec, make_config, request, state

from assignment_3.dispatch.common import (
    NEAR_TIE_REL,
    Candidate,
    Decision,
    Direction,
    ElevatorStatesMismatchError,
    candidates,
    direction,
    has_room,
    index_states,
    make_decision,
    pick_min,
)
from assignment_3.model import ElevatorState


def _config():
    return make_config([elevator_spec("E10"), elevator_spec("E2"), elevator_spec("E3")])


def test_direction_values() -> None:
    assert (Direction.UP, Direction.DOWN, Direction.NONE) == ("up", "down", "none")


def test_index_states_returns_config_order_when_shuffled() -> None:
    cfg = _config()
    shuffled = [state("E3", 1), state("E10", 2), state("E2", 3)]
    result = index_states(cfg, shuffled)
    assert [s.elevator_id for s in result] == ["E10", "E2", "E3"]


@pytest.mark.parametrize(
    ("states", "bad_id"),
    [
        ([state("E10", 0), state("E2", 0), state("E3", 0), state("E99", 0)], "E99"),
        ([state("E10", 0), state("E2", 0), state("E2", 1), state("E3", 0)], "E2"),
        ([state("E10", 0), state("E2", 0)], "E3"),
    ],
    ids=["unknown", "duplicate", "missing"],
)
def test_index_states_mismatch_names_id(states: list[ElevatorState], bad_id: str) -> None:
    with pytest.raises(ElevatorStatesMismatchError, match=bad_id):
        index_states(_config(), states)


def test_mismatch_error_is_value_error() -> None:
    assert issubclass(ElevatorStatesMismatchError, ValueError)


def test_has_room_cases() -> None:
    elev = make_config(
        [elevator_spec("E1", max_persons=4, max_weight_kg=400.0)]
    ).building.elevators[0]
    assert not has_room(elev, state("E1", 0, persons=4, load_kg=10.0))
    assert not has_room(elev, state("E1", 0, persons=1, load_kg=400.0))
    assert has_room(elev, state("E1", 0, persons=3, load_kg=399.0))
    assert has_room(elev, ElevatorState("E1", 0.0, 0, ()))
    assert has_room(elev, ElevatorState("E1", 0.0, 0, (), persons=3))
    assert has_room(elev, ElevatorState("E1", 0.0, 0, (), load_kg=399.0))
    assert not has_room(elev, ElevatorState("E1", 0.0, 0, (), persons=4))


@pytest.mark.parametrize(
    ("queue", "expected"),
    [
        ((), Direction.NONE),
        ((5,), Direction.NONE),
        ((5, 5), Direction.NONE),
        ((5, 8), Direction.UP),
        ((4, 10), Direction.DOWN),
        ((5, 5, 2), Direction.DOWN),
    ],
)
def test_direction(queue: tuple[int, ...], expected: Direction) -> None:
    assert direction(state("E1", 5, queue)) is expected


def test_candidates_eligibility_and_config_order() -> None:
    cfg = make_config(
        [
            elevator_spec("E10", (0, 10)),
            elevator_spec("E2", (0, 4)),
            elevator_spec("E3", [0, 6, 9]),
            elevator_spec("E4", (0, 10)),
        ]
    )
    states = [state(e.id, 0) for e in cfg.building.elevators]
    result = candidates(cfg, request("r", 0.0, 0, 9), states)
    assert [c.elevator.id for c in result] == ["E10", "E3", "E4"]
    assert [c.index for c in result] == [0, 2, 3]
    assert [c.state.elevator_id for c in result] == ["E10", "E3", "E4"]
    assert all(isinstance(c, Candidate) for c in result)


def test_candidates_keeps_e10_before_e2() -> None:
    cfg = _config()
    states = [state("E2", 0), state("E3", 0), state("E10", 0)]
    result = candidates(cfg, request("r", 0.0, 0, 5), states)
    assert [c.elevator.id for c in result] == ["E10", "E2", "E3"]


def test_candidates_drops_full_when_another_has_room() -> None:
    cfg = _config()
    states = [state("E10", 0, persons=8), state("E2", 0), state("E3", 0, load_kg=640.0)]
    result = candidates(cfg, request("r", 0.0, 0, 5), states)
    assert [c.elevator.id for c in result] == ["E2"]


def test_candidates_all_full_returns_every_eligible() -> None:
    cfg = _config()
    states = [state("E10", 0, persons=8), state("E2", 0, persons=8), state("E3", 0, load_kg=640.0)]
    result = candidates(cfg, request("r", 0.0, 0, 5), states)
    assert [c.elevator.id for c in result] == ["E10", "E2", "E3"]


def test_candidates_full_ineligible_does_not_count() -> None:
    cfg = make_config([elevator_spec("E1", (0, 3)), elevator_spec("E2", (0, 10))])
    states = [state("E1", 0), state("E2", 0, persons=8)]
    result = candidates(cfg, request("r", 0.0, 0, 8), states)
    assert [c.elevator.id for c in result] == ["E2"]


def test_candidates_none_serve_returns_empty_tuple() -> None:
    cfg = make_config([elevator_spec("E1", (0, 3)), elevator_spec("E2", (0, 4))])
    states = [state("E1", 0), state("E2", 0)]
    assert candidates(cfg, request("r", 0.0, 0, 8), states) == ()


def test_candidates_raises_on_mismatched_states() -> None:
    cfg = _config()
    with pytest.raises(ElevatorStatesMismatchError, match="E3"):
        candidates(cfg, request("r", 0.0, 0, 5), [state("E10", 0), state("E2", 0)])


def test_pick_min_first_on_tie() -> None:
    items = [("E10", 3.0), ("E2", 3.0), ("E3", 4.0)]
    assert pick_min(items, key=lambda x: x[1]) == ("E10", 3.0)


def test_pick_min_smallest_and_empty() -> None:
    assert pick_min([5, 2, 9, 2], key=lambda x: x) == 2
    with pytest.raises(ValueError, match="empty"):
        pick_min([], key=lambda x: x)


def test_make_decision_one_score() -> None:
    d = make_decision("r1", "E1", [("E1", 4.0)])
    assert (d.best, d.second, d.relative_gap, d.near_tie) == (4.0, None, None, False)
    assert d.scores == (("E1", 4.0),)
    assert (d.request_id, d.chosen) == ("r1", "E1")


def test_make_decision_exact_tie() -> None:
    d = make_decision("r", "E10", [("E10", 10.0), ("E2", 10.0)])
    assert (d.best, d.second, d.relative_gap, d.near_tie) == (10.0, 10.0, 0.0, True)


def test_make_decision_near_tie_tiny_gap() -> None:
    d = make_decision("r", "E1", [("E1", 10.0), ("E2", 10.0 + 1e-12)])
    assert d.near_tie
    assert d.relative_gap is not None and 0.0 < d.relative_gap < NEAR_TIE_REL


def test_make_decision_clear_gap() -> None:
    d = make_decision("r", "E1", [("E1", 10.0), ("E2", 10.5)])
    assert not d.near_tie
    assert d.relative_gap == (10.5 - 10.0) / 10.5


def test_make_decision_zero_scores() -> None:
    d = make_decision("r", "E1", [("E1", 0.0), ("E2", 0.0)])
    assert d.relative_gap == 0.0
    assert d.near_tie


def test_make_decision_negative_scores() -> None:
    d = make_decision("r", "E2", [("E1", -1.0), ("E2", -3.0), ("E3", 5.0)])
    assert (d.best, d.second) == (-3.0, -1.0)
    assert d.relative_gap == (-1.0 - -3.0) / 3.0
    assert d.scores == (("E1", -1.0), ("E2", -3.0), ("E3", 5.0))


def test_make_decision_keeps_config_order_and_second_smallest() -> None:
    d = make_decision("r", "E3", [("E1", 9.0), ("E2", 7.0), ("E3", 2.0)])
    assert [e for e, _ in d.scores] == ["E1", "E2", "E3"]
    assert (d.best, d.second) == (2.0, 7.0)


def test_make_decision_rejects_empty_and_unknown_chosen() -> None:
    with pytest.raises(ValueError, match="scores"):
        make_decision("r", "E1", [])
    with pytest.raises(ValueError, match="E9"):
        make_decision("r", "E9", [("E1", 1.0)])


def test_near_tie_constant() -> None:
    assert NEAR_TIE_REL == 1e-9


def test_value_types_are_frozen() -> None:
    d = make_decision("r", "E1", [("E1", 1.0)])
    with pytest.raises(dataclasses.FrozenInstanceError):
        d.best = 2.0  # type: ignore[misc]
    assert isinstance(d, Decision)
    cfg = make_config()
    cand = candidates(cfg, request("r", 0.0, 0, 5), [state("E1", 0), state("E2", 0)])[0]
    with pytest.raises(dataclasses.FrozenInstanceError):
        cand.index = 5  # type: ignore[misc]
    assert not hasattr(d, "__dict__")
    assert not hasattr(cand, "__dict__")


def test_make_decision_chosen_need_not_be_best() -> None:
    d = make_decision("r", "E3", [("E1", 1.0), ("E2", 2.0), ("E3", 9.0)])
    assert d.chosen == "E3"
    assert (d.best, d.second) == (1.0, 2.0)


@pytest.mark.parametrize("bad", [math.inf, -math.inf, math.nan])
def test_make_decision_rejects_non_finite_scores(bad: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        make_decision("r", "E1", [("E1", 1.0), ("E2", bad)])


def test_iterables_accepted_as_generators() -> None:
    cfg = _config()
    shuffled = [state("E3", 1), state("E10", 2), state("E2", 3)]
    assert [s.elevator_id for s in index_states(cfg, (s for s in shuffled))] == ["E10", "E2", "E3"]
    result = candidates(cfg, request("r", 0.0, 0, 5), (s for s in shuffled))
    assert [c.elevator.id for c in result] == ["E10", "E2", "E3"]
    assert pick_min((x for x in [("E10", 1.0), ("E2", 1.0)]), key=lambda x: x[1]) == ("E10", 1.0)
