"""T020: manual requests through ``add_request(src, dst)`` (FR-028; clarify Q3, Q4; R2.1)."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Sequence
from pathlib import Path

import pytest
from invariants import check_run

from assignment_3.dispatch import FcfsDispatcher
from assignment_3.engine import (
    DispatcherAnswerError,
    EngineFailedError,
    RequestRejectedError,
    SimulationEngine,
)
from assignment_3.engine.records import EventKind
from assignment_3.model import (
    ElevatorState,
    Request,
    Response,
    RuntimeConfig,
    SimulationConfig,
    load_runtime_config,
    load_simulation_config,
)

FIXTURES = Path(__file__).parent / "fixtures"
RUNTIME = load_runtime_config(FIXTURES / "fcfs.runtime.json")
CAPACITY_RUNTIME = load_runtime_config(FIXTURES / "capacity.runtime.json")
ONE_CAR = load_simulation_config(FIXTURES / "one_car.config.json")
TWO_CARS = load_simulation_config(FIXTURES / "two_cars_subsets.config.json")
ONE_PERSON = load_simulation_config(FIXTURES / "one_person.config.json")
LIGHT_CAR = load_simulation_config(FIXTURES / "light_car.config.json")


class _Recording(FcfsDispatcher):
    """FCFS that records the request ids in the order it is asked."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[str] = []

    def assign(self, request: Request, states: Sequence[ElevatorState]) -> Response:
        """Record the id, then answer as FCFS."""
        self.asked.append(request.request_id)
        return super().assign(request, states)


class _WrongCar:
    """Answers with an elevator that does not exist."""

    def configure(self, config: object) -> None:
        """Accept any configuration."""

    def assign(self, request: Request, states: object) -> Response:
        """Answer with an unknown elevator."""
        return Response(request.request_id, "NOPE")


def _engine(
    config: SimulationConfig = ONE_CAR,
    *requests: Request,
    runtime: RuntimeConfig = RUNTIME,
    dispatcher: object | None = None,
) -> SimulationEngine:
    return SimulationEngine(config, list(requests), runtime, dispatcher or FcfsDispatcher())  # type: ignore[arg-type]


# --- ids --------------------------------------------------------------------------------------


def test_ids_are_m1_m2_in_creation_order() -> None:
    engine = _engine()
    assert engine.add_request(0, 5) == "M1"
    engine.advance(1.0)
    assert engine.add_request(3, 1) == "M2"


def test_the_passenger_is_marked_manual() -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 1, 2))
    engine.advance(0.5)
    engine.add_request(4, 0)
    assert engine._passengers["M1"].manual
    assert not engine._passengers["R1"].manual


def test_a_manual_request_shows_in_the_next_snapshot() -> None:
    engine = _engine()
    engine.advance(1.0)
    before = engine.snapshot()
    engine.add_request(4, 0)
    after = engine.snapshot()
    assert after is not before
    [waiting] = after.waiting_at(4)
    assert (waiting.request_id, waiting.dst, waiting.elevator_id) == ("M1", 0, "E1")
    assert (waiting.call_time_s, waiting.original_time_s) == (1.0, 1.0)


# --- refusals ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("config", "src", "dst", "reason"),
    [
        (ONE_CAR, 3, 3, "src and dst are the same floor 3"),
        (ONE_CAR, 3, 12, "no elevator stops at floor 12"),
        (TWO_CARS, 1, 8, "no single elevator stops at both 1 and 8"),
    ],
)
def test_rule_6_refusals_list_the_reason_and_change_nothing(
    config: SimulationConfig, src: int, dst: int, reason: str
) -> None:
    engine = _engine(config)
    engine.advance(1.0)
    before = engine.snapshot()
    with pytest.raises(RequestRejectedError) as raised:
        engine.add_request(src, dst)
    assert (raised.value.src, raised.value.dst) == (src, dst)
    assert any(reason in text for text in raised.value.reasons)
    assert engine.snapshot() == before
    assert engine.add_request(0, 4 if config is ONE_CAR else 2) == "M1"  # no id used up


def test_a_passenger_too_heavy_for_every_serving_car_is_refused() -> None:
    heavy = dataclasses.replace(
        CAPACITY_RUNTIME,
        passenger_weight_kg=dataclasses.replace(
            CAPACITY_RUNTIME.passenger_weight_kg, mean=200.0, max=250.0
        ),
    )
    engine = _engine(LIGHT_CAR, runtime=heavy)
    with pytest.raises(RequestRejectedError) as raised:
        engine.add_request(0, 5)
    assert any("exceeds every elevator" in text for text in raised.value.reasons)
    assert engine.snapshot().metrics.waiting == 0
    assert engine.run_to_completion().manual_requests == 0


# --- timing -----------------------------------------------------------------------------------


