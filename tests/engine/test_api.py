"""Tests for the GUI-facing engine interface module (T001, contracts/engine-api.md)."""

import ast
import dataclasses
import pickle
import sys
from pathlib import Path

import pytest

from assignment_3.engine import (
    Direction,
    DispatcherAnswerError,
    DoorState,
    ElevatorView,
    EngineApi,
    EngineError,
    EngineFailedError,
    FloorWaiting,
    LiveMetrics,
    MetricsSummary,
    OutputFiles,
    OutputWriteError,
    RequestFileError,
    RequestRejectedError,
    RiderView,
    RowProblem,
    Snapshot,
    TimeStats,
    WaitingView,
)
from assignment_3.model import Request, Response, SimulationConfig, Violation

API_FILE = Path(__file__).resolve().parents[2] / "src" / "assignment_3" / "engine" / "api.py"


def _rider() -> RiderView:
    return RiderView("R17-2", "R17", 0, 9, 72.5)


def _waiting(request_id: str = "R3", floor: int = 4) -> WaitingView:
    return WaitingView(request_id, request_id, floor, 9, "E1", 3.1, 3.1)


def _car() -> ElevatorView:
    return ElevatorView("E1", 3.42, 3, Direction.UP, DoorState.CLOSED, (_rider(),), 1, 72.5, (5, 9))


def _snapshot() -> Snapshot:
    floors = (FloorWaiting(4, (_waiting("R3"), _waiting("R4"))),)
    return Snapshot(12.5, (_car(),), floors, LiveMetrics(None, None, 2, 1, 0, 0), 3, False)


def _stats(value: float | None) -> TimeStats:
    return TimeStats(value, value, value)


def _summary(stats: TimeStats) -> MetricsSummary:
    return MetricsSummary(
        dispatcher="FCFS",
        seed=42,
        traffic_profile="up_peak",
        finished=True,
        end_time_s=812.3449,
        requests=120,
        manual_requests=0,
        delivered=120,
        failed_attempts=3,
        wait=stats,
        ride=stats,
        total=stats,
    )


# --- enums ---------------------------------------------------------------------------------


def test_direction_values() -> None:
    assert [d.value for d in Direction] == ["up", "down", "none"]


def test_door_state_values() -> None:
    assert [d.value for d in DoorState] == ["closed", "opening", "open", "closing"]


# --- immutability --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "field"),
    [
        (_rider(), "dst"),
        (_waiting(), "elevator_id"),
        (_car(), "position"),
        (FloorWaiting(4, ()), "floor"),
        (LiveMetrics(None, None, 0, 0, 0, 0), "waiting"),
        (_snapshot(), "time_s"),
        (_stats(1.0), "avg"),
        (_summary(_stats(1.0)), "seed"),
        (OutputFiles(Path("a"), Path("b"), Path("c")), "output_csv"),
        (RowProblem(3, "R1", "bad"), "line"),
    ],
)
def test_value_types_are_frozen(value: object, field: str) -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(value, field, 0)


def test_collections_given_as_lists_are_stored_as_tuples() -> None:
    car = ElevatorView("E1", 0.0, 0, Direction.NONE, DoorState.OPEN, [_rider()], 1, 72.5, [3, 1])
    floor = FloorWaiting(4, [_waiting()])
    snap = Snapshot(0.0, [car], [floor], LiveMetrics(None, None, 1, 1, 0, 0), 0, False)
    assert isinstance(car.riders, tuple) and isinstance(car.queue, tuple)
    assert isinstance(floor.waiting, tuple)
    assert isinstance(snap.elevators, tuple) and isinstance(snap.floors, tuple)


def test_snapshot_does_not_share_a_list_with_the_caller() -> None:
    riders = [_rider()]
    car = ElevatorView("E1", 0.0, 0, Direction.NONE, DoorState.OPEN, riders, 1, 72.5, ())
    riders.clear()
    assert len(car.riders) == 1


# --- Snapshot.waiting_at -------------------------------------------------------------------


def test_waiting_at_returns_the_floor_queue() -> None:
    assert [w.request_id for w in _snapshot().waiting_at(4)] == ["R3", "R4"]


def test_waiting_at_empty_floor_is_empty_tuple() -> None:
    assert _snapshot().waiting_at(7) == ()


# --- MetricsSummary.to_dict ----------------------------------------------------------------


def test_metrics_to_dict_key_order_matches_files_md() -> None:
    data = _summary(_stats(1.0)).to_dict()
    assert list(data) == [
        "dispatcher",
        "seed",
        "traffic_profile",
        "finished",
        "end_time_s",
        "requests",
        "manual_requests",
        "delivered",
        "failed_attempts",
        "wait",
        "ride",
        "total",
    ]
    assert list(data["wait"]) == ["avg", "max", "p95"]


def test_metrics_to_dict_rounds_times_to_two_decimals() -> None:
    data = _summary(TimeStats(12.3049, 45.0, 38.199999)).to_dict()
    assert data["end_time_s"] == 812.34
    assert data["wait"] == {"avg": 12.3, "max": 45.0, "p95": 38.2}


def test_metrics_to_dict_no_data_is_none() -> None:
    data = _summary(_stats(None)).to_dict()
    assert data["total"] == {"avg": None, "max": None, "p95": None}


def test_metrics_to_dict_returns_a_fresh_dict() -> None:
    summary = _summary(_stats(1.0))
    summary.to_dict()["wait"]["avg"] = 99
    assert summary.to_dict()["wait"]["avg"] == 1.0


# --- errors --------------------------------------------------------------------------------


