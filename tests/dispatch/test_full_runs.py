"""Full engine runs with every dispatcher (feature 004, T024; SC-005, SC-006, US4 scenario 7).

Every run goes through 003's public API only: ``load_engine(..., dispatcher=...)``,
``run_to_completion`` and ``write_outputs``, then 003's post-run invariant checker
(``tests/engine/invariants.py``). The scenarios are:

- 003's fixtures: ``two_cars_subsets`` + ``two_cars.csv`` (elevators serving floor subsets) and
  ``one_person`` + ``full_persons.csv`` (full-car re-requests);
- 004's committed fixtures: ``contracts/example.config.json`` + ``example.requests.csv`` and
  ``four_cars.config.json`` (4 cars, all floors) + ``four_cars.requests.csv``, both made by
  ``make_full_run_fixtures.py``.

The performance checks (T025; SC-005, research R12) use a 10,000-request stream built in memory
with the same helper, in ``four_cars.config.json`` (20 floors, 4 elevators, as in 003 SC-004).

The full runs and every timed check are marked ``slow``. The byte-identical regeneration check of
the fixtures and the 10,000-request identical-answers replay are not, so they run by default.
"""

import csv
import dataclasses
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final, Literal

import pytest
from fake_esp32 import Behaviour, FakeEsp32, ServerFactory, answer, close, late, silent
from invariants import check_run
from make_full_run_fixtures import FIXTURES, SPECS, StreamSpec, make_rows, render

from assignment_3.dispatch import (
    CostInsertionDispatcher,
    FallbackReason,
    FcfsDispatcher,
    LinkStats,
    RemoteDispatcher,
    ScanDispatcher,
)
from assignment_3.dispatch.base import Dispatcher
from assignment_3.engine import MetricsSummary, SimulationEngine, load_engine
from assignment_3.model import (
    DispatcherName,
    ElevatorState,
    Esp32Params,
    Request,
    Response,
    SimulationConfig,
    load_runtime_config,
    load_simulation_config,
)

REPO: Final = Path(__file__).resolve().parents[2]
ENGINE_FIXTURES: Final = REPO / "tests" / "engine" / "fixtures"
TIMEOUT_MS: Final = 40
SLACK_MS: Final = 50
CLOSE_AT: Final = 10

Chooser = Callable[[Mapping[str, Any], tuple[Mapping[str, Any], ...]], str]
Source = Literal["remote", "fallback", "local"]


@dataclasses.dataclass(frozen=True)
class Scenario:
    """The three input files of one run."""

    config: Path
    requests: Path
    runtime: Path


SCENARIOS: Final = {
    "example": Scenario(
        REPO / "contracts" / "example.config.json",
        FIXTURES / "example.requests.csv",
        ENGINE_FIXTURES / "fcfs.runtime.json",
    ),
    "four_cars": Scenario(
        FIXTURES / "four_cars.config.json",
        FIXTURES / "four_cars.requests.csv",
        ENGINE_FIXTURES / "fcfs.runtime.json",
    ),
    "two_cars_subsets": Scenario(
        ENGINE_FIXTURES / "two_cars_subsets.config.json",
        ENGINE_FIXTURES / "two_cars.csv",
        ENGINE_FIXTURES / "fcfs.runtime.json",
    ),
    "one_person_full": Scenario(
        ENGINE_FIXTURES / "one_person.config.json",
        ENGINE_FIXTURES / "full_persons.csv",
        ENGINE_FIXTURES / "capacity.runtime.json",
    ),
}


