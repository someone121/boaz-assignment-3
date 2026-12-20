"""Tests for building the engine of a run (T009; FR-001, FR-002, FR-024, FR-032, FR-033, R1)."""

from __future__ import annotations

import copy
import json
import socket
import tempfile
from pathlib import Path
from typing import Any

import pytest

from assignment_3.dispatch import RemoteDispatcher
from assignment_3.engine import RequestFileError, SimulationEngine
from assignment_3.gui import session
from assignment_3.gui.cars import CarEditRefused, CarList
from assignment_3.gui.session import DEMO_CONFIG_PATH, RunSource, build_engine, open_session
from assignment_3.model import (
    ConfigFileError,
    ContractValidationError,
    DispatcherName,
    RuntimeConfig,
    RuntimeConfigError,
    load_runtime_config,
    parse_runtime_config,
)

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "contracts" / "example.config.json"


def _car(elevator_id: str, floors: list[int]) -> dict[str, Any]:
    """A car copied from the example's first car, serving ``floors``."""
    document = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    car = copy.deepcopy(document["building"]["elevators"][0])
    car["id"] = elevator_id
    car["floors"] = floors
    car["initial_floor"] = floors[0]
    return car


def _split_building() -> dict[str, Any]:
    """Floors 0-2; E1 serves 0 and 1, E2 serves 0 and 2: nobody serves 1 and 2 together."""
    document = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    document["building"]["floors"] = {"min": 0, "max": 2}
    document["building"]["elevators"] = [_car("E1", [0, 1]), _car("E2", [0, 2])]
    return document


def _write_config(folder: Path, document: dict[str, Any]) -> Path:
    path = folder / "config.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _write_requests(folder: Path, rows: list[str] | None = None) -> Path:
    path = folder / "requests.csv"
    body = rows if rows is not None else ["R1,0.000,1,2"]
    path.write_text("request_id,time_s,src,dst\n" + "\n".join(body) + "\n", encoding="utf-8")
    return path


def _runtime(
    name: str = "CostInsertion", *, fallback: str = "FCFS", port: int = 5000
) -> RuntimeConfig:
    return parse_runtime_config(
        {
            "dispatcher": {"name": name, "alpha": 1.0, "fallback": fallback},
            "esp32": {"host": "127.0.0.1", "port": port, "timeout_ms": 50},
        }
    )


def _split_source(tmp_path: Path) -> tuple[RunSource, CarList]:
    config_path = _write_config(tmp_path, _split_building())
    source = RunSource(config_path, _write_requests(tmp_path), None)
    return source, CarList.from_document(_split_building())


def _edited_cars(cars: CarList) -> CarList:
    return cars.with_floors("E1", [0, 1, 2])


# --- R1 (a) -------------------------------------------------------------------------------


def test_request_file_only_the_edited_building_can_serve_loads(tmp_path: Path) -> None:
    source, cars = _split_source(tmp_path)
    engine = build_engine(source, _edited_cars(cars), DispatcherName.FCFS, _runtime())
    summary = engine.run_to_completion()
    assert summary.delivered == 1
    assert summary.dispatcher == "FCFS"


def test_same_request_file_with_unedited_building_is_refused(tmp_path: Path) -> None:
    source, cars = _split_source(tmp_path)
    with pytest.raises(RequestFileError):
        build_engine(source, cars, DispatcherName.FCFS, _runtime())


# --- R1 (b) -------------------------------------------------------------------------------


class _RecordingTempDir(tempfile.TemporaryDirectory):  # type: ignore[type-arg]
    """Remember the path of every directory made."""

    made: list[Path] = []  # noqa: RUF012 - reset by the fixture

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        type(self).made.append(Path(self.name))


