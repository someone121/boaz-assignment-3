"""The error-path sweep (T027; FR-035, FR-036, SC-008).

For every ``RunSession`` command and every error the engine, the loaders or the link can
raise for it, the command returns a ``CommandResult`` with a message, no exception escapes,
and the state is unchanged or ``FAILED``. In ``FAILED`` only ``reset`` is accepted.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from tests.gui.conftest import EXAMPLE_CONFIG, FakeEngine

from assignment_3.dispatch import Esp32SettingsMissingError, UnknownDispatcherError
from assignment_3.engine import (
    DispatcherAnswerError,
    EngineFailedError,
    OutputWriteError,
    RequestFileError,
    RequestRejectedError,
    RowProblem,
)
from assignment_3.gui import session as session_module
from assignment_3.gui.cars import CarList
from assignment_3.gui.session import CommandResult, RunSession, RunSource, RunState
from assignment_3.model import (
    DispatcherName,
    Request,
    Response,
    Violation,
    parse_runtime_config,
    parse_simulation_config,
)

RUNTIME = parse_runtime_config({})


def _errors() -> dict[str, Exception]:
    """One instance of every error a session command can meet."""
    return {
        "engine_failed": EngineFailedError(),
        "dispatcher_answer": DispatcherAnswerError(
            Request("R1", 1.0, 0, 5),
            Response("R1", "E9"),
            [Violation("runtime", 8, "/elevator_id", "no such car")],
        ),
        "request_rejected": RequestRejectedError(3, 3, ["same floor"]),
        "request_file": RequestFileError([RowProblem(2, "R1", "floor 99 is not in the building")]),
        "output_write": OutputWriteError(Path("out"), "read-only folder"),
        "os_error": OSError("esp32 link lost"),
        "unexpected": RuntimeError("a bug"),
    }


ERROR_NAMES = sorted(_errors())

# (command name, engine method that fails for it, how to call it)
ENGINE_COMMANDS: list[tuple[str, str, Callable[[RunSession, Path], CommandResult]]] = [
    ("advance", "advance", lambda s, _: s.advance(0.1)),
    ("add_passenger", "add_request", lambda s, _: s.add_passenger(0, 5)),
    ("reset", "reset", lambda s, _: s.reset()),
    ("add_car", "reset", lambda s, _: s.add_car(s.cars.draft_for_add())),
    ("remove_car", "reset", lambda s, _: s.remove_car()),
    ("save_results", "write_outputs", lambda s, folder: s.save_results(folder)),
]

BUILD_COMMANDS: list[tuple[str, Callable[[RunSession, Path], CommandResult]]] = [
    ("choose_method", lambda s, _: s.choose_method(DispatcherName.FCFS)),
    ("load_requests", lambda s, folder: s.load_requests(folder / "requests.csv")),
]

# Per command, the errors that are a plain refusal: the state must not change. Any other
# error may move the run to FAILED (for advance, every error does: FR-036).
_REFUSALS: dict[str, set[str]] = {
    "advance": set(),
    "add_passenger": {"request_rejected"},
    "reset": {"request_file"},
    "add_car": {"request_file"},
    "remove_car": {"request_file"},
    "save_results": {"output_write"},
}


def _session() -> tuple[RunSession, FakeEngine]:
    document = json.loads(Path(EXAMPLE_CONFIG).read_text(encoding="utf-8"))
    engine = FakeEngine(parse_simulation_config(document))
    cars = CarList.from_document(document)
    return RunSession(RunSource(Path(EXAMPLE_CONFIG)), RUNTIME, cars, engine), engine


def _check(result: CommandResult, before: RunState, after: RunState, refusal: bool) -> None:
    assert isinstance(result, CommandResult)
    assert not result.ok
    assert result.message is not None
    assert result.message.lines
    assert "Traceback" not in "\n".join(result.message.lines)
    if refusal:
        assert after is before
    else:
        assert after in (before, RunState.FAILED)


@pytest.mark.parametrize("error_name", ERROR_NAMES)
@pytest.mark.parametrize(
    ("command", "method", "call"), ENGINE_COMMANDS, ids=[c[0] for c in ENGINE_COMMANDS]
)
def test_engine_errors_never_escape(
    command: str,
    method: str,
    call: Callable[[RunSession, Path], CommandResult],
    error_name: str,
    tmp_path: Path,
) -> None:
    session, engine = _session()
    if command == "advance":
        session.start()
    before = session.state
    engine.fail_next(method, _errors()[error_name])
    # A failed car-change reset is followed by a resync reset; make that one fail too.
    refusal = error_name in _REFUSALS[command]
    if command in ("add_car", "remove_car") and not refusal:
        engine.fail_next("reset", OSError("still failing"))
    result = call(session, tmp_path)
    _check(result, before, session.state, refusal)


@pytest.mark.parametrize("error_name", ERROR_NAMES)
def test_snapshot_errors_move_to_failed_without_escaping(error_name: str) -> None:
    session, engine = _session()
    session.start()
    session.advance(0.1)
    engine.fail_next("snapshot", _errors()[error_name])
    result = session.add_passenger(0, 5)
    assert not result.ok
    assert session.state is RunState.FAILED
    assert session.message is not None


def _build_errors() -> dict[str, Exception]:
    errors = _errors()
    errors["esp32_settings_missing"] = Esp32SettingsMissingError()
    errors["unknown_dispatcher"] = UnknownDispatcherError("Fancy", ["FCFS", "SCAN"])
    return errors


@pytest.mark.parametrize("error_name", sorted(_build_errors()))
@pytest.mark.parametrize(("command", "call"), BUILD_COMMANDS, ids=[c[0] for c in BUILD_COMMANDS])
def test_build_errors_are_refusals(
    command: str,
    call: Callable[[RunSession, Path], CommandResult],
    error_name: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    error = _build_errors()[error_name]

    def failing_build(*_args: Any) -> Any:
        raise error

    monkeypatch.setattr(session_module, "build_engine_and_dispatcher", failing_build)
    session, engine = _session()
    source, method = session.source, session.method
    result = call(session, tmp_path)
    assert not result.ok
    assert result.message is not None and result.message.lines
    assert (session.engine, session.source, session.method) == (engine, source, method)
    assert session.state is RunState.PAUSED


ALL_BUT_RESET: list[tuple[str, Callable[[RunSession, Path], CommandResult]]] = [
    ("start", lambda s, _: s.start()),
    ("resume", lambda s, _: s.resume()),
    ("pause", lambda s, _: s.pause()),
    ("faster", lambda s, _: s.faster()),
    ("slower", lambda s, _: s.slower()),
    ("advance", lambda s, _: s.advance(0.1)),
    ("add_passenger", lambda s, _: s.add_passenger(0, 5)),
    ("choose_method", lambda s, _: s.choose_method(DispatcherName.FCFS, confirmed=True)),
    ("add_car", lambda s, _: s.add_car(s.cars.draft_for_add(), confirmed=True)),
    ("edit_car", lambda s, _: s.edit_car(s.cars.draft_for_edit("E1"), confirmed=True)),
    ("remove_car", lambda s, _: s.remove_car(confirmed=True)),
    ("load_requests", lambda s, folder: s.load_requests(folder / "r.csv", confirmed=True)),
    ("save_results", lambda s, folder: s.save_results(folder)),
]


def _failed_session() -> tuple[RunSession, FakeEngine]:
    session, engine = _session()
    session.start()
    engine.fail_next("advance", EngineFailedError())
    session.advance(0.1)
    assert session.state is RunState.FAILED
    return session, engine


@pytest.mark.parametrize(("command", "call"), ALL_BUT_RESET, ids=[c[0] for c in ALL_BUT_RESET])
def test_failed_accepts_only_reset(
    command: str, call: Callable[[RunSession, Path], CommandResult], tmp_path: Path
) -> None:
    session, engine = _failed_session()
    calls = (len(engine.advance_steps), len(engine.added_requests), len(engine.reset_configs))
    result = call(session, tmp_path)
    assert not result.ok
    assert session.state is RunState.FAILED
    after = (len(engine.advance_steps), len(engine.added_requests), len(engine.reset_configs))
    assert after == calls
    assert engine.written_folders == []


def test_reset_leaves_failed() -> None:
    session, _ = _failed_session()
    assert session.reset().ok
    assert session.state is RunState.PAUSED


def test_failed_snapshot_is_the_last_good_one() -> None:
    session, engine = _session()
    session.start()
    session.advance(0.1)
    good = session.snapshot()
    engine.fail_next("advance", EngineFailedError())
    session.advance(0.1)
    calls = engine.snapshot_calls
    assert session.snapshot() is good
    assert session.snapshot() is good
    assert engine.snapshot_calls == calls
