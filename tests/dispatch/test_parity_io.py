"""Tests for the parity vector and soak inputs I/O (feature 004, T014; item 11, FR-021, R9)."""

import json
import sys
import types
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from builders import (
    elevator_spec,
    example_config,
    make_config,
    parity_config,
    request,
    state,
)

# The package computes the text; writing files is in scripts/ (constitution III).
from parity_files import write_inputs, write_vector

from assignment_3.dispatch.common import Decision, make_decision
from assignment_3.dispatch.parity import (
    DispatcherRegistryMissingError,
    InputsHeader,
    ReplayResult,
    ScoreGap,
    VectorHeader,
    inputs_text,
    read_inputs,
    read_vector,
    replay_vector,
    vector_text,
)
from assignment_3.model import (
    DispatcherName,
    DispatcherParams,
    ElevatorState,
    Request,
    Response,
    SimulationConfig,
)

_REGISTRY = "assignment_3.dispatch.registry"


def header(**changes: Any) -> VectorHeader:
    """A valid strict FCFS header, with fields overridden by ``changes``."""
    base = VectorHeader(
        parity_vector=1,
        algorithm=DispatcherName.FCFS,
        params={},
        scenario="unit",
        building="custom",
        numbers="exact",
        near_ties=0,
    )
    return replace(base, **changes)


def gap(request_id: str, *, near_tie: bool = False) -> ScoreGap:
    """A score gap line."""
    if near_tie:
        return ScoreGap(request_id, 1.0, 1.0, 0.0, True)
    return ScoreGap(request_id, 1.5, 3.0, 0.5, False)


def small_stream() -> list[Any]:
    """Config, states, request, response, gap, then a reset config and a second request."""
    config = make_config()
    return [
        config,
        state("E1", 0, time_s=1.0),
        state("E2", 3, queue=(5,), time_s=1.0, persons=2, load_kg=150.0),
        request("r1", 1.0, 0, 4),
        Response("r1", "E1"),
        gap("r1"),
        make_config(seed=2),
        state("E1", 0, time_s=2.0),
        state("E2", 3, time_s=2.0),
        request("r2", 2.0, 3, 1),
        Response("r2", "E2"),
        ScoreGap("r2", 2.0, None, None, False),
    ]


# ---------------------------------------------------------------- round trips and bytes


def test_vector_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    lines = small_stream()
    write_vector(path, header(), lines)
    read_header, read_lines = read_vector(path)
    assert read_header == header()
    assert list(read_lines) == lines


def test_vector_round_trip_is_byte_stable(tmp_path: Path) -> None:
    first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    write_vector(first, header(), small_stream())
    read_header, read_lines = read_vector(first)
    write_vector(second, read_header, read_lines)
    assert first.read_bytes() == second.read_bytes()


def test_vector_bytes_are_compact(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())
    raw = path.read_bytes()
    assert raw.endswith(b"\n")
    assert not raw.endswith(b"\n\n")
    assert b"\r" not in raw
    assert b", " not in raw
    assert b": " not in raw
    first = json.loads(raw.split(b"\n")[0])
    assert list(first) == [
        "parity_vector",
        "algorithm",
        "params",
        "scenario",
        "building",
        "numbers",
        "near_ties",
    ]


def test_vector_lines_use_contract_key_order(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())
    rows = [json.loads(text) for text in path.read_text(encoding="utf-8").splitlines()]
    assert list(rows[2]) == ["elevator_id", "time_s", "floor", "queue"] + ["persons", "load_kg"]
    assert list(rows[5]) == ["request_id", "elevator_id"]
    assert list(rows[6]) == ["score_gap"]
    assert list(rows[6]["score_gap"]) == [
        "request_id",
        "best",
        "second",
        "relative_gap",
        "near_tie",
    ]


