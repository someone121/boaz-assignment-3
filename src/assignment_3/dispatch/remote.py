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
    DispatcherName,
    ElevatorState,
    Esp32Params,
    Request,
    Response,
    SimulationConfig,
)

_NS_PER_MS = 1_000_000
_RECV_BYTES = 4096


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

    @property
    def esp32(self) -> Esp32Params:
        """The link settings given to the constructor."""
        return self._esp32

    @property
    def fallback(self) -> LocalDispatcher:
        """The local fallback dispatcher."""
        return self._fallback

    @property
    def link_state(self) -> LinkState:
        """``UP`` while a connection is open, else ``DOWN``."""
        return LinkState.UP if self._link is not None else LinkState.DOWN

    def configure(self, config: SimulationConfig) -> None:
        """Configure the fallback, connect (or reuse the open link) and send the configuration.

        Args:
            config: The validated simulation configuration.
        """
        self._fallback.configure(config)
        self._config = config
        self._buffer.clear()
        if self._link is None:
            self._link = socket.create_connection(
                (self._esp32.host, self._esp32.port), timeout=self._timeout_s()
            )
        self._link.sendall(_encode(config))

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Ask the ESP32 for an elevator and let the fallback follow the answer.

        Args:
            request: The new call.
            elevator_states: One state per elevator, in config order.

        Returns:
            The ESP32's answer.

        Raises:
            DispatcherNotConfiguredError: If called before ``configure``.
        """
        if self._config is None:
            raise DispatcherNotConfiguredError
        self._counters.requests += 1
        link = self._link
        if link is None:
            raise ConnectionError("no link to the ESP32")
        started = time.perf_counter_ns()
        link.sendall(b"".join(_encode(m) for m in (*elevator_states, request)))
        response = self._read_response(link, request)
        self._counters.record_remote_answer((time.perf_counter_ns() - started) / _NS_PER_MS)
        self._fallback.observe(request, elevator_states, response)
        return response

    def stats(self) -> LinkStats:
        """Return a snapshot of the link statistics (they are never reset)."""
        return self._counters.snapshot()

    def close(self) -> None:
        """Close the connection, if any. Safe to call more than once."""
        link, self._link = self._link, None
        if link is not None:
            link.close()

    def _timeout_s(self) -> float:
        """The reply timeout in seconds."""
        return self._esp32.timeout_ms / 1000

    def _read_response(self, link: socket.socket, request: Request) -> Response:
        """Read lines until the one that answers ``request``; other ids are counted as stale."""
        link.settimeout(self._timeout_s())
        while True:
            line = self._read_line(link)
            response = Response.from_contract(json.loads(line))
            if response.request_id == request.request_id:
                return response
            self._counters.stale_lines += 1

    def _read_line(self, link: socket.socket) -> bytes:
        """Return the next complete line from the link, without its line ending."""
        end = self._buffer.find(b"\n")
        while end < 0:
            self._buffer += link.recv(_RECV_BYTES)
            end = self._buffer.find(b"\n")
        line = bytes(self._buffer[:end])
        del self._buffer[: end + 1]
        return line.rstrip(b"\r")