@pytest.fixture
def temp_dirs(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    _RecordingTempDir.made = []
    monkeypatch.setattr(tempfile, "TemporaryDirectory", _RecordingTempDir)
    return _RecordingTempDir.made


def test_temporary_directory_removed_after_success(tmp_path: Path, temp_dirs: list[Path]) -> None:
    source, cars = _split_source(tmp_path)
    build_engine(source, _edited_cars(cars), DispatcherName.FCFS, _runtime())
    assert len(temp_dirs) == 1
    assert not temp_dirs[0].exists()


def test_temporary_directory_removed_after_failure(tmp_path: Path, temp_dirs: list[Path]) -> None:
    source, cars = _split_source(tmp_path)
    source = RunSource(source.config_path, _write_requests(tmp_path, ["R1,0.000,0,9"]), None)
    with pytest.raises(RequestFileError):
        build_engine(source, _edited_cars(cars), DispatcherName.FCFS, _runtime())
    assert len(temp_dirs) == 1
    assert not temp_dirs[0].exists()


def test_the_users_config_file_is_never_changed(tmp_path: Path) -> None:
    source, cars = _split_source(tmp_path)
    before = source.config_path.read_bytes()
    build_engine(source, _edited_cars(cars), DispatcherName.FCFS, _runtime())
    assert source.config_path.read_bytes() == before


# --- R1 (c) -------------------------------------------------------------------------------


def test_invalid_edit_is_refused_before_load_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[Any, ...]] = []
    real = session.load_engine

    def spy(*args: Any, **kwargs: Any) -> Any:
        calls.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(session, "load_engine", spy)
    config_path = _write_config(tmp_path, _split_building())
    requests = _write_requests(tmp_path, ["R1,0.000,0,1"])
    source = RunSource(config_path, requests, None)
    cars = CarList.from_document(_split_building())
    with pytest.raises(CarEditRefused):
        cars.with_floors("E1", [1])  # rule 3: the initial floor 0 is no longer served
    assert calls == []
    assert not cars.edited
    build_engine(source, cars, DispatcherName.FCFS, _runtime())
    assert calls == [(config_path, requests, None)]


# --- R1 (d) -------------------------------------------------------------------------------


def test_unedited_building_loads_the_original_config_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, temp_dirs: list[Path]
) -> None:
    config_path = _write_config(tmp_path, _split_building() | {"seed": 7})
    requests = _write_requests(tmp_path, ["R1,0.000,0,1"])
    seen: list[tuple[Any, ...]] = []
    real = session.load_engine

    def spy(*args: Any, **kwargs: Any) -> Any:
        seen.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(session, "load_engine", spy)
    cars = CarList.from_document(json.loads(config_path.read_text(encoding="utf-8")))
    runtime_path = tmp_path / "runtime_config.json"
    runtime_path.write_text("{}", encoding="utf-8")
    source = RunSource(config_path, requests, runtime_path)
    build_engine(source, cars, DispatcherName.SCAN, load_runtime_config(runtime_path))
    assert seen == [(config_path, requests, runtime_path)]
    assert temp_dirs == []


# --- no request file ----------------------------------------------------------------------


def test_no_request_file_gives_an_engine_without_requests(tmp_path: Path) -> None:
    cars = CarList.from_document(_split_building())
    source = RunSource(_write_config(tmp_path, _split_building()), None, None)
    engine = build_engine(source, cars, DispatcherName.FCFS, _runtime())
    assert isinstance(engine, SimulationEngine)
    assert engine.config == cars.config
    summary = engine.run_to_completion()
    assert summary.delivered == 0
    assert summary.requests == 0


def test_no_request_file_has_no_pending_requests(tmp_path: Path) -> None:
    cars = CarList.from_document(_split_building())
    source = RunSource(_write_config(tmp_path, _split_building()), None, None)
    engine = build_engine(source, cars, DispatcherName.FCFS, _runtime())
    assert engine.snapshot().pending_requests == 0  # type: ignore[attr-defined]


def test_no_request_file_uses_the_edited_building(tmp_path: Path) -> None:
    cars = _edited_cars(CarList.from_document(_split_building()))
    source = RunSource(_write_config(tmp_path, _split_building()), None, None)
    engine = build_engine(source, cars, DispatcherName.FCFS, _runtime())
    assert engine.config == cars.config  # type: ignore[attr-defined]


# --- method -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "method", [DispatcherName.FCFS, DispatcherName.SCAN, DispatcherName.COST_INSERTION]
)
def test_metrics_are_named_after_the_method(tmp_path: Path, method: DispatcherName) -> None:
    source, cars = _split_source(tmp_path)
    engine = build_engine(source, _edited_cars(cars), method, _runtime())
    assert engine.run_to_completion().dispatcher == method.value


