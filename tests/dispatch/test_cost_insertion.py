"""Tests for CostInsertionDispatcher (feature 004, T011, FR-010 to FR-017).

Defaults of ``builders``: speed 2, acceleration 1, doors 1 s + 1 s, mean boarding 0.5 s.
``travel_time`` is then exact for a distance of 1 (2.0 s), 4 (4.0 s), 5 (4.5 s), 8 (6.0 s):
``d/2 + 2`` from a distance of 4 on, ``2*sqrt(d)`` below. Every input is a multiple of 1/8.
"""

import math
from typing import Any, Final

import pytest
from builders import elevator_spec, make_config, request, state

from assignment_3.dispatch import cost_insertion
from assignment_3.dispatch.base import Dispatcher, DispatcherNotConfiguredError
from assignment_3.dispatch.common import ElevatorStatesMismatchError
from assignment_3.dispatch.cost_insertion import CostInsertionDispatcher, Phase
from assignment_3.dispatch.follower import Follower
from assignment_3.dispatch.sweep import StopPlan
from assignment_3.model import DispatcherName, ElevatorState, Request, Response, SimulationConfig
from assignment_3.model.rules import response_violations

# A stream T016 reuses: (request, states, forced elevator id or None to ask the dispatcher).
Step = tuple[Request, tuple[ElevatorState, ...], str | None]

ALPHA_CONFIG: Final[SimulationConfig] = make_config([elevator_spec("A"), elevator_spec("B")])
"""Two identical elevators, floors 0..10."""

ALPHA_STREAM: Final[tuple[Step, ...]] = (
    # r1 (0 -> 8) is given to A; both cars are idle at floor 0.
    (request("r1", 0.0, 0, 8), (state("A", 0), state("B", 0)), "A"),
    # r2 (4 -> 8): A is at floor 4 carrying r1 (queue [8]); B is idle at floor 5.
    (
        request("r2", 0.0, 4, 8),
        (state("A", 4, [8], persons=1), state("B", 5)),
        None,
    ),
)
"""Designed stream. On r2 (alpha 0 picks A, alpha 1 picks B):

A: stop 4 (arrive 0, open 1, dwell 0.5, close, leave 2.5), then 8 (4.0 s): arrive 6.5, open 7.5.
   new_total = 7.5. r1 alone: 8 reached at 4.0, open 5.0; with r2 it drops at 7.5, extra = 2.5.
   cost = 7.5 + alpha * 2.5   (7.5 for alpha 0, 10.0 for alpha 1).
B: down 1 floor (2.0): arrive 2, open 3, leave 4.5; up 4 floors (4.0): arrive 8.5, open 9.5.
   new_total = 9.5, nobody to delay: cost 9.5.
"""


def _single(**spec: Any) -> CostInsertionDispatcher:
    """A configured alpha-1 dispatcher with a single elevator E1 (floors 0..10)."""
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(make_config([elevator_spec("E1", **spec)]))
    return d


def _run_stream(alpha: float) -> tuple[CostInsertionDispatcher, Response]:
    """Replay ALPHA_STREAM; return the dispatcher and the answer to the last request."""
    d = CostInsertionDispatcher(alpha=alpha)
    d.configure(ALPHA_CONFIG)
    answer: Response | None = None
    for req, states, forced in ALPHA_STREAM:
        if forced is None:
            answer = d.assign(req, states)
        else:
            d.observe(req, states, Response(request_id=req.request_id, elevator_id=forced))
    assert answer is not None
    return d, answer


def test_name_protocols_and_alpha() -> None:
    d = CostInsertionDispatcher(alpha=0.25)
    assert CostInsertionDispatcher.name is DispatcherName.COST_INSERTION
    assert isinstance(d, Dispatcher)
    assert isinstance(d, Follower)
    assert d.alpha == 0.25
    assert d.last_decision() is None
    assert d.remembered() == ()


def test_alpha_has_no_default() -> None:
    with pytest.raises(TypeError):
        CostInsertionDispatcher()  # type: ignore[call-arg]


@pytest.mark.parametrize("alpha", [-0.5, math.nan, math.inf, -math.inf])
def test_bad_alpha_is_a_value_error(alpha: float) -> None:
    with pytest.raises(ValueError, match="alpha"):
        CostInsertionDispatcher(alpha=alpha)


