"""PassengerRun and EventLog (data-model.md: Passenger in the run, Event records)."""

from __future__ import annotations

import pytest

from assignment_3.engine.records import EventKind, EventLog, PassengerRun, PassengerStatus
from assignment_3.model import Passenger, Request


def _run(request_id: str, time_s: float, elevator_id: str | None = "E1") -> PassengerRun:
    passenger = Passenger(request_id, time_s, 1, 4, 70.0)
    return PassengerRun(passenger, time_s, elevator_id=elevator_id)


def test_passenger_run_exposes_the_current_attempt() -> None:
    run = _run("R7", 2.0)
    run.passenger = run.passenger.retry()
    run.call_time_s = 9.0
    assert run.request_id == "R7-2"
    assert run.original_request_id == "R7"
    assert run.original_time_s == 2.0
    assert (run.src, run.dst, run.weight_kg) == (1, 4, 70.0)
    assert run.status is PassengerStatus.WAITING
    assert run.call_order == (2.0, "R7-2")
    assert run.to_request() == Request("R7-2", 9.0, 1, 4)


def test_passenger_runs_compare_by_identity() -> None:
    assert _run("R1", 0.0) != _run("R1", 0.0)


def test_rows_are_grouped_per_request_by_assign_time_then_id() -> None:
    log = EventLog()
    late, early_b, early_a = _run("R3", 5.0), _run("R2", 1.0), _run("R10", 1.0)
    log.record(late, EventKind.ASSIGN, 5.0, 1)
    log.record(early_b, EventKind.ASSIGN, 1.0, 1)
    log.record(early_a, EventKind.ASSIGN, 1.0, 1)
    log.record(early_b, EventKind.PICKUP, 6.0, 1)
    assert [(row.request_id, row.event) for row in log.rows()] == [
        ("R10", EventKind.ASSIGN),
        ("R2", EventKind.ASSIGN),
        ("R2", EventKind.PICKUP),
        ("R3", EventKind.ASSIGN),
    ]
    assert log.events_of("R2")[1].time_s == 6.0
    assert log.events_of("nobody") == ()


def test_recording_needs_an_assigned_elevator() -> None:
    with pytest.raises(ValueError, match="no assigned elevator"):
        EventLog().record(_run("R1", 0.0, elevator_id=None), EventKind.ASSIGN, 0.0, 1)
