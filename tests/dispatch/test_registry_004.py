"""Tests for the 004 registry changes: SCAN registered, Remote needs esp32 (T007, R10)."""

import pickle

import pytest

from assignment_3.dispatch import (
    DispatcherNotConfiguredError,
    Esp32SettingsMissingError,
    FcfsDispatcher,
    ScanDispatcher,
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
R10_MESSAGE = (
    "dispatcher 'Remote' needs the esp32 settings (host, port, timeout_ms); "
    "pass esp32=runtime.esp32"
)


def _params(name: DispatcherName) -> DispatcherParams:
    return DispatcherParams(name, alpha=0.5, fallback=DispatcherName.FCFS)


def test_available_dispatchers_are_fcfs_and_scan() -> None:
    assert available_dispatchers() == (DispatcherName.FCFS, DispatcherName.SCAN)


@pytest.mark.parametrize(
    ("name", "kind"),
    [(DispatcherName.FCFS, FcfsDispatcher), (DispatcherName.SCAN, ScanDispatcher)],
)
@pytest.mark.parametrize("esp32", [None, ESP32])
def test_create_returns_a_new_unconfigured_dispatcher(
    name: DispatcherName, kind: type, esp32: Esp32Params | None
) -> None:
    first = create_dispatcher(_params(name), esp32=esp32)
    second = create_dispatcher(_params(name), esp32=esp32)
    assert isinstance(first, kind)
    assert first is not second
    with pytest.raises(DispatcherNotConfiguredError):
        first.assign(Request("r1", 0.0, 0, 1), [ElevatorState("E1", 0.0, 0, (), 0, 0.0)])


def test_remote_without_esp32_raises_settings_missing() -> None:
    with pytest.raises(Esp32SettingsMissingError) as caught:
        create_dispatcher(_params(DispatcherName.REMOTE))
    assert isinstance(caught.value, ValueError)
    assert "esp32" in str(caught.value)
    assert str(caught.value) == R10_MESSAGE


def test_remote_with_esp32_is_still_unknown_until_us4() -> None:
    with pytest.raises(UnknownDispatcherError) as caught:
        create_dispatcher(_params(DispatcherName.REMOTE), esp32=ESP32)
    assert not isinstance(caught.value, Esp32SettingsMissingError)


def test_esp32_settings_missing_error_survives_pickling() -> None:
    error = Esp32SettingsMissingError()
    copy = pickle.loads(pickle.dumps(error))
    assert type(copy) is Esp32SettingsMissingError
    assert str(copy) == R10_MESSAGE