def test_inputs_round_trip_and_bytes(tmp_path: Path) -> None:
    path = tmp_path / "i.jsonl"
    head = InputsHeader(parity_inputs=1, scenario="soak", building="parity", source="unit test")
    lines = [parity_config(), state("E1", 0), state("E2", 10), request("r1", 12.0009765625, 0, 12)]
    write_inputs(path, head, lines)
    read_head, read_lines = read_inputs(path)
    assert read_head == head
    assert list(read_lines) == lines
    raw = path.read_bytes()
    assert raw.endswith(b"\n")
    assert b"\r" not in raw
    for text in raw.decode("utf-8").splitlines():
        assert text == json.dumps(json.loads(text), separators=(",", ":"), ensure_ascii=False)


def test_vector_with_cost_insertion_params_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    head = header(algorithm=DispatcherName.COST_INSERTION, params={"alpha": 0.5})
    write_vector(path, head, small_stream())
    assert read_vector(path)[0] == head


# ---------------------------------------------------------------- line identification


def _write_raw(path: Path, rows: Sequence[Any]) -> None:
    text = "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows)
    path.write_bytes(text.encode("utf-8"))


def _header_row() -> dict[str, Any]:
    return {
        "parity_vector": 1,
        "algorithm": "FCFS",
        "params": {},
        "scenario": "unit",
        "building": "custom",
        "numbers": "exact",
        "near_ties": 0,
    }


def test_each_line_kind_is_recognised_by_its_keys(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())
    _, lines = read_vector(path)
    kinds = [type(line) for line in lines]
    assert kinds[:6] == [
        SimulationConfig,
        ElevatorState,
        ElevatorState,
        Request,
        Response,
        ScoreGap,
    ]


