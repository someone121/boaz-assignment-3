"""Prove that the real ESP32 board answers exactly like Python (feature 006; items 9, 11, 12).

Run by hand from the repository root, with the PC on the board's network:

    uv run python scripts/esp32_parity.py vectors
    uv run python scripts/esp32_parity.py run --algo CostInsertion --alpha 1

``vectors`` replays ``parity/vectors/`` over TCP and compares every answer. ``run`` simulates
the same requests twice, with the local dispatcher and through the board, and compares the two
``output.csv`` files byte for byte. The tool never changes the board's settings: it prints the
console commands to type. See ``specs/006-esp32-firmware/contracts/parity-tool.md``.
"""

import argparse
import csv
import json
import socket
import sys
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import groupby, zip_longest
from pathlib import Path
from typing import Final

from assignment_3.dispatch import LinkStats, RemoteDispatcher, create_dispatcher
from assignment_3.dispatch.parity import VectorHeader, read_inputs, read_vector
from assignment_3.engine import EngineError, load_engine
from assignment_3.model import (
    ConfigError,
    DispatcherName,
    DispatcherParams,
    ElevatorState,
    Esp32Params,
    Request,
    Response,
    SimulationConfig,
)

ROOT: Final = Path(__file__).resolve().parents[1]
VECTORS: Final = ROOT / "parity" / "vectors"
EXAMPLE_CONFIG: Final = ROOT / "contracts" / "example.config.json"
EXAMPLE_STREAM: Final = ROOT / "parity" / "inputs" / "soak_200_example.jsonl"
HOST: Final = "192.168.4.1"
PORT: Final = 5000
GUARD_S = 2.0  # how long one answer may take before it counts as missing
DRAIN_S = 0.1  # how long to listen for lines that nobody asked for, after the last answer
CONNECT_S: Final = 5.0
NOISE_ID: Final = "noise-"  # every request of the noise mode has an id that starts so
CONSOLE_NAMES: Final = {
    DispatcherName.FCFS: "fcfs",
    DispatcherName.SCAN: "scan",
    DispatcherName.COST_INSERTION: "costins",
}


class BoardUnreachableError(Exception):
    """The board does not accept a connection."""


# ---------------------------------------------------------------------------------- vectors


@dataclass(frozen=True, slots=True)
class Group:
    """Vector files that need the same board settings, and the console commands for them."""

    commands: tuple[str, ...]
    files: tuple[Path, ...]


@dataclass(slots=True)
class FileResult:
    """What the board answered to one vector file."""

    name: str
    requests: int = 0
    mismatches: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    unexpected: list[str] = field(default_factory=list)
    times_ms: list[float] = field(default_factory=list)
    reply: str = ""  # the last one

    @property
    def ok(self) -> bool:
        """Whether every request got the recorded answer, and nothing else came back."""
        return self.requests > 0 and not (self.mismatches or self.missing or self.unexpected)

    def summary(self) -> str:
        """The result line of the file (parity-tool.md)."""
        times = self.times_ms
        shown = (
            f"{min(times):.1f}/{sum(times) / len(times):.1f}/{max(times):.1f}" if times else "-/-/-"
        )
        extra = f", {len(self.unexpected)} unexpected" if self.unexpected else ""
        return (
            f"{self.name}: {self.requests} requests, {len(self.mismatches)} mismatches, "
            f"{len(self.missing)} missing{extra}, time min/avg/max {shown} ms"
        )


class BoardLink:
    """One TCP connection to the board: sends whole groups of lines, reads answer lines."""

    def __init__(self, host: str, port: int) -> None:
        """Connect.

        Raises:
            BoardUnreachableError: If the board does not accept the connection.
        """
        try:
            self._socket = socket.create_connection((host, port), timeout=CONNECT_S)
        except OSError as error:
            raise BoardUnreachableError(
                f"cannot reach the board at {host}:{port}: {error}"
            ) from error
        self._socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._buffer = b""

    def __enter__(self) -> "BoardLink":
        """Return the open link."""
        return self

    def __exit__(self, *_: object) -> None:
        """Close the connection."""
        self._socket.close()

    def send(self, lines: Sequence[str]) -> None:
        """Send the lines in one call, as ``RemoteDispatcher`` does."""
        self._socket.settimeout(CONNECT_S)
        self._socket.sendall("".join(line + "\n" for line in lines).encode("utf-8"))

    def read_line(self, deadline: float) -> str | None:
        """Return the next line, or ``None`` when ``deadline`` (``perf_counter``) passes.

        Raises:
            ConnectionError: If the board closes the connection.
        """
        while b"\n" not in self._buffer:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                return None
            self._socket.settimeout(remaining)
            try:
                chunk = self._socket.recv(4096)
            except TimeoutError:
                continue
            if not chunk:
                raise ConnectionResetError("the board closed the connection")
            self._buffer += chunk
        line, self._buffer = self._buffer.split(b"\n", 1)
        return line.decode("utf-8", errors="replace")