def test_alpha_zero_is_allowed() -> None:
    assert CostInsertionDispatcher(alpha=0.0).alpha == 0.0


def test_us2_1_two_idle_elevators_smaller_total_wins() -> None:
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(make_config([elevator_spec("E1"), elevator_spec("E2")]))
    # r: 5 -> 6 at t=0.
    # E1 at 0: to 5 (4.5): open 5.5, leave 7.0; to 6 (2.0): arrive 9.0, open 10.0 -> 10.0.
    # E2 at 5: stop 5 now: open 1.0, leave 2.5; to 6 (2.0): arrive 4.5, open 5.5 -> 5.5.
    answer = d.assign(request("r1", 0.0, 5, 6), [state("E1", 0), state("E2", 5)])
    assert answer == Response(request_id="r1", elevator_id="E2")
    decision = d.last_decision()
    assert decision is not None
    assert decision.scores == (("E1", 10.0), ("E2", 5.5))
    assert decision.best == 5.5
    assert decision.chosen == "E2"


def test_new_total_is_measured_from_the_request_time() -> None:
    d = _single()
    # State time 3.0, request time 2.0: E1 at 5 idle, 5 -> 6: drop-off at 3 + 5.5 = 8.5 - 2.0.
    d.assign(request("r1", 2.0, 5, 6), [state("E1", 5, time_s=3.0)])
    decision = d.last_decision()
    assert decision is not None
    assert decision.scores == (("E1", 6.5),)


def test_us2_2_insertion_on_the_way_counts_extra_delay() -> None:
    d = CostInsertionDispatcher(alpha=0.5)
    d.configure(make_config([elevator_spec("E1")]))
    d.assign(request("r1", 0.0, 0, 8), [state("E1", 0)])
    # The engine lists the stops of r1 before the next request.
    states = [state("E1", 0, [0, 8])]
    d.assign(request("r2", 0.0, 4, 8), states)
    # Before: r1 boards at 0 (leave 2.5), 8 at 6.0 later: arrive 8.5, open 9.5.
    # After: 0 (leave 2.5), 4 (4.0 s: arrive 6.5, open 7.5, leave 9.0), 8 (4.0 s: arrive 13.0,
    # open 14.0). r2 total 14.0; r1 drops at 14.0, extra 4.5; cost = 14.0 + 0.5 * 4.5 = 16.25.
    decision = d.last_decision()
    assert decision is not None
    assert decision.scores == (("E1", 16.25),)
    assert [(p.request_id, p.phase, p.seq) for p in d.remembered()] == [
        ("r1", Phase.WAITING, 0),
        ("r2", Phase.WAITING, 1),
    ]


def test_extra_delay_sums_the_delay_of_every_remembered_passenger() -> None:
    d = _single()
    d.assign(request("r1", 0.0, 0, 8), [state("E1", 0)])
    d.assign(request("r2", 0.0, 0, 8), [state("E1", 0, [0, 8], persons=0)])
    # Third, 0 -> 8 again: r1, r2 and r3 all board at 0 and drop at 8.
    # Before (r1, r2): 0: open 1, dwell 1.0, leave 3.0; 8: arrive 9.0, open 10.0.
    # After: 0: dwell 1.5, leave 3.5; arrive 9.5, open 10.5. r3 total 10.5; r1, r2 delayed 0.5
    # each: extra 1.0; cost 11.5 (alpha 1).
    d.assign(request("r3", 0.0, 0, 8), [state("E1", 0, [0, 8], persons=0)])
    decision = d.last_decision()
    assert decision is not None
    assert decision.scores == (("E1", 11.5),)


def test_negative_deltas_are_clamped_to_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    """The ``d > 0`` clamp of research R3.

    With the real estimator a new stop never makes an existing passenger arrive earlier (random
    search over 200k small scenarios found no case), so the plans are faked here: before the
    insertion r1 and r2 drop at 10.0 and 10.0; after it r1 drops at 8.0 (delta -2.0), r2 at 12.0
    (delta +2.0) and the new passenger at 14.0. Clamped: extra = 0.0 + 2.0, cost = 14.0 + 2.0 =
    16.0. Unclamped it would be 14.0 + (-2.0 + 2.0) = 14.0.
    """
    d = _single()
    d.assign(request("r1", 0.0, 0, 8), [state("E1", 0)])
    d.assign(request("r2", 0.0, 0, 8), [state("E1", 0, [0, 8])])

    def fake_plan(candidate: object, passengers: object) -> StopPlan:
        seqs = [p.seq for p in passengers]  # type: ignore[attr-defined]
        if seqs == [0, 1]:
            return StopPlan(stops=(), dropoff_s=((0, 10.0), (1, 10.0)))
        return StopPlan(stops=(), dropoff_s=((0, 8.0), (1, 12.0), (2, 14.0)))

    monkeypatch.setattr(cost_insertion, "_plan", fake_plan)
    d.assign(request("r3", 0.0, 0, 8), [state("E1", 0, [0, 8])])
    decision = d.last_decision()
    assert decision is not None
    assert decision.scores == (("E1", 16.0),)