def test_unknown_line_names_its_line_number(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    _write_raw(path, [_header_row(), {"hello": 1}])
    with pytest.raises(ValueError, match="line 2"):
        read_vector(path)


def test_blank_line_is_rejected_with_line_number(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    path.write_bytes((json.dumps(_header_row()) + "\n\n").encode("utf-8"))
    with pytest.raises(ValueError, match="line 2"):
        read_vector(path)


def test_invalid_json_names_its_line_number(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    path.write_bytes((json.dumps(_header_row()) + "\n{nope\n").encode("utf-8"))
    with pytest.raises(ValueError, match="line 2"):
        read_vector(path)


def test_response_with_extra_key_is_unknown(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    _write_raw(path, [_header_row(), {"request_id": "r", "elevator_id": "E1", "x": 1}])
    with pytest.raises(ValueError, match="line 2"):
        read_vector(path)


def test_malformed_score_gap_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    _write_raw(path, [_header_row(), {"score_gap": {"request_id": "r"}}])
    with pytest.raises(ValueError, match="line 2"):
        read_vector(path)


def test_empty_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    path.write_bytes(b"")
    with pytest.raises(ValueError, match="empty"):
        read_vector(path)


def test_read_vector_rejects_an_inputs_file(tmp_path: Path) -> None:
    path = tmp_path / "i.jsonl"
    write_inputs(path, InputsHeader(1, "s", "parity", "x"), [parity_config()])
    with pytest.raises(ValueError, match="inputs"):
        read_vector(path)


def test_read_inputs_rejects_a_vector_file(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())
    with pytest.raises(ValueError, match="vector"):
        read_inputs(path)


def test_read_inputs_rejects_response_lines(tmp_path: Path) -> None:
    path = tmp_path / "i.jsonl"
    _write_raw(
        path,
        [
            {"parity_inputs": 1, "scenario": "s", "building": "parity", "source": "x"},
            {"request_id": "r", "elevator_id": "E1"},
        ],
    )
    with pytest.raises(ValueError, match="line 2"):
        read_inputs(path)


def test_read_vector_rejects_unsupported_version(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    _write_raw(path, [{**_header_row(), "parity_vector": 2}])
    with pytest.raises(ValueError, match="parity_vector"):
        read_vector(path)


# ---------------------------------------------------------------- header validation


def test_remote_algorithm_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Remote"):
        write_vector(tmp_path / "v.jsonl", header(algorithm=DispatcherName.REMOTE), [])
    path = tmp_path / "r.jsonl"
    _write_raw(path, [{**_header_row(), "algorithm": "Remote"}])
    with pytest.raises(ValueError, match="Remote"):
        read_vector(path)


def test_unknown_algorithm_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    _write_raw(path, [{**_header_row(), "algorithm": "Nope"}])
    with pytest.raises(ValueError, match="algorithm"):
        read_vector(path)


@pytest.mark.parametrize(
    ("building", "numbers"),
    [("parity", "shortest"), ("custom", "shortest"), ("example", "exact")],
)
def test_building_numbers_mismatch_is_rejected(tmp_path: Path, building: str, numbers: str) -> None:
    with pytest.raises(ValueError, match="numbers"):
        write_vector(tmp_path / "w.jsonl", header(building=building, numbers=numbers), [])
    path = tmp_path / "r.jsonl"
    _write_raw(path, [{**_header_row(), "building": building, "numbers": numbers}])
    with pytest.raises(ValueError, match="numbers"):
        read_vector(path)


def test_unknown_building_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    _write_raw(path, [{**_header_row(), "building": "tower"}])
    with pytest.raises(ValueError, match="building"):
        read_vector(path)


def test_near_ties_count_must_match_flagged_lines(tmp_path: Path) -> None:
    lines = [make_config(), state("E1", 0), request("r1", 1.0, 0, 1), Response("r1", "E1")]
    flagged = [*lines, gap("r1", near_tie=True)]
    with pytest.raises(ValueError, match="near_ties"):
        write_vector(tmp_path / "w.jsonl", header(near_ties=0), flagged)
    write_vector(tmp_path / "ok.jsonl", header(near_ties=1), flagged)
    assert read_vector(tmp_path / "ok.jsonl")[0].near_ties == 1
    path = tmp_path / "r.jsonl"
    _write_raw(path, [{**_header_row(), "near_ties": 3}])
    with pytest.raises(ValueError, match="near_ties"):
        read_vector(path)


def test_params_must_match_algorithm(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="params"):
        write_vector(tmp_path / "a.jsonl", header(params={"alpha": 1.0}), [])
    with pytest.raises(ValueError, match="params"):
        write_vector(
            tmp_path / "b.jsonl", header(algorithm=DispatcherName.COST_INSERTION, params={}), []
        )


def test_negative_near_ties_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="near_ties"):
        write_vector(tmp_path / "w.jsonl", header(near_ties=-1), [])


def test_inputs_header_building_must_be_parity_or_example(tmp_path: Path) -> None:
    path = tmp_path / "i.jsonl"
    _write_raw(path, [{"parity_inputs": 1, "scenario": "s", "building": "custom", "source": "x"}])
    with pytest.raises(ValueError, match="building"):
        read_inputs(path)
    with pytest.raises(ValueError, match="building"):
        write_inputs(tmp_path / "w.jsonl", InputsHeader(1, "s", "custom", "x"), [])  # type: ignore[arg-type]


# ---------------------------------------------------------------- the exact number rule


def _vector_with_time(time_s: float) -> list[Any]:
    return [make_config(), state("E1", 0), request("r1", time_s, 0, 1), Response("r1", "E1")]


@pytest.mark.parametrize("bad", [0.8, 0.1, 16384.5])
def test_exact_rejects_bad_numbers(tmp_path: Path, bad: float) -> None:
    with pytest.raises(ValueError, match="exact"):
        write_vector(tmp_path / "v.jsonl", header(), _vector_with_time(bad))


@pytest.mark.parametrize("good", [0.875, 12.0009765625, 16383.0, 3.0])
def test_exact_accepts_good_numbers(tmp_path: Path, good: float) -> None:
    write_vector(tmp_path / "v.jsonl", header(), _vector_with_time(good))
    assert read_vector(tmp_path / "v.jsonl")[1][2] == request("r1", good, 0, 1)


def test_exact_rejects_bad_number_inside_config_and_state(tmp_path: Path) -> None:
    config = make_config([elevator_spec("E1", speed=0.8)])
    with pytest.raises(ValueError, match="exact"):
        write_vector(tmp_path / "a.jsonl", header(), [config])
    odd_state = ElevatorState("E1", 0.0, 0, (), 0, 0.1)
    with pytest.raises(ValueError, match="exact"):
        write_vector(tmp_path / "b.jsonl", header(), [make_config(), odd_state])


def test_exact_ignores_score_gap_values(tmp_path: Path) -> None:
    lines = [*_vector_with_time(1.0), ScoreGap("r1", 0.1, 0.3, 2.0, False)]
    write_vector(tmp_path / "v.jsonl", header(), lines)


def test_shortest_accepts_non_exact_numbers(tmp_path: Path) -> None:
    head = header(building="example", numbers="shortest")
    write_vector(tmp_path / "v.jsonl", head, _vector_with_time(0.8))
    assert read_vector(tmp_path / "v.jsonl")[1][2].time_s == 0.8  # type: ignore[union-attr]
    write_vector(tmp_path / "e.jsonl", head, [example_config()])


def test_inputs_number_rule_depends_on_building(tmp_path: Path) -> None:
    lines = _vector_with_time(0.8)[:3]
    with pytest.raises(ValueError, match="exact"):
        write_inputs(tmp_path / "p.jsonl", InputsHeader(1, "s", "parity", "x"), lines)
    write_inputs(tmp_path / "e.jsonl", InputsHeader(1, "s", "example", "x"), lines)


# ---------------------------------------------------------------- parity_config


def test_parity_config_matches_example_structure() -> None:
    parity, example = parity_config(), example_config()
    assert parity.building.floors == example.building.floors
    assert len(parity.building.elevators) == len(example.building.elevators)
    for ours, theirs in zip(parity.building.elevators, example.building.elevators, strict=True):
        assert ours.id == theirs.id
        assert ours.floors == theirs.floors
        assert ours.initial_floor == theirs.initial_floor
        assert ours.max_persons == theirs.max_persons
        assert ours.max_weight_kg == theirs.max_weight_kg
    assert parity.seed == example.seed


def test_parity_config_values_follow_the_table() -> None:
    e1, e2 = parity_config().building.elevators
    assert (e1.max_speed_floors_per_s, e2.max_speed_floors_per_s) == (0.75, 1.25)
    assert (e1.acceleration_floors_per_s2, e2.acceleration_floors_per_s2) == (0.25, 0.375)
    assert (e1.door_open_s, e2.door_open_s) == (2.0, 1.75)
    assert (e1.door_close_s, e2.door_close_s) == (2.5, 2.25)
    assert e1.boarding_time_s.to_contract() == {"mean": 1.25, "std": 0.25, "min": 0.25}
    assert e2.boarding_time_s.to_contract() == {"mean": 1.0, "std": 0.25, "min": 0.25}


def test_parity_config_numbers_are_multiples_of_an_eighth() -> None:
    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, float):
            assert (value * 8).is_integer()

    walk(parity_config().to_contract())


def test_parity_config_is_a_fresh_equal_value_each_time() -> None:
    assert parity_config() == parity_config()


# ---------------------------------------------------------------- replay


class RecordingStub:
    """A dispatcher stub with ``configure`` and ``assign`` only; it answers E1."""

    def __init__(self, answer: str = "E1") -> None:
        self.answer = answer
        self.calls: list[tuple[str, Any]] = []

    def configure(self, config: SimulationConfig) -> None:
        self.calls.append(("configure", config))

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        self.calls.append(("assign", (request, tuple(elevator_states))))
        return Response(request.request_id, self.answer)


class DecidingStub(RecordingStub):
    """A stub that also reports a ``Decision`` (for the request just assigned)."""

    def __init__(self, decision: Decision | None) -> None:
        super().__init__()
        self.decision = decision
        self.last_id = ""

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        self.last_id = request.request_id
        return super().assign(request, elevator_states)

    def last_decision(self) -> Decision | None:
        if self.decision is None:
            return None
        return replace(self.decision, request_id=self.last_id)


class LaggingStub(RecordingStub):
    """A stub whose ``last_decision`` always reports an old request."""

    def __init__(self, decision: Decision) -> None:
        super().__init__()
        self.decision = decision

    def last_decision(self) -> Decision:
        return self.decision


def test_replay_returns_one_result_per_request(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())
    stub = RecordingStub("E1")
    results = replay_vector(path, make_dispatcher=lambda _head: stub)
    assert len(results) == 2
    assert all(isinstance(r, ReplayResult) for r in results)
    assert results[0].expected == Response("r1", "E1")
    assert results[0].actual == Response("r1", "E1")
    assert results[1].expected == Response("r2", "E2")
    assert results[1].actual == Response("r2", "E1")
    assert results[0].recorded_gap == gap("r1")
    assert results[1].recorded_gap == ScoreGap("r2", 2.0, None, None, False)
    assert results[0].actual_gap is None


def test_replay_configures_on_every_config_and_collects_states(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    lines = small_stream()
    write_vector(path, header(), lines)
    stub = RecordingStub()
    replay_vector(path, make_dispatcher=lambda _head: stub)
    assert [name for name, _ in stub.calls] == ["configure", "assign", "configure", "assign"]
    assert stub.calls[0][1] == lines[0]
    assert stub.calls[2][1] == lines[6]
    assert stub.calls[1][1] == (lines[3], (lines[1], lines[2]))
    assert stub.calls[3][1] == (lines[9], (lines[7], lines[8]))


def test_replay_passes_the_header_to_the_factory(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(scenario="named"), small_stream())
    seen: list[VectorHeader] = []

    def factory(head: VectorHeader) -> RecordingStub:
        seen.append(head)
        return RecordingStub()

    replay_vector(path, make_dispatcher=factory)
    assert [h.scenario for h in seen] == ["named"]


def test_replay_actual_gap_comes_from_last_decision(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())
    decision = make_decision("r1", "E1", [("E1", 1.0), ("E2", 1.0)])
    results = replay_vector(path, make_dispatcher=lambda _h: DecidingStub(decision))
    assert results[0].actual_gap == ScoreGap("r1", 1.0, 1.0, 0.0, True)
    assert results[0].actual_gap == ScoreGap.from_decision(decision)


def test_replay_actual_gap_is_none_when_last_decision_is_none(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())
    results = replay_vector(path, make_dispatcher=lambda _h: DecidingStub(None))
    assert [r.actual_gap for r in results] == [None, None]


def test_score_gap_from_decision_single_candidate() -> None:
    decision = make_decision("r9", "E1", [("E1", 4.5)])
    assert ScoreGap.from_decision(decision) == ScoreGap("r9", 4.5, None, None, False)


def test_replay_rejects_request_without_response(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), [make_config(), state("E1", 0), request("r1", 1.0, 0, 1)])
    with pytest.raises(ValueError, match="r1"):
        replay_vector(path, make_dispatcher=lambda _h: RecordingStub())


def test_replay_rejects_request_without_score_gap(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), _vector_with_time(1.0))
    with pytest.raises(ValueError, match="score_gap"):
        replay_vector(path, make_dispatcher=lambda _h: RecordingStub())


def test_replay_rejects_response_for_another_request(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    lines = [
        make_config(),
        state("E1", 0),
        request("r1", 1.0, 0, 1),
        Response("zz", "E1"),
        gap("r1"),
    ]
    write_vector(path, header(), lines)
    with pytest.raises(ValueError, match="zz"):
        replay_vector(path, make_dispatcher=lambda _h: RecordingStub())


def test_replay_rejects_stray_response(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), [make_config(), Response("r1", "E1")])
    with pytest.raises(ValueError, match="r1"):
        replay_vector(path, make_dispatcher=lambda _h: RecordingStub())


# ---------------------------------------------------------------- default (registry) path


def test_default_path_without_registry_raises_dedicated_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())
    monkeypatch.setitem(sys.modules, _REGISTRY, None)
    with pytest.raises(DispatcherRegistryMissingError, match="make_dispatcher") as info:
        replay_vector(path)
    assert isinstance(info.value, RuntimeError)
    assert not isinstance(info.value, ImportError)


def test_default_path_with_registry_lacking_factory_raises_dedicated_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())
    monkeypatch.setitem(sys.modules, _REGISTRY, types.ModuleType(_REGISTRY))
    with pytest.raises(DispatcherRegistryMissingError):
        replay_vector(path)


