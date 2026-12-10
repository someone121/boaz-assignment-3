"""Dispatch layer (feature 003, extended by 004): allocation strategies behind one interface."""

from assignment_3.dispatch.base import Dispatcher, DispatcherNotConfiguredError
from assignment_3.dispatch.common import (
    NEAR_TIE_REL,
    Decision,
    Direction,
    ElevatorStatesMismatchError,
)
from assignment_3.dispatch.fcfs import FcfsDispatcher
from assignment_3.dispatch.follower import Follower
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
    Esp32SettingsMissingError,
    UnknownDispatcherError,
    available_dispatchers,
    create_dispatcher,
)
from assignment_3.dispatch.scan import ScanDispatcher

__all__ = [
    "Decision",
    "Direction",
    "Dispatcher",
    "DispatcherNotConfiguredError",
    "DispatcherRegistryMissingError",
    "ElevatorStatesMismatchError",
    "Esp32SettingsMissingError",
    "FcfsDispatcher",
    "Follower",
    "InputsHeader",
    "InputsLine",
    "MotionProfile",
    "NEAR_TIE_REL",
    "ReplayResult",
    "Replayable",
    "ScanDispatcher",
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