def test_all_errors_are_engine_errors() -> None:
    for error_type in (
        RequestFileError,
        RequestRejectedError,
        DispatcherAnswerError,
        EngineFailedError,
        OutputWriteError,
    ):
        assert issubclass(error_type, EngineError)


def test_row_problem_str_names_line_and_id() -> None:
    assert str(RowProblem(9, "R8", "time_s 'abc' is not a number")) == (
        "line 9 (R8): time_s 'abc' is not a number"
    )
    assert str(RowProblem(1, None, "bad header")) == "line 1: bad header"
    assert str(RowProblem(0, "M1", "too heavy")) == "M1: too heavy"
    assert str(RowProblem(0, None, "too heavy")) == "too heavy"


def test_request_file_error_lists_every_problem() -> None:
    problems = (RowProblem(3, "R2", "a"), RowProblem(7, "R6", "b"))
    error = RequestFileError(problems, path=Path("requests.csv"))
    assert error.problems == problems
    assert error.path == Path("requests.csv")
    text = str(error)
    assert "2 problems" in text and "requests.csv" in text
    assert "line 3 (R2): a" in text and "line 7 (R6): b" in text


def test_request_file_error_needs_a_problem() -> None:
    with pytest.raises(ValueError):
        RequestFileError(())


@pytest.mark.parametrize(
    ("error", "attributes"),
    [
        (RequestFileError([RowProblem(2, "R1", "x")], path=Path("r.csv")), ("problems", "path")),
        (RequestRejectedError(1, 1, ["same floor"]), ("src", "dst", "reasons")),
        (
            DispatcherAnswerError(
                Request("R5", 3.0, 0, 7),
                Response("R5", "E9"),
                [Violation("semantic", 8, "/elevator_id", "unknown elevator 'E9'")],
            ),
            ("request", "response", "violations"),
        ),
        (EngineFailedError(), ()),
        (OutputWriteError(Path("out"), "disk full"), ("folder", "reason")),
    ],
)
def test_errors_survive_pickling(error: EngineError, attributes: tuple[str, ...]) -> None:
    copy = pickle.loads(pickle.dumps(error))
    assert type(copy) is type(error) and str(copy) == str(error)
    for name in attributes:
        assert getattr(copy, name) == getattr(error, name)


def test_request_rejected_error_names_the_request() -> None:
    error = RequestRejectedError(3, 3, ["src and dst are the same floor 3"])
    assert (error.src, error.dst) == (3, 3)
    assert error.reasons == ("src and dst are the same floor 3",)
    assert "3" in str(error) and "same floor" in str(error)


def test_request_rejected_error_needs_a_reason() -> None:
    with pytest.raises(ValueError):
        RequestRejectedError(1, 2, [])


def test_dispatcher_answer_error_names_request_and_answer() -> None:
    request = Request("R5", 3.0, 0, 7)
    response = Response("R5", "E9")
    violation = Violation("semantic", 8, "/elevator_id", "unknown elevator 'E9'")
    error = DispatcherAnswerError(request, response, [violation])
    assert error.request == request and error.response == response
    assert error.violations == (violation,)
    assert "R5" in str(error) and "E9" in str(error)


def test_engine_failed_error_tells_to_reset() -> None:
    assert "reset" in str(EngineFailedError())


def test_output_write_error_names_the_folder() -> None:
    error = OutputWriteError(Path("out"), "disk full")
    assert error.folder == Path("out")
    assert "out" in str(error) and "disk full" in str(error)


# --- EngineApi protocol --------------------------------------------------------------------


class FakeEngine:
    """The fake-engine sketch of contracts/engine-api.md."""

    def __init__(self, config: SimulationConfig | None) -> None:
        self._config, self._t = config, 0.0

    @property
    def config(self) -> SimulationConfig | None:
        return self._config

    def advance(self, dt_s: float) -> None:
        self._t += dt_s

    def snapshot(self) -> Snapshot:
        return Snapshot(self._t, (), (), LiveMetrics(None, None, 0, 0, 0, 0), 0, False)

    def add_request(self, src: int, dst: int) -> str:
        return "M1"

    def reset(self, config: SimulationConfig | None = None) -> None:
        self._t = 0.0

    def run_to_completion(self) -> MetricsSummary:
        raise NotImplementedError

    def write_outputs(self, folder: object) -> OutputFiles:
        raise NotImplementedError


def test_fake_engine_satisfies_engine_api() -> None:
    assert isinstance(FakeEngine(None), EngineApi)


def test_class_missing_a_member_is_not_an_engine_api() -> None:
    class NoReset(FakeEngine):
        reset = None  # type: ignore[assignment]

    class Partial:
        def advance(self, dt_s: float) -> None: ...

    class NoConfig:
        def advance(self, dt_s: float) -> None: ...
        def snapshot(self) -> None: ...
        def add_request(self, src: int, dst: int) -> str: ...
        def reset(self, config: object = None) -> None: ...
        def run_to_completion(self) -> None: ...
        def write_outputs(self, folder: object) -> None: ...

    assert not isinstance(Partial(), EngineApi)
    assert not isinstance(NoReset(None), EngineApi)
    assert not isinstance(NoConfig(), EngineApi)


# --- dependencies of api.py ----------------------------------------------------------------


def test_api_imports_only_stdlib_and_model() -> None:
    tree = ast.parse(API_FILE.read_text(encoding="utf-8"))
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative imports are not allowed in api.py"
            imported.append(node.module or "")
    for name in imported:
        top = name.split(".")[0]
        allowed = top in sys.stdlib_module_names or name == "assignment_3.model"
        assert allowed, f"api.py imports {name}"