def test_default_path_uses_registry_factory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "v.jsonl"
    head = header(algorithm=DispatcherName.COST_INSERTION, params={"alpha": 0.25})
    write_vector(path, head, small_stream())
    received: list[DispatcherParams] = []
    stub = RecordingStub()

    def create_dispatcher(params: DispatcherParams) -> RecordingStub:
        received.append(params)
        return stub

    fake = types.ModuleType(_REGISTRY)
    fake.create_dispatcher = create_dispatcher  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, _REGISTRY, fake)
    results = replay_vector(path)
    assert len(results) == 2
    assert len(received) == 1
    assert received[0].name is DispatcherName.COST_INSERTION
    assert received[0].alpha == 0.25
    assert received[0].fallback is not DispatcherName.REMOTE


def test_other_import_errors_propagate_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())

    def boom(name: str) -> Any:
        raise ModuleNotFoundError("No module named 'something_else'", name="something_else")

    monkeypatch.setattr("importlib.import_module", boom)
    with pytest.raises(ModuleNotFoundError, match="something_else"):
        replay_vector(path)


# ---------------------------------------------------------------- review round: stricter checks


def test_params_that_is_not_a_mapping_is_a_value_error(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="params"):
        write_vector(tmp_path / "w.jsonl", header(params=[1.0]), [])  # type: ignore[arg-type]
    path = tmp_path / "r.jsonl"
    _write_raw(path, [{**_header_row(), "params": [1.0]}])
    with pytest.raises(ValueError, match="params"):
        read_vector(path)


