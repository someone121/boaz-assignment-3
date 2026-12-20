"""Fake ESP32 server for the remote dispatcher tests (feature 004, research R11).

A thread-backed TCP server on ``127.0.0.1`` (ephemeral port) that speaks the wire protocol of
``specs/004-dispatchers/contracts/esp32-wire.md``: one compact JSON object per line. It records
every received line and answers each Request according to a script of behaviours, one behaviour
per Request received.
"""

import json
import socket
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Literal, Protocol

HOST = "127.0.0.1"
_POLL_S = 0.05
_JOIN_S = 2.0

ElevatorChoice = str | Callable[[Mapping[str, Any], tuple[Mapping[str, Any], ...]], str]
Kind = Literal[
    "answer", "garbage", "wrong_elevator", "other_id", "close", "silent", "fragmented", "raw"
]


@dataclass(frozen=True)
class Behaviour:
    """What the fake server does for one Request.

    Build instances with the factory functions (``answer``, ``delay``, ...), not directly.
    """

    kind: Kind
    elevator: ElevatorChoice = ""
    delay_ms: int = 0
    then_answer: bool = True
    chunks: int = 1
    pause_ms: int = 0
    data: bytes = b""


def answer(elevator: ElevatorChoice) -> Behaviour:
    """Reply at once with a fixed elevator id, or one computed by a callable.

    The callable gets the request dict and the ElevatorState dicts received since the previous
    request, and returns the elevator id.
    """
    return Behaviour("answer", elevator)


def delay(ms: int, elevator: ElevatorChoice) -> Behaviour:
    """Reply with ``elevator`` after ``ms`` milliseconds, without blocking later requests."""
    return Behaviour("answer", elevator, delay_ms=ms)


def late(ms: int, elevator: ElevatorChoice) -> Behaviour:
    """Same mechanics as ``delay``; for replies that come after the client's timeout."""
    return Behaviour("answer", elevator, delay_ms=ms)


def garbage() -> Behaviour:
    """Reply with a line that is not JSON."""
    return Behaviour("garbage")


def wrong_elevator(elevator_id: str = "NOPE") -> Behaviour:
    """Reply with the right request id but an elevator the client must reject."""
    return Behaviour("wrong_elevator", elevator_id)


def other_id(elevator: ElevatorChoice, then_answer: bool = True) -> Behaviour:
    """Send a Response with another request id first, then (optionally) the real answer."""
    return Behaviour("other_id", elevator, then_answer=then_answer)


def fragmented(elevator: ElevatorChoice, chunks: int = 3, pause_ms: int = 5) -> Behaviour:
    """Reply with the correct answer split into ``chunks`` writes, ``pause_ms`` apart."""
    return Behaviour("fragmented", elevator, chunks=chunks, pause_ms=pause_ms)


def close() -> Behaviour:
    """Close the connection on receiving the request, without a reply."""
    return Behaviour("close")


def raw(data: bytes) -> Behaviour:
    """Reply with exactly these bytes (they need not be a line, JSON or a Response)."""
    return Behaviour("raw", data=data)


def silent() -> Behaviour:
    """Never reply, and keep the connection open."""
    return Behaviour("silent")


class ServerFactory(Protocol):
    """Callable that creates and starts a ``FakeEsp32`` (the ``fake_esp32`` fixture)."""

    def __call__(
        self, script: Sequence[Behaviour] = (), *, default: Behaviour | None = None
    ) -> "FakeEsp32":
        """Create and start a server."""
        ...


