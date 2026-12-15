"""Tests for the fake ESP32 TCP server (feature 004, research R11)."""

import json
import socket
import time
from collections.abc import Callable, Mapping
from typing import Any

import pytest
from fake_esp32 import (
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

CONFIG = {"seed": 1, "building": {"floors": 10}}
STATE_A = {"elevator_id": "A", "queue": []}
STATE_B = {"elevator_id": "B", "queue": []}
REQUEST = {"request_id": "r1", "time_s": 1.0, "src": 0, "dst": 5}
TIMEOUT_S = 0.5

MakeServer = ServerFactory


def _connect(server: FakeEsp32) -> socket.socket:
    """Open a raw client socket with a short timeout."""
    return socket.create_connection((server.host, server.port), timeout=TIMEOUT_S)


def _send(sock: socket.socket, message: Mapping[str, Any], eol: str = "\n") -> None:
    """Send one compact JSON line."""
    text = json.dumps(message, separators=(",", ":")) + eol
    sock.sendall(text.encode("utf-8"))


def _read_line(sock: socket.socket) -> str:
    """Read one newline-terminated line (without the newline)."""
    data = b""
    while not data.endswith(b"\n"):
        chunk = sock.recv(1)
        if not chunk:
            break
        data += chunk
    return data.decode("utf-8").rstrip("\r\n")


def _handshake(sock: socket.socket) -> None:
    """Send the configuration and two states (no reply expected)."""
    _send(sock, CONFIG)
    _send(sock, STATE_A)
    _send(sock, STATE_B)


def _wait_for(predicate: Callable[[], bool], limit_s: float = 2.0) -> bool:
    """Poll until ``predicate`` is true or the limit passes."""
    end = time.monotonic() + limit_s
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


def test_answer_fixed(fake_esp32: MakeServer) -> None:
    """A fixed answer returns the request id and the scripted elevator."""
    server = fake_esp32([answer("B")])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        reply = _read_line(sock)
    assert reply == '{"request_id":"r1","elevator_id":"B"}'


def test_answer_callable_uses_request_and_states(fake_esp32: MakeServer) -> None:
    """A callable receives the request and the states seen since the previous request."""
    seen: list[tuple[Mapping[str, Any], tuple[Mapping[str, Any], ...]]] = []

    def pick(request: Mapping[str, Any], states: tuple[Mapping[str, Any], ...]) -> str:
        seen.append((request, states))
        return str(states[-1]["elevator_id"])

    server = fake_esp32([answer(pick)])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        reply = json.loads(_read_line(sock))
    assert reply == {"request_id": "r1", "elevator_id": "B"}
    assert seen == [(REQUEST, (STATE_A, STATE_B))]


def test_states_reset_between_requests(fake_esp32: MakeServer) -> None:
    """The state list given to a callable only holds states since the previous request."""
    batches: list[tuple[Mapping[str, Any], ...]] = []

    def pick(_request: Mapping[str, Any], states: tuple[Mapping[str, Any], ...]) -> str:
        batches.append(states)
        return "A"

    server = fake_esp32([answer(pick), answer(pick)])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        _read_line(sock)
        _send(sock, STATE_B)
        _send(sock, {**REQUEST, "request_id": "r2"})
        _read_line(sock)
    assert batches == [(STATE_A, STATE_B), (STATE_B,)]


def test_lines_recorded_in_order(fake_esp32: MakeServer) -> None:
    """Every received line is recorded in order, including config and states."""
    server = fake_esp32([answer("A")])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        _read_line(sock)
    expected = tuple(
        json.dumps(m, separators=(",", ":")) for m in (CONFIG, STATE_A, STATE_B, REQUEST)
    )
    assert server.lines() == expected
    assert server.messages() == (CONFIG, STATE_A, STATE_B, REQUEST)
    assert server.requests_seen == 1
    assert server.connections == 1


def test_delay_reply_not_earlier_than_delay(fake_esp32: MakeServer) -> None:
    """A delayed answer arrives after at least the scripted delay."""
    server = fake_esp32([delay(100, "A")])
    with _connect(server) as sock:
        _handshake(sock)
        start = time.monotonic()
        _send(sock, REQUEST)
        reply = _read_line(sock)
        elapsed = time.monotonic() - start
    assert json.loads(reply)["elevator_id"] == "A"
    assert elapsed >= 0.05


def test_late_reply_arrives_after_client_timeout(fake_esp32: MakeServer) -> None:
    """A late answer is not available within a shorter client timeout, then arrives."""
    server = fake_esp32([late(1000, "A")])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        sock.settimeout(0.05)
        with pytest.raises(socket.timeout):
            sock.recv(1)
        sock.settimeout(3.0)
        reply = _read_line(sock)
    assert json.loads(reply) == {"request_id": "r1", "elevator_id": "A"}


def test_garbage_reply_is_not_json(fake_esp32: MakeServer) -> None:
    """A garbage behaviour sends a line that is not valid JSON."""
    server = fake_esp32([garbage()])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        reply = _read_line(sock)
    with pytest.raises(json.JSONDecodeError):
        json.loads(reply)


def test_wrong_elevator_default_and_custom(fake_esp32: MakeServer) -> None:
    """The wrong elevator reply keeps the request id but carries the bad elevator id."""
    server = fake_esp32([wrong_elevator(), wrong_elevator("ZZ")])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        first = json.loads(_read_line(sock))
        _send(sock, {**REQUEST, "request_id": "r2"})
        second = json.loads(_read_line(sock))
    assert first == {"request_id": "r1", "elevator_id": "NOPE"}
    assert second == {"request_id": "r2", "elevator_id": "ZZ"}


def test_other_id_then_real_answer(fake_esp32: MakeServer) -> None:
    """other_id sends a stale response first, then the correct one."""
    server = fake_esp32([other_id("A")])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        stale = json.loads(_read_line(sock))
        real = json.loads(_read_line(sock))
    assert stale == {"request_id": "r1-stale", "elevator_id": "A"}
    assert real == {"request_id": "r1", "elevator_id": "A"}


def test_other_id_without_real_answer(fake_esp32: MakeServer) -> None:
    """With then_answer=False only the stale line is sent."""
    server = fake_esp32([other_id("A", then_answer=False)])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        stale = json.loads(_read_line(sock))
        sock.settimeout(0.1)
        with pytest.raises(socket.timeout):
            sock.recv(1)
    assert stale["request_id"] == "r1-stale"


def test_close_ends_connection(fake_esp32: MakeServer) -> None:
    """The close behaviour drops the connection without a reply."""
    server = fake_esp32([close()])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        assert sock.recv(10) == b""


def test_silent_sends_nothing(fake_esp32: MakeServer) -> None:
    """The silent behaviour never replies and keeps the connection open."""
    server = fake_esp32([silent()])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        sock.settimeout(0.15)
        with pytest.raises(socket.timeout):
            sock.recv(10)


def test_script_exhaustion_uses_default(fake_esp32: MakeServer) -> None:
    """After the script is used up, the default behaviour answers."""
    server = fake_esp32([answer("A")], default=answer("B"))
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        first = json.loads(_read_line(sock))
        _send(sock, {**REQUEST, "request_id": "r2"})
        second = json.loads(_read_line(sock))
    assert first["elevator_id"] == "A"
    assert second == {"request_id": "r2", "elevator_id": "B"}


def test_no_default_answers_first_state_id(fake_esp32: MakeServer) -> None:
    """Without a default, the first ElevatorState id received is the answer."""
    server = fake_esp32()
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        reply = json.loads(_read_line(sock))
    assert reply == {"request_id": "r1", "elevator_id": "A"}


def test_crlf_line_endings_accepted(fake_esp32: MakeServer) -> None:
    """Lines ending in CRLF are accepted and recorded without the line ending."""
    server = fake_esp32([answer("A")])
    with _connect(server) as sock:
        _send(sock, CONFIG, "\r\n")
        _send(sock, STATE_A, "\r\n")
        _send(sock, REQUEST, "\r\n")
        reply = json.loads(_read_line(sock))
    assert reply["elevator_id"] == "A"
    assert server.messages() == (CONFIG, STATE_A, REQUEST)
    assert all("\r" not in line for line in server.lines())


def test_second_connection_served_after_close(fake_esp32: MakeServer) -> None:
    """The server accepts a new connection after the first one was closed."""
    server = fake_esp32([close(), answer("B")])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        assert sock.recv(10) == b""
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        reply = json.loads(_read_line(sock))
    assert reply == {"request_id": "r1", "elevator_id": "B"}
    assert _wait_for(lambda: server.connections == 2)
    assert server.requests_seen == 2


@pytest.mark.parametrize("behaviour", [silent(), delay(5000, "A"), late(5000, "A")])
def test_stop_prompt_while_pending(fake_esp32: MakeServer, behaviour: Any) -> None:
    """stop() returns quickly even while a silent or delayed behaviour is pending."""
    server = fake_esp32([behaviour])
    sock = _connect(server)
    try:
        _handshake(sock)
        _send(sock, REQUEST)
        assert _wait_for(lambda: server.requests_seen == 1)
        start = time.monotonic()
        server.stop()
        assert time.monotonic() - start < 2.0
    finally:
        sock.close()


def test_stop_is_idempotent() -> None:
    """Calling stop() twice (or without start) is harmless; the context manager stops."""
    with FakeEsp32() as server:
        port = server.port
        assert port > 0
        assert server.host == "127.0.0.1"
    server.stop()
    server.stop()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=0.2).close()