def test_bool_version_and_near_ties_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="parity_vector"):
        write_vector(tmp_path / "a.jsonl", header(parity_vector=True), [])
    with pytest.raises(ValueError, match="near_ties"):
        write_vector(tmp_path / "b.jsonl", header(near_ties=False), [])
    with pytest.raises(ValueError, match="parity_inputs"):
        write_inputs(tmp_path / "c.jsonl", InputsHeader(True, "s", "parity", "x"), [])  # type: ignore[arg-type]


def test_non_string_scenario_and_source_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="scenario"):
        write_vector(tmp_path / "a.jsonl", header(scenario=5), [])
    with pytest.raises(ValueError, match="scenario"):
        write_inputs(tmp_path / "b.jsonl", InputsHeader(1, 5, "parity", "x"), [])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="source"):
        write_inputs(tmp_path / "c.jsonl", InputsHeader(1, "s", "parity", None), [])  # type: ignore[arg-type]


@pytest.mark.parametrize("alpha", [True, -1.0, float("inf"), float("nan"), "1"])
def test_bad_alpha_is_rejected(tmp_path: Path, alpha: Any) -> None:
    head = header(algorithm=DispatcherName.COST_INSERTION, params={"alpha": alpha})
    with pytest.raises(ValueError, match="alpha"):
        write_vector(tmp_path / "w.jsonl", head, [])


