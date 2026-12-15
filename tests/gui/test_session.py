"""Tests for the RunSession core (T010; FR-013, FR-015, FR-018, FR-035, FR-036, R3, R6)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.gui.conftest import EXAMPLE_CONFIG, FakeEngine, car_view, snapshot

from assignment_3.dispatch import Esp32SettingsMissingError
from assignment_3.engine import (
    DispatcherAnswerError,
    EngineFailedError,
    OutputWriteError,
    RequestFileError,
    RequestRejectedError,
    RowProblem,
    SimulationEngine,
)
from assignment_3.gui import session as session_module
from assignment_3.gui.cars import CarDraft, CarList
from assignment_3.gui.messages import UiMessage
from assignment_3.gui.pace import MAX_SPEED, MIN_SPEED, FrameClock, SpeedControl
from assignment_3.gui.session import (
    METHOD_NAMES,
    BuiltEngine,
    CommandResult,
    RunSession,
    RunSource,
    RunState,
    open_session,
)
from assignment_3.model import (
    DispatcherName,
    Request,
    Response,
    Violation,
    parse_runtime_config,
    parse_simulation_config,
)

RUNTIME = parse_runtime_config({})


class _Dispatcher:
    """Counts ``close`` calls."""

    def __init__(self) -> None:
        self.closed = 0

    def close(self) -> None:
        self.closed += 1


class _NoCloseDispatcher:
    """A dispatcher without ``close``."""


def _document() -> dict[str, Any]:
    return json.loads(Path(EXAMPLE_CONFIG).read_text(encoding="utf-8"))


def _make(*snapshots: Any, dispatcher: object | None = None) -> tuple[RunSession, FakeEngine]:
    cars = CarList.from_document(_document())
    engine = FakeEngine(parse_simulation_config(_document()), snapshots)
    session = RunSession(RunSource(Path(EXAMPLE_CONFIG)), RUNTIME, cars, engine, dispatcher)
    return session, engine


def _answer_error() -> DispatcherAnswerError:
    return DispatcherAnswerError(
        Request("R1", 1.0, 0, 5),
        Response("R1", "E9"),
        [Violation("runtime", 8, "/elevator_id", "no such car")],
    )


# --- new session ---------------------------------------------------------------------------


def test_new_session_is_paused_at_time_zero() -> None:
    session, engine = _make()
    assert session.state is RunState.PAUSED
    assert session.snapshot().time_s == 0.0
    assert engine.advance_steps == []


def test_new_session_fields() -> None:
    session, engine = _make()
    assert session.engine is engine
    assert session.runtime is RUNTIME
    assert session.method is RUNTIME.dispatcher.name
    assert isinstance(session.speed, SpeedControl)
    assert session.speed.factor == RUNTIME.gui.speed_factor
    assert session.inspected is None
    assert session.message is None
    assert isinstance(session.cars, CarList)


def test_advance_while_paused_calls_nothing() -> None:
    session, engine = _make()
    result = session.advance(0.1)
    assert result.ok
    assert engine.advance_steps == []
    assert engine.snapshot_calls == 1  # only the first snapshot, taken at construction


# --- start / pause / resume ----------------------------------------------------------------


def test_start_runs() -> None:
    session, _ = _make()
    result = session.start()
    assert result == CommandResult(ok=True)
    assert session.state is RunState.RUNNING


def test_start_while_running_is_refused_without_change() -> None:
    session, _ = _make()
    session.start()
    assert not session.start().ok
    assert not session.resume().ok
    assert session.state is RunState.RUNNING


def test_pause_then_resume() -> None:
    session, engine = _make()
    session.start()
    assert session.pause().ok
    assert session.state is RunState.PAUSED
    session.advance(0.1)
    assert engine.advance_steps == []
    assert session.resume().ok
    assert session.state is RunState.RUNNING


def test_pause_while_paused_is_refused() -> None:
    session, _ = _make()
    assert not session.pause().ok
    assert session.state is RunState.PAUSED


def test_start_restarts_the_frame_clock() -> None:
    ticks = iter([0.0, 100.0, 100.1])
    session, _ = _make()
    session.clock.now = lambda: next(ticks)
    session.clock.tick()  # reference at 0.0
    session.start()  # forgets the reference: the paused 100 s are not counted
    assert session.clock.tick() == 0.0
    assert session.clock.tick() == pytest.approx(0.1)


# --- advance -------------------------------------------------------------------------------


def test_advance_scales_by_speed() -> None:
    session, engine = _make()
    session.speed.factor = 2.0
    session.start()
    assert session.advance(0.1).ok
    assert engine.advance_steps == [pytest.approx(0.2)]


def test_a_three_second_gap_is_capped() -> None:
    session, engine = _make()
    session.speed.factor = 1.0
    session.start()
    session.advance(3.0)
    assert engine.advance_steps == [0.25]


def test_the_cap_applies_before_the_speed() -> None:
    session, engine = _make()
    session.speed.factor = 4.0
    session.start()
    session.advance(3.0)
    assert engine.advance_steps == [1.0]


def test_cap_follows_the_clocks_max_step() -> None:
    session, engine = _make()
    session.speed.factor = 1.0
    session.clock.max_step_s = 0.1
    session.start()
    session.advance(3.0)
    assert engine.advance_steps == [0.1]


@pytest.mark.parametrize("bad", [0.0, -1.0, float("nan")])
def test_non_positive_or_nan_dt_does_not_call_the_engine(bad: float) -> None:
    session, engine = _make()
    session.start()
    assert session.advance(bad).ok
    assert engine.advance_steps == []
    assert session.state is RunState.RUNNING


def test_infinite_dt_is_capped_like_any_long_gap() -> None:
    session, engine = _make()
    session.speed.factor = 1.0
    session.start()
    assert session.advance(float("inf")).ok
    assert engine.advance_steps == [0.25]


def test_finished_snapshot_moves_to_finished_and_stops_advancing() -> None:
    session, engine = _make(snapshot(time_s=1.0, finished=True))
    session.start()
    assert session.advance(0.1).ok
    assert session.state is RunState.FINISHED
    assert len(engine.advance_steps) == 1
    assert session.advance(0.1).ok
    assert len(engine.advance_steps) == 1


def test_unfinished_snapshot_keeps_running() -> None:
    session, _ = _make(snapshot(time_s=1.0, finished=False))
    session.start()
    session.advance(0.1)
    assert session.state is RunState.RUNNING


def test_finished_then_pause_then_start_advances_once_more() -> None:
    session, engine = _make(snapshot(finished=True))
    session.start()
    session.advance(0.1)
    assert session.pause().ok
    assert session.state is RunState.PAUSED
    assert session.start().ok
    session.advance(0.1)
    assert len(engine.advance_steps) == 2
    assert session.state is RunState.FINISHED


def test_start_is_refused_in_finished() -> None:
    session, _ = _make(snapshot(finished=True))
    session.start()
    session.advance(0.1)
    assert not session.start().ok
    assert session.state is RunState.FINISHED


# --- failures ------------------------------------------------------------------------------


@pytest.mark.parametrize("error", [_answer_error(), EngineFailedError()])
def test_engine_errors_move_to_failed_with_a_message(error: Exception) -> None:
    session, engine = _make()
    engine.fail_next("advance", error)
    session.start()
    result = session.advance(0.1)
    assert not result.ok
    assert session.state is RunState.FAILED
    assert isinstance(result.message, UiMessage)
    assert result.message.level == "error"
    assert session.message == result.message
    assert "Traceback" not in "".join(result.message.lines)


def test_failed_engine_from_the_engine_state_moves_to_failed() -> None:
    session, engine = _make()
    engine.fail_engine()
    session.start()
    session.advance(0.1)
    assert session.state is RunState.FAILED


def test_failed_refuses_every_present_command() -> None:
    session, engine = _make()
    engine.fail_next("advance", EngineFailedError())
    session.start()
    session.advance(0.1)
    shown = session.message
    calls_before = list(engine.advance_steps)
    for command in (session.start, session.resume, session.pause):
        result = command()
        assert not result.ok
        assert result.message is not None
    assert not session.advance(0.1).ok
    assert engine.advance_steps == calls_before
    assert session.state is RunState.FAILED
    assert session.message == shown


def test_unexpected_engine_error_fails_the_run_with_an_error_message() -> None:
    session, engine = _make()
    engine.fail_next("advance", RuntimeError("boom\nsecond line"))
    session.start()
    result = session.advance(0.1)
    assert not result.ok
    assert result.message is not None
    assert result.message.level == "error"
    assert session.state is RunState.FAILED
    assert session.message == result.message


def test_snapshot_error_while_advancing_fails_the_run() -> None:
    session, engine = _make()
    engine.fail_next("snapshot", RuntimeError("bad snapshot"))
    session.start()
    result = session.advance(0.1)
    assert not result.ok
    assert session.state is RunState.FAILED
    assert session.message is not None
    assert session.message.level == "error"


# --- close ---------------------------------------------------------------------------------


def test_close_closes_the_dispatcher_once() -> None:
    dispatcher = _Dispatcher()
    session, _ = _make(dispatcher=dispatcher)
    assert session.close().ok
    assert session.close().ok
    assert dispatcher.closed == 1


def test_close_without_a_dispatcher_or_without_close_is_safe() -> None:
    assert _make()[0].close().ok
    assert _make(dispatcher=_NoCloseDispatcher())[0].close().ok


def test_close_works_in_failed_state() -> None:
    dispatcher = _Dispatcher()
    session, engine = _make(dispatcher=dispatcher)
    engine.fail_next("advance", EngineFailedError())
    session.start()
    session.advance(0.1)
    assert session.close().ok
    assert dispatcher.closed == 1


def test_close_error_does_not_escape() -> None:
    class Broken:
        def close(self) -> None:
            raise OSError("socket gone")

    session, _ = _make(dispatcher=Broken())
    result = session.close()
    assert not result.ok
    assert result.message is not None
    assert session.message is not None
    assert session.message.level == "error"
    assert session.close().ok  # already closed


def test_commands_after_close_are_refused_without_engine_calls() -> None:
    session, engine = _make()
    session.close()
    calls = engine.snapshot_calls
    for command in (session.start, session.resume, session.pause):
        assert not command().ok
    assert not session.advance(0.1).ok
    assert engine.advance_steps == []
    assert engine.snapshot_calls == calls
    assert session.state is RunState.PAUSED


def test_advance_after_close_of_a_running_session_is_refused() -> None:
    session, engine = _make()
    session.start()
    session.close()
    assert not session.advance(0.1).ok
    assert engine.advance_steps == []


# --- snapshot ------------------------------------------------------------------------------


def test_snapshot_is_the_engines() -> None:
    expected = snapshot(time_s=2.5, elevators=[car_view("A", floor=1)])
    session, _ = _make(expected)
    assert session.snapshot() == expected


def test_snapshot_after_advance_reuses_the_cached_one() -> None:
    session, engine = _make()
    session.start()
    session.advance(0.1)
    calls = engine.snapshot_calls
    session.snapshot()
    assert engine.snapshot_calls == calls  # the view costs no second engine.snapshot()


def test_snapshot_while_paused_asks_the_engine() -> None:
    first = snapshot(time_s=0.0)
    later = snapshot(time_s=5.0)
    session, engine = _make(first, later)
    assert session.snapshot() == first  # taken at construction
    assert session.snapshot() == later
    assert engine.snapshot_calls == 2


def test_failing_snapshot_returns_the_last_good_one_and_fails_the_run() -> None:
    good = snapshot(time_s=2.5, elevators=[car_view("A", floor=1)])
    session, engine = _make(good)
    assert session.snapshot() == good
    engine.fail_next("snapshot", RuntimeError("no snapshot"))
    assert session.snapshot() == good
    assert session.state is RunState.FAILED
    assert session.message is not None
    assert session.message.level == "error"


def test_failing_first_snapshot_gives_an_idle_one_and_fails_the_run() -> None:
    config = parse_simulation_config(_document())
    engine = FakeEngine(config)
    engine.fail_next("snapshot", RuntimeError("no snapshot"))
    cars = CarList.from_document(_document())
    session = RunSession(RunSource(Path(EXAMPLE_CONFIG)), RUNTIME, cars, engine)
    assert session.state is RunState.FAILED
    assert session.message is not None
    shown = session.snapshot()
    assert [c.elevator_id for c in shown.elevators] == [e.id for e in config.building.elevators]
    assert shown.time_s == 0.0
    assert not shown.finished


# --- open_session --------------------------------------------------------------------------


def test_open_session_returns_a_paused_session_that_can_run_and_close() -> None:
    session = open_session(RunSource.from_args(None, None, None))
    assert isinstance(session, RunSession)
    assert isinstance(session.engine, SimulationEngine)
    assert session.state is RunState.PAUSED
    assert session.method is DispatcherName.COST_INSERTION
    assert session.close().ok


def test_view_state_reports_the_session_values() -> None:
    session, _ = _make()
    session.speed.factor = 1.0
    session.start()
    session.speed.faster()
    view = session.view_state()
    assert view.config is session.cars.config
    assert (view.state, view.speed_factor, view.speed_text) == ("RUNNING", 2.0, "×2")
    assert view.method == str(session.method)
    assert view.inspected is None


# --- T015: pace commands --------------------------------------------------------------------


@pytest.mark.parametrize("state", ["PAUSED", "RUNNING", "FINISHED"])
def test_faster_and_slower_change_the_speed_within_limits(state: str) -> None:
    session, _ = _make()
    session.state = RunState(state)
    session.speed.factor = 1.0
    assert session.faster().ok
    assert session.speed.factor == 2.0
    for _ in range(10):
        session.faster()
    assert session.speed.factor == MAX_SPEED
    for _ in range(20):
        assert session.slower().ok
    assert session.speed.factor == MIN_SPEED


def test_faster_and_slower_are_refused_when_failed() -> None:
    session, engine = _make()
    session.start()
    engine.fail_next("advance", EngineFailedError())
    session.advance(0.1)
    assert session.state is RunState.FAILED
    before = session.speed.factor
    assert not session.faster().ok
    assert not session.slower().ok
    assert session.speed.factor == before


def test_resume_does_not_count_paused_time() -> None:
    now = [10.0]
    session, engine = _make()
    session.clock = FrameClock(lambda: now[0])
    session.start()
    session.clock.tick()
    now[0] += 0.1
    session.advance(session.clock.tick())
    session.pause()
    now[0] += 30.0
    session.resume()
    assert session.clock.tick() == 0.0
    now[0] += 0.05
    session.advance(session.clock.tick())
    assert engine.advance_steps == pytest.approx([0.1, 0.05])


# --- error policy (review of T012-T016) -------------------------------------------------------


def test_engine_and_connection_errors_fail_without_a_traceback_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    for error in (EngineFailedError(), ConnectionResetError("link lost")):
        session, engine = _make()
        session.start()
        engine.fail_next("advance", error)
        with caplog.at_level("ERROR", logger="assignment_3.gui.session"):
            session.advance(0.1)
        assert session.state is RunState.FAILED
        assert caplog.records == []


def test_a_bug_in_the_engine_fails_the_run_and_logs_the_traceback(
    caplog: pytest.LogCaptureFixture,
) -> None:
    session, engine = _make()
    session.start()
    engine.fail_next("advance", TypeError("bug"))
    with caplog.at_level("ERROR", logger="assignment_3.gui.session"):
        session.advance(0.1)
    assert session.state is RunState.FAILED
    assert [r.exc_info[0] for r in caplog.records if r.exc_info] == [TypeError]


def test_a_failed_session_stops_asking_the_engine_for_snapshots() -> None:
    session, engine = _make()
    session.start()
    engine.fail_next("advance", EngineFailedError())
    session.advance(0.1)
    before = engine.snapshot_calls
    last = session.snapshot()
    for _ in range(5):
        assert session.snapshot() is last
    assert engine.snapshot_calls == before


# --- add_passenger (T019, FR-020 - FR-022, SC-004) ---------------------------------------------


def test_add_passenger_returns_the_new_ids() -> None:
    session, engine = _make()
    first = session.add_passenger(3, 9)
    second = session.add_passenger(9, 0)
    assert (first.ok, first.value) == (True, "M1")
    assert (second.ok, second.value) == (True, "M2")
    assert engine.added_requests == [(3, 9), (9, 0)]


def test_add_passenger_refusal_carries_the_engine_reasons() -> None:
    session, engine = _make()
    engine.fail_next("add_request", RequestRejectedError(3, 3, ["source equals destination"]))
    result = session.add_passenger(3, 3)
    assert not result.ok
    assert result.message is not None
    assert result.message.title == "Passenger refused"
    assert "source equals destination" in result.message.lines
    assert session.state is RunState.PAUSED


def test_add_passenger_refreshes_the_snapshot() -> None:
    later = snapshot(time_s=0.0, elevators=[car_view("E1"), car_view("E2", floor=12)])
    session, engine = _make(snapshot(), later)
    session.snapshot()
    calls = engine.snapshot_calls
    session.add_passenger(3, 9)
    assert engine.snapshot_calls == calls + 1
    assert session.snapshot() is later


def test_add_passenger_in_finished_returns_to_running() -> None:
    session, _ = _make(snapshot(finished=True))
    session.start()
    session.advance(0.1)
    assert session.state is RunState.FINISHED
    assert session.add_passenger(0, 5).ok
    assert session.state is RunState.RUNNING


def test_add_passenger_in_paused_stays_paused() -> None:
    session, _ = _make(snapshot(finished=True))
    session.start()
    session.advance(0.1)
    assert session.pause().ok
    assert session.state is RunState.PAUSED
    assert session.add_passenger(0, 5).ok
    assert session.state is RunState.PAUSED


def test_add_passenger_refused_in_failed() -> None:
    session, engine = _make()
    session.start()
    engine.fail_next("advance", EngineFailedError())
    session.advance(0.1)
    result = session.add_passenger(0, 5)
    assert not result.ok
    assert engine.added_requests == []


def test_add_passenger_engine_failure_moves_to_failed() -> None:
    session, engine = _make()
    engine.fail_next("add_request", EngineFailedError())
    result = session.add_passenger(0, 5)
    assert not result.ok
    assert session.state is RunState.FAILED


# --- choose_method (T021, FR-023 - FR-025, R1) ------------------------------------------------


class _Builds:
    """Stands in for ``build_engine_and_dispatcher``: records calls, returns fresh fakes."""

    def __init__(self, events: list[str], error: Exception | None = None) -> None:
        self.events = events
        self.error = error
        self.calls: list[tuple[Any, ...]] = []
        self.built: list[tuple[FakeEngine, _Dispatcher]] = []

    def __call__(
        self, source: RunSource, cars: CarList, method: DispatcherName, runtime: Any
    ) -> BuiltEngine:
        self.calls.append((source, cars, method, runtime))
        self.events.append(f"build {method}")
        if self.error is not None:
            raise self.error
        engine, dispatcher = FakeEngine(cars.config), _Dispatcher()
        self.built.append((engine, dispatcher))
        return BuiltEngine(engine, dispatcher)


class _LoggingDispatcher(_Dispatcher):
    def __init__(self, events: list[str]) -> None:
        super().__init__()
        self.events = events

    def close(self) -> None:
        self.events.append("close old")
        super().close()


def _method_session(
    monkeypatch: pytest.MonkeyPatch, *snapshots: Any, error: Exception | None = None
) -> tuple[RunSession, FakeEngine, _LoggingDispatcher, _Builds]:
    events: list[str] = []
    old = _LoggingDispatcher(events)
    session, engine = _make(*snapshots, dispatcher=old)
    builds = _Builds(events, error)
    monkeypatch.setattr(session_module, "build_engine_and_dispatcher", builds)
    return session, engine, old, builds


def test_method_names_in_order() -> None:
    assert METHOD_NAMES == ("FCFS", "SCAN", "CostInsertion", "Remote")


def test_choosing_the_same_method_is_a_no_op(monkeypatch: pytest.MonkeyPatch) -> None:
    session, engine, _, builds = _method_session(monkeypatch)
    assert session.choose_method(session.method).ok
    assert builds.calls == []
    assert session.engine is engine


def test_choosing_at_time_zero_rebuilds_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    session, _, old, builds = _method_session(monkeypatch)
    result = session.choose_method(DispatcherName.FCFS)
    assert result.ok and not result.needs_confirmation
    ((source, cars, method, runtime),) = builds.calls
    assert (source, cars, method, runtime) == (
        session.source,
        session.cars,
        DispatcherName.FCFS,
        session.runtime,
    )
    new_engine, new_dispatcher = builds.built[0]
    assert session.engine is new_engine
    assert session.dispatcher is new_dispatcher
    assert session.method is DispatcherName.FCFS
    assert old.closed == 1
    assert session.view_state().method == "FCFS"


def test_choosing_on_a_started_run_needs_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    session, engine, old, builds = _method_session(monkeypatch, snapshot(time_s=12.0))
    method = session.method
    result = session.choose_method(DispatcherName.FCFS)
    assert result.needs_confirmation and not result.ok
    assert builds.calls == []
    assert (session.engine, session.method, old.closed) == (engine, method, 0)


def test_confirmed_choice_restarts_paused_at_zero_and_keeps_the_cars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, _, old, builds = _method_session(monkeypatch, snapshot(time_s=12.0))
    session.cars = session.cars.with_floors("E2", [0, 10, 12])
    edited = session.cars
    session.start()
    result = session.choose_method(DispatcherName.SCAN, confirmed=True)
    assert result.ok
    assert session.state is RunState.PAUSED
    assert session.snapshot().time_s == 0.0
    assert session.method is DispatcherName.SCAN
    assert session.cars is edited
    assert builds.calls[0][1] is edited
    assert old.events == ["build SCAN", "close old"]


def test_failed_build_keeps_the_old_engine_and_method(monkeypatch: pytest.MonkeyPatch) -> None:
    error = Esp32SettingsMissingError()
    session, engine, old, _ = _method_session(monkeypatch, error=error)
    method = session.method
    result = session.choose_method(DispatcherName.REMOTE)
    assert not result.ok
    assert result.message is not None
    assert (session.engine, session.method, session.dispatcher) == (engine, method, old)
    assert old.closed == 0
    assert session.state is RunState.PAUSED


def test_choose_method_refused_in_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    session, engine, _, builds = _method_session(monkeypatch)
    session.start()
    engine.fail_next("advance", EngineFailedError())
    session.advance(0.1)
    assert not session.choose_method(DispatcherName.FCFS).ok
    assert builds.calls == []


def test_old_dispatcher_close_error_does_not_undo_the_switch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, _, old, builds = _method_session(monkeypatch)

    def broken_close() -> None:
        raise OSError("socket gone")

    monkeypatch.setattr(old, "close", broken_close)
    result = session.choose_method(DispatcherName.FCFS)
    assert result.ok
    assert session.engine is builds.built[0][0]
    assert session.method is DispatcherName.FCFS


# --- cars and reset (T023, FR-026, FR-028 - FR-031) -------------------------------------------


def _started(*extra: Any) -> tuple[RunSession, FakeEngine]:
    session, engine = _make(snapshot(time_s=8.0), *extra)
    return session, engine


def test_car_changes_on_a_started_run_need_confirmation() -> None:
    session, engine = _started()
    cars = session.cars
    add = session.add_car(cars.draft_for_add())
    edit = session.edit_car(CarDraft("E2", (0, 10, 12), "E2"))
    remove = session.remove_car()
    for result in (add, edit, remove):
        assert result.needs_confirmation and not result.ok
    assert session.cars is cars
    assert engine.reset_configs == []


def test_add_car_at_time_zero_resets_the_engine_with_the_new_building() -> None:
    session, engine = _make()
    result = session.add_car(session.cars.draft_for_add())
    assert result.ok
    assert [e.id for e in session.cars.config.building.elevators] == ["E1", "E2", "E3"]
    assert engine.reset_configs == [session.cars.config]
    assert session.state is RunState.PAUSED


def test_confirmed_edit_restarts_paused_at_zero() -> None:
    session, engine = _make()
    session.start()
    session.advance(0.5)
    assert session.snapshot().time_s > 0
    assert session.edit_car(CarDraft("E2", (0, 10, 12), "E2")).needs_confirmation
    result = session.edit_car(CarDraft("E2", (0, 10, 12), "E2"), confirmed=True)
    assert result.ok
    assert session.cars.edited
    assert engine.reset_configs == [session.cars.config]
    assert session.state is RunState.PAUSED
    assert session.snapshot().time_s == 0.0


def test_refused_edit_keeps_the_old_cars_and_engine() -> None:
    session, engine = _make()
    cars = session.cars
    result = session.edit_car(CarDraft("E2", (0, 12), "E2"))
    assert not result.ok
    assert result.message is not None and result.message.lines
    assert session.cars is cars
    assert engine.reset_configs == []


def test_engine_reset_refusal_keeps_the_old_cars() -> None:
    session, engine = _make()
    cars = session.cars
    engine.fail_next("reset", RequestFileError([RowProblem(2, "R1", "no elevator serves 1 and 2")]))
    result = session.remove_car()
    assert not result.ok
    assert result.message is not None
    assert any("no elevator serves" in line for line in result.message.lines)
    assert session.cars is cars


def test_remove_car_at_one_car_is_refused() -> None:
    session, engine = _make()
    assert session.remove_car().ok
    assert session.cars.count == 1
    result = session.remove_car()
    assert not result.ok
    assert session.cars.count == 1


def test_removing_the_inspected_car_clears_the_inspector() -> None:
    session, _ = _make()
    session.inspect("E2")
    assert session.remove_car().ok
    assert session.inspected is None


def test_car_changes_refused_in_failed() -> None:
    session, engine = _make()
    session.start()
    engine.fail_next("advance", EngineFailedError())
    session.advance(0.1)
    assert not session.add_car(session.cars.draft_for_add()).ok
    assert not session.remove_car().ok
    assert engine.reset_configs == []


def test_reset_from_failed_returns_to_paused_at_zero() -> None:
    session, engine = _make()
    session.start()
    engine.fail_next("advance", EngineFailedError())
    session.advance(0.1)
    assert session.state is RunState.FAILED
    result = session.reset()
    assert result.ok
    assert session.state is RunState.PAUSED
    assert session.message is None
    assert engine.reset_configs == [session.cars.config]
    assert session.snapshot().time_s == 0.0


def test_reset_restarts_manual_ids() -> None:
    session, _ = _make()
    session.add_passenger(0, 5)
    session.reset()
    assert session.add_passenger(0, 5).value == "M1"


def test_failed_reset_keeps_the_state_and_shows_the_error() -> None:
    session, engine = _make()
    engine.fail_next("reset", RequestFileError([RowProblem(2, "R1", "bad row")]))
    result = session.reset()
    assert not result.ok
    assert result.message is not None
    assert session.state is RunState.PAUSED


def test_reset_configure_failure_resyncs_the_old_building() -> None:
    """A reset that fails after validation (dispatcher configure) is undone with the old cars."""
    session, engine = _make()
    cars = session.cars
    engine.fail_next("reset", OSError("esp32 link lost"))
    result = session.remove_car()
    assert not result.ok
    assert session.cars is cars
    assert engine.reset_configs[-1] is cars.config
    assert len(engine.reset_configs) == 2
    assert session.state is RunState.PAUSED


def test_failed_resync_moves_to_failed() -> None:
    session, engine = _make()
    engine.fail_next("reset", OSError("esp32 link lost"))
    engine.fail_next("reset", OSError("still lost"))
    result = session.remove_car()
    assert not result.ok
    assert session.state is RunState.FAILED


def test_validation_refusal_needs_no_resync() -> None:
    session, engine = _make()
    engine.fail_next("reset", RequestFileError([RowProblem(2, "R1", "unserved")]))
    session.remove_car()
    assert len(engine.reset_configs) == 1


def test_manual_passenger_at_time_zero_counts_as_started(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, _, _, builds = _method_session(monkeypatch)
    assert session.add_passenger(3, 9).ok
    assert session.choose_method(DispatcherName.FCFS).needs_confirmation
    assert session.remove_car().needs_confirmation
    assert builds.calls == []
    assert session.reset().ok
    assert session.remove_car().ok


def test_restart_into_failed_is_reported_as_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    session, engine = _make()
    engine.fail_next("snapshot", EngineFailedError())
    result = session.remove_car()
    assert not result.ok
    assert session.state is RunState.FAILED


# --- load_requests and save_results (T025, FR-033, FR-034) ------------------------------------


def test_load_requests_on_a_started_run_needs_confirmation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    session, engine, _, builds = _method_session(monkeypatch, snapshot(time_s=3.0))
    source = session.source
    result = session.load_requests(tmp_path / "r.csv")
    assert result.needs_confirmation and not result.ok
    assert builds.calls == []
    assert (session.source, session.engine) == (source, engine)


def test_confirmed_load_rebuilds_with_the_new_file_and_current_cars(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    session, _, old, builds = _method_session(monkeypatch, snapshot(time_s=3.0))
    path = tmp_path / "r.csv"
    result = session.load_requests(path, confirmed=True)
    assert result.ok
    ((source, cars, method, _),) = builds.calls
    assert source == RunSource(session.source.config_path, path, session.source.runtime_path)
    assert (cars, method) == (session.cars, session.method)
    assert session.source.requests_path == path
    assert session.engine is builds.built[0][0]
    assert session.state is RunState.PAUSED
    assert old.closed == 1


def test_failed_load_keeps_the_old_source_and_engine(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    error = RequestFileError([RowProblem(1, None, "bad header"), RowProblem(3, "R2", "floor 99")])
    session, engine, old, _ = _method_session(monkeypatch, error=error)
    source = session.source
    result = session.load_requests(tmp_path / "bad.csv")
    assert not result.ok
    assert result.message is not None and len(result.message.lines) == 2
    assert (session.source, session.engine, old.closed) == (source, engine, 0)


def test_load_requests_refused_in_failed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    session, engine, _, builds = _method_session(monkeypatch)
    session.start()
    engine.fail_next("advance", EngineFailedError())
    session.advance(0.1)
    assert not session.load_requests(tmp_path / "r.csv").ok
    assert builds.calls == []


def test_save_results_writes_through_the_engine(tmp_path: Path) -> None:
    session, engine = _make()
    result = session.save_results(tmp_path)
    assert (result.ok, result.value) == (True, str(tmp_path))
    assert engine.written_folders == [tmp_path]


def test_save_error_is_shown_and_the_run_goes_on(tmp_path: Path) -> None:
    session, engine = _make()
    session.start()
    engine.fail_next("write_outputs", OutputWriteError(tmp_path, "read-only folder"))
    result = session.save_results(tmp_path)
    assert not result.ok
    assert result.message is not None and result.message.level == "error"
    assert session.state is RunState.RUNNING


def test_save_results_refused_in_failed(tmp_path: Path) -> None:
    session, engine = _make()
    session.start()
    engine.fail_next("advance", EngineFailedError())
    session.advance(0.1)
    assert not session.save_results(tmp_path).ok
    assert engine.written_folders == []


# --- inspect (T017, FR-019) ------------------------------------------------------------------


def test_inspect_sets_and_clears_the_inspected_car() -> None:
    session, _ = _make()
    assert session.inspect("E2") == CommandResult(ok=True)
    assert session.inspected == "E2"
    assert session.view_state().inspected == "E2"
    assert session.inspect(None) == CommandResult(ok=True)
    assert session.inspected is None


def test_inspect_missing_car_is_refused_and_keeps_the_old_choice() -> None:
    session, _ = _make()
    session.inspect("E1")
    result = session.inspect("E9")
    assert not result.ok
    assert result.message is not None
    assert "E9" in " ".join(result.message.lines)
    assert session.inspected == "E1"


def test_inspect_is_accepted_in_failed() -> None:
    session, engine = _make()
    session.start()
    engine.fail_next("advance", EngineFailedError())
    session.advance(0.1)
    assert session.state is RunState.FAILED
    assert session.inspect("E1").ok
    assert session.inspected == "E1"


def test_inspection_is_dropped_when_its_car_leaves_the_building() -> None:
    session, _ = _make()
    session.inspect("E2")
    session.cars = session.cars.remove_last()
    session._drop_missing_inspection()
    assert session.inspected is None