def test_late_reply_does_not_block_next_request(fake_esp32: MakeServer) -> None:
    """A pending late reply does not stop the server from answering the next request.

    Order is asserted, not tight timing: the second answer comes first, the late stale one after.
    Lower bounds are loose because timers can fire a clock tick early on Windows.
    """
    server = fake_esp32([late(500, "E1"), answer("E2")])
    with _connect(server) as sock:
        sock.settimeout(2.0)
        _handshake(sock)
        first_sent = time.monotonic()
        _send(sock, REQUEST)
        time.sleep(0.05)
        second_sent = time.monotonic()
        _send(sock, {**REQUEST, "request_id": "r2"})
        second = json.loads(_read_line(sock))
        second_elapsed = time.monotonic() - second_sent
        first = json.loads(_read_line(sock))
        first_elapsed = time.monotonic() - first_sent
    assert second == {"request_id": "r2", "elevator_id": "E2"}
    assert second_elapsed < 1.5
    assert first == {"request_id": "r1", "elevator_id": "E1"}
    assert first_elapsed >= 0.45


def test_stop_cancels_pending_delayed_reply(fake_esp32: MakeServer) -> None:
    """A delayed reply that is still pending when the server stops is never sent."""
    server = fake_esp32([delay(5000, "A")])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        assert _wait_for(lambda: server.requests_seen == 1)
        server.stop()
        assert sock.recv(10) == b""