def test_method_argument_wins_over_the_runtime_name(tmp_path: Path) -> None:
    source, cars = _split_source(tmp_path)
    engine = build_engine(
        source, _edited_cars(cars), DispatcherName.SCAN, _runtime("CostInsertion")
    )
    assert engine.run_to_completion().dispatcher == "SCAN"


def test_remote_with_unreachable_port_falls_back_and_finishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    made: list[Any] = []
    real = session.create_dispatcher

    def spy(*args: Any, **kwargs: Any) -> Any:
        made.append(real(*args, **kwargs))
        return made[-1]

    monkeypatch.setattr(session, "create_dispatcher", spy)
    runtime = _runtime("Remote", fallback="FCFS", port=port)
    source, cars = _split_source(tmp_path)
    engine = build_engine(source, _edited_cars(cars), DispatcherName.REMOTE, runtime)
    try:
        assert engine.run_to_completion().delivered == 1
    finally:
        made[0].close()
    assert isinstance(made[0], RemoteDispatcher)
    stats = made[0].stats()
    assert stats.requests == 1
    assert stats.remote_answers == 0
    assert sum(count for _, count in stats.fallbacks) == 1


class _FakeDispatcher:
    """Records ``close`` calls."""

    def __init__(self) -> None:
        self.closed = 0

    def close(self) -> None:
        self.closed += 1


def test_dispatcher_is_closed_when_the_build_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeDispatcher()
    monkeypatch.setattr(session, "create_dispatcher", lambda *a, **k: fake)

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("boom")

    monkeypatch.setattr(session, "load_engine", boom)
    source, cars = _split_source(tmp_path)
    with pytest.raises(RuntimeError, match="boom"):
        build_engine(source, cars, DispatcherName.FCFS, _runtime())
    assert fake.closed == 1


def test_failing_close_does_not_hide_the_build_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _BrokenClose:
        def close(self) -> None:
            raise OSError("socket close failed")

    monkeypatch.setattr(session, "create_dispatcher", lambda *a, **k: _BrokenClose())
    source, cars = _split_source(tmp_path)
    with pytest.raises(RequestFileError):
        build_engine(source, cars, DispatcherName.FCFS, _runtime())


def test_dispatcher_without_close_is_tolerated_when_the_build_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session, "create_dispatcher", lambda *a, **k: object())
    source, cars = _split_source(tmp_path)
    with pytest.raises(RequestFileError):
        build_engine(source, cars, DispatcherName.FCFS, _runtime())


# --- open_session -------------------------------------------------------------------------


def test_demo_config_path_is_the_shipped_file() -> None:
    assert DEMO_CONFIG_PATH == ROOT / "config" / "demo_3cars.config.json"
    assert DEMO_CONFIG_PATH.is_file()


def test_open_session_without_config_uses_the_demo() -> None:
    opened = open_session(RunSource.from_args(None, None, None))
    assert opened.source.config_path == DEMO_CONFIG_PATH
    assert [e.id for e in opened.cars.config.building.elevators] == ["E1", "E2", "E3"]
    assert not opened.cars.edited
    assert opened.runtime.dispatcher.name is DispatcherName.COST_INSERTION
    assert isinstance(opened.engine, SimulationEngine)
    assert opened.engine.run_to_completion().dispatcher == "CostInsertion"


def test_manual_passenger_is_shown_at_once_and_delivered() -> None:
    """SC-004: the next frame already shows M1 at its source floor; it is then delivered."""
    opened = open_session(RunSource.from_args(None, None, None))
    try:
        result = opened.add_passenger(5, 9)
        assert (result.ok, result.value) == (True, "M1")
        assert [w.request_id for w in opened.snapshot().waiting_at(5)] == ["M1"]
        assert opened.add_passenger(9, 1).value == "M2"
        opened.start()
        for _ in range(10_000):
            if opened.state is session.RunState.FINISHED:
                break
            opened.advance(opened.clock.max_step_s)
        assert opened.state is session.RunState.FINISHED
        assert opened.snapshot().metrics.delivered == 2
    finally:
        opened.close()


