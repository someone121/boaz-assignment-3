"""T012: the event loop and assignment (R2, R2.1, R12; FR-002, FR-008, FR-009, FR-010)."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from assignment_3.engine import (
    DispatcherAnswerError,
    EngineFailedError,
    SimulationEngine,
)
from assignment_3.engine.records import EventKind, PassengerStatus
from assignment_3.model import (
    ElevatorState,
    Request,
    Response,
    SimulationConfig,
    load_runtime_config,
    load_simulation_config,
)

FIXTURES = Path(__file__).parent / "fixtures"
TWO_CARS = load_simulation_config(FIXTURES / "two_cars_subsets.config.json")
ONE_CAR = load_simulation_config(FIXTURES / "one_car.config.json")
RUNTIME = load_runtime_config(FIXTURES / "fcfs.runtime.json")


class StubDispatcher:
    """Answers with the first elevator that serves both floors, or a forced answer."""

    def __init__(self, forced: dict[str, str] | None = None) -> None:
        self.forced = forced or {}
        self.config: SimulationConfig | None = None
        self.seen: list[tuple[Request, tuple[ElevatorState, ...]]] = []

    def configure(self, config: SimulationConfig) -> None:
        self.config = config

    def assign(self, request: Request, elevator_states: tuple[ElevatorState, ...]) -> Response:
        self.seen.append((request, elevator_states))
        assert self.config is not None
        if request.request_id in self.forced:
            return Response(request.request_id, self.forced[request.request_id])
        (first, *_) = self.config.building.eligible_elevators(request.src, request.dst)
        return Response(request.request_id, first.id)


def _engine(
    config: SimulationConfig, *requests: Request, dispatcher: StubDispatcher | None = None
) -> tuple[SimulationEngine, StubDispatcher]:
    stub = dispatcher or StubDispatcher()
    return SimulationEngine(config, list(requests), RUNTIME, stub), stub


# --- what the dispatcher receives -----------------------------------------------------------


def test_one_state_per_elevator_in_configuration_order_before_each_request() -> None:
    engine, stub = _engine(TWO_CARS, Request("R1", 0.0, 1, 2), Request("R2", 1.0, 3, 4))
    engine.advance(1.0)
    assert [request.request_id for request, _ in stub.seen] == ["R1", "R2"]
    for request, states in stub.seen:
        assert [state.elevator_id for state in states] == ["E1", "E2"]
        assert all(state.time_s == request.time_s for state in states)
        assert all(state.persons == 0 and state.load_kg == 0.0 for state in states)
    _, before_r1 = stub.seen[0]
    assert [state.queue for state in before_r1] == [(), ()]
    assert [state.floor for state in before_r1] == [0, 9]
    _, before_r2 = stub.seen[1]
    assert before_r2[0].queue == (1, 2)  # E1 is on its way to R1's floor, then R1's destination
    assert before_r2[1].queue == ()


def test_assignment_records_assign_and_waits_for_the_car() -> None:
    engine, _ = _engine(ONE_CAR, Request("R1", 2.5, 3, 7))
    engine.advance(3.0)
    run = engine._passengers["R1"]
    assert run.elevator_id == "E1"
    assert run.status is PassengerStatus.WAITING
    (assign,) = engine._events.events_of("R1")
    assert (assign.event, assign.time_s, assign.floor, assign.elevator_id) == (
        EventKind.ASSIGN,
        2.5,
        3,
        "E1",
    )
    (car,) = engine._cars
    assert car.assigned_waiting == [run]
    assert car.target == 3  # moving to the call


def test_a_request_is_assigned_exactly_at_its_time_inside_a_large_step() -> None:
    engine, stub = _engine(ONE_CAR, Request("R1", 3.7, 1, 2))
    engine.advance(50.0)
    ((request, states),) = stub.seen
    assert request.time_s == 3.7
    assert states[0].time_s == 3.7
    assert engine._events.events_of("R1")[0].time_s == 3.7
    assert engine._time_s == 50.0


@pytest.mark.parametrize("step", [0.1, 0.25, 0.37, 1.0, 2.0])
def test_events_and_motion_do_not_depend_on_the_step_size(step: float) -> None:
    # R2 arrives while the car moves up to R1's floor, so the car re-targets mid-motion.
    requests = (Request("R1", 0.3, 0, 5), Request("R2", 0.9, 1, 4), Request("R3", 2.05, 9, 2))
    coarse, _ = _engine(ONE_CAR, Request("R0", 0.0, 3, 6), *requests)
    fine, _ = _engine(ONE_CAR, Request("R0", 0.0, 3, 6), *requests)
    coarse.advance(4.0)
    while fine._time_s + step < 4.0:
        fine.advance(step)
    fine.advance(4.0 - fine._time_s)
    (a,), (b,) = coarse._cars, fine._cars
    assert (a.state, a.target, a.origin, a.motion) == (b.state, b.target, b.origin, b.motion)
    assert (a.phase_start_s, a.phase_end_s) == (b.phase_start_s, b.phase_end_s)
    for t in (4.0, 4.5, 5.0):
        assert a.position(t) == b.position(t)
        assert a.to_state(t) == b.to_state(t)
    assert fine._events.rows() == coarse._events.rows()


def test_a_request_at_time_zero_is_assigned_by_the_first_advance() -> None:
    engine, stub = _engine(ONE_CAR, Request("R1", 0.0, 1, 2))
    assert stub.seen == []
    engine.advance(0.001)
    assert len(stub.seen) == 1


def test_requests_at_one_instant_are_assigned_in_file_order() -> None:
    engine, stub = _engine(
        TWO_CARS, Request("R1", 1.0, 1, 2), Request("R2", 1.0, 0, 7), Request("R3", 1.0, 3, 0)
    )
    engine.advance(1.0)
    assert [request.request_id for request, _ in stub.seen] == ["R1", "R2", "R3"]
    _, before_r3 = stub.seen[2]
    assert before_r3[1].queue == (0, 7)  # E2 already planned R2 (9 -> 0, then 7)


# --- invalid dispatcher answers -------------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "message"),
    [("E9", "unknown elevator id 'E9'"), ("E2", "does not stop at both 1 and 2")],
)
def test_a_bad_answer_fails_the_engine(answer: str, message: str) -> None:
    engine, _ = _engine(
        TWO_CARS,
        Request("R1", 0.5, 0, 3),
        Request("R2", 1.0, 1, 2),
        Request("R3", 1.0, 2, 4),
        dispatcher=StubDispatcher({"R2": answer}),
    )
    with pytest.raises(DispatcherAnswerError, match=message) as caught:
        engine.advance(5.0)
    assert caught.value.request == Request("R2", 1.0, 1, 2)
    assert caught.value.response == Response("R2", answer)
    assert "R2" in str(caught.value) and answer in str(caught.value)
    assert "R2" not in engine._passengers  # the request was not added
    assert "R3" not in engine._passengers  # nothing after it at that instant either
    assert engine._time_s == 1.0
    assert engine._failed is caught.value
    with pytest.raises(EngineFailedError):
        engine.advance(1.0)
    assert engine._time_s == 1.0


def test_an_answer_for_another_request_fails_the_engine() -> None:
    class WrongId(StubDispatcher):
        def assign(self, request: Request, elevator_states: tuple[ElevatorState, ...]) -> Response:
            return Response("R99", "E1")

    engine, _ = _engine(ONE_CAR, Request("R1", 0.0, 1, 2), dispatcher=WrongId())
    with pytest.raises(DispatcherAnswerError, match="R99"):
        engine.advance(1.0)


# --- dt validation --------------------------------------------------------------------------


@pytest.mark.parametrize("dt", [0.0, -1.0, math.nan, math.inf, -math.inf])
def test_advance_rejects_bad_steps_without_changing_anything(dt: float) -> None:
    engine, stub = _engine(ONE_CAR, Request("R1", 0.0, 1, 2))
    with pytest.raises(ValueError, match="dt_s"):
        engine.advance(dt)
    assert engine._time_s == 0.0
    assert stub.seen == []


def test_time_moves_by_exactly_dt() -> None:
    engine, _ = _engine(ONE_CAR)
    engine.advance(0.25)
    engine.advance(0.5)
    assert engine._time_s == 0.75


def test_events_that_never_run_out_at_one_instant_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    import assignment_3.engine.engine as engine_module

    engine, _ = _engine(ONE_CAR, Request("R1", 0.0, 1, 2))
    monkeypatch.setattr(engine_module, "_MAX_STEPS_PER_INSTANT", 50)
    monkeypatch.setattr(engine, "_end_phase", lambda car, t: None)  # a phase that never ends
    with pytest.raises(RuntimeError, match="never ran out"):
        engine.advance(10.0)


class _Order(StubDispatcher):
    """Records the doors of every car at each assign."""

    def __init__(self) -> None:
        super().__init__()
        self.engine: SimulationEngine | None = None
        self.doors: list[tuple[str, ...]] = []

    def assign(self, request: Request, elevator_states: tuple[ElevatorState, ...]) -> Response:
        assert self.engine is not None
        self.doors.append(tuple(car.state for car in self.engine._cars))
        return super().assign(request, elevator_states)


def test_a_file_request_at_a_phase_end_comes_after_that_phase_end() -> None:
    # R1 moves the car 0 -> 1, arriving at 2.0; R2 calls at exactly 2.0.
    stub = _Order()
    engine, _ = _engine(
        ONE_CAR, Request("R1", 0.0, 1, 2), Request("R2", 2.0, 5, 6), dispatcher=stub
    )
    stub.engine = engine
    engine.advance(2.0)
    assert stub.doors[1] == ("doors_opening",)  # the arrival at 2.0 was handled first


def test_phase_ends_at_one_instant_are_handled_in_configuration_order() -> None:
    order: list[str] = []
    engine, _ = _engine(TWO_CARS, Request("R1", 0.0, 0, 1), Request("R2", 0.0, 9, 8))
    original = engine._end_phase

    def spy(car, t):  # type: ignore[no-untyped-def]
        order.append(f"{car.elevator_id}:{car.state}")
        original(car, t)

    engine._end_phase = spy  # type: ignore[method-assign]
    engine.advance(2.0)  # both cars open doors at their own floor from 0.0 to 2.0
    cars = [entry.split(":")[0] for entry in order]
    assert order[0] == "E1:doors_opening" and "E2:doors_opening" in order
    assert cars == sorted(cars)  # every E1 phase end at 2.0 before any of E2


def test_a_dispatcher_crash_does_not_lose_the_request() -> None:
    class Crashing(StubDispatcher):
        crash = True

        def assign(self, request: Request, elevator_states: tuple[ElevatorState, ...]) -> Response:
            if self.crash:
                raise ConnectionError("lost")
            return super().assign(request, elevator_states)

    stub = Crashing()
    engine, _ = _engine(ONE_CAR, Request("R1", 0.0, 1, 2), dispatcher=stub)
    with pytest.raises(ConnectionError):
        engine.advance(1.0)
    assert engine._next_request == 0 and "R1" not in engine._passengers
    stub.crash = False
    engine.advance(1.0)
    assert engine._passengers["R1"].elevator_id == "E1"