class Recorder:
    """Wraps a dispatcher; records every request, answer, source and ``assign`` duration.

    For a ``RemoteDispatcher`` the source of each answer ("remote" or "fallback") is read from
    its link statistics: ``remote_answers`` grows by one exactly when the ESP32 answered.
    """

    def __init__(self, inner: Dispatcher) -> None:
        """Wrap ``inner``; the engine sees the inner dispatcher's name."""
        self.inner = inner
        self.name: DispatcherName = inner.name
        self.requests: list[Request] = []
        self.answers: list[Response] = []
        self.sources: list[Source] = []
        self.assign_ms: list[float] = []

    def configure(self, config: SimulationConfig) -> None:
        """Configure the wrapped dispatcher."""
        self.inner.configure(config)

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Answer with the wrapped dispatcher and record the answer and its duration."""
        remote = self.inner if isinstance(self.inner, RemoteDispatcher) else None
        before = remote.stats().remote_answers if remote else 0
        start = time.perf_counter_ns()
        response = self.inner.assign(request, elevator_states)
        self.assign_ms.append((time.perf_counter_ns() - start) / 1e6)
        source: Source = "local"
        if remote is not None:
            source = "remote" if remote.stats().remote_answers > before else "fallback"
        self.requests.append(request)
        self.answers.append(response)
        self.sources.append(source)
        return response


def _read_requests(path: Path) -> list[Request]:
    with path.open(encoding="utf-8", newline="") as handle:
        return [
            Request(row["request_id"], float(row["time_s"]), int(row["src"]), int(row["dst"]))
            for row in csv.DictReader(handle)
        ]


def _run(
    name: str, dispatcher: Dispatcher, folder: Path
) -> tuple[MetricsSummary, list[dict[str, str]]]:
    """Run one scenario to the end, check 003's invariants and return the summary and rows."""
    scenario = SCENARIOS[name]
    engine = load_engine(
        scenario.config, scenario.requests, scenario.runtime, dispatcher=dispatcher
    )
    summary = engine.run_to_completion()
    files = engine.write_outputs(folder)
    requests = _read_requests(scenario.requests)
    problems = check_run(
        engine.config,
        load_runtime_config(scenario.runtime),
        requests,
        files.output_csv,
        files.failed_requests_csv,
    )
    assert problems == []
    assert summary.finished
    assert summary.delivered == len(requests)
    with files.output_csv.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 3 * len(requests)
    return summary, rows


def _assert_assign_rows_match(
    scenario: str, rows: list[dict[str, str]], recorder: Recorder
) -> None:
    """Every ASSIGN row names the elevator the dispatcher answered, and it stops at src and dst."""
    elevators = {
        e.id: e for e in load_simulation_config(SCENARIOS[scenario].config).building.elevators
    }
    answered = {r.request_id: r.elevator_id for r in recorder.answers}
    assigns = [row for row in rows if row["event"] == "ASSIGN"]
    assert assigns
    assert {row["request_id"] for row in assigns} <= answered.keys()
    for row in assigns:
        assert row["elevator_id"] == answered[row["request_id"]], row
        assert elevators[row["elevator_id"]].serves(int(row["src"]), int(row["dst"])), row


def _local(kind: str) -> Dispatcher:
    if kind == "FCFS":
        return FcfsDispatcher()
    if kind == "SCAN":
        return ScanDispatcher()
    return CostInsertionDispatcher(alpha=float(kind.removeprefix("CostInsertion-a")))


def _server_choice(config_path: Path) -> Chooser:
    """Return a fake-server answer function: the last elevator (config order) serving both floors.

    It differs from what the local dispatchers often pick, so the run mixes the two sources.
    """
    elevators = load_simulation_config(config_path).building.elevators

    def choose(request: Mapping[str, Any], _states: tuple[Mapping[str, Any], ...]) -> str:
        src, dst = request["src"], request["dst"]
        serving = [e.id for e in elevators if e.serves(src, dst)]
        return serving[-1]

    return choose


def _remote(server: FakeEsp32) -> RemoteDispatcher:
    return RemoteDispatcher(
        Esp32Params(server.host, server.port, TIMEOUT_MS),
        fallback=CostInsertionDispatcher(alpha=1.0),
    )


