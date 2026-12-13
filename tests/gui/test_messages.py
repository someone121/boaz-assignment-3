"""Tests for turning errors into readable window messages (FR-035)."""

from __future__ import annotations

import dataclasses
import traceback
from pathlib import Path

import pytest

from assignment_3.dispatch import Esp32SettingsMissingError, UnknownDispatcherError
from assignment_3.engine import (
    DispatcherAnswerError,
    EngineFailedError,
    OutputWriteError,
    RequestFileError,
    RequestRejectedError,
    RowProblem,
)
from assignment_3.gui.messages import UiMessage, message_for
from assignment_3.model import (
    ConfigError,
    ConfigFileError,
    ContractValidationError,
    DispatcherName,
    Request,
    Response,
    RuntimeConfigError,
    Violation,
)

_VIOLATIONS = (
    Violation("schema", None, "/building/floors", "must have at least 2 items"),
    Violation("semantic", 3, "/building/elevators/0/id", "duplicate id"),
)


class _Odd(Exception):
    """An exception type the module has never heard of."""


def _all_errors() -> list[Exception]:
    request = Request("R7", 1.0, 0, 5)
    return [
        RequestRejectedError(0, 5, ["floor 5 does not exist"]),
        RequestFileError([RowProblem(3, "R2", "unknown floor")], Path("requests.csv")),
        ContractValidationError(_VIOLATIONS),
        ConfigFileError(_VIOLATIONS, Path("config.json")),
        RuntimeConfigError(_VIOLATIONS),
        DispatcherAnswerError(
            request, Response("R7", "E9"), [Violation("runtime", 8, "/elevator_id", "no such car")]
        ),
        EngineFailedError(),
        OutputWriteError(Path("out"), "disk full"),
        UnknownDispatcherError(DispatcherName.REMOTE, (DispatcherName.FCFS,)),
        Esp32SettingsMissingError(),
        ConnectionRefusedError(111, "refused"),
        TimeoutError("timed out"),
        FileNotFoundError(2, "No such file", "x.csv"),
        _Odd("boom"),
    ]


def test_ui_message_is_frozen() -> None:
    message = UiMessage("info", "t", ("a",))
    with pytest.raises(dataclasses.FrozenInstanceError):
        message.title = "other"  # type: ignore[misc]


def test_request_rejected_gives_its_reasons() -> None:
    error = RequestRejectedError(0, 5, ["floor 5 does not exist", "src equals dst"])
    message = message_for(error)
    assert message.level == "error"
    assert message.lines == ("floor 5 does not exist", "src equals dst")


def test_request_file_error_one_line_per_problem() -> None:
    error = RequestFileError(
        [RowProblem(3, "R2", "unknown floor"), RowProblem(9, "R8", "time goes back")]
    )
    lines = message_for(error).lines
    assert len(lines) == 2
    assert "line 3" in lines[0] and "R2" in lines[0] and "unknown floor" in lines[0]
    assert "line 9" in lines[1] and "R8" in lines[1]


def test_contract_validation_one_line_per_violation_with_path() -> None:
    lines = message_for(ContractValidationError(_VIOLATIONS)).lines
    assert len(lines) == 2
    assert "/building/floors" in lines[0]
    assert "/building/elevators/0/id" in lines[1]


@pytest.mark.parametrize(
    ("kind", "title"),
    [
        (ConfigFileError, "Configuration file problem"),
        (RuntimeConfigError, "Runtime settings problem"),
        (ContractValidationError, "Contract violation"),
    ],
)
def test_config_errors_list_violations_and_file(kind: type[ConfigError], title: str) -> None:
    message = message_for(kind(_VIOLATIONS, Path("c.json")))
    assert message.level == "error"
    assert message.title == title
    assert "duplicate id" in message.lines[-1]
    assert any("c.json" in line for line in message.lines)


def test_config_error_without_path_has_only_violation_lines() -> None:
    assert len(message_for(ConfigFileError(_VIOLATIONS)).lines) == 2


def test_request_file_error_names_the_file() -> None:
    error = RequestFileError([RowProblem(3, "R2", "unknown floor")], Path("reqs.csv"))
    lines = message_for(error).lines
    assert any("reqs.csv" in line for line in lines)
    assert len(lines) == 2


@pytest.mark.parametrize("error", [ConnectionRefusedError(111, "refused"), TimeoutError("late")])
def test_connection_errors_have_their_own_title(error: OSError) -> None:
    message = message_for(error)
    assert message.title == "Connection problem"
    assert message.lines


def test_dispatcher_answer_names_request_and_elevator() -> None:
    error = DispatcherAnswerError(
        Request("R7", 1.0, 0, 5),
        Response("R7", "E9"),
        [Violation("runtime", 8, "/elevator_id", "no such car")],
    )
    text = " ".join(message_for(error).lines)
    assert "R7" in text and "E9" in text and "no such car" in text
    assert "cannot serve" not in text


def test_engine_failed_mentions_reset() -> None:
    message = message_for(EngineFailedError())
    assert message.level == "error"
    assert any("reset" in line.lower() for line in message.lines)


def test_output_write_error_names_folder_and_reason() -> None:
    text = " ".join(message_for(OutputWriteError(Path("out_dir"), "disk full")).lines)
    assert "out_dir" in text and "disk full" in text


def test_unknown_dispatcher_names_it_and_alternatives() -> None:
    error = UnknownDispatcherError(
        DispatcherName.REMOTE, (DispatcherName.FCFS, DispatcherName.SCAN)
    )
    text = " ".join(message_for(error).lines)
    assert "Remote" in text and "FCFS" in text and "SCAN" in text


def test_unknown_dispatcher_with_nothing_available() -> None:
    error = UnknownDispatcherError(DispatcherName.REMOTE, ())
    assert "Available: none" in message_for(error).lines


def test_esp32_settings_missing_is_readable() -> None:
    message = message_for(Esp32SettingsMissingError())
    assert message.level == "error"
    assert any("esp32" in line.lower() for line in message.lines)


def test_os_error_names_the_file() -> None:
    message = message_for(FileNotFoundError(2, "No such file or directory", "x.csv"))
    assert message.level == "error"
    assert "x.csv" in " ".join(message.lines)


def test_unknown_exception_shows_type_name() -> None:
    message = message_for(_Odd("boom"))
    assert message.level == "error"
    assert "_Odd" in " ".join((message.title, *message.lines))
    assert "boom" in " ".join(message.lines)


def test_unknown_exception_carrying_a_traceback_shows_one_line() -> None:
    try:
        raise ValueError("inner failure")
    except ValueError:
        text = traceback.format_exc()
    assert "Traceback" in text and 'File "' in text
    message = message_for(_Odd(text))
    assert len(message.lines) == 1
    assert "_Odd" in message.lines[0]
    assert "inner failure" in message.lines[0]
    for line in (message.title, *message.lines):
        assert "Traceback" not in line
        assert 'File "' not in line


def test_unknown_exception_with_empty_text_still_has_a_line() -> None:
    assert message_for(_Odd()).lines


@pytest.mark.parametrize("error", _all_errors(), ids=lambda e: type(e).__name__)
def test_every_message_is_an_error_without_traceback(error: Exception) -> None:
    message = message_for(error)
    assert message.level == "error"
    assert message.title
    assert message.lines
    for text in (message.title, *message.lines):
        assert "Traceback" not in text
        assert 'File "' not in text
