"""RemoteDispatcher: forward the contract messages to the ESP32 over TCP (feature 004, item 11).

Spec FR-022 – FR-025, research R6 – R8, ``specs/004-dispatchers/contracts/esp32-wire.md``.

The dispatcher sends ``SimulationConfig`` on ``configure`` and, on each ``assign``, every
``ElevatorState`` followed by the ``Request``, one compact JSON object per line. It waits for the
matching ``Response`` line and tells its local fallback about the answer (``Follower.observe``),
so the fallback's model stays in step with what was actually assigned (FR-024).

The only clock used is ``time.perf_counter_ns`` for latency and the reply deadline; the link
statistics never feed back into a choice, so the answers stay deterministic.
"""

import json
import socket
import time
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, ClassVar, Protocol

from assignment_3.dispatch.base import Dispatcher, DispatcherNotConfiguredError
from assignment_3.dispatch.follower import Follower
from assignment_3.model import (
    ContractValidationError,
    DispatcherName,
    ElevatorState,
    Esp32Params,
    Request,
    Response,
    SimulationConfig,
    response_violations,
)

_NS_PER_MS = 1_000_000
_NS_PER_S = 1_000_000_000
_RECV_BYTES = 4096
#: Longest reply line accepted, without its line ending. A Response is well under 200 bytes; a
#: longer line is malformed, and the link is dropped because the stream cannot be resynchronised.
MAX_LINE_BYTES = 4096


class LinkState(StrEnum):
    """Whether the TCP link to the ESP32 is open."""

    UP = "up"
    DOWN = "down"


class FallbackReason(StrEnum):
    """Why the local fallback answered a request instead of the ESP32 (FR-023)."""

    NOT_CONNECTED = "not_connected"
    TIMEOUT = "timeout"
    DISCONNECTED = "disconnected"
    MALFORMED = "malformed"
    RULE8 = "rule8"


@dataclass(frozen=True, slots=True)
class LinkStats:
    """A snapshot of the link statistics (FR-025); never written to an engine output file.

    Attributes:
        requests: Requests asked of this dispatcher.
        remote_answers: Requests answered by the ESP32.
        fallbacks: ``(reason, count)`` for every ``FallbackReason``, in enum order.
        stale_lines: Reply lines discarded because they answered another request.
        latency_min_ms: Smallest latency of a remote answer, or ``None`` with none yet.
        latency_avg_ms: Average latency of the remote answers, or ``None``.
        latency_max_ms: Largest latency of a remote answer, or ``None``.
    """

    requests: int
    remote_answers: int
    fallbacks: tuple[tuple[FallbackReason, int], ...]
    stale_lines: int
    latency_min_ms: float | None
    latency_avg_ms: float | None
    latency_max_ms: float | None


class LocalDispatcher(Dispatcher, Follower, Protocol):
    """A local dispatcher that can also follow answers it did not choose (the fallback)."""


class _Counters:
    """The mutable counters behind ``LinkStats``; they live as long as the dispatcher."""

    def __init__(self) -> None:
        """Start every counter at zero."""
        self.requests = 0
        self.remote_answers = 0
        self.fallbacks = dict.fromkeys(FallbackReason, 0)
        self.stale_lines = 0
        self.latency_sum_ms = 0.0
        self.latency_min_ms: float | None = None
        self.latency_max_ms: float | None = None

    def record_remote_answer(self, latency_ms: float) -> None:
        """Count one remote answer and its latency."""
        self.remote_answers += 1
        self.latency_sum_ms += latency_ms
        if self.latency_min_ms is None or latency_ms < self.latency_min_ms:
            self.latency_min_ms = latency_ms
        if self.latency_max_ms is None or latency_ms > self.latency_max_ms:
            self.latency_max_ms = latency_ms

    def snapshot(self) -> LinkStats:
        """Return the counters as a frozen ``LinkStats``."""
        average = self.latency_sum_ms / self.remote_answers if self.remote_answers else None
        return LinkStats(
            requests=self.requests,
            remote_answers=self.remote_answers,
            fallbacks=tuple((reason, self.fallbacks[reason]) for reason in FallbackReason),
            stale_lines=self.stale_lines,
            latency_min_ms=self.latency_min_ms,
            latency_avg_ms=average,
            latency_max_ms=self.latency_max_ms,
        )


class _LinkLostError(Exception):
    """The ESP32 closed or reset the connection (internal; never leaves this module)."""


class _LineTooLongError(Exception):
    """A reply line is longer than ``MAX_LINE_BYTES`` (internal; never leaves this module)."""


