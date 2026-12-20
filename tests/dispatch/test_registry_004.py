"""Tests for the 004 registry changes: SCAN, CostInsertion, Remote (T007, T012, T023, R10)."""

import json
import pickle
from pathlib import Path

import pytest

from assignment_3.dispatch import (
    CostInsertionDispatcher,
    DispatcherNotConfiguredError,
    Esp32SettingsMissingError,
    FcfsDispatcher,
    RemoteDispatcher,
    ScanDispatcher,
    available_dispatchers,
    create_dispatcher,
)
from assignment_3.model import (
    DispatcherName,
    DispatcherParams,
    ElevatorState,
    Esp32Params,
    Request,
    load_runtime_config,
)

ESP32 = Esp32Params("192.168.1.50", 5000, 200)
R10_MESSAGE = (
    "dispatcher 'Remote' needs the esp32 settings (host, port, timeout_ms); "
    "pass esp32=runtime.esp32"
)


def _params(name: DispatcherName) -> DispatcherParams:
    return DispatcherParams(name, alpha=0.5, fallback=DispatcherName.FCFS)


def test_available_dispatchers_are_all_four_in_name_order() -> None:
    assert available_dispatchers() == (
        DispatcherName.FCFS,
        DispatcherName.SCAN,
        DispatcherName.COST_INSERTION,
        DispatcherName.REMOTE,
    )


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        (DispatcherName.FCFS, FcfsDispatcher),
        (DispatcherName.SCAN, ScanDispatcher),
        (DispatcherName.COST_INSERTION, CostInsertionDispatcher),
    ],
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


@pytest.mark.parametrize(
    ("fallback", "kind"),
    [
        (DispatcherName.FCFS, FcfsDispatcher),
        (DispatcherName.SCAN, ScanDispatcher),
        (DispatcherName.COST_INSERTION, CostInsertionDispatcher),
    ],
)
def test_remote_with_esp32_wraps_the_named_fallback(fallback: DispatcherName, kind: type) -> None:
    """US1 scenario 11, second half (FR-018, research R10)."""
    params = DispatcherParams(DispatcherName.REMOTE, alpha=0.25, fallback=fallback)
    first = create_dispatcher(params, esp32=ESP32)
    second = create_dispatcher(params, esp32=ESP32)
    assert isinstance(first, RemoteDispatcher)
    assert first is not second
    assert first.fallback is not second.fallback
    assert first.esp32 == ESP32
    assert type(first.fallback) is kind
    if isinstance(first.fallback, CostInsertionDispatcher):
        assert first.fallback.alpha == 0.25
    # Unconfigured, and no connection was attempted.
    assert first.stats().requests == 0
    with pytest.raises(DispatcherNotConfiguredError):
        first.assign(Request("r1", 0.0, 0, 1), [ElevatorState("E1", 0.0, 0, (), 0, 0.0)])


def test_esp32_settings_missing_error_survives_pickling() -> None:
    error = Esp32SettingsMissingError()
    copy = pickle.loads(pickle.dumps(error))
    assert type(copy) is Esp32SettingsMissingError
    assert str(copy) == R10_MESSAGE


@pytest.mark.parametrize("esp32", [None, ESP32])
def test_cost_insertion_gets_alpha_from_params(esp32: Esp32Params | None) -> None:
    params = DispatcherParams(
        DispatcherName.COST_INSERTION, alpha=0.25, fallback=DispatcherName.FCFS
    )
    first = create_dispatcher(params, esp32=esp32)
    second = create_dispatcher(params, esp32=esp32)
    assert isinstance(first, CostInsertionDispatcher)
    assert first.alpha == 0.25
    assert first is not second


def test_missing_alpha_comes_from_the_default_runtime_config(tmp_path: Path) -> None:
    """US2 scenario 7: the 1.0 lives in config/runtime_config.default.json, not in dispatch."""
    user = tmp_path / "runtime_config.json"
    user.write_text(
        json.dumps({"dispatcher": {"name": "CostInsertion", "fallback": "FCFS"}}),
        encoding="utf-8",
    )
    runtime = load_runtime_config(user)
    assert runtime.dispatcher.alpha == 1.0
    dispatcher = create_dispatcher(runtime.dispatcher)
    assert isinstance(dispatcher, CostInsertionDispatcher)
    assert dispatcher.alpha == 1.0


def test_cost_insertion_has_no_default_alpha() -> None:
    with pytest.raises(TypeError):
        CostInsertionDispatcher()  # type: ignore[call-arg]
