"""The hardware parity tool against a fake board (feature 006, T016 and T017; items 9, 11, 12)."""

import importlib.util
import json
import sys
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from fake_esp32 import Behaviour, FakeEsp32, answer, close, other_id, silent

from assignment_3.dispatch import create_dispatcher
from assignment_3.model import (
    DispatcherName,
    DispatcherParams,
    ElevatorState,
    Request,
    load_simulation_config,
)

ROOT = Path(__file__).resolve().parents[2]
VECTORS = ROOT / "parity" / "vectors"
EXAMPLE = ROOT / "contracts" / "example.config.json"


def _load_tool() -> ModuleType:
    """Load the script by path: ``scripts/`` is not a package."""
    spec = importlib.util.spec_from_file_location(
        "esp32_parity", ROOT / "scripts" / "esp32_parity.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


tool = _load_tool()


def _recorded(*files: str, wrong_at: int | None = None) -> Behaviour:
    """Answer with the recorded responses of the files, one of them wrong if asked."""
    rows = [json.loads(x) for f in files for x in (VECTORS / f).read_text("utf-8").splitlines()]
    expected = [r["elevator_id"] for r in rows if set(r) == {"request_id", "elevator_id"}]
    if wrong_at is not None:
        expected[wrong_at] = "WRONG"
    answers = iter(expected)
    return answer(lambda _request, _states: next(answers))


def _address(server: FakeEsp32) -> list[str]:
    return ["--host", server.host, "--port", str(server.port)]


def _vectors(server: FakeEsp32, pattern: str) -> int:
    return tool.main(["vectors", *_address(server), "--files", pattern, "--yes"])


@pytest.fixture(autouse=True)
def _temp_folders_here(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The tool's output folders go with the test's own folder."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


# ---------------------------------------------------------------------------------- vectors


def test_vectors_all_equal(capsys: pytest.CaptureFixture[str]) -> None:
    with FakeEsp32(default=_recorded("fcfs_basic.jsonl", "scan_basic.jsonl")) as server:
        assert _vectors(server, "[fs]c*_basic.jsonl") == 0
        assert server.connections == 2  # one per file
    out = capsys.readouterr().out
    assert "fcfs_basic.jsonl: 10 requests, 0 mismatches, 0 missing, time min/avg/max " in out
    assert "scan_basic.jsonl: 10 requests, 0 mismatches, 0 missing, time min/avg/max " in out
    assert out.index("algo fcfs") < out.index("algo scan")


def test_vectors_send_only_contract_lines_unchanged() -> None:
    with FakeEsp32(default=_recorded("costins_a1_edge.jsonl")) as server:
        assert _vectors(server, "costins_a1_edge.jsonl") == 0
        received = server.lines()
    recorded = (VECTORS / "costins_a1_edge.jsonl").read_text("utf-8").splitlines()[1:]
    skipped = ('{"score_gap"', '{"request_id":')
    contract = [x for x in recorded if not x.startswith(skipped) or '"src"' in x]
    assert list(received) == contract


def test_vectors_report_a_wrong_answer(capsys: pytest.CaptureFixture[str]) -> None:
    with FakeEsp32(default=_recorded("fcfs_basic.jsonl", wrong_at=3)) as server:
        assert _vectors(server, "fcfs_basic.jsonl") == 1
    out = capsys.readouterr().out
    assert "fcfs_basic.jsonl: 10 requests, 1 mismatches, 0 missing" in out
    assert '"elevator_id":"WRONG"' in out
    assert "near_tie=" in out


def test_vectors_report_silence_as_missing(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tool, "GUARD_S", 0.05)
    with FakeEsp32(default=silent()) as server:
        assert _vectors(server, "fcfs_edge.jsonl") == 1
    out = capsys.readouterr().out
    assert "fcfs_edge.jsonl: 7 requests, 0 mismatches, 7 missing, time min/avg/max -/-/- ms" in out


def test_vectors_late_answer_does_not_shift_the_next_ones(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tool, "GUARD_S", 0.2)
    recorded = _recorded("fcfs_edge.jsonl")
    first = Behaviour("answer", recorded.elevator, delay_ms=900)
    with FakeEsp32([first], default=recorded) as server:
        result = tool.play_file(VECTORS / "fcfs_edge.jsonl", server.host, server.port)
    assert (len(result.missing), len(result.mismatches)) == (1, 0)


def test_vectors_closed_connection_counts_the_rest_as_missing() -> None:
    recorded = _recorded("fcfs_edge.jsonl")
    with FakeEsp32([recorded, close()], default=recorded) as server:
        result = tool.play_file(VECTORS / "fcfs_edge.jsonl", server.host, server.port)
    assert (result.requests, len(result.missing), len(result.mismatches)) == (7, 6, 0)


def test_vectors_board_not_reachable(capsys: pytest.CaptureFixture[str]) -> None:
    with FakeEsp32() as server:
        gone = _address(server)
    assert tool.main(["vectors", *gone, "--files", "fcfs_edge.jsonl", "--yes"]) == 1
    assert "cannot reach the board" in capsys.readouterr().err


def test_vectors_no_matching_file_is_an_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert tool.main(["vectors", "--files", "nothing*.jsonl", "--yes"]) == 1
    assert "no vector files match" in capsys.readouterr().err


def test_groups_name_the_console_commands() -> None:
    groups = tool.group_files(sorted(VECTORS.glob("*.jsonl")))
    assert [g.commands for g in groups] == [
        ("algo costins", "alpha 0"),
        ("algo costins", "alpha 1"),
        ("algo fcfs",),
        ("algo scan",),
    ]
    assert sum(len(g.files) for g in groups) == 15


def test_vectors_report_lines_after_the_last_answer(capsys: pytest.CaptureFixture[str]) -> None:
    recorded = _recorded("fcfs_edge.jsonl")
    with FakeEsp32([recorded] * 6 + [other_id(recorded.elevator)]) as server:
        assert _vectors(server, "fcfs_edge.jsonl") == 1
    out = capsys.readouterr().out
    assert "1 mismatches, 0 missing, 1 unexpected" in out
    assert "UNEXPECTED {" in out


def test_vectors_without_a_keyboard(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_input(_prompt: str) -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", no_input)
    assert tool.main(["vectors", "--files", "fcfs_edge.jsonl"]) == 1
    assert "use --yes" in capsys.readouterr().err


def test_prompt_waits_before_each_group(monkeypatch: pytest.MonkeyPatch) -> None:
    prompts: list[str] = []
    monkeypatch.setattr("builtins.input", lambda text="": prompts.append(text) or "")
    with FakeEsp32(default=_recorded("fcfs_edge.jsonl")) as server:
        assert tool.main(["vectors", *_address(server), "--files", "fcfs_edge.jsonl"]) == 0
    assert len(prompts) == 1


class _IgnoresNoise(FakeEsp32):
    """Answers like a correct board: a noise request gets nothing."""

    def _on_request(self, conn: Any, request: Mapping[str, Any]) -> bool:
        if not str(request.get("request_id")).startswith("noise-"):
            return super()._on_request(conn, request)
        self._states = []
        return True


def test_noise_is_sent_and_ignored(capsys: pytest.CaptureFixture[str]) -> None:
    files = ["costins_a1_edge.jsonl", "--noise"]
    with _IgnoresNoise(default=_recorded("costins_a1_edge.jsonl")) as server:
        code = tool.main(["vectors", *_address(server), "--yes", "--files", *files])
        received = list(server.lines())
    assert code == 0, capsys.readouterr().out
    for bad in (*tool.JUNK, *tool.BAD_REQUESTS, *tool.BAD_STATES, *tool.BAD_CONFIGS):
        assert bad in received
    recorded = (VECTORS / "costins_a1_edge.jsonl").read_text("utf-8").splitlines()[1:]
    contract = [x for x in recorded if '"queue"' in x or '"src"' in x or '"seed"' in x]
    rest = iter(received)
    assert all(line in rest for line in contract)  # unchanged and in order
    assert len(received) - len(contract) >= 100


def test_noise_that_is_answered_is_reported(capsys: pytest.CaptureFixture[str]) -> None:
    with FakeEsp32(default=answer("E10")) as server:
        result = tool.play_file(VECTORS / "fcfs_edge.jsonl", server.host, server.port, noise=True)
    assert len(result.unexpected) >= result.requests
    assert not result.ok
    assert "unexpected" in result.summary()


# -------------------------------------------------------------------------------------- run


def _board(name: DispatcherName) -> Callable[[Mapping[str, Any], Any], str]:
    """A board that decides exactly like the local Python dispatcher."""
    dispatcher = create_dispatcher(DispatcherParams(name, 1.0, DispatcherName.FCFS))
    dispatcher.configure(load_simulation_config(EXAMPLE))

    def choose(request: Mapping[str, Any], states: Any) -> str:
        parsed = [ElevatorState.from_contract(s) for s in states]
        return dispatcher.assign(Request.from_contract(request), parsed).elevator_id

    return choose


@pytest.mark.parametrize("name", ["FCFS", "SCAN", "CostInsertion"])
def test_run_is_identical(name: str, capsys: pytest.CaptureFixture[str]) -> None:
    with FakeEsp32(default=answer(_board(DispatcherName(name)))) as server:
        code = tool.main(["run", "--algo", name, "--timeout-ms", "2000", *_address(server)])
        seen = server.requests_seen
    out = capsys.readouterr().out
    assert code == 0, out
    assert seen >= 200
    assert "output.csv: identical" in out
    assert f"remote answers {seen} of {seen}, fallbacks 0" in out
    assert "latency min/avg/max " in out


def test_run_counts_fallbacks(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    requests = tmp_path / "requests.csv"
    rows = [f"R{i:02d},{i * 5}.0,{i % 9},{10 + i % 9}" for i in range(20)]
    requests.write_text("request_id,time_s,src,dst\n" + "\n".join(rows) + "\n", "utf-8")
    choose = _board(DispatcherName.COST_INSERTION)
    script: list[Behaviour] = []
    for i in range(1, 60):
        script.append(silent() if i % 10 == 0 else answer(choose))
    with FakeEsp32(script, default=answer(choose)) as server:
        code = tool.main(
            ["run", "--requests", str(requests), "--timeout-ms", "1000", *_address(server)]
        )
    out = capsys.readouterr().out
    assert code == 1
    assert "timeout 2" in out


def test_run_with_another_algorithm_on_the_board(capsys: pytest.CaptureFixture[str]) -> None:
    with FakeEsp32(default=answer(_board(DispatcherName.FCFS))) as server:
        code = tool.main(["run", "--algo", "SCAN", "--timeout-ms", "2000", *_address(server)])
    out = capsys.readouterr().out
    assert code == 1
    assert "output.csv: DIFFERENT at line " in out
    assert "fallbacks 0" in out
    assert "algo scan" in out


def test_run_without_requests_is_not_a_success(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    (tmp_path / "empty.csv").write_bytes(b"request_id,time_s,src,dst\n")
    assert tool.main(["run", "--requests", str(tmp_path / "empty.csv"), "--port", "1"]) == 1
    assert "nothing was compared" in capsys.readouterr().err


def test_run_without_a_board_fails(capsys: pytest.CaptureFixture[str]) -> None:
    with FakeEsp32() as server:
        gone = _address(server)
    assert tool.main(["run", *gone]) == 1
    out = capsys.readouterr().out
    assert "remote answers 0 of " in out
    assert "not_connected" in out


def test_run_reports_a_bad_request_file(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert tool.main(["run", "--requests", str(tmp_path / "none.csv")]) == 1
    assert "error: " in capsys.readouterr().err


def test_run_reports_different_files(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_bytes(b"h\n1\n2\n")
    (tmp_path / "b.csv").write_bytes(b"h\n1\n3\n")
    assert tool.first_difference(tmp_path / "a.csv", tmp_path / "a.csv") is None
    assert tool.first_difference(tmp_path / "a.csv", tmp_path / "b.csv") == (3, "2", "3")
    (tmp_path / "c.csv").write_bytes(b"h\n1\n")
    assert tool.first_difference(tmp_path / "a.csv", tmp_path / "c.csv") == (3, "2", "")