def test_all_eligible_full_still_answers_one_of_them() -> None:
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(
        make_config([elevator_spec("E1", max_persons=1), elevator_spec("E2", max_persons=1)])
    )
    states = [state("E1", 0, persons=1), state("E2", 0, persons=1)]
    assert d.assign(request("r1", 0.0, 5, 6), states).elevator_id in {"E1", "E2"}


@pytest.mark.parametrize(
    ("alpha", "chosen", "scores"),
    [
        (0.0, "A", (("A", 7.5), ("B", 9.5))),
        (1.0, "B", (("A", 10.0), ("B", 9.5))),
    ],
)
def test_us2_3_alpha_changes_the_choice(
    alpha: float, chosen: str, scores: tuple[tuple[str, float], ...]
) -> None:
    d, answer = _run_stream(alpha)
    assert answer.elevator_id == chosen
    decision = d.last_decision()
    assert decision is not None
    assert decision.scores == scores
    assert decision.request_id == "r2"


def test_us2_4_equal_cost_goes_to_config_order_and_is_a_near_tie() -> None:
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(make_config([elevator_spec("E10"), elevator_spec("E2")]))
    # r 5 -> 6: both cars are 1 floor away (E10 at 4, E2 at 6): identical costs.
    states = [state("E2", 6), state("E10", 4)]
    answer = d.assign(request("r1", 0.0, 5, 6), states)
    assert answer.elevator_id == "E10"
    decision = d.last_decision()
    assert decision is not None
    assert decision.best == decision.second
    assert decision.near_tie is True


def test_only_elevators_serving_both_floors_are_candidates() -> None:
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(make_config([elevator_spec("L", (0, 5)), elevator_spec("H", (0, 10))]))
    answer = d.assign(request("r1", 0.0, 1, 8), [state("L", 1), state("H", 9)])
    assert answer.elevator_id == "H"
    decision = d.last_decision()
    assert decision is not None
    assert [eid for eid, _ in decision.scores] == ["H"]


def test_full_elevator_is_not_a_candidate_when_another_has_room() -> None:
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(make_config([elevator_spec("E1", max_persons=1), elevator_spec("E2")]))
    states = [state("E1", 5, persons=1), state("E2", 0)]
    assert d.assign(request("r1", 0.0, 5, 6), states).elevator_id == "E2"


def test_no_eligible_elevator_names_the_request_and_floors() -> None:
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(make_config([elevator_spec("L", (0, 5)), elevator_spec("H", (6, 10))]))
    with pytest.raises(ValueError, match=r"r9.*src 2.*dst 8"):
        d.assign(request("r9", 0.0, 2, 8), [state("L", 0), state("H", 6)])


def test_assign_remembers_the_passenger_on_the_choice() -> None:
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(make_config([elevator_spec("E1"), elevator_spec("E2")]))
    d.assign(request("r1", 0.0, 5, 6), [state("E1", 0), state("E2", 5)])
    (p,) = d.remembered()
    assert (p.request_id, p.src, p.dst, p.elevator_index, p.seq, p.phase) == (
        "r1",
        5,
        6,
        1,
        0,
        Phase.WAITING,
    )


def test_delivered_passengers_leave_the_model_before_choosing() -> None:
    d = _single()
    d.assign(request("r1", 0.0, 0, 8), [state("E1", 0)])
    # The next state no longer lists floor 8: r1 is delivered and must not count.
    d.assign(request("r2", 100.0, 5, 6), [state("E1", 5, time_s=100.0)])
    assert [p.request_id for p in d.remembered()] == ["r2"]
    decision = d.last_decision()
    assert decision is not None
    assert decision.scores == (("E1", 5.5),)


