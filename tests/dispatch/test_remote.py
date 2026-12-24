"""Tests for RemoteDispatcher (feature 004, US4, FR-022 – FR-025, research R6 – R8).

Every test drives the dispatcher against the scripted fake server in ``fake_esp32.py``.
"""

import json
import socket
import time
from collections.abc import Sequence
from typing import Any

import pytest
from builders import elevator_spec, make_config, request, state
from fake_esp32 import (
    Behaviour,
    FakeEsp32,
    ServerFactory,
    answer,
    close,
    delay,
    fragmented,
    garbage,
    late,
    other_id,
    silent,
    wrong_elevator,
)

from assignment_3.dispatch import CostInsertionDispatcher, FcfsDispatcher
from assignment_3.dispatch import remote as remote_module
from assignment_3.dispatch.base import DispatcherNotConfiguredError
from assignment_3.dispatch.remote import (
    FallbackReason,
    LinkState,
    LinkStats,
    RemoteDispatcher,
)
from assignment_3.model import ElevatorState, Esp32Params, Request, Response, SimulationConfig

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


def test_a_second_configure_opens_a_new_link_and_keeps_the_stats(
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
    # One connection per configured run (esp32-wire.md, "Transport").
    assert server.connections == 2
    assert server.lines().count(_line(CONFIG)) == 2
    assert (stats.requests, stats.remote_answers) == (6, 6)


# ------------------------------------------------------------------------------ T020: failures

#: Slack allowed on top of the timeout (US4 scenario 2).
SLACK_MS = 50


def _fallbacks(dispatcher: RemoteDispatcher) -> dict[FallbackReason, int]:
    """The non-zero fallback counts by reason."""
    return {reason: count for reason, count in dispatcher.stats().fallbacks if count}


def test_a_silent_request_is_answered_by_the_fallback_within_the_timeout(
    fake_esp32: ServerFactory,
) -> None:
    server = fake_esp32([silent(), answer("E2")])
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    try:
        dispatcher.configure(CONFIG)
        started = time.perf_counter()
        first = dispatcher.assign(*STEPS[0])
        waited_ms = (time.perf_counter() - started) * 1000
        second = dispatcher.assign(*STEPS[1])
        link_state = dispatcher.link_state
    finally:
        dispatcher.close()
    # Both idle at 0: FCFS takes E1, the first in config order.
    assert first == Response("r1", "E1")
    assert TIMEOUT_MS <= waited_ms < TIMEOUT_MS + SLACK_MS
    assert second == Response("r2", "E2")
    assert _fallbacks(dispatcher) == {FallbackReason.TIMEOUT: 1}
    assert dispatcher.stats().remote_answers == 1
    # A timeout does not close the connection.
    assert link_state is LinkState.UP
    assert server.connections == 1


def test_a_late_reply_is_discarded_and_never_taken_as_the_next_answer(
    fake_esp32: ServerFactory,
) -> None:
    # r1's reply ("E2") comes ~100 ms into r2's wait; r2's own reply ("E1") comes after it.
    server = fake_esp32([late(TIMEOUT_MS + 100, "E2"), delay(150, "E1")])
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    try:
        dispatcher.configure(CONFIG)
        first = dispatcher.assign(*STEPS[0])
        second = dispatcher.assign(*STEPS[1])
    finally:
        dispatcher.close()
    assert first == Response("r1", "E1")
    assert second == Response("r2", "E1")
    stats = dispatcher.stats()
    assert stats.stale_lines == 1
    assert _fallbacks(dispatcher) == {FallbackReason.TIMEOUT: 1}


def test_the_deadline_counts_from_the_send_not_from_each_line(fake_esp32: ServerFactory) -> None:
    # A stale line at 0.6 x the timeout must not restart the wait (that would take ~1.6 x).
    stale_later = Behaviour("other_id", "E2", delay_ms=TIMEOUT_MS * 6 // 10, then_answer=False)
    server = fake_esp32([stale_later])
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    try:
        dispatcher.configure(CONFIG)
        started = time.perf_counter()
        dispatcher.assign(*STEPS[0])
        waited_ms = (time.perf_counter() - started) * 1000
    finally:
        dispatcher.close()
    assert TIMEOUT_MS <= waited_ms < TIMEOUT_MS + SLACK_MS
    assert dispatcher.stats().stale_lines == 1
    assert _fallbacks(dispatcher) == {FallbackReason.TIMEOUT: 1}


@pytest.mark.parametrize(
    ("behaviour", "reason"),
    [
        (garbage(), FallbackReason.MALFORMED),
        (wrong_elevator("NOPE"), FallbackReason.RULE8),
        # E2 does not stop at 2 (r3 goes 2 -> 8): known elevator, rule 8 broken.
        (wrong_elevator("E2"), FallbackReason.RULE8),
        (other_id("E2", then_answer=False), FallbackReason.TIMEOUT),
    ],
    ids=["garbage", "unknown-elevator", "not-serving", "other-id-only"],
)
def test_a_bad_answer_is_replaced_by_the_fallback(
    fake_esp32: ServerFactory, behaviour: Behaviour, reason: FallbackReason
) -> None:
    # The server's later answer (E2) differs from the fallback's (FCFS: E1, first in order).
    server = fake_esp32([behaviour], default=answer("E2"))
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    req, states = STEPS[2]
    try:
        dispatcher.configure(CONFIG)
        got = dispatcher.assign(req, states)
        after = dispatcher.assign(request("r4", 4.0, 0, 10), _states(4.0, e1=4, e2=5))
        link_state = dispatcher.link_state
    finally:
        dispatcher.close()
    # Only E1 serves 2 and 8.
    assert got == Response("r3", "E1")
    assert after == Response("r4", "E2")
    assert _fallbacks(dispatcher) == {reason: 1}
    assert dispatcher.stats().remote_answers == 1
    assert link_state is LinkState.UP


def test_another_id_before_the_real_answer_is_stale_and_the_answer_is_taken(
    fake_esp32: ServerFactory,
) -> None:
    server = fake_esp32([other_id("E2")])
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    try:
        dispatcher.configure(CONFIG)
        got = dispatcher.assign(*STEPS[0])
    finally:
        dispatcher.close()
    assert got == Response("r1", "E2")
    stats = dispatcher.stats()
    assert (stats.stale_lines, stats.remote_answers) == (1, 1)
    assert _fallbacks(dispatcher) == {}


def test_the_fallback_chooses_itself_when_it_answers(fake_esp32: ServerFactory) -> None:
    observed: list[str] = []
    assigned: list[str] = []

    class Spy(FcfsDispatcher):
        """FCFS that records how it was used."""

        def observe(
            self, request: Request, elevator_states: Sequence[ElevatorState], response: Response
        ) -> None:
            """Observe as FCFS does, and record the request."""
            super().observe(request, elevator_states, response)
            observed.append(request.request_id)

        def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
            """Assign as FCFS does, and record the request."""
            assigned.append(request.request_id)
            return super().assign(request, elevator_states)

    server = fake_esp32([answer("E2"), silent(), garbage()])
    dispatcher = RemoteDispatcher(_esp32(server, timeout_ms=100), fallback=Spy())
    try:
        _run(dispatcher)
    finally:
        dispatcher.close()
    assert observed == ["r1"]
    assert assigned == ["r2", "r3"]


# ------------------------------------------------------------------------------ T021: link loss

#: A long timeout, so "no waiting" is clearly distinguishable from a timeout.
LONG_TIMEOUT_MS = 2000
#: What "no waiting" means here: far below LONG_TIMEOUT_MS.
QUICK_MS = 500


def _timed(dispatcher: RemoteDispatcher, step: tuple[Request, tuple[ElevatorState, ...]]) -> float:
    """Assign one step and return how long it took, in ms."""
    started = time.perf_counter()
    dispatcher.assign(*step)
    return (time.perf_counter() - started) * 1000


def _free_port() -> int:
    """A local port with nothing listening on it."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def test_after_the_server_closes_the_fallback_answers_without_waiting(
    fake_esp32: ServerFactory,
) -> None:
    server = fake_esp32([answer("E2"), close()], default=answer("E2"))
    dispatcher = RemoteDispatcher(
        _esp32(server, timeout_ms=LONG_TIMEOUT_MS), fallback=FcfsDispatcher()
    )
    try:
        dispatcher.configure(CONFIG)
        assert dispatcher.assign(*STEPS[0]) == Response("r1", "E2")
        lost_ms = _timed(dispatcher, STEPS[1])
        state_after_loss = dispatcher.link_state
        lines_when_lost = server.lines()
        down_ms = _timed(dispatcher, STEPS[2])
        connections_before_configure = server.connections
        # No I/O once the link is down: the server saw nothing of r3.
        assert server.lines() == lines_when_lost
        assert server.requests_seen == 2
        assert _fallbacks(dispatcher) == {
            FallbackReason.DISCONNECTED: 1,
            FallbackReason.NOT_CONNECTED: 1,
        }
        # The next configure reconnects and sends the configuration again.
        dispatcher.configure(CONFIG)
        again = dispatcher.assign(request("r4", 4.0, 0, 10), _states(4.0))
    finally:
        dispatcher.close()
    assert lost_ms < QUICK_MS
    assert down_ms < QUICK_MS
    assert state_after_loss is LinkState.DOWN
    assert connections_before_configure == 1
    assert server.connections == 2
    assert server.lines().count(_line(CONFIG)) == 2
    assert again == Response("r4", "E2")


def test_with_no_server_configure_does_not_raise_and_the_fallback_answers() -> None:
    esp32 = Esp32Params(host="127.0.0.1", port=_free_port(), timeout_ms=TIMEOUT_MS)
    dispatcher = RemoteDispatcher(esp32, fallback=FcfsDispatcher())
    started = time.perf_counter()
    dispatcher.configure(CONFIG)
    configure_ms = (time.perf_counter() - started) * 1000
    answers = [dispatcher.assign(req, states) for req, states in STEPS]
    dispatcher.close()
    # The connect is bounded by timeout_ms, even where a refused connect is slow (Windows).
    assert configure_ms < TIMEOUT_MS + QUICK_MS
    assert dispatcher.link_state is LinkState.DOWN
    assert answers == [Response("r1", "E1"), Response("r2", "E1"), Response("r3", "E1")]
    assert _fallbacks(dispatcher) == {FallbackReason.NOT_CONNECTED: 3}
    assert dispatcher.stats().remote_answers == 0


def test_a_reset_on_a_live_link_reconnects_and_reconfigures_the_fallback(
    fake_esp32: ServerFactory,
) -> None:
    configured: list[int] = []

    class Spy(FcfsDispatcher):
        """FCFS that counts its configurations."""

        def configure(self, config: SimulationConfig) -> None:
            """Configure as FCFS does, and count it."""
            super().configure(config)
            configured.append(len(config.building.elevators))

    other = make_config([elevator_spec("A", (0, 4))])
    asked = request("x1", 0.0, 0, 4)
    server = fake_esp32(default=answer("E1"))
    dispatcher = RemoteDispatcher(_esp32(server), fallback=Spy())
    try:
        _run(dispatcher)
        dispatcher.configure(other)
        got = dispatcher.assign(asked, (state("A", 0),))
    finally:
        dispatcher.close()
    assert configured == [2, 1]
    assert server.connections == 2  # the old link is closed, a new one carries the new run
    assert server.lines()[-3:] == (_line(other), _line(state("A", 0)), _line(asked))
    # The fake server answers "E1", which the new building does not have: rule 8, fallback.
    assert got == Response("x1", "A")
    assert dispatcher.stats().requests == 4


def test_a_reset_clears_a_half_read_reply(fake_esp32: ServerFactory) -> None:
    # The reply's first half arrives before the timeout, the rest long after.
    split = fragmented("E2", chunks=2, pause_ms=TIMEOUT_MS * 3)
    server = fake_esp32([split], default=answer("E1"))
    dispatcher = RemoteDispatcher(_esp32(server), fallback=FcfsDispatcher())
    try:
        dispatcher.configure(CONFIG)
        dispatcher.assign(*STEPS[0])
        assert dispatcher.buffered_bytes > 0
        dispatcher.configure(CONFIG)
        assert dispatcher.buffered_bytes == 0
    finally:
        dispatcher.close()
    assert _fallbacks(dispatcher) == {FallbackReason.TIMEOUT: 1}


class _BrokenSocket:
    """A stand-in client socket whose ``recv`` or ``sendall`` raises a chosen error."""

    def __init__(self, *, recv_error: OSError | None, send_error: OSError | None) -> None:
        """Remember which call fails."""
        self.recv_error = recv_error
        self.send_error = send_error
        self.sends = 0
        self.closed = False

    def setsockopt(self, *args: object) -> None:
        """Accept any option."""

    def settimeout(self, value: float | None) -> None:
        """Accept any timeout."""

    def sendall(self, data: bytes) -> None:
        """Fail on every send after the first (the config) when a send error is set."""
        self.sends += 1
        if self.send_error is not None and self.sends > 1:
            raise self.send_error

    def recv(self, size: int) -> bytes:
        """Fail with the chosen error."""
        raise self.recv_error or TimeoutError()

    def close(self) -> None:
        """Record the close."""
        self.closed = True


def _patch_link(monkeypatch: pytest.MonkeyPatch, link: object) -> None:
    """Make the dispatcher's connect return ``link``."""
    monkeypatch.setattr(remote_module.socket, "create_connection", lambda *args, **kwargs: link)


@pytest.mark.parametrize(
    ("recv_error", "send_error"),
    [
        (ConnectionResetError(10054, "reset by peer"), None),
        (ConnectionAbortedError(10053, "aborted"), None),
        (BrokenPipeError(32, "broken pipe"), None),
        (None, BrokenPipeError(32, "broken pipe")),
        (None, ConnectionResetError(10054, "reset by peer")),
    ],
    ids=["recv-reset", "recv-aborted", "recv-broken-pipe", "send-broken-pipe", "send-reset"],
)
def test_a_reset_or_failed_send_counts_as_disconnected(
    monkeypatch: pytest.MonkeyPatch, recv_error: OSError | None, send_error: OSError | None
) -> None:
    link = _BrokenSocket(recv_error=recv_error, send_error=send_error)
    _patch_link(monkeypatch, link)
    esp32 = Esp32Params(host="127.0.0.1", port=1, timeout_ms=LONG_TIMEOUT_MS)
    dispatcher = RemoteDispatcher(esp32, fallback=FcfsDispatcher())
    dispatcher.configure(CONFIG)
    first = dispatcher.assign(*STEPS[0])
    second = dispatcher.assign(*STEPS[1])
    assert (first, second) == (Response("r1", "E1"), Response("r2", "E1"))
    assert _fallbacks(dispatcher) == {
        FallbackReason.DISCONNECTED: 1,
        FallbackReason.NOT_CONNECTED: 1,
    }
    assert dispatcher.link_state is LinkState.DOWN
    assert link.closed


def test_configure_survives_a_failed_first_send(monkeypatch: pytest.MonkeyPatch) -> None:
    link = _BrokenSocket(recv_error=None, send_error=BrokenPipeError(32, "broken pipe"))
    link.sends = 1  # the very first send (the config) fails
    _patch_link(monkeypatch, link)
    esp32 = Esp32Params(host="127.0.0.1", port=1, timeout_ms=TIMEOUT_MS)
    dispatcher = RemoteDispatcher(esp32, fallback=FcfsDispatcher())
    dispatcher.configure(CONFIG)
    assert dispatcher.link_state is LinkState.DOWN
    assert dispatcher.assign(*STEPS[0]) == Response("r1", "E1")
    assert _fallbacks(dispatcher) == {FallbackReason.NOT_CONNECTED: 1}


# ------------------------------------------------------------------------------ T022: model sync


def test_the_cost_insertion_fallback_remembers_every_final_answer(
    fake_esp32: ServerFactory,
) -> None:
    """US4 scenario 6 (FR-024): remote and local answers both reach the fallback's model."""
    script = [
        answer("E2"),
        silent(),
        answer("E1"),
        garbage(),
        wrong_elevator("NOPE"),
        answer("E2"),
        other_id("E1", then_answer=False),
        answer("E1"),
    ]
    trips = [(0, 10), (10, 5), (5, 0), (0, 5), (10, 0), (5, 10), (0, 10), (10, 5)]
    server = fake_esp32(script)
    fallback = CostInsertionDispatcher(alpha=1.0)
    dispatcher = RemoteDispatcher(_esp32(server), fallback=fallback)
    index = {"E1": 0, "E2": 1}  # config order
    queues: dict[str, list[int]] = {"E1": [], "E2": []}
    # (request_id, config index of the answer actually returned), remote or local.
    final: list[tuple[str, int]] = []
    try:
        dispatcher.configure(CONFIG)
        for number, (src, dst) in enumerate(trips, start=1):
            # Every assigned trip stays in its car's queue, so no passenger is a ghost.
            states = tuple(
                state(car, 0, queue, time_s=float(number)) for car, queue in queues.items()
            )
            got = dispatcher.assign(request(f"m{number}", float(number), src, dst), states)
            queues[got.elevator_id] += [src, dst]
            final.append((got.request_id, index[got.elevator_id]))
    finally:
        dispatcher.close()
    remembered = [(p.request_id, p.elevator_index) for p in fallback.remembered()]
    assert remembered == final
    stats = dispatcher.stats()
    assert stats.remote_answers == 4
    assert sum(count for _, count in stats.fallbacks) == 4
    # m1 and m6 are served by the remote's choice, E2.
    assert dict(final)["m1"] == dict(final)["m6"] == index["E2"]


def test_last_call_answered_tells_who_answered_the_latest_request() -> None:
    config = make_config()
    elevator = config.building.elevators[0].id
    states = [state(e.id, 0) for e in config.building.elevators]
    with FakeEsp32([answer(elevator), silent(), answer(elevator)]) as server:
        remote = RemoteDispatcher(
            Esp32Params(server.host, server.port, 100), fallback=FcfsDispatcher()
        )
        assert remote.last_call_answered is None
        remote.configure(config)
        seen = []
        for number in range(3):
            remote.assign(request(f"R{number}", 0.0, 0, 5), states)
            seen.append(remote.last_call_answered)
        assert seen == [True, False, True]
        remote.configure(config)  # a new run has no latest call yet
        assert remote.last_call_answered is None
        remote.close()