def _fallbacks(stats: LinkStats) -> dict[FallbackReason, int]:
    return dict(stats.fallbacks)


# --- the committed fixtures -------------------------------------------------------------------


@pytest.mark.parametrize("spec", SPECS, ids=lambda s: s.file_name)
def test_the_request_fixtures_are_byte_identical_on_regeneration(spec: StreamSpec) -> None:
    assert (FIXTURES / spec.file_name).read_bytes() == render(spec).encode("utf-8")


def test_the_four_car_building_has_four_cars_serving_every_floor() -> None:
    config = load_simulation_config(FIXTURES / "four_cars.config.json")
    floors = range(config.building.floors.lowest, config.building.floors.highest + 1)
    assert len(config.building.elevators) == 4
    assert all(e.serves(f, f) for e in config.building.elevators for f in floors)


# --- local dispatchers (SC-005) -----------------------------------------------------------------

LOCAL_KINDS: Final = ("FCFS", "SCAN", "CostInsertion-a0", "CostInsertion-a1")
METRICS_NAME: Final = {
    "FCFS": "FCFS",
    "SCAN": "SCAN",
    "CostInsertion-a0": "CostInsertion",
    "CostInsertion-a1": "CostInsertion",
}


@pytest.mark.slow
@pytest.mark.parametrize("scenario", list(SCENARIOS))
@pytest.mark.parametrize("kind", LOCAL_KINDS)
def test_a_full_run_with_a_local_dispatcher_delivers_everyone(
    kind: str, scenario: str, tmp_path: Path
) -> None:
    recorder = Recorder(_local(kind))
    summary, rows = _run(scenario, recorder, tmp_path)
    _assert_assign_rows_match(scenario, rows, recorder)
    assert summary.dispatcher == METRICS_NAME[kind]


@pytest.mark.slow
def test_the_four_local_dispatchers_make_different_runs(tmp_path: Path) -> None:
    """A dispatcher that silently used another one's rule would make an identical output.csv."""
    outputs = set()
    for kind in LOCAL_KINDS:
        _run("four_cars", _local(kind), tmp_path / kind)
        outputs.add((tmp_path / kind / "output.csv").read_bytes())
    assert len(outputs) == len(LOCAL_KINDS)


@pytest.mark.slow
def test_full_runs_re_request_when_a_car_is_full(tmp_path: Path) -> None:
    summary, _ = _run("one_person_full", CostInsertionDispatcher(alpha=1.0), tmp_path)
    assert summary.failed_attempts > 0


