"""Simulation engine (feature 003): the GUI-facing interface and, later, the engine itself.

Import from here only; every other module of this package is internal. The shared interface
with the GUI (feature 005) is documented in
``specs/003-simulation-engine/contracts/engine-api.md``.
"""

from assignment_3.engine.api import (
    Direction,
    DispatcherAnswerError,
    DoorState,
    ElevatorView,
    EngineApi,
    EngineError,
    EngineFailedError,
    FloorWaiting,
    LiveMetrics,
    MetricsSummary,
    OutputFiles,
    OutputWriteError,
    RequestFileError,
    RequestRejectedError,
    RiderView,
    RowProblem,
    Snapshot,
    TimeStats,
    WaitingView,
)

__all__ = [
    "Direction",
    "DispatcherAnswerError",
    "DoorState",
    "ElevatorView",
    "EngineApi",
    "EngineError",
    "EngineFailedError",
    "FloorWaiting",
    "LiveMetrics",
    "MetricsSummary",
    "OutputFiles",
    "OutputWriteError",
    "RequestFileError",
    "RequestRejectedError",
    "RiderView",
    "RowProblem",
    "Snapshot",
    "TimeStats",
    "WaitingView",
]
