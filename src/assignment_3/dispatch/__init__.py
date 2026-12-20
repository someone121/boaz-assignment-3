"""Dispatch layer (feature 003, extended by 004): allocation strategies behind one interface."""

from assignment_3.dispatch.base import Dispatcher, DispatcherNotConfiguredError
from assignment_3.dispatch.common import (
    NEAR_TIE_REL,
    Decision,
    Direction,
    ElevatorStatesMismatchError,
)
from assignment_3.dispatch.cost_insertion import (
    CostInsertionDispatcher,
    Phase,
    RememberedPassenger,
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
from assignment_3.dispatch.remote import FallbackReason, LinkStats, RemoteDispatcher
from assignment_3.dispatch.scan import ScanDispatcher
from assignment_3.dispatch.sweep import PlannedStop, StopPlan, estimate_plan

__all__ = [
    "CostInsertionDispatcher",
    "Decision",
    "Direction",
    "Dispatcher",
    "DispatcherNotConfiguredError",
    "DispatcherRegistryMissingError",
    "ElevatorStatesMismatchError",
    "Esp32SettingsMissingError",
    "FallbackReason",
    "FcfsDispatcher",
    "Follower",
    "InputsHeader",
    "InputsLine",
    "LinkStats",
    "MotionProfile",
    "NEAR_TIE_REL",
    "Phase",
    "PlannedStop",
    "RememberedPassenger",
    "RemoteDispatcher",
    "ReplayResult",
    "Replayable",
    "ScanDispatcher",
    "ScoreGap",
    "StopPlan",
    "UnknownDispatcherError",
    "VectorHeader",
    "VectorLine",
    "available_dispatchers",
    "create_dispatcher",
    "estimate_plan",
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