def test_assigned_at_the_current_time_after_the_file_requests_of_that_instant() -> None:
    dispatcher = _Recording()
    engine = _engine(ONE_CAR, Request("R1", 2.0, 5, 1), dispatcher=dispatcher)
    engine.advance(2.0)
    engine.add_request(6, 0)
    assert dispatcher.asked == ["R1", "M1"]
    [assign] = [e for e in engine._events.events_of("M1") if e.event is EventKind.ASSIGN]
    assert assign.time_s == 2.0


def test_at_time_zero_the_file_requests_of_that_instant_still_come_first() -> None:
    dispatcher = _Recording()
    engine = _engine(ONE_CAR, Request("R1", 0.0, 5, 1), dispatcher=dispatcher)
    engine.add_request(6, 0)
    assert dispatcher.asked == ["R1", "M1"]


def test_at_time_zero_the_run_equals_one_whose_instant_zero_was_handled_first(
    tmp_path: Path,
) -> None:
    requests = (Request("R1", 0.0, 5, 1), Request("R2", 0.0, 6, 2))
    fresh = _engine(ONE_CAR, *requests)
    fresh.add_request(6, 0)
    fresh.run_to_completion()
    handled = _engine(ONE_CAR, *requests)
    handled._advance_to(0.0)  # handle the events of time 0 without moving time
    handled.add_request(6, 0)
    handled.run_to_completion()
    a = fresh.write_outputs(tmp_path / "fresh").output_csv.read_bytes()
    b = handled.write_outputs(tmp_path / "handled").output_csv.read_bytes()
    assert a == b


def test_a_manual_joiner_at_open_doors_is_picked_up_at_the_call_time() -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 1, 2))
    engine.advance(4.5)  # doors open at floor 1 from 4 to 5
    engine.add_request(1, 3)
    times = {e.event: e.time_s for e in engine._events.events_of("M1")}
    assert times[EventKind.ASSIGN] == times[EventKind.PICKUP] == 4.5


def test_a_manual_joiner_who_does_not_fit_re_requests_inside_add_request() -> None:
    engine = _engine(ONE_PERSON, Request("R1", 0.0, 0, 5), runtime=CAPACITY_RUNTIME)
    engine.advance(2.5)  # R1 boards at 2 (doors open at once); doors open until 3
    assert engine.add_request(0, 5) == "M1"
    [failed] = engine._events.failed
    assert (failed.request_id, failed.new_request_id, failed.fail_time_s) == ("M1", "M1-2", 2.5)
    assert [w.request_id for w in engine.snapshot().waiting_at(0)] == ["M1-2"]


def test_allowed_after_the_run_finished_and_unfinishes_it(tmp_path: Path) -> None:
    engine = _engine(ONE_CAR, Request("R1", 0.0, 1, 2))
    engine.run_to_completion()
    end = engine.snapshot().time_s
    assert engine.snapshot().finished
    engine.add_request(2, 7)
    assert not engine.snapshot().finished
    summary = engine.run_to_completion()
    assert summary.finished
    assert summary.manual_requests == 1
    assert summary.delivered == 2
    [assign] = [e for e in engine._events.events_of("M1") if e.event is EventKind.ASSIGN]
    assert assign.time_s == end
    files = engine.write_outputs(tmp_path)
    requests = [Request("R1", 0.0, 1, 2), Request("M1", end, 2, 7)]
    assert check_run(ONE_CAR, RUNTIME, requests, files.output_csv, files.failed_requests_csv) == []


def test_manual_requests_appear_in_output_csv(tmp_path: Path) -> None:
    engine = _engine()
    engine.add_request(0, 3)
    engine.run_to_completion()
    rows = engine.write_outputs(tmp_path).output_csv.read_text(encoding="utf-8").splitlines()
    assert [row.split(",")[0] for row in rows[1:]] == ["M1", "M1", "M1"]


# --- re-requests ------------------------------------------------------------------------------


def test_a_manual_passenger_who_does_not_fit_re_requests_as_m_k() -> None:
    engine = _engine(ONE_PERSON, runtime=CAPACITY_RUNTIME)
    engine.add_request(0, 5)
    engine.add_request(0, 5)
    engine.run_to_completion()
    failed = engine._events.failed
    assert [(f.request_id, f.new_request_id) for f in failed][:1] == [("M2", "M2-2")]
    assert engine.snapshot().metrics.delivered == 2


# --- failed engine ----------------------------------------------------------------------------


def test_an_invalid_answer_fails_the_engine_then_add_request_is_refused(tmp_path: Path) -> None:
    engine = _engine(dispatcher=_WrongCar())
    with pytest.raises(DispatcherAnswerError):
        engine.add_request(0, 5)
    with pytest.raises(EngineFailedError):
        engine.add_request(0, 5)
    assert engine.snapshot().metrics.waiting == 0
    summary = json.loads(engine.write_outputs(tmp_path).metrics_json.read_text(encoding="utf-8"))
    assert summary["manual_requests"] == 0
