"""``run_to_completion`` closes a dispatcher that has ``close()`` (PR 004 and PR 5 reviews).

The ``Dispatcher`` protocol is unchanged: ``close`` is optional and looked up by name, so a
dispatcher without it (FCFS, SCAN, CostInsertion, test doubles) is unaffected. Remote uses it to
release its socket; it then answers from its fallback until the next ``configure`` (a reset).
A stepped run (the GUI) is never closed at its end: more passengers can be added by hand, and the
ESP32 must answer them too.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from assignment_3.dispatch import FcfsDispatcher
from assignment_3.engine import load_engine
from assignment_3.model import ElevatorState, Request, Response, SimulationConfig

FIXTURES = Path(__file__).parent / "fixtures"
FCFS = FIXTURES / "fcfs.runtime.json"
ONE_CAR = FIXTURES / "one_car.config.json"


class ClosingFcfs:
    """FCFS that records ``configure`` and ``close`` calls in order."""

    def __init__(self) -> None:
        """Wrap a fresh FCFS."""
        self.inner = FcfsDispatcher()
        self.events: list[str] = []

    def configure(self, config: SimulationConfig) -> None:
        """Configure the wrapped FCFS and record it."""
        self.events.append("configure")
        self.inner.configure(config)

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Answer as FCFS and record it."""
        self.events.append(f"assign {request.request_id}")
        return self.inner.assign(request, elevator_states)

    def close(self) -> None:
        """Record the call."""
        self.events.append("close")


def test_a_headless_run_closes_the_dispatcher_at_its_end() -> None:
    spy = ClosingFcfs()
    engine = load_engine(ONE_CAR, FIXTURES / "short_trip.csv", FCFS, dispatcher=spy)
    engine.run_to_completion()
    engine.advance(5.0)
    assert spy.events == ["configure", "assign R1", "close"]


def test_stepping_to_the_end_keeps_the_dispatcher_open() -> None:
    spy = ClosingFcfs()
    engine = load_engine(ONE_CAR, FIXTURES / "short_trip.csv", FCFS, dispatcher=spy)
    while not engine.snapshot().finished:
        engine.advance(0.5)
    assert engine.add_request(3, 0) == "M1"
    while not engine.snapshot().finished:
        engine.advance(0.5)
    assert spy.events == ["configure", "assign R1", "assign M1"]


def test_a_reset_reconfigures_and_the_next_finish_closes_again() -> None:
    spy = ClosingFcfs()
    engine = load_engine(ONE_CAR, FIXTURES / "short_trip.csv", FCFS, dispatcher=spy)
    engine.run_to_completion()
    engine.reset()
    engine.run_to_completion()
    assert spy.events == ["configure", "assign R1", "close"] * 2


def test_a_manual_request_after_the_end_is_still_assigned_and_closes_again() -> None:
    spy = ClosingFcfs()
    engine = load_engine(ONE_CAR, FIXTURES / "short_trip.csv", FCFS, dispatcher=spy)
    engine.run_to_completion()
    assert engine.add_request(3, 0) == "M1"
    engine.run_to_completion()
    assert spy.events == ["configure", "assign R1", "close", "assign M1", "close"]


def test_loading_an_empty_run_keeps_the_dispatcher_open() -> None:
    spy = ClosingFcfs()
    engine = load_engine(ONE_CAR, FIXTURES / "empty.csv", FCFS, dispatcher=spy)
    assert spy.events == ["configure"]
    engine.run_to_completion()
    assert spy.events == ["configure", "close"]


def test_a_dispatcher_without_close_is_fine() -> None:
    engine = load_engine(ONE_CAR, FIXTURES / "short_trip.csv", FCFS, dispatcher=FcfsDispatcher())
    assert engine.run_to_completion().finished
