"""Tests for the Follower protocol (T004, research R5)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

from assignment_3.dispatch import base
from assignment_3.dispatch.follower import Follower
from assignment_3.model import ElevatorState, Request, Response, SimulationConfig


def _protocol_members(proto: type) -> set[str]:
    """Names of the callables a Protocol class itself defines (non-dunder, non-private)."""
    return {
        name for name, value in vars(proto).items() if callable(value) and not name.startswith("_")
    }


class _WithObserve:
    def observe(
        self, request: Request, elevator_states: Sequence[ElevatorState], response: Response
    ) -> None:
        return None


class _ConfigureAssignOnly:
    def configure(self, config: SimulationConfig) -> None:
        return None

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Any:
        return None


def test_class_with_observe_is_a_follower() -> None:
    assert isinstance(_WithObserve(), Follower)


def test_class_with_only_configure_and_assign_is_not_a_follower() -> None:
    assert not isinstance(_ConfigureAssignOnly(), Follower)


def test_arbitrary_object_is_not_a_follower() -> None:
    assert not isinstance(object(), Follower)


def test_follower_is_a_protocol_defining_only_observe() -> None:
    assert Protocol in Follower.__mro__
    assert _protocol_members(Follower) == {"observe"}


def test_dispatcher_protocol_is_unchanged() -> None:
    assert _protocol_members(base.Dispatcher) == {"configure", "assign"}


def test_follower_is_independent_of_dispatcher() -> None:
    assert Follower not in base.Dispatcher.__mro__
    assert base.Dispatcher not in Follower.__mro__
