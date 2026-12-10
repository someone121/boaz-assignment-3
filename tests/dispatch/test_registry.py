"""Tests for the dispatcher registry and the package exports (T006, contracts/dispatch-api.md)."""

import pickle

import pytest

import assignment_3.dispatch as dispatch
from assignment_3.dispatch import (
    Dispatcher,
    DispatcherNotConfiguredError,
    FcfsDispatcher,
    UnknownDispatcherError,
    available_dispatchers,
    create_dispatcher,
)
from assignment_3.model import (
    DispatcherName,
    DispatcherParams,
    ElevatorState,
    Esp32Params,
    Request,
)

ESP32 = Esp32Params("192.168.1.50", 5000, 200)


def _params(name: DispatcherName) -> DispatcherParams:
    return DispatcherParams(name, alpha=0.5, fallback=DispatcherName.FCFS)


def test_available_dispatchers_in_feature_003() -> None:
    # Feature 004 registers SCAN and CostInsertion (plan SI-2, Track A edit flagged in the PR).
    assert available_dispatchers() == (
        DispatcherName.FCFS,
        DispatcherName.SCAN,
        DispatcherName.COST_INSERTION,
    )


def test_create_returns_a_new_fcfs_each_call() -> None:
    first = create_dispatcher(_params(DispatcherName.FCFS))
    second = create_dispatcher(_params(DispatcherName.FCFS))
    assert isinstance(first, FcfsDispatcher)
    assert isinstance(first, Dispatcher)
    assert first is not second


def test_create_accepts_esp32_params_and_fcfs_ignores_them() -> None:
    dispatcher = create_dispatcher(_params(DispatcherName.FCFS), esp32=ESP32)
    assert isinstance(dispatcher, FcfsDispatcher)


def test_esp32_is_keyword_only() -> None:
    with pytest.raises(TypeError):
        create_dispatcher(_params(DispatcherName.FCFS), ESP32)  # type: ignore[misc]


@pytest.mark.parametrize("name", available_dispatchers())
def test_every_created_dispatcher_is_unconfigured(name: DispatcherName) -> None:
    dispatcher = create_dispatcher(_params(name))
    with pytest.raises(DispatcherNotConfiguredError):
        dispatcher.assign(Request("r1", 0.0, 0, 1), [ElevatorState("E1", 0.0, 0, (), 0, 0.0)])


@pytest.mark.parametrize(
    ("name", "text"),
    [
        # CostInsertion is registered by 004 (plan SI-2, Track A edit flagged in the PR).
        (DispatcherName.REMOTE, "Remote"),
    ],
)
def test_unimplemented_dispatcher_raises(name: DispatcherName, text: str) -> None:
    with pytest.raises(UnknownDispatcherError) as caught:
        create_dispatcher(_params(name), esp32=ESP32)
    error = caught.value
    assert isinstance(error, ValueError)
    assert error.name is name
    # SCAN and CostInsertion are registered by 004 (plan SI-2, Track A edit flagged in the PR).
    assert error.available == (
        DispatcherName.FCFS,
        DispatcherName.SCAN,
        DispatcherName.COST_INSERTION,
    )
    assert str(error) == (
        f"dispatcher '{text}' is not available yet; available: FCFS, SCAN, CostInsertion"
    )


def test_unknown_dispatcher_error_survives_pickling() -> None:
    error = UnknownDispatcherError(DispatcherName.SCAN, (DispatcherName.FCFS,))
    copy = pickle.loads(pickle.dumps(error))
    assert (copy.name, copy.available, str(copy)) == (error.name, error.available, str(error))


def test_package_exports_every_contract_name() -> None:
    expected = {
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
    # Feature 004 adds its own names (plan SI-2, Track A edit flagged in the PR); 003's must stay.
    assert expected <= set(dispatch.__all__)
    assert list(dispatch.__all__) == sorted(dispatch.__all__)
    for name in expected:
        assert getattr(dispatch, name) is not None
