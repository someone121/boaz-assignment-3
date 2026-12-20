"""The generator command line: files written, summary, exit codes 0/1/2 (T005, item 7)."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from assignment_3.generator import cli

REPO = Path(__file__).resolve().parents[2]
EXAMPLE = REPO / "contracts" / "example.config.json"
FIXTURES = Path(__file__).parent / "fixtures"


def _runtime(tmp_path: Path, traffic: dict[str, object], name: str = "runtime.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps({"traffic": traffic}), encoding="utf-8")
    return path


def test_writes_the_file_and_prints_one_summary_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "data" / "requests.csv"
    runtime = _runtime(tmp_path, {"profile": "lunch", "arrival_rate_per_s": 0.1, "duration_s": 600})
    code = cli.main(["--config", str(EXAMPLE), "--runtime", str(runtime), "--out", str(out)])
    captured = capsys.readouterr()
    lines = out.read_text(encoding="utf-8").splitlines()
    assert code == 0
    assert lines[0] == "request_id,time_s,src,dst"
    assert captured.out == f"wrote {len(lines) - 1} requests (lunch) to {out}\n"
    assert captured.err == ""


def test_without_a_runtime_file_the_defaults_are_used(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "requests.csv"
    assert cli.main(["--config", str(EXAMPLE), "--out", str(out)]) == 0
    assert "(up_peak)" in capsys.readouterr().out
    assert len(out.read_text(encoding="utf-8").splitlines()) == 720  # header + 719 (golden)


def test_the_default_output_is_data_requests_csv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    runtime = _runtime(tmp_path, {"arrival_rate_per_s": 0.1, "duration_s": 60})
    assert cli.main(["--config", str(EXAMPLE), "--runtime", str(runtime)]) == 0
    assert (tmp_path / "data" / "requests.csv").is_file()


def test_two_runs_give_byte_identical_files(tmp_path: Path) -> None:
    first, second = tmp_path / "a.csv", tmp_path / "b.csv"
    assert cli.main(["--config", str(EXAMPLE), "--out", str(first)]) == 0
    assert cli.main(["--config", str(EXAMPLE), "--out", str(second)]) == 0
    assert first.read_bytes() == second.read_bytes()


def test_a_tiny_load_writes_the_header_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "requests.csv"
    runtime = _runtime(tmp_path, {"arrival_rate_per_s": 1e-9, "duration_s": 1})
    assert cli.main(["--config", str(EXAMPLE), "--runtime", str(runtime), "--out", str(out)]) == 0
    assert out.read_bytes() == b"request_id,time_s,src,dst\n"
    assert capsys.readouterr().out.startswith("wrote 0 requests (up_peak)")


def test_a_missing_config_fails_with_an_error_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "requests.csv"
    code = cli.main(["--config", str(tmp_path / "missing.json"), "--out", str(out)])
    err = capsys.readouterr().err.splitlines()
    assert code == 1
    assert err and all(line.startswith("error: ") for line in err)
    assert "missing.json" in err[0]
    assert not out.exists()


def test_every_config_problem_gets_its_own_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    data["building"]["elevators"][1]["id"] = "E1"  # rule 1
    data["building"]["metadata"]["lobby_floor"] = 99  # rule 7
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(data), encoding="utf-8")
    code = cli.main(["--config", str(bad), "--out", str(tmp_path / "r.csv")])
    err = capsys.readouterr().err.splitlines()
    assert code == 1
    assert len(err) >= 2
    assert all(line.startswith("error: ") for line in err)
    assert not (tmp_path / "r.csv").exists()


def test_an_invalid_runtime_file_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    runtime = _runtime(tmp_path, {"profile": "rush_hour"})
    out = tmp_path / "requests.csv"
    code = cli.main(["--config", str(EXAMPLE), "--runtime", str(runtime), "--out", str(out)])
    assert code == 1
    assert capsys.readouterr().err.startswith("error: ")
    assert not out.exists()


def test_a_generation_error_keeps_an_existing_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "requests.csv"
    out.write_bytes(b"old\n")
    code = cli.main(["--config", str(FIXTURES / "no_pairs.config.json"), "--out", str(out)])
    assert code == 1
    assert "no floor pair" in capsys.readouterr().err
    assert out.read_bytes() == b"old\n"


def test_too_many_requests_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    runtime = _runtime(tmp_path, {"arrival_rate_per_s": 1000, "duration_s": 3600})
    out = tmp_path / "requests.csv"
    code = cli.main(["--config", str(EXAMPLE), "--runtime", str(runtime), "--out", str(out)])
    err = capsys.readouterr().err
    assert code == 1
    assert "3,600,000" in err and "1,000,000" in err
    assert not out.exists()


def test_a_write_failure_fails_cleanly(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "requests.csv"
    out.mkdir()  # cannot replace a folder with a file
    code = cli.main(["--config", str(EXAMPLE), "--out", str(out)])
    err = capsys.readouterr().err.splitlines()
    assert code == 1
    assert len(err) == 1 and err[0].startswith("error: cannot write ")
    assert out.is_dir()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["requests.csv"]


def test_missing_config_option_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        cli.main([])
    assert caught.value.code == 2
    assert "--config" in capsys.readouterr().err


def test_python_dash_m_runs_the_command(tmp_path: Path) -> None:
    out = tmp_path / "requests.csv"
    runtime = _runtime(tmp_path, {"arrival_rate_per_s": 0.05, "duration_s": 120})
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    command = [sys.executable, "-m", "assignment_3.generator", "--config", str(EXAMPLE)]
    command += ["--runtime", str(runtime), "--out", str(out)]
    result = subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8", env=env, check=False
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("wrote ")
    assert out.is_file()


def test_a_non_ascii_path_does_not_crash_a_narrow_console(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = io.BytesIO()
    narrow = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", narrow)
    out = tmp_path / "בקשות.csv"
    assert cli.main(["--config", str(EXAMPLE), "--out", str(out)]) == 0
    narrow.flush()
    assert raw.getvalue().startswith(b"wrote ")
    assert out.is_file()


def test_a_stream_without_reconfigure_is_left_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    buffer = io.StringIO()  # StringIO has no reconfigure()
    monkeypatch.setattr(sys, "stdout", buffer)
    assert cli.main(["--config", str(EXAMPLE), "--out", str(tmp_path / "r.csv")]) == 0
    assert buffer.getvalue().startswith("wrote ")


def _narrow_stderr(monkeypatch: pytest.MonkeyPatch) -> io.BytesIO:
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stderr", io.TextIOWrapper(raw, encoding="cp1252", errors="strict"))
    return raw


def test_a_usage_error_with_hebrew_does_not_crash_a_narrow_console(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = _narrow_stderr(monkeypatch)
    with pytest.raises(SystemExit) as caught:
        cli.main(["--config", "x.json", "--בקשות"])
    assert caught.value.code == 2
    sys.stderr.flush()
    assert b"\\u05d1" in raw.getvalue()


def test_an_error_on_a_hebrew_path_does_not_crash_a_narrow_console(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = _narrow_stderr(monkeypatch)
    assert cli.main(["--config", str(tmp_path / "חסר.json")]) == 1
    sys.stderr.flush()
    assert raw.getvalue().startswith(b"error: ")


def test_an_output_under_a_regular_file_fails_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    blocker = tmp_path / "file.txt"
    blocker.write_bytes(b"x")
    code = cli.main(["--config", str(EXAMPLE), "--out", str(blocker / "requests.csv")])
    assert code == 1
    assert capsys.readouterr().err.startswith("error: cannot write ")
    assert blocker.read_bytes() == b"x"
