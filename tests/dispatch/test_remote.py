"""Tests for RemoteDispatcher (feature 004, US4, FR-022 – FR-025, research R6 – R8).

Every test drives the dispatcher against the scripted fake server in ``fake_esp32.py``.
"""

import json
from collections.abc import Sequence
from typing import Any

import pytest
from builders import elevator_spec, make_config, request, state
from fake_esp32 import FakeEsp32, ServerFactory, answer, fragmented

from assignment_3.dispatch import FcfsDispatcher
from assignment_3.dispatch.base import DispatcherNotConfiguredError
from assignment_3.dispatch.remote import (
    FallbackReason,
    LinkState,
    LinkStats,
    RemoteDispatcher,
)
from assignment_3.model import ElevatorState, Esp32Params, Request, Response

#: E1 serves every floor; E2 only 0, 5 and 10.
CONFIG = make_config([elevator_spec("E1", (0, 10)), elevator_spec("E2", [0, 5, 10])])
TIMEOUT_MS = 200


def _esp32(server: FakeEsp32, timeout_ms: int = TIMEOUT_MS) -> Esp32Params:
    """The link settings pointing at the fake server."""
    return Esp32Params(host=server.host, port=server.port, timeout_ms=timeout_ms)


def _states(time_s: float, e1: int = 0, e2: int = 0) -> tuple[ElevatorState, ...]:
    """One idle state per elevator, in config order."""
    return (state("E1", e1, time_s=time_s), state("E2", e2, time_s=time_s))


def _line(message: Any) -> str:
    """The compact JSON line the client must send for a contract message."""
    return json.dumps(message.to_contract(), separators=(",", ":"), ensure_ascii=False)


STEPS: tuple[tuple[Request, tuple[ElevatorState, ...]], ...] = (
    (request("r1", 1.0, 0, 5), _states(1.0)),
    (request("r2", 2.0, 5, 10), _states(2.0, e1=3)),
    (request("r3", 3.0, 2, 8), _states(3.0, e1=4, e2=5)),
)


def _run(
    dispatcher: RemoteDispatcher,
    steps: Sequence[tuple[Request, tuple[ElevatorState, ...]]] = STEPS,
) -> list[Response]:
    """Configure, then assign every step; return the answers."""
    dispatcher.configure(CONFIG)
    return [dispatcher.assign(req, states) for req, states in steps]


# ------------------------------------------------------------------------------ T019: happy path


def test_the_servers_answers_are_returned(fake_esp32: ServerFactory) -> None:
    server = fake_esp32([answer("E2"), answer("E1"), answer("E1")])
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    try:
        answers = _run(dispatcher)
    finally:
        dispatcher.close()
    assert answers == [Response("r1", "E2"), Response("r2", "E1"), Response("r3", "E1")]


def test_the_server_receives_exactly_the_contract_messages_in_protocol_order(
    fake_esp32: ServerFactory,
) -> None:
    server = fake_esp32(default=answer("E1"))
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    try:
        _run(dispatcher)
    finally:
        dispatcher.close()
    expected = [_line(CONFIG)]
    for req, states in STEPS:
        expected += [_line(s) for s in states] + [_line(req)]
    assert list(server.lines()) == expected
    assert server.lines()[3] == '{"request_id":"r1","time_s":1.0,"src":0,"dst":5}'
    for message in server.messages():
        assert "score_gap" not in message
        if "queue" in message:
            assert {"persons", "load_kg"} <= message.keys()


def test_link_stats_after_a_clean_run(fake_esp32: ServerFactory) -> None:
    server = fake_esp32(default=answer("E1"))
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    try:
        _run(dispatcher)
        stats = dispatcher.stats()
        link_state = dispatcher.link_state
    finally:
        dispatcher.close()
    assert isinstance(stats, LinkStats)
    assert (stats.requests, stats.remote_answers, stats.stale_lines) == (3, 3, 0)
    assert stats.fallbacks == tuple((reason, 0) for reason in FallbackReason)
    assert stats.latency_min_ms is not None
    assert stats.latency_avg_ms is not None
    assert stats.latency_max_ms is not None
    assert 0.0 <= stats.latency_min_ms <= stats.latency_avg_ms <= stats.latency_max_ms
    assert link_state is LinkState.UP


def test_stats_before_any_request_have_no_latency(fake_esp32: ServerFactory) -> None:
    server = fake_esp32()
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    stats = dispatcher.stats()
    assert (stats.requests, stats.remote_answers) == (0, 0)
    assert (stats.latency_min_ms, stats.latency_avg_ms, stats.latency_max_ms) == (None,) * 3
    assert dispatcher.link_state is LinkState.DOWN


def test_the_fallback_follows_every_remote_answer(fake_esp32: ServerFactory) -> None:
    seen: list[tuple[str, str]] = []

    class Spy(FcfsDispatcher):
        """FCFS that records what it is told to observe."""

        def observe(
            self, request: Request, elevator_states: Sequence[ElevatorState], response: Response
        ) -> None:
            """Observe as FCFS does, and record the answer."""
            super().observe(request, elevator_states, response)
            seen.append((request.request_id, response.elevator_id))

    server = fake_esp32([answer("E2"), answer("E1"), answer("E1")])
    dispatcher = RemoteDispatcher(_esp32(server), fallback=Spy())
    try:
        _run(dispatcher)
    finally:
        dispatcher.close()
    assert seen == [("r1", "E2"), ("r2", "E1"), ("r3", "E1")]


def test_a_fallback_without_observe_is_refused() -> None:
    class NoObserve:
        """A dispatcher that cannot follow answers it did not choose."""

        def configure(self, config: object) -> None:
            """Accept a configuration."""

        def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
            """Answer with the first elevator."""
            return Response(request.request_id, elevator_states[0].elevator_id)

    esp32 = Esp32Params(host="127.0.0.1", port=1, timeout_ms=TIMEOUT_MS)
    with pytest.raises(TypeError, match="observe"):
        RemoteDispatcher(esp32, fallback=NoObserve())  # type: ignore[arg-type]


def test_assign_before_configure_is_an_error(fake_esp32: ServerFactory) -> None:
    server = fake_esp32()
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    with pytest.raises(DispatcherNotConfiguredError):
        dispatcher.assign(*STEPS[0])
    assert server.connections == 0


def test_close_twice_does_not_raise(fake_esp32: ServerFactory) -> None:
    server = fake_esp32(default=answer("E1"))
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    _run(dispatcher)
    dispatcher.close()
    dispatcher.close()
    assert dispatcher.link_state is LinkState.DOWN


def test_a_reply_split_over_several_writes_is_read_whole(fake_esp32: ServerFactory) -> None:
    server = fake_esp32([fragmented("E2", chunks=4), answer("E1"), fragmented("E1", chunks=2)])
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    try:
        answers = _run(dispatcher)
    finally:
        dispatcher.close()
    assert [a.elevator_id for a in answers] == ["E2", "E1", "E1"]


def test_a_second_configure_reuses_the_link_and_keeps_the_stats(
    fake_esp32: ServerFactory,
) -> None:
    server = fake_esp32(default=answer("E1"))
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    try:
        _run(dispatcher)
        _run(dispatcher)
        stats = dispatcher.stats()
    finally:
        dispatcher.close()
    assert server.connections == 1
    assert server.lines().count(_line(CONFIG)) == 2
    assert (stats.requests, stats.remote_answers) == (6, 6)
