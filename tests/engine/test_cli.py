"""T016: the headless command line (files.md "Command line"; FR-023, FR-024, FR-025)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from assignment_3.engine.cli import main

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "engine" / "fixtures"
EXAMPLE = ROOT / "contracts" / "example.config.json"
FCFS = FIXTURES / "fcfs.runtime.json"
ONE_CAR = FIXTURES / "one_car.config.json"


def _args(config: Path, requests: Path, *extra: str, runtime: Path | None = FCFS) -> list[str]:
    args = ["--config", str(config), "--requests", str(requests)]
    if runtime is not None:
        args += ["--runtime", str(runtime)]
    return args + list(extra)


def test_success_writes_three_files_and_prints_the_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    code = main(_args(ONE_CAR, FIXTURES / "short_trip.csv", "--out", str(out)))
    assert code == 0
    assert sorted(p.name for p in out.iterdir()) == [
        "failed_requests.csv",
        "metrics.json",
        "output.csv",
    ]
    printed = capsys.readouterr().out
    assert printed == (
        "dispatcher FCFS | seed 7 | profile up_peak | end 14.00 s\n"
        "requests 1 (manual 0) | delivered 1 | failed attempts 0\n"
        "            avg      max      p95\n"
        "wait       4.00     4.00     4.00\n"
        "ride       7.00     7.00     7.00\n"
        "total     11.00    11.00    11.00\n"
    )


def test_the_default_output_folder_is_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(_args(ONE_CAR, FIXTURES / "short_trip.csv")) == 0
    assert (tmp_path / "data" / "output.csv").is_file()


def test_the_example_building_runs(tmp_path: Path) -> None:
    assert main(_args(EXAMPLE, FIXTURES / "small_requests.csv", "--out", str(tmp_path))) == 0
    metrics = json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["finished"] is True and metrics["delivered"] == 10


def test_a_bad_request_file_lists_every_line_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    code = main(_args(EXAMPLE, FIXTURES / "bad_requests.csv", "--out", str(out)))
    assert code == 1
    captured = capsys.readouterr()
    for line in range(3, 13):
        assert f"line {line}" in captured.err
    assert captured.out == ""
    assert not out.exists()


def test_a_failure_leaves_existing_outputs_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("output.csv", "failed_requests.csv", "metrics.json"):
        (tmp_path / name).write_text(f"old {name}", encoding="utf-8")
    assert main(_args(EXAMPLE, FIXTURES / "bad_requests.csv", "--out", str(tmp_path))) == 1
    assert {p.name: p.read_text(encoding="utf-8") for p in tmp_path.iterdir()} == {
        name: f"old {name}" for name in ("output.csv", "failed_requests.csv", "metrics.json")
    }


def test_an_invalid_config_or_runtime_returns_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text('{"seed": 1}', encoding="utf-8")
    assert main(_args(bad, FIXTURES / "short_trip.csv", "--out", str(tmp_path / "o"))) == 1
    assert (
        main(_args(ONE_CAR, FIXTURES / "short_trip.csv", "--out", str(tmp_path / "o"), runtime=bad))
        == 1
    )
    captured = capsys.readouterr()
    assert captured.err.count("error:") == 2 and captured.out == ""
    assert not (tmp_path / "o").exists()


def test_an_unexpected_error_is_one_readable_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import assignment_3.engine.cli as cli

    def explode(*args: object, **kwargs: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "load_engine", explode)
    assert main(_args(ONE_CAR, FIXTURES / "short_trip.csv", "--out", str(tmp_path / "o"))) == 1
    assert capsys.readouterr().err == "error: internal error: RuntimeError: boom\n"


def test_a_narrow_console_gets_escapes_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io

    raw = io.BytesIO()
    stderr = io.TextIOWrapper(raw, encoding="cp1252")
    monkeypatch.setattr(sys, "stderr", stderr)
    heavy = tmp_path / "heavy.json"
    heavy.write_text(
        '{"passenger_weight_kg": {"mean": 900, "std": 10, "min": 850, "max": 950},'
        ' "dispatcher": {"name": "FCFS", "alpha": 1.0, "fallback": "FCFS"}}',
        encoding="utf-8",
    )
    code = main(
        _args(ONE_CAR, FIXTURES / "short_trip.csv", "--out", str(tmp_path / "o"), runtime=heavy)
    )
    stderr.flush()
    assert code == 1
    assert b"serving 1\\u21922" in raw.getvalue()


def test_the_default_dispatcher_cost_insertion_runs(tmp_path: Path) -> None:
    # Feature 004 registers CostInsertion (plan SI-2, Track A edit flagged in the PR).
    out = tmp_path / "o"
    code = main(_args(ONE_CAR, FIXTURES / "short_trip.csv", "--out", str(out), runtime=None))
    assert code == 0
    assert (out / "output.csv").is_file()
    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["dispatcher"] == "CostInsertion"


def test_a_missing_file_returns_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(_args(ONE_CAR, tmp_path / "nope.csv", "--out", str(tmp_path / "o"))) == 1
    assert "nope.csv" in capsys.readouterr().err
    assert main(_args(tmp_path / "nope.json", FIXTURES / "short_trip.csv")) == 1


def test_an_output_that_cannot_be_written_returns_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    assert main(_args(ONE_CAR, FIXTURES / "short_trip.csv", "--out", str(blocker / "o"))) == 1
    assert "could not write output files" in capsys.readouterr().err


def test_a_missing_required_option_exits_with_2(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        main(["--config", str(ONE_CAR)])
    assert caught.value.code == 2
    assert "--requests" in capsys.readouterr().err


def test_an_empty_request_file_shows_no_data(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_args(ONE_CAR, FIXTURES / "empty.csv", "--out", str(tmp_path))) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "dispatcher FCFS | seed 7 | profile up_peak | end 0.00 s"
    assert lines[3:] == ["wait    no data", "ride    no data", "total   no data"]


def test_module_help_runs() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "assignment_3.engine", "--help"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0
    assert "--config" in result.stdout and "--out" in result.stdout


def test_streams_without_reconfigure_are_left_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io

    plain = io.StringIO()  # no reconfigure()
    monkeypatch.setattr(sys, "stdout", plain)
    assert main(_args(ONE_CAR, FIXTURES / "short_trip.csv", "--out", str(tmp_path))) == 0
    assert plain.getvalue().startswith("dispatcher FCFS")