@pytest.mark.slow
@pytest.mark.parametrize("kind", LOCAL_KINDS)
def test_a_full_run_is_byte_identical_when_repeated(kind: str, tmp_path: Path) -> None:
    _run("four_cars", _local(kind), tmp_path / "a")
    _run("four_cars", _local(kind), tmp_path / "b")
    for name in ("output.csv", "metrics.json"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


# --- Remote (US4 scenario 7, SC-006) ------------------------------------------------------------


def _timeout_script(count: int, choose: Chooser) -> list[Behaviour]:
    """Answer most requests; every 4th is ignored and every 8th (offset 1) answered too late."""
    script = []
    for i in range(count):
        if i % 4 == 3:
            script.append(silent())
        elif i % 8 == 1:
            script.append(late(2 * TIMEOUT_MS, choose))
        else:
            script.append(answer(choose))
    return script


@pytest.mark.slow
@pytest.mark.parametrize("scenario", ["example", "four_cars", "two_cars_subsets"])
def test_remote_with_a_server_that_times_out_on_some_requests(
    scenario: str, fake_esp32: ServerFactory, tmp_path: Path, record_property: Any
) -> None:
    """US4 scenario 7: the run finishes on a mix of ESP32 and fallback answers."""
    choose = _server_choice(SCENARIOS[scenario].config)
    count = len(_read_requests(SCENARIOS[scenario].requests))
    server = fake_esp32(_timeout_script(count, choose), default=answer(choose))
    remote = _remote(server)
    recorder = Recorder(remote)
    try:
        summary, rows = _run(scenario, recorder, tmp_path)
    finally:
        remote.close()
    stats = remote.stats()
    record_property("link_stats", dataclasses.asdict(stats))
    fallbacks = _fallbacks(stats)

    _assert_assign_rows_match(scenario, rows, recorder)
    assert summary.dispatcher == "Remote"
    assert stats.requests == len(recorder.answers) == server.requests_seen
    assert stats.remote_answers == recorder.sources.count("remote") > 0
    assert fallbacks[FallbackReason.TIMEOUT] == recorder.sources.count("fallback") > 0
    assert sum(fallbacks.values()) == fallbacks[FallbackReason.TIMEOUT]
    # A late reply arrives while a later request waits, and is discarded there. In
    # two_cars_subsets the only late reply is for the last request, so nothing reads it.
    if count > 2:
        assert stats.stale_lines > 0
    # Every ESP32 answer is used as sent; the fallback answers are the local dispatcher's own.
    for request, response, source in zip(
        recorder.requests, recorder.answers, recorder.sources, strict=True
    ):
        if source == "remote":
            assert response.elevator_id == choose(dataclasses.asdict(request), ()), request
    assert max(recorder.assign_ms) <= TIMEOUT_MS + SLACK_MS


@pytest.mark.slow
def test_remote_with_a_silent_server_finishes_on_fallback_answers(
    fake_esp32: ServerFactory, tmp_path: Path, record_property: Any
) -> None:
    server = fake_esp32(default=silent())
    remote = _remote(server)
    recorder = Recorder(remote)
    try:
        _, rows = _run("example", recorder, tmp_path)
    finally:
        remote.close()
    stats = remote.stats()
    record_property("link_stats", dataclasses.asdict(stats))

    _assert_assign_rows_match("example", rows, recorder)
    assert stats.remote_answers == 0
    assert _fallbacks(stats)[FallbackReason.TIMEOUT] == stats.requests == len(recorder.answers)
    assert max(recorder.assign_ms) <= TIMEOUT_MS + SLACK_MS


@pytest.mark.slow
def test_remote_after_a_disconnect_adds_no_waiting(
    fake_esp32: ServerFactory, tmp_path: Path, record_property: Any
) -> None:
    server = fake_esp32([answer("E1")] * (CLOSE_AT - 1) + [close()], default=answer("E1"))
    remote = _remote(server)
    recorder = Recorder(remote)
    try:
        _, rows = _run("four_cars", recorder, tmp_path)
    finally:
        remote.close()
    stats = remote.stats()
    record_property("link_stats", dataclasses.asdict(stats))
    fallbacks = _fallbacks(stats)

    _assert_assign_rows_match("four_cars", rows, recorder)
    # RemoteDispatcher never reconnects inside a run (only configure does), so the server sees
    # nothing after the close.
    assert server.requests_seen == CLOSE_AT
    assert stats.remote_answers == CLOSE_AT - 1
    assert fallbacks[FallbackReason.DISCONNECTED] == 1
    assert fallbacks[FallbackReason.NOT_CONNECTED] == stats.requests - CLOSE_AT
    # Requests after the disconnect do not wait for the link: each would take the whole timeout.
    # A busy machine can stall any single call that long, so 1 in 100 may be slow.
    after = recorder.assign_ms[CLOSE_AT:]
    assert len(after) >= 100
    slow = [ms for ms in after if ms >= TIMEOUT_MS]
    assert len(slow) <= len(after) // 100, slow


# --- performance (T025; SC-005, research R12) ---------------------------------------------------

BENCH_SPEC: Final = StreamSpec(
    "benchmark (in memory)",
    seed=4043,
    count=10_000,
    floors=tuple(range(1, 20)),
    gap_eighths=(8, 48),
    prefix="B",
)
BENCH_RUN_LIMIT_S: Final = 60.0
REPLAY_LIMIT_S: Final = 10.0


class _InputRecorder:
    """Records the configuration and every ``assign`` input, then answers with ``inner``."""

    def __init__(self, inner: Dispatcher) -> None:
        """Wrap ``inner``."""
        self.inner = inner
        self.name: DispatcherName = inner.name
        self.config: SimulationConfig | None = None
        self.calls: list[tuple[Request, tuple[ElevatorState, ...]]] = []
        self.answers: list[Response] = []

    def configure(self, config: SimulationConfig) -> None:
        """Record and forward the configuration."""
        self.config = config
        self.inner.configure(config)

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Record the inputs and the answer."""
        response = self.inner.assign(request, elevator_states)
        self.calls.append((request, tuple(elevator_states)))
        self.answers.append(response)
        return response


def _benchmark_engine(dispatcher: Dispatcher) -> SimulationEngine:
    requests = [Request(rid, t, src, dst) for rid, t, src, dst in make_rows(BENCH_SPEC)]
    return SimulationEngine(
        load_simulation_config(SCENARIOS["four_cars"].config),
        requests,
        load_runtime_config(SCENARIOS["four_cars"].runtime),
        dispatcher,
    )


@pytest.mark.slow
def test_the_10000_request_benchmark_with_cost_insertion_finishes_in_time(
    record_property: Any,
) -> None:
    """003 SC-004 with CostInsertion: 10,000 requests, 20 floors, 4 elevators, under 60 s."""
    engine = _benchmark_engine(CostInsertionDispatcher(alpha=1.0))
    start = time.perf_counter()
    summary = engine.run_to_completion()
    elapsed = time.perf_counter() - start
    record_property("benchmark_s", round(elapsed, 2))
    assert summary.finished
    assert summary.delivered == BENCH_SPEC.count
    assert elapsed < BENCH_RUN_LIMIT_S


@pytest.fixture(scope="module")
def benchmark_recording() -> _InputRecorder:
    """The 10,000-request run with CostInsertion, recorded once for the replay tests below."""
    recorder = _InputRecorder(CostInsertionDispatcher(alpha=1.0))
    summary = _benchmark_engine(recorder).run_to_completion()
    assert summary.finished
    assert summary.delivered == BENCH_SPEC.count
    assert recorder.config is not None
    assert len(recorder.calls) >= BENCH_SPEC.count
    return recorder


def _replay(recording: _InputRecorder) -> list[Response]:
    """Replay every recorded ``assign`` call through a fresh CostInsertion."""
    assert recording.config is not None
    replay = CostInsertionDispatcher(alpha=1.0)
    replay.configure(recording.config)
    return [replay.assign(request, states) for request, states in recording.calls]


def test_a_replay_of_the_10000_request_run_gives_identical_answers(
    benchmark_recording: _InputRecorder,
) -> None:
    """Determinism (FR-020): the same inputs give the same answers. Not timed, so not ``slow``.

    Every recorded ``assign`` call is replayed: 10,000 requests plus any full-car re-requests.
    """
    assert _replay(benchmark_recording) == benchmark_recording.answers


@pytest.mark.slow
def test_an_assign_only_replay_of_10000_requests_finishes_in_time(
    benchmark_recording: _InputRecorder, record_property: Any
) -> None:
    """Research R12: the recorded inputs, replayed through a fresh CostInsertion, under 10 s.

    The limit is wall-clock time on the development machine, so this test is ``slow`` and the
    default suite never depends on machine speed; if it fails, check the machine's load before
    optimising. The identical-answers check runs in the default suite (test above).
    """
    start = time.perf_counter()
    _replay(benchmark_recording)
    elapsed = time.perf_counter() - start
    record_property("replay_s", round(elapsed, 2))
    record_property("replay_calls", len(benchmark_recording.calls))
    assert elapsed < REPLAY_LIMIT_S
