"""RemoteDispatcher hardening after the PR 004 review (FR-023; esp32-wire.md "Transport").

* A reply that makes the JSON parser raise anything (``ValueError``, ``RecursionError``) is
  ``MALFORMED``: ``assign`` falls back, it never raises because of the link.
* A reply line longer than ``MAX_LINE_BYTES`` is ``MALFORMED`` and drops the link (the stream
  cannot be resynchronised), and the receive buffer never grows past the cap.
* ``configure`` opens a new connection for every run ("one connection per configured run"), so a
  late reply from before a reset can never be taken as an answer of the new run.
"""

import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from builders import elevator_spec, make_config, request, state
from fake_esp32 import FakeEsp32, ServerFactory, answer, late, raw, silent

from assignment_3.dispatch import FcfsDispatcher
from assignment_3.dispatch import remote as remote_module
from assignment_3.dispatch.remote import MAX_LINE_BYTES, FallbackReason, LinkState, RemoteDispatcher
from assignment_3.engine import load_engine
from assignment_3.model import ElevatorState, Esp32Params, Response

CONFIG = make_config([elevator_spec("E1", (0, 10)), elevator_spec("E2", [0, 5, 10])])
TIMEOUT_MS = 200
STATES: tuple[ElevatorState, ...] = (state("E1", 0, time_s=1.0), state("E2", 0, time_s=1.0))
R1 = request("r1", 1.0, 0, 5)
R2 = request("r2", 2.0, 0, 5)


def _dispatcher(server: FakeEsp32) -> RemoteDispatcher:
    esp32 = Esp32Params(host=server.host, port=server.port, timeout_ms=TIMEOUT_MS)
    return RemoteDispatcher(esp32, fallback=FcfsDispatcher())


def _fallbacks(dispatcher: RemoteDispatcher) -> dict[FallbackReason, int]:
    return {reason: count for reason, count in dispatcher.stats().fallbacks if count}


def test_the_line_cap_is_a_few_kilobytes() -> None:
    assert 1024 <= MAX_LINE_BYTES <= 16 * 1024


# --- parser errors ------------------------------------------------------------------------------


def test_a_deeply_nested_reply_falls_back_instead_of_raising(fake_esp32: ServerFactory) -> None:
    # json.loads raises RecursionError (not JSONDecodeError) on deep nesting.
    server = fake_esp32([raw(b"[" * 3000 + b"\n"), answer("E2")])
    dispatcher = _dispatcher(server)
    try:
        dispatcher.configure(CONFIG)
        first = dispatcher.assign(R1, STATES)
        second = dispatcher.assign(R2, STATES)
    finally:
        dispatcher.close()
    assert first == Response("r1", "E1")  # FCFS: both idle at 0, E1 is listed first
    assert second == Response("r2", "E2")  # the link is still usable after a bad line
    assert _fallbacks(dispatcher) == {FallbackReason.MALFORMED: 1}


