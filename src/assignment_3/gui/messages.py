"""Readable window messages for engine, loader and registry errors (FR-035).

Display-free: no tkinter here. The session turns every exception into a ``UiMessage`` so
the window never shows a traceback.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from assignment_3.dispatch import Esp32SettingsMissingError, UnknownDispatcherError
from assignment_3.engine import (
    DispatcherAnswerError,
    EngineFailedError,
    OutputWriteError,
    RequestFileError,
    RequestRejectedError,
)
from assignment_3.model import (
    ConfigFileError,
    ContractValidationError,
    RuntimeConfigError,
    Violation,
)

__all__ = ["UiMessage", "message_for"]


@dataclass(frozen=True, slots=True)
class UiMessage:
    """A message to show in the window.

    Attributes:
        level: ``info``, ``warning`` or ``error`` (``error`` for engine and loader errors).
        title: Short heading, for example "Passenger refused".
        lines: Readable reasons, one per problem; never a traceback.
    """

    level: Literal["info", "warning", "error"]
    title: str
    lines: tuple[str, ...]


def _error(title: str, *lines: str) -> UiMessage:
    """Build an ``error`` message, never with an empty ``lines``."""
    return UiMessage("error", title, lines or (title,))


def _violation_lines(violations: tuple[Violation, ...]) -> tuple[str, ...]:
    """Format each violation as ``path: message`` (``<root>`` for the document root)."""
    return tuple(f"{v.path or '<root>'}: {v.message}" for v in violations)


def _with_file(path: Path | None, lines: tuple[str, ...]) -> tuple[str, ...]:
    """Prepend a ``File: <path>`` line when the error names a file."""
    return lines if path is None else (f"File: {path}", *lines)


def _summary(error: Exception) -> str:
    """Return one short line for an unknown exception, never a traceback.

    A text that starts with ``Traceback`` is reduced to its last line (the final
    ``Type: message``); any other text to its first non-empty line.
    """
    lines = [line.strip() for line in str(error).splitlines() if line.strip()]
    if not lines:
        return type(error).__name__
    line = lines[-1] if lines[0].startswith("Traceback") else lines[0]
    return f"{type(error).__name__}: {line}"


def message_for(error: Exception) -> UiMessage:
    """Turn an exception into a readable message (FR-035).

    Args:
        error: Any exception raised by the engine, a loader, the registry or the OS.

    Returns:
        An ``error`` message with one line per problem and no traceback text. An
        exception of an unknown type still gives a message naming its type.
    """
    if isinstance(error, RequestRejectedError):
        return _error("Passenger refused", *error.reasons)
    if isinstance(error, RequestFileError):
        return _error(
            "Request file refused", *_with_file(error.path, tuple(str(p) for p in error.problems))
        )
    if isinstance(error, ContractValidationError):
        return _error(
            "Contract violation", *_with_file(error.path, _violation_lines(error.violations))
        )
    if isinstance(error, ConfigFileError):
        return _error(
            "Configuration file problem",
            *_with_file(error.path, _violation_lines(error.violations)),
        )
    if isinstance(error, RuntimeConfigError):
        return _error(
            "Runtime settings problem", *_with_file(error.path, _violation_lines(error.violations))
        )
    if isinstance(error, DispatcherAnswerError):
        head = (
            f"Request {error.request.request_id}: the dispatcher answered "
            f"elevator {error.response.elevator_id}, and the answer was rejected."
        )
        return _error("Dispatcher answer rejected", head, *(str(v) for v in error.violations))
    if isinstance(error, EngineFailedError):
        return _error(
            "Simulation failed",
            "The run stopped after an invalid dispatcher answer.",
            "Press Reset to start again.",
        )
    if isinstance(error, OutputWriteError):
        return _error("Could not save results", f"Folder {error.folder}: {error.reason}")
    if isinstance(error, UnknownDispatcherError):
        available = ", ".join(str(item) for item in error.available) or "none"
        return _error(
            "Dispatcher not available",
            f"Dispatcher '{error.name}' is not available yet.",
            f"Available: {available}",
        )
    if isinstance(error, Esp32SettingsMissingError):
        return _error(
            "ESP32 settings missing",
            "The Remote dispatcher needs the esp32 settings (host, port, timeout_ms).",
        )
    if isinstance(error, ConnectionError | TimeoutError):
        return _error("Connection problem", str(error) or type(error).__name__)
    if isinstance(error, OSError):
        detail = error.strerror or str(error)
        where = f" ({error.filename})" if error.filename is not None else ""
        return _error("File problem", f"{detail}{where}")
    return _error("Unexpected problem", _summary(error))
