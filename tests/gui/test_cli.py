"""The GUI command line (T011; FR-001 to FR-003; contracts/gui-cli.md). No Tk is needed."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from assignment_3.gui import cli
from assignment_3.gui.cli import main
from assignment_3.gui.messages import UiMessage
from assignment_3.gui.session import CommandResult, RunSession

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_CONFIG = ROOT / "contracts" / "example.config.json"
EXAMPLE_REQUESTS = ROOT / "tests" / "dispatch" / "fixtures" / "example.requests.csv"


EXPECTED_BAD_LINES = """error: Request file refused
  File: PATH
  line 2 (ZZ1): no elevator stops at floor 99
  line 3 (ZZ2): time_s 'xyz' is not a number"""


class Recorder:
    """A launcher that keeps the sessions it receives."""

    def __init__(self) -> None:
        self.sessions: list[RunSession] = []

    def __call__(self, session: RunSession) -> None:
        self.sessions.append(session)


def _raising(error: Exception) -> Callable[[RunSession], None]:
    """A launcher that raises ``error``."""

    def launch(session: RunSession) -> None:
        raise error

    return launch


def test_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--help"])
    assert stop.value.code == 0
    out = capsys.readouterr().out
    assert "--config" in out
    assert "--requests" in out
    assert "--runtime" in out


def test_unknown_option_exits_two() -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--bogus"])
    assert stop.value.code == 2


def test_no_arguments_opens_the_demo_building() -> None:
    launcher = Recorder()
    assert main([], launch=launcher) == 0
    assert len(launcher.sessions) == 1
    assert launcher.sessions[0].cars.count == 3


def test_example_files_open_normally() -> None:
    launcher = Recorder()
    argv = ["--config", str(EXAMPLE_CONFIG), "--requests", str(EXAMPLE_REQUESTS)]
    assert main(argv, launch=launcher) == 0
    assert len(launcher.sessions) == 1
    assert launcher.sessions[0].source.requests_path == EXAMPLE_REQUESTS


def _watch_close(
    session: RunSession, calls: list[str], result: CommandResult | None = None
) -> None:
    """Replace ``session.close`` by a function that records the call."""
    original = session.close

    def close() -> CommandResult:
        calls.append("close")
        return result if result is not None else original()

    session.close = close  # type: ignore[method-assign]  # test seam on a plain attribute


def test_session_is_closed_after_the_launcher_returns() -> None:
    calls: list[str] = []
    assert main([], launch=lambda session: _watch_close(session, calls)) == 0
    assert calls == ["close"]


def test_failed_close_is_reported_on_stderr_but_keeps_the_exit_code(
    capsys: pytest.CaptureFixture[str],
) -> None:
    failure = CommandResult(ok=False, message=UiMessage("error", "Close failed", ("socket stuck",)))
    calls: list[str] = []
    assert main([], launch=lambda session: _watch_close(session, calls, failure)) == 0
    err = capsys.readouterr().err
    assert "Close failed" in err
    assert "socket stuck" in err


def test_session_is_closed_even_when_the_launcher_fails() -> None:
    calls: list[str] = []

    def launch(session: RunSession) -> None:
        _watch_close(session, calls)
        raise RuntimeError("bug")

    with pytest.raises(RuntimeError):
        main([], launch=launch)
    assert calls == ["close"]


def test_missing_request_file_prints_the_file_and_returns_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "nope.csv"
    launcher = Recorder()
    assert main(["--requests", str(missing)], launch=launcher) == 2
    assert launcher.sessions == []
    assert "nope.csv" in capsys.readouterr().err


def test_invalid_request_file_prints_every_row_problem(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text(
        "request_id,time_s,src,dst\nZZ1,1.0,0,99\nZZ2,xyz,0,1\nZZ3,2.0,0,1\n", encoding="utf-8"
    )
    launcher = Recorder()
    assert main(["--requests", str(bad)], launch=launcher) == 2
    assert launcher.sessions == []
    lines = capsys.readouterr().err.splitlines()
    assert lines == EXPECTED_BAD_LINES.replace("PATH", str(bad)).splitlines()


def test_missing_config_file_prints_the_file_and_returns_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    launcher = Recorder()
    assert main(["--config", str(tmp_path / "ghost.config.json")], launch=launcher) == 2
    assert launcher.sessions == []
    assert "ghost.config.json" in capsys.readouterr().err


def test_unexpected_open_error_is_not_reported_as_bad_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(source: object) -> RunSession:
        raise KeyError("bug")

    monkeypatch.setattr(cli, "open_session", broken)
    launcher = Recorder()
    with pytest.raises(KeyError):
        main([], launch=launcher)
    assert launcher.sessions == []


def test_invalid_config_prints_the_file_and_returns_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "broken.config.json"
    config.write_text(json.dumps({"seed": "x", "building": {}}), encoding="utf-8")
    launcher = Recorder()
    assert main(["--config", str(config)], launch=launcher) == 2
    assert launcher.sessions == []
    assert "broken.config.json" in capsys.readouterr().err


def test_invalid_runtime_prints_the_file_and_returns_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runtime = tmp_path / "rt.json"
    runtime.write_text('{"dispatcher": {"name": "NOPE"}}', encoding="utf-8")
    launcher = Recorder()
    assert main(["--runtime", str(runtime)], launch=launcher) == 2
    assert launcher.sessions == []
    assert "rt.json" in capsys.readouterr().err


def test_fake_tcl_error_returns_three_with_the_hint(capsys: pytest.CaptureFixture[str]) -> None:
    fake = type("TclError", (Exception,), {"__module__": "_tkinter"})
    assert main([], launch=_raising(fake("Can't find a usable init.tcl"))) == 3
    err = capsys.readouterr().err
    assert "init.tcl" in err
    assert "TCL_LIBRARY" in err


def test_real_tcl_error_returns_three(capsys: pytest.CaptureFixture[str]) -> None:
    tkinter = pytest.importorskip("tkinter")
    assert main([], launch=_raising(tkinter.TclError("no display"))) == 3
    assert "TCL_LIBRARY" in capsys.readouterr().err


def test_missing_tkinter_returns_three_with_a_hint(capsys: pytest.CaptureFixture[str]) -> None:
    error = ModuleNotFoundError("No module named 'tkinter'", name="tkinter")
    assert main([], launch=_raising(error)) == 3
    err = capsys.readouterr().err
    assert "tkinter" in err
    assert "not installed" in err


def test_other_import_errors_are_not_swallowed() -> None:
    with pytest.raises(ModuleNotFoundError):
        main([], launch=_raising(ModuleNotFoundError("no", name="elsewhere")))


def test_other_launcher_errors_are_not_swallowed() -> None:
    with pytest.raises(RuntimeError):
        main([], launch=_raising(RuntimeError("bug")))


def test_same_named_error_from_another_module_is_not_a_tk_failure() -> None:
    other = type("TclError", (Exception,), {"__module__": "mylib"})
    with pytest.raises(Exception, match="x") as caught:
        main([], launch=_raising(other("x")))
    assert type(caught.value) is other


def test_python_dash_m_help_exits_zero() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "assignment_3.gui", "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--config" in result.stdout