def _encode(message: Any) -> bytes:
    """One contract message as a compact UTF-8 JSON line (esp32-wire.md, "Transport")."""
    text = json.dumps(message.to_contract(), separators=(",", ":"), ensure_ascii=False)
    return (text + "\n").encode("utf-8")


class RemoteDispatcher:
    """Dispatch through the ESP32 firmware, with a local fallback kept in step (FR-022 – FR-025).

    Attributes:
        name: Always ``Remote``.
    """

    name: ClassVar[DispatcherName] = DispatcherName.REMOTE

    def __init__(self, esp32: Esp32Params, *, fallback: LocalDispatcher) -> None:
        """Create an unconfigured dispatcher; no connection is opened until ``configure``.

        Args:
            esp32: Host, port and reply timeout of the ESP32 (runtime_config.json).
            fallback: The local dispatcher that answers when the ESP32 cannot; it must also be
                a ``Follower`` so it can learn the ESP32's answers.

        Raises:
            TypeError: If ``fallback`` has no ``observe`` method.
        """
        if not isinstance(fallback, Follower):
            raise TypeError(
                f"the fallback {type(fallback).__name__} must be a Follower (it needs observe())"
            )
        self._esp32 = esp32
        self._fallback = fallback
        self._config: SimulationConfig | None = None
        self._link: socket.socket | None = None
        self._buffer = bytearray()
        self._counters = _Counters()
        self._last_call_answered: bool | None = None

    @property
    def esp32(self) -> Esp32Params:
        """The link settings given to the constructor."""
        return self._esp32

    @property
    def fallback(self) -> LocalDispatcher:
        """The local fallback dispatcher."""
        return self._fallback

    @property
    def buffered_bytes(self) -> int:
        """Bytes received but not yet read as a line (diagnostic; ``configure`` clears them)."""
        return len(self._buffer)

    @property
    def link_state(self) -> LinkState:
        """``UP`` while a connection is open, else ``DOWN``."""
        return LinkState.UP if self._link is not None else LinkState.DOWN

    @property
    def last_call_answered(self) -> bool | None:
        """Whether the ESP32's answer was used for the latest request (diagnostic).

        ``False`` when the fallback chose; ``None`` before the first request of a run.
        """
        return self._last_call_answered

    def configure(self, config: SimulationConfig) -> None:
        """Configure the fallback, open a new connection and send the configuration.

        There is one connection per configured run (esp32-wire.md, "Transport"): an open link is
        closed first, so a late reply to a request of the previous run can never be read as an
        answer in this one (request ids repeat when the same requests are replayed).

        A link that cannot be opened or written leaves the dispatcher ``DOWN``: every request up
        to the next ``configure`` is then answered by the fallback (FR-023). Never raises
        because of the link.

        Args:
            config: The validated simulation configuration.
        """
        self._fallback.configure(config)
        self._config = config
        self._last_call_answered = None
        self._drop_link()
        self._link = self._connect()
        if self._link is not None:
            try:
                self._link.settimeout(self._timeout_s())
                self._link.sendall(_encode(config))
            except OSError:
                self._drop_link()

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Ask the ESP32 for an elevator; let the fallback answer when the ESP32 cannot.

        The ESP32's answer is used when a valid ``Response`` for this request arrives within
        ``timeout_ms`` of the start of sending; the fallback then observes it (FR-024).
        Otherwise the fallback chooses, and the reason is counted (FR-023, research R8).

        Args:
            request: The new call.
            elevator_states: One state per elevator, in config order.

        Returns:
            The ESP32's answer, or the fallback's.

        Raises:
            DispatcherNotConfiguredError: If called before ``configure``.
        """
        config = self._config
        if config is None:
            raise DispatcherNotConfiguredError
        self._counters.requests += 1
        link = self._link
        if link is None:
            return self._fall_back(FallbackReason.NOT_CONNECTED, request, elevator_states)
        started = time.perf_counter_ns()
        deadline = started + self._esp32.timeout_ms * _NS_PER_MS
        try:
            link.settimeout(self._timeout_s())
            link.sendall(b"".join(_encode(m) for m in (*elevator_states, request)))
            outcome = self._await_answer(link, request, config, deadline)
        except _LineTooLongError:
            self._drop_link()
            outcome = FallbackReason.MALFORMED
        except (_LinkLostError, OSError):
            # Also a sendall timeout: a partial write desynchronises the stream, so the link
            # is dropped and the reason is DISCONNECTED.
            self._drop_link()
            outcome = FallbackReason.DISCONNECTED
        if isinstance(outcome, FallbackReason):
            return self._fall_back(outcome, request, elevator_states)
        self._counters.record_remote_answer((time.perf_counter_ns() - started) / _NS_PER_MS)
        self._last_call_answered = True
        self._fallback.observe(request, elevator_states, outcome)
        return outcome

    def stats(self) -> LinkStats:
        """Return a snapshot of the link statistics (they are never reset)."""
        return self._counters.snapshot()

    def close(self) -> None:
        """Close the connection, if any. Safe to call more than once.

        Every later request up to the next ``configure`` is answered by the fallback, which stays
        in step. The engine calls this at the end of ``run_to_completion``, never in ``advance``.
        """
        self._drop_link()

    def _connect(self) -> socket.socket | None:
        """Open the link, bounded by ``timeout_ms``; ``None`` if the ESP32 is unreachable.

        The bound is per address: a host name with several addresses may take longer, and its
        name lookup is not bounded, so ``esp32.host`` should be an IP address.
        """
        try:
            link = socket.create_connection(
                (self._esp32.host, self._esp32.port), timeout=self._timeout_s()
            )
        except OSError:
            return None
        try:
            link.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            link.close()
            return None
        return link

    def _drop_link(self) -> None:
        """Close the link (if any), forget it and its unread bytes; the dispatcher is ``DOWN``."""
        link, self._link = self._link, None
        self._buffer.clear()
        if link is not None:
            try:
                link.close()
            except OSError:
                pass

    def _fall_back(
        self, reason: FallbackReason, request: Request, elevator_states: Sequence[ElevatorState]
    ) -> Response:
        """Count the reason and let the fallback choose (it updates its own model)."""
        self._counters.fallbacks[reason] += 1
        self._last_call_answered = False
        return self._fallback.assign(request, elevator_states)

    def _timeout_s(self) -> float:
        """The reply timeout in seconds."""
        return self._esp32.timeout_ms / 1000

    def _await_answer(
        self, link: socket.socket, request: Request, config: SimulationConfig, deadline: int
    ) -> Response | FallbackReason:
        """Read reply lines until this request's answer, or the reason to fall back (R8).

        A line that is not JSON (any parser error, including ``RecursionError`` on deep nesting
        and ``ValueError`` on an over-long number), not an object or not a contract ``Response``
        is ``MALFORMED``.
        A valid ``Response`` for another request is stale: counted, discarded, and reading goes
        on. This request's answer is ``RULE8`` when its elevator does not stop at both floors.
        No answer by ``deadline`` (``perf_counter_ns``) is ``TIMEOUT``.

        Raises:
            _LinkLostError: If the ESP32 closes or resets the connection.
            _LineTooLongError: If a line is longer than ``MAX_LINE_BYTES``.
        """
        while True:
            line = self._read_line(link, deadline)
            if line is None:
                return FallbackReason.TIMEOUT
            try:
                data = json.loads(line)
                if not isinstance(data, dict):
                    return FallbackReason.MALFORMED
                response = Response.from_contract(data)
            except (ValueError, RecursionError, ContractValidationError):
                # ValueError covers JSONDecodeError and UnicodeDecodeError too.
                return FallbackReason.MALFORMED
            if response.request_id != request.request_id:
                self._counters.stale_lines += 1
                continue
            if response_violations(response, request, config.building):
                return FallbackReason.RULE8
            return response

    def _read_line(self, link: socket.socket, deadline: int) -> bytes | None:
        """Return the next complete line, without its line ending; ``None`` past ``deadline``.

        Each ``recv`` waits only for the time left until ``deadline``, so stale lines never
        extend the wait.

        Raises:
            _LinkLostError: On end of file, or a reset or abort by the peer. On Windows a close
                by the server can arrive as ``ConnectionResetError`` (WinError 10054).
            _LineTooLongError: If the line is longer than ``MAX_LINE_BYTES``; the buffer then
                never holds more than ``MAX_LINE_BYTES`` + one ``recv``.
        """
        end = self._buffer.find(b"\n")
        while end < 0:
            if len(self._buffer) > MAX_LINE_BYTES + 1:  # + 1: a CR before the coming LF
                raise _LineTooLongError
            remaining = deadline - time.perf_counter_ns()
            if remaining <= 0:
                return None
            link.settimeout(remaining / _NS_PER_S)
            try:
                chunk = link.recv(_RECV_BYTES)
            except TimeoutError:
                continue  # re-check the deadline: a socket timeout may end a little early
            except OSError as exc:  # ConnectionResetError, ConnectionAbortedError, ...
                raise _LinkLostError from exc
            if not chunk:
                raise _LinkLostError
            self._buffer += chunk
            end = self._buffer.find(b"\n")
        line = bytes(self._buffer[:end]).rstrip(b"\r")
        if len(line) > MAX_LINE_BYTES:
            raise _LineTooLongError
        del self._buffer[: end + 1]
        return line
