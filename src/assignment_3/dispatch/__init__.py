"""Dispatch layer (feature 003, extended by 004): allocation strategies behind one interface."""

from assignment_3.dispatch.base import Dispatcher, DispatcherNotConfiguredError
from assignment_3.dispatch.fcfs import FcfsDispatcher
from assignment_3.dispatch.motion import (
    MotionProfile,
    plan_motion,
    stopping_distance,
    travel_time,
)
from assignment_3.dispatch.registry import (
    UnknownDispatcherError,
    available_dispatchers,
    create_dispatcher,
)

__all__ = [
    "Dispatcher",
    "DispatcherNotConfiguredError",
    "FcfsDispatcher",
    "MotionProfile",
    "UnknownDispatcherError",
    "available_dispatchers",
    "create_dispatcher",
    "plan_motion",
    "stopping_distance",
    "travel_time",
]
