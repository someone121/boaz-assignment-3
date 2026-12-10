"""Dispatch layer (feature 003, extended by 004): allocation strategies behind one interface."""

from assignment_3.dispatch.base import Dispatcher, DispatcherNotConfiguredError
from assignment_3.dispatch.fcfs import FcfsDispatcher
from assignment_3.dispatch.motion import (
    MotionProfile,
    plan_motion,
    stopping_distance,
    travel_time,
)
from assignment_3.dispatch.parity import (
    DispatcherRegistryMissingError,
    InputsHeader,
    InputsLine,
    Replayable,
    ReplayResult,
    ScoreGap,
    VectorHeader,
    VectorLine,
    parity_config,
    read_inputs,
    read_vector,
    replay_vector,
    write_inputs,
    write_vector,
)
from assignment_3.dispatch.registry import (
    UnknownDispatcherError,
    available_dispatchers,
    create_dispatcher,
)

__all__ = [
    "Dispatcher",
    "DispatcherNotConfiguredError",
    "DispatcherRegistryMissingError",
    "FcfsDispatcher",
    "InputsHeader",
    "InputsLine",
    "MotionProfile",
    "ReplayResult",
    "Replayable",
    "ScoreGap",
    "UnknownDispatcherError",
    "VectorHeader",
    "VectorLine",
    "available_dispatchers",
    "create_dispatcher",
    "parity_config",
    "plan_motion",
    "read_inputs",
    "read_vector",
    "replay_vector",
    "stopping_distance",
    "travel_time",
    "write_inputs",
    "write_vector",
]