def test_strict_alpha_follows_the_exact_number_rule(tmp_path: Path) -> None:
    kind = DispatcherName.COST_INSERTION
    with pytest.raises(ValueError, match="alpha"):
        write_vector(tmp_path / "a.jsonl", header(algorithm=kind, params={"alpha": 0.1}), [])
    write_vector(tmp_path / "b.jsonl", header(algorithm=kind, params={"alpha": 0.5}), [])
    shortest = header(algorithm=kind, params={"alpha": 0.1}, building="example", numbers="shortest")
    write_vector(tmp_path / "c.jsonl", shortest, [])


def test_carriage_return_is_rejected_with_line_number(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())
    lines = path.read_bytes().split(b"\n")
    lines[2] += b"\r"
    path.write_bytes(b"\n".join(lines))
    with pytest.raises(ValueError, match="line 3.*carriage return"):
        read_vector(path)
    inputs = tmp_path / "i.jsonl"
    write_inputs(inputs, InputsHeader(1, "s", "parity", "x"), [parity_config()])
    inputs.write_bytes(inputs.read_bytes().replace(b"\n", b"\r\n"))
    with pytest.raises(ValueError, match="line 1.*carriage return"):
        read_inputs(inputs)


def _gap_row(**changes: Any) -> dict[str, Any]:
    body = {"request_id": "r", "best": 1.0, "second": 2.0, "relative_gap": 0.5, "near_tie": False}
    return {"score_gap": {**body, **changes}}


