"""Tests for the names 004 re-exports from ``assignment_3.dispatch`` (dispatch-api-004.md)."""

import pytest

import assignment_3.dispatch as dispatch
from assignment_3.dispatch import (
    common,
    cost_insertion,
    follower,
    parity,
    registry,
    remote,
    scan,
    sweep,
)

#: The names feature 003 exports (its own test checks them too).
NAMES_003 = frozenset(
    {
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
    }
)

#: The parity-vector names (T014), re-exported once 003's package was on this branch.
PARITY_NAMES = (
    "DispatcherRegistryMissingError",
    "InputsHeader",
    "InputsLine",
    "Replayable",
    "ReplayResult",
    "ScoreGap",
    "VectorHeader",
    "VectorLine",
    "parity_config",
    "read_inputs",
    "read_vector",
    "replay_vector",
    "write_inputs",
    "write_vector",
)

#: The names T007 re-exports, with the module each one lives in.
T007_NAMES = (
    "Decision",
    "Direction",
    "ElevatorStatesMismatchError",
    "Esp32SettingsMissingError",
    "Follower",
    "NEAR_TIE_REL",
    "ScanDispatcher",
)
_T007_MODULES = {
    "Decision": common,
    "Direction": common,
    "ElevatorStatesMismatchError": common,
    "NEAR_TIE_REL": common,
    "Follower": follower,
    "ScanDispatcher": scan,
    "Esp32SettingsMissingError": registry,
}

#: The names T012 re-exports, with the module each one lives in.
T012_NAMES = (
    "CostInsertionDispatcher",
    "PlannedStop",
    "Phase",
    "RememberedPassenger",
    "StopPlan",
    "estimate_plan",
)
_T012_MODULES = {
    "CostInsertionDispatcher": cost_insertion,
    "Phase": cost_insertion,
    "RememberedPassenger": cost_insertion,
    "PlannedStop": sweep,
    "StopPlan": sweep,
    "estimate_plan": sweep,
}


#: The names T023 re-exports, all from ``remote``.
T023_NAMES = ("FallbackReason", "LinkStats", "RemoteDispatcher")


@pytest.mark.parametrize("name", PARITY_NAMES)
def test_parity_name_is_re_exported(name: str) -> None:
    assert name in dispatch.__all__
    assert getattr(dispatch, name) is getattr(parity, name)


@pytest.mark.parametrize("name", T007_NAMES)
def test_t007_name_is_re_exported(name: str) -> None:
    assert name in dispatch.__all__
    assert getattr(dispatch, name) is getattr(_T007_MODULES[name], name)


@pytest.mark.parametrize("name", T012_NAMES)
def test_t012_name_is_re_exported(name: str) -> None:
    assert name in dispatch.__all__
    assert getattr(dispatch, name) is getattr(_T012_MODULES[name], name)


@pytest.mark.parametrize("name", T023_NAMES)
def test_t023_name_is_re_exported(name: str) -> None:
    assert name in dispatch.__all__
    assert getattr(dispatch, name) is getattr(remote, name)


def test_exports_are_exactly_003_names_plus_004_names() -> None:
    # 003's own test now only checks that its names are present (plan SI-2), so this one is exact.
    names_004 = set(PARITY_NAMES) | set(T007_NAMES) | set(T012_NAMES) | set(T023_NAMES)
    assert set(dispatch.__all__) == NAMES_003 | names_004


def test_every_exported_name_is_unique_and_defined() -> None:
    assert len(dispatch.__all__) == len(set(dispatch.__all__))
    missing = [name for name in dispatch.__all__ if not hasattr(dispatch, name)]
    assert missing == []