def test_riders_dropped_by_the_persons_cap_do_not_count() -> None:
    d = _single()
    d.assign(request("r1", 0.0, 0, 8), [state("E1", 0)])
    # r1 rides (queue [8]) but persons says nobody is aboard: ghost, dropped by the cap.
    d.assign(request("r2", 1.0, 4, 8), [state("E1", 4, [8], time_s=1.0, persons=0)])
    assert [p.request_id for p in d.remembered()] == ["r2"]


def test_same_time_second_request_with_stale_states_drops_the_first_passenger() -> None:
    """Documented behaviour (FR-016), not a bug.

    A state whose queue does not yet list the first passenger's stops says, by the drop rule,
    that the passenger is delivered. The engine guarantees (003 FR-006/FR-008, spec assumptions)
    that every state lists the stops of all undelivered passengers, including those assigned a
    moment ago at the same ``time_s``; a harness that does not do so breaks the model's input.
    """
    d = _single()
    d.assign(request("r1", 0.0, 0, 8), [state("E1", 0)])
    d.assign(request("r2", 0.0, 4, 8), [state("E1", 0)])  # stale: queue does not list r1
    assert [p.request_id for p in d.remembered()] == ["r2"]


def test_same_time_second_request_with_engine_states_keeps_the_first_passenger() -> None:
    d = _single()
    d.assign(request("r1", 0.0, 0, 8), [state("E1", 0)])
    d.assign(request("r2", 0.0, 4, 8), [state("E1", 0, [0, 8])])
    assert [p.request_id for p in d.remembered()] == ["r1", "r2"]


def test_reconcile_runs_on_every_elevator_even_a_non_candidate() -> None:
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(make_config([elevator_spec("L", (0, 5)), elevator_spec("H", (0, 10))]))
    d.assign(request("r1", 0.0, 0, 4), [state("L", 0), state("H", 10)])  # -> L (idle at 0)
    assert d.remembered()[0].elevator_index == 0
    # r2 only H can serve; L's state shows r1 delivered (empty queue): r1 must be dropped.
    d.assign(request("r2", 9.0, 6, 8), [state("L", 4, time_s=9.0), state("H", 10, time_s=9.0)])
    assert [p.request_id for p in d.remembered()] == ["r2"]


def test_us2_6_configure_resets_everything_but_alpha() -> None:
    d, _ = _run_stream(1.0)
    assert d.remembered() and d.last_decision() is not None
    d.configure(ALPHA_CONFIG)
    assert d.remembered() == ()
    assert d.alpha == 1.0
    assert d.last_decision() is None
    # Seq restarts at 0 and the answer equals a new instance's.
    other = CostInsertionDispatcher(alpha=1.0)
    other.configure(ALPHA_CONFIG)
    req, states = request("n1", 0.0, 4, 8), [state("A", 4), state("B", 5)]
    assert d.assign(req, states) == other.assign(req, states)
    assert d.last_decision() == other.last_decision()
    assert d.remembered()[0].seq == 0


def test_us2_6_configure_with_a_different_elevator_list() -> None:
    d, _ = _run_stream(1.0)
    config = make_config([elevator_spec("X"), elevator_spec("Y", (0, 5))])
    d.configure(config)
    other = CostInsertionDispatcher(alpha=1.0)
    other.configure(config)
    req, states = request("n1", 0.0, 2, 4), [state("X", 0), state("Y", 3)]
    assert d.assign(req, states) == other.assign(req, states)
    assert d.remembered() == other.remembered()


def test_observe_records_the_response_elevator_not_its_own_choice() -> None:
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(make_config([elevator_spec("E1"), elevator_spec("E2")]))
    states = [state("E1", 5), state("E2", 0)]
    req = request("r1", 0.0, 5, 6)
    assert d.assign(req, states).elevator_id == "E1"  # own choice
    other = CostInsertionDispatcher(alpha=1.0)
    other.configure(make_config([elevator_spec("E1"), elevator_spec("E2")]))
    other.observe(req, states, Response(request_id="r1", elevator_id="E2"))
    (p,) = other.remembered()
    assert (p.elevator_index, p.seq, p.phase) == (1, 0, Phase.WAITING)
    assert other.last_decision() is None