def console_commands(header: VectorHeader) -> tuple[str, ...]:
    """The console commands that make the board use the header's algorithm and alpha."""
    algo = f"algo {CONSOLE_NAMES[header.algorithm]}"
    alpha = header.params.get("alpha")
    return (algo,) if alpha is None else (algo, f"alpha {alpha:.17g}")


def group_files(files: Sequence[Path]) -> list[Group]:
    """Group the files by the board settings they need, in the order of the commands."""
    keyed = sorted((console_commands(read_vector(path)[0]), path) for path in files)
    return [
        Group(commands, tuple(path for _, path in items))
        for commands, items in groupby(keyed, key=lambda item: item[0])
    ]


def _answer_id(text: str) -> str | None:
    """The ``request_id`` of an answer line, or ``None`` if it has none."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    found = data.get("request_id") if isinstance(data, dict) else None
    return found if isinstance(found, str) else None


def _is_expected(text: str, expected: Response) -> bool:
    """Whether the line is exactly the expected ``Response`` object."""
    try:
        return bool(json.loads(text) == expected.to_contract())
    except json.JSONDecodeError:
        return False


def _bad_request(tag: str, **changes: object) -> str:
    """A request that may never be answered; its id says so."""
    fields = {"request_id": f"{NOISE_ID}{tag}", "time_s": 0.0, "src": 0, "dst": 8}
    return json.dumps(fields | changes, separators=(",", ":"))


def _bad_state(elevator_id: str, floor: object = 0) -> str:
    """The state of an elevator that does not exist, or one with a bad floor."""
    fields = {"elevator_id": elevator_id, "time_s": 0.0, "floor": floor, "queue": []}
    return json.dumps(fields, separators=(",", ":"))


JUNK: Final = (
    "hello",
    "}{",
    '{"request_id":"noise-cut","time_s":',
    '{"request_id":"noise-number","time_s":01,"src":0,"dst":8}',
    '{"request_id":"noise-nan","time_s":NaN,"src":0,"dst":8}',
    '{"a":1}',
    "[1,2,3]",
    " " * 8193 + "{}",
    "\x00\x01\xff",
)
BAD_REQUESTS: Final = (
    _bad_request("no-states"),
    _bad_request("long-id-" + "x" * 64),
    _bad_request("src", src="zero"),
)
BAD_STATES: Final = (
    _bad_state("NOPE"),
    _bad_state("x" * 64),
    _bad_state("NOPE", floor="zero"),
)
BAD_CONFIGS: Final = ('{"seed":1,"building":{}}', '{"seed":1,"building":7}')


def noise_before_config() -> list[str]:
    """Bad lines to send before a ``SimulationConfig``: they leave the board unconfigured."""
    return [*BAD_CONFIGS, *JUNK, _bad_state("NOPE"), _bad_request("not-configured")]


def noise_before_group(group: Sequence[str], turn: int) -> list[str]:
    """Bad lines to send before a group of states and their request, different every turn.

    The last ones are a broken copy of the group: one more bad line inside it, and a request id
    of its own. The board must not answer it, nor remember its passenger.
    """
    *states, request = group
    pick = turn // 3  # so that each of the three kinds below goes through all its lines
    inside = (JUNK[pick % len(JUNK)], BAD_STATES[pick % len(BAD_STATES)], states[0])[turn % 3]
    broken = json.loads(request) | {"request_id": f"{NOISE_ID}broken-{turn}"}
    return [
        JUNK[turn % len(JUNK)],
        BAD_REQUESTS[turn % len(BAD_REQUESTS)],
        states[0],
        inside,
        *states[1:],
        json.dumps(broken, separators=(",", ":")),
    ]


def play_file(path: Path, host: str, port: int, *, noise: bool = False) -> FileResult:
    """Replay one vector file over a new connection and compare every answer.

    The contract lines are sent byte for byte as recorded. The time of an answer runs from the
    start of sending the request's states to its reply, as in ``RemoteDispatcher``.

    Args:
        path: The vector file.
        host: The board's address.
        port: The board's TCP port.
        noise: Also send bad lines before every config and every group.

    Returns:
        The mismatches, the missing answers, the unexpected lines and the answer times.

    Raises:
        BoardUnreachableError: If the board does not accept the connection.
    """
    _, lines = read_vector(path)
    texts = path.read_text(encoding="utf-8").splitlines()[1:]
    ids = [line.request_id for line in lines if isinstance(line, Request)]
    result = FileResult(path.name, len(ids))
    group: list[str] = []
    late: set[str] = set()
    turn = 0
    with BoardLink(host, port) as link:
        try:
            for index, (line, text) in enumerate(zip(lines, texts, strict=True)):
                if isinstance(line, SimulationConfig):
                    link.send([*(noise_before_config() if noise else ()), text])
                elif isinstance(line, ElevatorState):
                    group.append(text)
                elif isinstance(line, Request):
                    group.append(text)
                    if noise:
                        link.send(noise_before_group(group, turn))
                    _ask(link, group, line.request_id, result, late)
                    group = []
                    turn += 1
                elif isinstance(line, Response) and line.request_id not in late:
                    _compare(result, line, texts[index], texts[index + 1])
        except OSError as error:
            result.missing += [f"{rid} ({error})" for rid in ids[turn:]]
            return result
        result.unexpected += _drain(link, late)
    return result


def _ask(
    link: BoardLink, group: Sequence[str], request_id: str, result: FileResult, late: set[str]
) -> None:
    """Send one group; store the reply and its time, or count the answer as missing."""
    started = time.perf_counter()
    link.send(group)
    while (reply := link.read_line(started + GUARD_S)) is not None:
        answered = _answer_id(reply)
        if answered in late:
            continue  # too late: already counted missing
        if answered is not None and answered.startswith(NOISE_ID):
            result.unexpected.append(reply)
            continue
        result.times_ms.append((time.perf_counter() - started) * 1000)
        result.reply = reply
        return
    late.add(request_id)
    result.missing.append(f"{request_id} (no answer within {GUARD_S:g} s)")


def _compare(result: FileResult, expected: Response, text: str, gap: str) -> None:
    """Compare the last reply with the recorded ``Response``."""
    if not _is_expected(result.reply, expected):
        near_tie = str(json.loads(gap)["score_gap"]["near_tie"]).lower()
        result.mismatches.append(
            f"{expected.request_id} expected={text} actual={result.reply} near_tie={near_tie}"
        )


def _drain(link: BoardLink, unanswered: set[str]) -> list[str]:
    """Lines that still arrive after the last answer, except late answers."""
    extra: list[str] = []
    deadline = time.perf_counter() + DRAIN_S
    try:
        while (line := link.read_line(deadline)) is not None:
            if _answer_id(line) not in unanswered:
                extra.append(line)
    except OSError:
        pass  # closed after its last answer: nothing more can come
    return extra


def run_vectors(pattern: str, host: str, port: int, *, ask: bool, noise: bool) -> int:
    """Replay the matching vector files, group by group; return the exit code."""
    files = sorted(VECTORS.glob(pattern))
    if not files:
        print(f"error: no vector files match {pattern!r} in {VECTORS}", file=sys.stderr)
        return 1
    results: list[FileResult] = []
    for group in group_files(files):
        print(f"\nBoard settings for the next {len(group.files)} file(s), typed on its console:")
        for command in group.commands:
            print(f"    {command}")
        if ask:
            input("Press Enter when they are set... ")
        for path in group.files:
            result = play_file(path, host, port, noise=noise)
            results.append(result)
            print(result.summary(), flush=True)
            for problem in result.mismatches:
                print(f"    MISMATCH {problem}")
            for problem in result.missing:
                print(f"    MISSING {problem}")
            for line in result.unexpected:
                print(f"    UNEXPECTED {line}")
    good = sum(result.ok for result in results)
    print(f"\n{good} of {len(results)} files equal to Python")
    return 0 if good == len(results) else 1


# -------------------------------------------------------------------------------------- run


def write_example_requests(path: Path) -> None:
    """Write the recorded 200-request example stream as a ``requests.csv``."""
    _, lines = read_inputs(EXAMPLE_STREAM)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("request_id", "time_s", "src", "dst"))
        for line in lines:
            if isinstance(line, Request) and "-" not in line.request_id:  # no re-requests
                writer.writerow((line.request_id, repr(line.time_s), line.src, line.dst))


def first_difference(local: Path, remote: Path) -> tuple[int, str, str] | None:
    """Return the first different line as ``(number, local, remote)``; ``None`` if identical."""
    ours, theirs = local.read_bytes(), remote.read_bytes()
    if ours == theirs:
        return None
    pairs = zip_longest(ours.split(b"\n"), theirs.split(b"\n"), fillvalue=b"")
    for number, (a, b) in enumerate(pairs, start=1):
        if a != b:
            return number, a.decode("utf-8", "replace"), b.decode("utf-8", "replace")
    raise AssertionError("different bytes always give a different line")


def format_stats(stats: LinkStats) -> str:
    """The link statistics of the remote run, in two lines."""
    total = sum(count for _, count in stats.fallbacks)
    reasons = ", ".join(f"{reason.value} {count}" for reason, count in stats.fallbacks if count)
    times = (stats.latency_min_ms, stats.latency_avg_ms, stats.latency_max_ms)
    shown = "/".join("-" if value is None else f"{value:.1f}" for value in times)
    return (
        f"remote answers {stats.remote_answers} of {stats.requests}, fallbacks {total}"
        f"{f' ({reasons})' if reasons else ''}, stale lines {stats.stale_lines}\n"
        f"latency min/avg/max {shown} ms"
    )


def run_simulation(
    name: DispatcherName, alpha: float, config: Path, requests: Path | None, esp32: Esp32Params
) -> int:
    """Simulate with the local dispatcher and through the board; return the exit code."""
    folder = Path(tempfile.mkdtemp(prefix="esp32-parity-"))
    print(f"outputs: {folder}")
    if requests is None:
        requests = folder / "requests.csv"
        write_example_requests(requests)
    local = create_dispatcher(DispatcherParams(name, alpha, DispatcherName.FCFS))
    remote = create_dispatcher(DispatcherParams(DispatcherName.REMOTE, alpha, name), esp32=esp32)
    assert isinstance(remote, RemoteDispatcher)
    outputs: list[Path] = []
    try:
        for label, dispatcher in (("local", local), ("remote", remote)):
            engine = load_engine(config, requests, dispatcher=dispatcher)
            engine.run_to_completion()
            engine.write_outputs(folder / label)
            outputs.append(folder / label / "output.csv")
    finally:
        remote.close()
    stats = remote.stats()
    if stats.requests == 0:
        print(f"error: no requests in {requests}, nothing was compared", file=sys.stderr)
        return 1
    difference = first_difference(*outputs)
    if difference is None:
        print("output.csv: identical")
    else:
        number, ours, theirs = difference
        print(f"output.csv: DIFFERENT at line {number}: local {ours!r}, board {theirs!r}")
    print(format_stats(stats))
    if difference is not None or stats.remote_answers < stats.requests:
        commands = f"algo {CONSOLE_NAMES[name]}, alpha {alpha:.17g} (alpha: costins only)"
        print(f"If the board was reachable, check its console settings: {commands}")
        return 1
    return 0


# ------------------------------------------------------------------------------------- main


def _parser() -> argparse.ArgumentParser:
    """The command line of parity-tool.md."""
    parser = argparse.ArgumentParser(description="Compare the ESP32 board with Python.")
    modes = parser.add_subparsers(dest="mode", required=True)
    vectors = modes.add_parser("vectors", help="replay parity/vectors/ over TCP")
    vectors.add_argument("--files", default="*.jsonl", help="glob inside parity/vectors/")
    vectors.add_argument("--yes", action="store_true", help="do not wait for Enter")
    vectors.add_argument("--noise", action="store_true", help="mix in lines the board must refuse")
    run = modes.add_parser("run", help="simulate locally and through the board")
    names = [name.value for name in CONSOLE_NAMES]
    run.add_argument("--algo", choices=names, default=DispatcherName.COST_INSERTION.value)
    run.add_argument("--alpha", type=float, default=1.0)
    run.add_argument("--config", type=Path, default=EXAMPLE_CONFIG)
    run.add_argument(
        "--requests", type=Path, help="requests.csv (default: the 200-request example stream)"
    )
    run.add_argument("--timeout-ms", type=int, default=200)
    for mode in (vectors, run):
        mode.add_argument("--host", default=HOST)
        mode.add_argument("--port", type=int, default=PORT)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the tool; return 0 only when the board equals Python."""
    args = _parser().parse_args(argv)
    try:
        if args.mode == "vectors":
            return run_vectors(args.files, args.host, args.port, ask=not args.yes, noise=args.noise)
        esp32 = Esp32Params(args.host, args.port, args.timeout_ms)
        name = DispatcherName(args.algo)
        return run_simulation(name, args.alpha, args.config, args.requests, esp32)
    except EOFError:
        print("error: nobody can press Enter here, use --yes", file=sys.stderr)
        return 1
    except NotImplementedError:
        print("error: --files is a pattern inside parity/vectors/", file=sys.stderr)
        return 1
    except (BoardUnreachableError, ConfigError, EngineError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