@pytest.mark.parametrize(
    "changes",
    [
        {"request_id": 7},
        {"request_id": None},
        {"best": float("nan")},
        {"second": float("inf")},
        {"relative_gap": float("-inf")},
        {"best": "1"},
        {"near_tie": 1},
    ],
)
def test_score_gap_value_types_are_checked(tmp_path: Path, changes: dict[str, Any]) -> None:
    path = tmp_path / "v.jsonl"
    path.write_bytes(
        (json.dumps(_header_row()) + "\n" + json.dumps(_gap_row(**changes)) + "\n").encode()
    )
    with pytest.raises(ValueError, match="line 2"):
        read_vector(path)


def test_score_gap_null_values_are_accepted(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    row = _gap_row(second=None, relative_gap=None)
    path.write_bytes((json.dumps(_header_row()) + "\n" + json.dumps(row) + "\n").encode())
    assert read_vector(path)[1] == (ScoreGap("r", 1.0, None, None, False),)


def test_replay_errors_name_the_file_line(tmp_path: Path) -> None:
    stray = tmp_path / "a.jsonl"
    write_vector(stray, header(), [make_config(), Response("r1", "E1")])
    with pytest.raises(ValueError, match="line 3"):
        replay_vector(stray, make_dispatcher=lambda _h: RecordingStub())
    missing = tmp_path / "b.jsonl"
    write_vector(missing, header(), [make_config(), state("E1", 0), request("r1", 1.0, 0, 1)])
    with pytest.raises(ValueError, match="line 4"):
        replay_vector(missing, make_dispatcher=lambda _h: RecordingStub())
    no_gap = tmp_path / "c.jsonl"
    write_vector(no_gap, header(), _vector_with_time(1.0))
    with pytest.raises(ValueError, match="line 4"):
        replay_vector(no_gap, make_dispatcher=lambda _h: RecordingStub())


def test_replay_rejects_a_stale_decision(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())
    stale = make_decision("old", "E1", [("E1", 1.0), ("E2", 2.0)])
    with pytest.raises(ValueError, match="stale"):
        replay_vector(path, make_dispatcher=lambda _h: LaggingStub(stale))


def test_parity_config_matches_example_metadata() -> None:
    ours, theirs = parity_config().building, example_config().building
    assert ours.name == theirs.name
    assert ours.address == theirs.address
    assert ours.metadata == theirs.metadata
    assert ours.floors == theirs.floors


# ------------------------------------------------------------------------------ PR 004 review


def test_the_script_writes_exactly_the_packages_text(tmp_path: Path) -> None:
    # dispatch computes the text (no file I/O, constitution III); scripts/parity_files.py writes it.
    path = tmp_path / "v.jsonl"
    write_vector(path, header(), small_stream())
    assert path.read_bytes() == vector_text(header(), small_stream()).encode("utf-8")
    inputs = tmp_path / "i.jsonl"
    head = InputsHeader(1, "s", "parity", "x")
    write_inputs(inputs, head, [parity_config()])
    assert inputs.read_bytes() == inputs_text(head, [parity_config()]).encode("utf-8")


def test_an_invalid_header_writes_nothing(tmp_path: Path) -> None:
    path = tmp_path / "w.jsonl"
    with pytest.raises(ValueError):
        write_vector(path, header(near_ties=-1), [])
    assert not path.exists()