def test_observe_leaves_last_decision_unchanged_and_advances_seq() -> None:
    d = _single()
    d.assign(request("r1", 0.0, 5, 6), [state("E1", 5)])
    before = d.last_decision()
    d.observe(
        request("r2", 0.0, 4, 6),
        [state("E1", 5, [5, 6])],
        Response(request_id="r2", elevator_id="E1"),
    )
    assert d.last_decision() is before
    assert [p.seq for p in d.remembered()] == [0, 1]


def test_observe_reconciles_before_recording() -> None:
    d = _single()
    d.assign(request("r1", 0.0, 0, 8), [state("E1", 0)])
    d.observe(
        request("r2", 50.0, 5, 6),
        [state("E1", 5, time_s=50.0)],
        Response(request_id="r2", elevator_id="E1"),
    )
    assert [p.request_id for p in d.remembered()] == ["r2"]


def test_observed_passenger_counts_in_later_costs() -> None:
    d, _ = _run_stream(1.0)
    assert [p.request_id for p in d.remembered()] == ["r1", "r2"]
    assert d.remembered()[1].elevator_index == 1  # B chosen by assign at alpha 1


def _seed(d: CostInsertionDispatcher, elevator_id: str = "E1") -> None:
    """Remember one passenger "r0" (1 -> 4) on ``elevator_id`` of a configured dispatcher."""
    config_ids = [e.id for e in d._config.building.elevators]  # type: ignore[union-attr]
    states = [state(i, 0) for i in config_ids]
    d.observe(request("r0", 0.0, 1, 4), states, Response(request_id="r0", elevator_id=elevator_id))
    assert [p.request_id for p in d.remembered()] == ["r0"]


def _assert_r0_kept(d: CostInsertionDispatcher) -> None:
    """r0 survives: empty queues would have dropped it had reconcile run before validation."""
    assert [p.request_id for p in d.remembered()] == ["r0"]


def test_observe_request_id_mismatch_is_an_error() -> None:
    d = _single()
    _seed(d)
    with pytest.raises(ValueError, match="r1"):
        d.observe(
            request("r1", 0.0, 1, 2), [state("E1", 0)], Response(request_id="zz", elevator_id="E1")
        )
    _assert_r0_kept(d)


def test_observe_rule_8_breach_is_an_error() -> None:
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(make_config([elevator_spec("L", (0, 5)), elevator_spec("H", (0, 10))]))
    _seed(d, "H")
    states = [state("L", 0), state("H", 0)]
    req = request("r1", 0.0, 1, 8)
    with pytest.raises(ValueError, match="r1"):
        d.observe(req, states, Response(request_id="r1", elevator_id="L"))
    with pytest.raises(ValueError, match="r1"):
        d.observe(req, states, Response(request_id="r1", elevator_id="ghost"))
    _assert_r0_kept(d)


def test_assign_and_observe_before_configure_raise() -> None:
    d = CostInsertionDispatcher(alpha=1.0)
    with pytest.raises(DispatcherNotConfiguredError):
        d.assign(request("r1", 0.0, 1, 2), [state("E1", 0)])
    with pytest.raises(DispatcherNotConfiguredError):
        d.observe(
            request("r1", 0.0, 1, 2), [state("E1", 0)], Response(request_id="r1", elevator_id="E1")
        )


@pytest.mark.parametrize("method", ["assign", "observe"])
@pytest.mark.parametrize(
    "states",
    [
        [],  # missing
        [state("E1", 0), state("E1", 0)],  # duplicate (and E2 missing)
        [state("E1", 0), state("E2", 0), state("E3", 0)],  # unknown
    ],
)
def test_bad_states_are_a_mismatch_error(method: str, states: list[ElevatorState]) -> None:
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(make_config([elevator_spec("E1"), elevator_spec("E2")]))
    _seed(d)
    req = request("r1", 0.0, 1, 2)
    with pytest.raises(ElevatorStatesMismatchError):
        if method == "assign":
            d.assign(req, states)
        else:
            d.observe(req, states, Response(request_id="r1", elevator_id="E1"))
    _assert_r0_kept(d)