def test_raising_callable_is_recorded_and_reraised_by_stop(fake_esp32: MakeServer) -> None:
    """An exception in a scripted callable closes the connection and surfaces in stop()."""

    def boom(_request: Mapping[str, Any], _states: tuple[Mapping[str, Any], ...]) -> str:
        raise ValueError("boom")

    server = fake_esp32([answer(boom), answer("A")])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        assert sock.recv(10) == b""
    assert _wait_for(lambda: len(server.errors) == 1)
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        assert json.loads(_read_line(sock))["elevator_id"] == "A"
    with pytest.raises(ValueError, match="boom"):
        server.stop()
    server.stop()


def test_request_sent_in_three_chunks(fake_esp32: MakeServer) -> None:
    """A request split over several writes is reassembled."""
    server = fake_esp32([answer("A")])
    data = json.dumps(REQUEST, separators=(",", ":")).encode("utf-8") + b"\n"
    third = len(data) // 3
    with _connect(server) as sock:
        _handshake(sock)
        for part in (data[:third], data[third : 2 * third], data[2 * third :]):
            sock.sendall(part)
            time.sleep(0.01)
        reply = json.loads(_read_line(sock))
    assert reply == {"request_id": "r1", "elevator_id": "A"}
    assert server.messages()[-1] == REQUEST


def test_several_lines_in_one_write(fake_esp32: MakeServer) -> None:
    """Config, states and request sent in one write are all processed in order."""
    server = fake_esp32([answer("B")])
    blob = "".join(
        json.dumps(m, separators=(",", ":")) + "\n" for m in (CONFIG, STATE_A, STATE_B, REQUEST)
    )
    with _connect(server) as sock:
        sock.sendall(blob.encode("utf-8"))
        reply = json.loads(_read_line(sock))
    assert reply == {"request_id": "r1", "elevator_id": "B"}
    assert server.messages() == (CONFIG, STATE_A, STATE_B, REQUEST)


def test_fragmented_reply_arrives_in_pieces(fake_esp32: MakeServer) -> None:
    """A fragmented reply is written in several pieces that join into one valid line."""
    server = fake_esp32([fragmented("A", chunks=3, pause_ms=100)])
    with _connect(server) as sock:
        _handshake(sock)
        _send(sock, REQUEST)
        first = sock.recv(4096)
        assert not first.endswith(b"\n")
        rest = _read_line(sock)
    reply = json.loads((first.decode("utf-8") + rest + "\n").strip())
    assert reply == {"request_id": "r1", "elevator_id": "A"}