def test_refused_manual_passenger_leaves_the_engine_unchanged() -> None:
    opened = open_session(RunSource.from_args(None, None, None))
    try:
        before = opened.snapshot()
        result = opened.add_passenger(3, 3)
        assert not result.ok
        assert result.message is not None and result.message.lines
        assert opened.snapshot() == before
        assert opened.add_passenger(3, 9).value == "M1"
    finally:
        opened.close()


def test_switching_method_after_start_restarts_with_the_same_requests(tmp_path: Path) -> None:
    source, cars = _split_source(tmp_path)
    cars = _edited_cars(cars)
    built = session.build_engine_and_dispatcher(source, cars, DispatcherName.FCFS, _runtime())
    run = session.RunSession(
        source, _runtime(), cars, built.engine, built.dispatcher, method=DispatcherName.FCFS
    )
    try:
        run.start()
        run.advance(0.2)
        assert run.snapshot().time_s > 0
        assert run.choose_method(DispatcherName.COST_INSERTION).needs_confirmation
        result = run.choose_method(DispatcherName.COST_INSERTION, confirmed=True)
        assert result.ok
        assert (run.snapshot().time_s, run.state) == (0.0, session.RunState.PAUSED)
        assert run.snapshot().pending_requests == 1
        assert run.cars is cars
        assert run.engine.run_to_completion().dispatcher == "CostInsertion"
    finally:
        run.close()


def test_remote_selected_with_an_unreachable_esp32_runs_on_fallback(tmp_path: Path) -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    runtime = _runtime("FCFS", fallback="FCFS", port=port)
    source, cars = _split_source(tmp_path)
    cars = _edited_cars(cars)
    built = session.build_engine_and_dispatcher(source, cars, DispatcherName.FCFS, runtime)
    run = session.RunSession(source, runtime, cars, built.engine, built.dispatcher)
    try:
        assert run.choose_method(DispatcherName.REMOTE).ok
        assert isinstance(run.dispatcher, RemoteDispatcher)
        run.start()
        for _ in range(10_000):
            if run.state is session.RunState.FINISHED:
                break
            run.advance(run.clock.max_step_s)
        assert run.state is session.RunState.FINISHED
        assert run.view_state().method == "Remote"
        assert run.snapshot().metrics.delivered == 1
    finally:
        run.close()


def test_removing_the_only_car_for_a_request_is_refused_with_the_rows(tmp_path: Path) -> None:
    config_path = _write_config(tmp_path, _split_building())
    source = RunSource(config_path, _write_requests(tmp_path, ["R1,0.000,0,2"]), None)
    cars = CarList.from_document(_split_building())
    built = session.build_engine_and_dispatcher(source, cars, DispatcherName.FCFS, _runtime())
    run = session.RunSession(source, _runtime(), cars, built.engine, built.dispatcher)
    try:
        result = run.remove_car()
        assert not result.ok
        assert result.message is not None
        assert any("R1" in line for line in result.message.lines)
        assert run.cars is cars
        assert run.snapshot().pending_requests == 1
    finally:
        run.close()


def test_adding_a_car_resets_the_real_engine(tmp_path: Path) -> None:
    source, cars = _split_source(tmp_path)
    cars = _edited_cars(cars)
    built = session.build_engine_and_dispatcher(source, cars, DispatcherName.FCFS, _runtime())
    run = session.RunSession(source, _runtime(), cars, built.engine, built.dispatcher)
    try:
        assert run.add_car(run.cars.draft_for_add()).ok
        assert [e.elevator_id for e in run.snapshot().elevators] == ["E1", "E2", "E3"]
        assert run.engine.run_to_completion().delivered == 1
    finally:
        run.close()


def _demo_run(tmp_path: Path, cars: CarList | None = None) -> session.RunSession:
    """A session on the split building without a request file."""
    config_path = _write_config(tmp_path, _split_building())
    source = RunSource(config_path, None, None)
    cars = cars if cars is not None else CarList.from_document(_split_building())
    built = session.build_engine_and_dispatcher(source, cars, DispatcherName.FCFS, _runtime())
    return session.RunSession(source, _runtime(), cars, built.engine, built.dispatcher)


