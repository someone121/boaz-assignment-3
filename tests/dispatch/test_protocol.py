"""Tests for the Dispatcher protocol and its error (T004, contracts/dispatch-api.md)."""

from collections.abc import Sequence

import pytest

from assignment_3.dispatch.base import Dispatcher, DispatcherNotConfiguredError
from assignment_3.model import ElevatorState, Request, Response, SimulationConfig


class _Complete:
    def configure(self, config: SimulationConfig) -> None:
        self.config = config

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        return Response(request.request_id, elevator_states[0].elevator_id)


class _NoConfigure:
    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        return Response(request.request_id, elevator_states[0].elevator_id)


class _NoAssign:
    def configure(self, config: SimulationConfig) -> None:
        self.config = config


def test_class_with_both_methods_is_a_dispatcher() -> None:
    assert isinstance(_Complete(), Dispatcher)


@pytest.mark.parametrize("cls", [_NoConfigure, _NoAssign])
def test_class_missing_a_method_is_not_a_dispatcher(cls: type) -> None:
    assert not isinstance(cls(), Dispatcher)


def test_not_configured_error_is_a_runtime_error() -> None:
    error = DispatcherNotConfiguredError("assign() before configure()")
    assert isinstance(error, RuntimeError)
    assert str(error) == "assign() before configure()"


def test_not_configured_error_has_a_default_message() -> None:
    assert "configure" in str(DispatcherNotConfiguredError())