def test_state_order_does_not_matter_and_runs_are_deterministic() -> None:
    answers = []
    for states in (
        [state("A", 4, [8], persons=1), state("B", 5)],
        [state("B", 5), state("A", 4, [8], persons=1)],
    ):
        d = CostInsertionDispatcher(alpha=1.0)
        d.configure(ALPHA_CONFIG)
        d.observe(
            request("r1", 0.0, 0, 8),
            [state("A", 0), state("B", 0)],
            Response(request_id="r1", elevator_id="A"),
        )
        answers.append((d.assign(request("r2", 0.0, 4, 8), states), d.last_decision()))
    assert answers[0] == answers[1]


# --- Hard cap (FR-016) --------------------------------------------------------------------------

#: Two cars, floors 0..10; requests whose stops stay in every later queue (nobody is delivered).
CAP_CONFIG: Final[SimulationConfig] = make_config([elevator_spec("A"), elevator_spec("B")])
CAP_REQUESTS: Final[tuple[Request, ...]] = tuple(
    request(f"r{i}", float(i), src, dst)
    for i, (src, dst) in enumerate(
        [(0, 8), (1, 9), (2, 7), (3, 10), (0, 6), (4, 9), (1, 5), (2, 8)]
    )
)


def _cap_run(
    monkeypatch: pytest.MonkeyPatch, cap: int
) -> list[tuple[str, tuple[tuple[str, int], ...]]]:
    """Run CAP_REQUESTS with a small cap; every state lists every stop of every request so far."""
    monkeypatch.setattr(cost_insertion, "MAX_REMEMBERED_PER_ELEVATOR", cap)
    d = CostInsertionDispatcher(alpha=1.0)
    d.configure(CAP_CONFIG)
    queue: list[int] = []
    out = []
    for req in CAP_REQUESTS:
        states = [state("A", 0, queue, persons=0), state("B", 0, queue, persons=0)]
        answer = d.assign(req, states)
        assert not response_violations(answer, req, CAP_CONFIG.building)
        out.append(
            (answer.elevator_id, tuple((p.request_id, p.elevator_index) for p in d.remembered()))
        )
        queue = sorted({*queue, req.src, req.dst})
    return out


def test_cap_holds_per_elevator_while_real_passengers_are_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = _cap_run(monkeypatch, 2)
    for _, remembered in run:
        for index in (0, 1):
            assert sum(1 for _, i in remembered if i == index) <= 2
    assert len(run[-1][1]) == 4  # all 8 are still undelivered; 4 real passengers were dropped


def test_cap_drops_the_earliest_assigned_and_keeps_answering(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cost_insertion, "MAX_REMEMBERED_PER_ELEVATOR", 1)
    d = _single()
    d.assign(request("r0", 0.0, 0, 8), [state("E1", 0)])
    d.assign(request("r1", 1.0, 2, 9), [state("E1", 0, [0, 8], persons=0)])
    assert [p.request_id for p in d.remembered()] == ["r1"]  # r0 is real but forgotten
    answer = d.assign(request("r2", 2.0, 3, 5), [state("E1", 0, [0, 2, 8, 9], persons=0)])
    assert answer == Response(request_id="r2", elevator_id="E1")
    assert [p.request_id for p in d.remembered()] == ["r2"]


#: Golden result of CAP_REQUESTS with a cap of 2: (answer, remembered (id, elevator index)).
#: On r4 A holds r0, r2, r4, so r0 is dropped; on r7 A drops r4 while B keeps r3 and r5.
CAP_GOLDEN: Final = [
    ("A", (("r0", 0),)),
    ("B", (("r0", 0), ("r1", 1))),
    ("A", (("r0", 0), ("r1", 1), ("r2", 0))),
    ("B", (("r0", 0), ("r1", 1), ("r2", 0), ("r3", 1))),
    ("A", (("r1", 1), ("r2", 0), ("r3", 1), ("r4", 0))),
    ("B", (("r2", 0), ("r3", 1), ("r4", 0), ("r5", 1))),
    ("A", (("r3", 1), ("r4", 0), ("r5", 1), ("r6", 0))),
    ("A", (("r3", 1), ("r5", 1), ("r6", 0), ("r7", 0))),
]


def test_capped_run_matches_the_golden_result(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _cap_run(monkeypatch, 2) == CAP_GOLDEN


def test_a_cap_above_the_load_changes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    at_load = _cap_run(monkeypatch, len(CAP_REQUESTS))
    assert [rid for rid, _ in at_load[-1][1]] == [r.request_id for r in CAP_REQUESTS]
    assert _cap_run(monkeypatch, 64) == at_load