def test_any_value_error_from_the_parser_falls_back(
    fake_esp32: ServerFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    # For example the int-digit limit raises a plain ValueError, not a JSONDecodeError.
    def refuse(_: bytes) -> object:
        raise ValueError("Exceeds the limit for integer string conversion")

    server = fake_esp32([raw(b'{"request_id":"r1","elevator_id":"E2"}\n')])
    dispatcher = _dispatcher(server)
    # Only remote.py sees the refusing parser; the fake server keeps the real one.
    monkeypatch.setattr(remote_module, "json", SimpleNamespace(loads=refuse, dumps=json.dumps))
    try:
        dispatcher.configure(CONFIG)
        got = dispatcher.assign(R1, STATES)
    finally:
        dispatcher.close()
    assert got == Response("r1", "E1")
    assert _fallbacks(dispatcher) == {FallbackReason.MALFORMED: 1}


# --- line cap ------------------------------------------------------------------------------------


def test_a_line_over_the_cap_is_malformed_and_drops_the_link(fake_esp32: ServerFactory) -> None:
    long_line = b'{"request_id":"r1","elevator_id":"' + b"E" * MAX_LINE_BYTES + b'"}\n'
    server = fake_esp32([raw(long_line), answer("E2")])
    dispatcher = _dispatcher(server)
    try:
        dispatcher.configure(CONFIG)
        first = dispatcher.assign(R1, STATES)
        state_after = dispatcher.link_state
        second = dispatcher.assign(R2, STATES)
    finally:
        dispatcher.close()
    assert first == Response("r1", "E1")
    assert state_after is LinkState.DOWN
    assert second == Response("r2", "E1")  # answered locally up to the next configure
    assert _fallbacks(dispatcher) == {
        FallbackReason.MALFORMED: 1,
        FallbackReason.NOT_CONNECTED: 1,
    }


def test_a_line_of_exactly_the_cap_with_crlf_is_accepted(fake_esp32: ServerFactory) -> None:
    head = b'{"request_id":"r1","elevator_id":"E2"'
    line = head + b" " * (MAX_LINE_BYTES - len(head) - 1) + b"}"
    assert len(line) == MAX_LINE_BYTES
    server = fake_esp32([raw(line + b"\r\n")])
    dispatcher = _dispatcher(server)
    try:
        dispatcher.configure(CONFIG)
        got = dispatcher.assign(R1, STATES)
    finally:
        dispatcher.close()
    assert got == Response("r1", "E2")
    assert dispatcher.stats().remote_answers == 1


def test_a_stream_without_newlines_never_grows_the_buffer_past_the_cap(
    fake_esp32: ServerFactory,
) -> None:
    server = fake_esp32([raw(b"x" * (40 * MAX_LINE_BYTES))])
    dispatcher = _dispatcher(server)
    try:
        dispatcher.configure(CONFIG)
        started = time.perf_counter()
        got = dispatcher.assign(R1, STATES)
        waited_ms = (time.perf_counter() - started) * 1000
        buffered = dispatcher.buffered_bytes
    finally:
        dispatcher.close()
    assert got == Response("r1", "E1")
    assert waited_ms < TIMEOUT_MS  # it does not wait for the deadline
    assert buffered <= MAX_LINE_BYTES
    assert _fallbacks(dispatcher) == {FallbackReason.MALFORMED: 1}


# --- one connection per configured run -----------------------------------------------------------


def test_every_configure_opens_a_new_connection(fake_esp32: ServerFactory) -> None:
    server = fake_esp32(default=answer("E1"))
    dispatcher = _dispatcher(server)
    try:
        dispatcher.configure(CONFIG)
        dispatcher.assign(R1, STATES)
        dispatcher.configure(CONFIG)
        got = dispatcher.assign(R1, STATES)
    finally:
        dispatcher.close()
    assert got == Response("r1", "E1")
    assert server.connections == 2
    assert dispatcher.stats().remote_answers == 2


def test_a_late_reply_from_before_a_reset_is_never_an_answer(fake_esp32: ServerFactory) -> None:
    # Run 1: r1 is answered "E2" after the timeout. Run 2 asks r1 again and the server stays
    # silent: the old "E2" reply must not be taken as run 2's answer.
    server = fake_esp32([late(TIMEOUT_MS + 100, "E2"), silent()])
    dispatcher = _dispatcher(server)
    try:
        dispatcher.configure(CONFIG)
        first = dispatcher.assign(R1, STATES)
        dispatcher.configure(CONFIG)
        time.sleep((TIMEOUT_MS + 500) / 1000)  # the late reply (at +100 ms) would be here by now
        second = dispatcher.assign(R1, STATES)
    finally:
        dispatcher.close()
    assert first == second == Response("r1", "E1")  # both from the fallback
    assert _fallbacks(dispatcher) == {FallbackReason.TIMEOUT: 2}
    assert dispatcher.stats().remote_answers == 0


# --- the link at the end of a run ----------------------------------------------------------------


def test_an_engine_run_closes_the_link_at_the_end(fake_esp32: ServerFactory) -> None:
    fixtures = Path(__file__).resolve().parents[1] / "engine" / "fixtures"
    server = fake_esp32(default=answer("E1"))
    dispatcher = _dispatcher(server)
    engine = load_engine(
        fixtures / "one_car.config.json",
        fixtures / "short_trip.csv",
        fixtures / "fcfs.runtime.json",
        dispatcher=dispatcher,
    )
    assert dispatcher.link_state is LinkState.UP
    assert engine.run_to_completion().finished
    assert dispatcher.link_state is LinkState.DOWN
    assert dispatcher.stats().remote_answers == 1


def test_the_esp32_answers_passengers_added_by_hand(fake_esp32: ServerFactory) -> None:
    # The GUI's demo: no request file, so the run is "finished" before anyone was added, and
    # again after each passenger. Every one of them must still be answered by the ESP32.
    fixtures = Path(__file__).resolve().parents[1] / "engine" / "fixtures"
    server = fake_esp32(default=answer("E1"))
    dispatcher = _dispatcher(server)
    engine = load_engine(
        fixtures / "one_car.config.json",
        fixtures / "empty.csv",
        fixtures / "fcfs.runtime.json",
        dispatcher=dispatcher,
    )
    try:
        for _ in range(2):
            engine.add_request(0, 3)
            while not engine.snapshot().finished:
                engine.advance(0.5)
        assert dispatcher.stats().remote_answers == 2
        assert _fallbacks(dispatcher) == {}
        assert dispatcher.link_state is LinkState.UP
    finally:
        dispatcher.close()