def _line(message: Mapping[str, Any]) -> bytes:
    """Encode one compact JSON line."""
    return (json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8")


def _shut(sock: socket.socket) -> None:
    """Shut down and close a socket, ignoring errors."""
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


class _Connection:
    """One accepted socket with a send lock and its pending delayed replies."""

    def __init__(self, sock: socket.socket) -> None:
        """Wrap an accepted socket."""
        self.sock = sock
        self._send_lock = threading.Lock()
        self._timer_lock = threading.Lock()
        self._timers: list[threading.Timer] = []
        self._closed = False

    def send(self, data: bytes) -> bool:
        """Send bytes; return False if the peer is gone."""
        with self._send_lock:
            try:
                self.sock.sendall(data)
            except OSError:
                return False
        return True

    def send_fragments(
        self, data: bytes, chunks: int, pause_s: float, halt: threading.Event
    ) -> bool:
        """Send ``data`` in several writes with pauses; False if the peer is gone or stopping."""
        count = max(1, min(chunks, len(data)))
        size = -(-len(data) // count)
        for start in range(0, len(data), size):
            if start and halt.wait(pause_s):
                return False
            if not self.send(data[start : start + size]):
                return False
        return True

    def send_later(self, delay_s: float, data: bytes) -> None:
        """Send ``data`` after ``delay_s`` on a timer thread, unless closed first."""
        with self._timer_lock:
            if self._closed:
                return
            timer = threading.Timer(delay_s, self.send, args=(data,))
            timer.daemon = True
            self._timers.append(timer)
            timer.start()

    def close(self) -> None:
        """Cancel pending replies and close the socket."""
        with self._timer_lock:
            self._closed = True
            for timer in self._timers:
                timer.cancel()
            self._timers.clear()
        _shut(self.sock)


class FakeEsp32:
    """Scriptable TCP server standing in for the ESP32 firmware.

    The script is consumed one behaviour per Request received. When it is exhausted, ``default``
    is used; if ``default`` is None the server answers with the id of the first ElevatorState
    received since the previous request (or the first such id seen so far).

    Limit: one connection is served at a time. A second connection is accepted (and served)
    only after the first one has ended, which is what the client does when it reconnects.

    An exception raised while serving (for example by a callable in the script) is stored in
    ``errors``, ends that connection, and is re-raised once by ``stop()``.
    """

    def __init__(
        self, script: Sequence[Behaviour] = (), *, default: Behaviour | None = None
    ) -> None:
        """Create the server; call ``start`` (or use ``with``) to listen."""
        self._script = list(script)
        self._default = default
        self._lock = threading.Lock()
        self._halt = threading.Event()
        self._lines: list[str] = []
        self._requests_seen = 0
        self._connections = 0
        self._listener: socket.socket | None = None
        self._conn: _Connection | None = None
        self._thread: threading.Thread | None = None
        self._port = 0
        self._states: list[Mapping[str, Any]] = []
        self._first_id = ""
        self._reported = False
        self.errors: list[BaseException] = []

    @property
    def host(self) -> str:
        """Address the server listens on."""
        return HOST

    @property
    def port(self) -> int:
        """Bound TCP port (0 before ``start``)."""
        return self._port

    @property
    def requests_seen(self) -> int:
        """Number of Request lines received so far."""
        with self._lock:
            return self._requests_seen

    @property
    def connections(self) -> int:
        """Number of connections accepted so far."""
        with self._lock:
            return self._connections

    def lines(self) -> tuple[str, ...]:
        """Every received line, in order, decoded and without the line ending."""
        with self._lock:
            return tuple(self._lines)

    def messages(self) -> tuple[Any, ...]:
        """Every received line parsed as JSON, in order (lines that are not JSON are skipped)."""
        parsed: list[Any] = []
        for text in self.lines():
            try:
                parsed.append(json.loads(text))
            except json.JSONDecodeError:
                continue
        return tuple(parsed)

    def start(self) -> None:
        """Bind to an ephemeral port and start the serving thread."""
        if self._thread is not None:
            return
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind((HOST, 0))
        listener.listen(4)
        listener.settimeout(_POLL_S)
        self._listener = listener
        self._port = int(listener.getsockname()[1])
        self._thread = threading.Thread(target=self._serve, name="fake-esp32", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop serving and close everything. Safe to call repeatedly.

        Raises:
            RuntimeError: if the serving thread does not end.
            BaseException: the first error raised while serving, once.
        """
        self._halt.set()
        with self._lock:
            listener, conn = self._listener, self._conn
            self._listener = None
        if listener is not None:
            _shut(listener)
        if conn is not None:
            conn.close()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(_JOIN_S)
            if thread.is_alive():
                raise RuntimeError("fake ESP32 serving thread did not stop")
        self._thread = None
        with self._lock:
            first = self.errors[0] if self.errors and not self._reported else None
            self._reported = self._reported or first is not None
        if first is not None:
            raise first

    def __enter__(self) -> "FakeEsp32":
        """Start the server."""
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Stop the server."""
        self.stop()

    def _serve(self) -> None:
        """Accept connections one after another until stopped."""
        while not self._halt.is_set():
            listener = self._listener
            if listener is None:
                return
            try:
                sock, _ = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.settimeout(_POLL_S)
            conn = _Connection(sock)
            with self._lock:
                self._conn = conn
                self._connections += 1
            try:
                self._handle(conn)
            except Exception as exc:  # noqa: BLE001 - recorded and re-raised by stop()
                with self._lock:
                    self.errors.append(exc)
            finally:
                conn.close()
                with self._lock:
                    self._conn = None

    def _handle(self, conn: _Connection) -> None:
        """Read lines from one connection until it ends or the server stops."""
        buffer = b""
        while not self._halt.is_set():
            try:
                chunk = conn.sock.recv(4096)
            except TimeoutError:
                continue
            except OSError:
                return
            if not chunk:
                return
            buffer += chunk
            while b"\n" in buffer:
                raw, buffer = buffer.split(b"\n", 1)
                text = raw.decode("utf-8", errors="replace").rstrip("\r")
                if not self._on_line(conn, text):
                    return

    def _on_line(self, conn: _Connection, text: str) -> bool:
        """Record one line and react to it. Return False when the connection should end."""
        with self._lock:
            self._lines.append(text)
        try:
            message = json.loads(text)
        except json.JSONDecodeError:
            return True
        if not isinstance(message, dict):
            return True
        if "queue" in message:
            self._states.append(message)
            if not self._first_id:
                self._first_id = str(message.get("elevator_id", ""))
            return True
        if "src" in message and "building" not in message:
            return self._on_request(conn, message)
        return True

    def _next_behaviour(self) -> Behaviour | None:
        """Pop the next scripted behaviour, or fall back to the default (None = auto)."""
        with self._lock:
            self._requests_seen += 1
            if self._script:
                return self._script.pop(0)
        return self._default

    def _on_request(self, conn: _Connection, request: Mapping[str, Any]) -> bool:
        """Run the behaviour for one Request. Return False when the connection should end."""
        states = tuple(self._states)
        self._states = []
        behaviour = self._next_behaviour()
        if behaviour is None:
            behaviour = answer(states[0].get("elevator_id", "") if states else self._first_id)
        rid = request.get("request_id")
        kind = behaviour.kind
        if kind == "close":
            return False
        if kind == "silent":
            return True
        if kind == "garbage":
            return conn.send(b"not json\n")
        if kind == "raw":
            return conn.send(behaviour.data)
        elevator = behaviour.elevator
        chosen = elevator(request, states) if callable(elevator) else elevator
        if kind == "wrong_elevator":
            return conn.send(_line({"request_id": rid, "elevator_id": chosen}))
        real = _line({"request_id": rid, "elevator_id": chosen})
        if kind == "fragmented":
            return conn.send_fragments(
                real, behaviour.chunks, behaviour.pause_ms / 1000, self._halt
            )
        data = real
        if kind == "other_id":
            stale = _line({"request_id": f"{rid}-stale", "elevator_id": chosen})
            data = stale + real if behaviour.then_answer else stale
        if behaviour.delay_ms > 0:
            conn.send_later(behaviour.delay_ms / 1000, data)
            return True
        return conn.send(data)