def test_loading_a_file_after_start_restarts_with_it(tmp_path: Path) -> None:
    run = _demo_run(tmp_path, _edited_cars(CarList.from_document(_split_building())))
    try:
        run.add_passenger(0, 2)
        run.start()
        run.advance(0.2)
        path = _write_requests(tmp_path, ["R1,1.000,1,2", "R2,2.000,2,0"])
        assert run.load_requests(path).needs_confirmation
        assert run.load_requests(path, confirmed=True).ok
        assert run.source.requests_path == path
        assert (run.snapshot().time_s, run.snapshot().pending_requests) == (0.0, 2)
        assert run.engine.run_to_completion().delivered == 2
    finally:
        run.close()


def test_request_file_is_checked_against_the_building_shown(tmp_path: Path) -> None:
    run = _demo_run(tmp_path)
    try:
        path = _write_requests(tmp_path, ["R1,1.000,1,2"])
        result = run.load_requests(path)
        assert not result.ok
        assert result.message is not None and result.message.lines
        assert run.source.requests_path is None
        run.cars = _edited_cars(run.cars)
        assert run.load_requests(path).ok
    finally:
        run.close()


def test_bad_request_file_lists_every_problem(tmp_path: Path) -> None:
    run = _demo_run(tmp_path)
    try:
        path = tmp_path / "bad.csv"
        path.write_text("id,time,src,dst\nR1,0.000,0,99\n", encoding="utf-8")
        result = run.load_requests(path)
        assert not result.ok
        assert result.message is not None and result.message.lines
        assert run.source.requests_path is None
    finally:
        run.close()


def test_save_results_writes_the_three_files(tmp_path: Path) -> None:
    run = _demo_run(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    try:
        run.add_passenger(0, 1)
        run.engine.run_to_completion()
        result = run.save_results(out)
        assert (result.ok, result.value) == (True, str(out))
        names = {"output.csv", "failed_requests.csv", "metrics.json"}
        assert names <= {p.name for p in out.iterdir()}
    finally:
        run.close()


def test_from_args_keeps_given_paths(tmp_path: Path) -> None:
    config, requests, runtime = tmp_path / "c.json", tmp_path / "r.csv", tmp_path / "rt.json"
    assert RunSource.from_args(config, requests, runtime) == RunSource(config, requests, runtime)
    assert RunSource.from_args(None, None, None) == RunSource(DEMO_CONFIG_PATH, None, None)


def test_open_session_builds_with_the_runtime_method(tmp_path: Path) -> None:
    runtime_path = tmp_path / "runtime_config.json"
    runtime_path.write_text('{"dispatcher": {"name": "SCAN"}}', encoding="utf-8")
    opened = open_session(RunSource.from_args(None, None, runtime_path))
    assert opened.runtime.dispatcher.name is DispatcherName.SCAN
    assert opened.engine.run_to_completion().dispatcher == "SCAN"


def test_open_session_reads_the_request_file(tmp_path: Path) -> None:
    config_path = _write_config(tmp_path, _split_building())
    requests = _write_requests(tmp_path, ["R1,0.000,0,1"])
    opened = open_session(RunSource(config_path, requests, None))
    assert opened.engine.run_to_completion().delivered == 1


def test_open_session_missing_config_raises_the_loaders_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigFileError):
        open_session(RunSource(tmp_path / "nope.json", None, None))


def test_open_session_invalid_config_raises_the_loaders_error(tmp_path: Path) -> None:
    document = _split_building()
    document["building"]["elevators"][0]["initial_floor"] = 2
    with pytest.raises(ContractValidationError):
        open_session(RunSource(_write_config(tmp_path, document), None, None))


def test_open_session_invalid_runtime_raises_the_loaders_error(tmp_path: Path) -> None:
    runtime_path = tmp_path / "runtime_config.json"
    runtime_path.write_text('{"dispatcher": {"name": "Nope"}}', encoding="utf-8")
    with pytest.raises(RuntimeConfigError):
        open_session(RunSource.from_args(None, None, runtime_path))


def test_open_session_bad_request_file_raises_request_file_error(tmp_path: Path) -> None:
    config_path = _write_config(tmp_path, _split_building())
    requests = _write_requests(tmp_path, ["R1,0.000,1,2"])
    with pytest.raises(RequestFileError):
        open_session(RunSource(config_path, requests, None))
