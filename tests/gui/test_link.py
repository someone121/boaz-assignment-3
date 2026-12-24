"""The ESP32 status of the window (feature 009): monitor, session and panel row."""

from __future__ import annotations

import json
import tkinter
from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.dispatch.fake_esp32 import Behaviour, FakeEsp32, answer, close, silent
from tests.gui.conftest import EXAMPLE_CONFIG

from assignment_3.dispatch import FcfsDispatcher, LinkStats, RemoteDispatcher
from assignment_3.gui.app import START_SIZE, App
from assignment_3.gui.cars import CarList
from assignment_3.gui.link import LinkMonitor, LinkStatus
from assignment_3.gui.session import (
    RunSession,
    RunSource,
    build_engine_and_dispatcher,
)
from assignment_3.gui.theme import DARK
from assignment_3.model import DispatcherName, Esp32Params, RuntimeConfig, parse_runtime_config


class ScriptedRemote(RemoteDispatcher):
    """A remote dispatcher whose link state and counters are set by the test."""

    def __init__(self) -> None:
        super().__init__(Esp32Params("127.0.0.1", 1, 1), fallback=FcfsDispatcher())
        self.up = True
        self.calls = 0
        self.answered = 0
        self.last: bool | None = None

    @property
    def last_call_answered(self) -> bool | None:
        return self.last

    @property
    def link_state(self) -> str:  # type: ignore[override]
        return "up" if self.up else "down"

    def stats(self) -> LinkStats:
        return LinkStats(self.calls, self.answered, (), 0, None, None, None)

    def play(self, answered: int = 0, missed: int = 0) -> None:
        self.calls += answered + missed
        self.answered += answered
        if answered or missed:
            self.last = missed == 0

    def play_missed_then_answered(self, missed: int, answered: int) -> None:
        self.play(missed=missed)
        self.play(answered=answered)


@pytest.fixture
def remote() -> ScriptedRemote:
    return ScriptedRemote()


@pytest.fixture
def monitor(remote: ScriptedRemote) -> LinkMonitor:
    monitor = LinkMonitor()
    monitor.restart(remote)
    return monitor


def test_no_status_without_a_remote_dispatcher() -> None:
    monitor = LinkMonitor()
    for dispatcher in (None, FcfsDispatcher()):
        monitor.restart(dispatcher)
        assert monitor.status() is None


def test_connected_without_calls(monitor: LinkMonitor) -> None:
    assert monitor.status() == LinkStatus("connected, no calls yet", warning=False)


@pytest.mark.parametrize(("count", "text"), [(1, "1 answer"), (12, "12 answers")])
def test_connected_and_every_call_answered(
    monitor: LinkMonitor, remote: ScriptedRemote, count: int, text: str
) -> None:
    remote.play(answered=count)
    assert monitor.status() == LinkStatus(f"connected, {text}", warning=False)


def test_unreachable_board(monitor: LinkMonitor, remote: ScriptedRemote) -> None:
    remote.up = False
    expected = LinkStatus("not connected, PC decides", warning=True)
    assert monitor.status() == expected
    remote.play(missed=3)
    assert monitor.status() == expected


def test_disconnected_during_the_run(monitor: LinkMonitor, remote: ScriptedRemote) -> None:
    remote.play(answered=10)
    monitor.status()
    remote.up = False
    remote.play(missed=2)
    assert monitor.status() == LinkStatus("disconnected, 10 of 12 answered", warning=True)


def test_a_silent_board_is_not_shown_as_connected(
    monitor: LinkMonitor, remote: ScriptedRemote
) -> None:
    # Both batches may fall in one frame: the status must not depend on how often it is read.
    remote.play(answered=10)
    remote.play(missed=2)
    silent_board = LinkStatus("no valid answer, 10 of 12 answered", warning=True)
    assert monitor.status() == silent_board
    assert monitor.status() == silent_board


def test_a_board_that_answers_again_is_connected(
    monitor: LinkMonitor, remote: ScriptedRemote
) -> None:
    remote.play_missed_then_answered(missed=2, answered=10)
    assert monitor.status() == LinkStatus("connected, 10 of 12 answered", warning=False)


def test_restart_counts_from_zero(monitor: LinkMonitor, remote: ScriptedRemote) -> None:
    remote.play(answered=4, missed=1)
    monitor.status()
    remote.play(missed=1)
    monitor.status()
    remote.last = None  # what ``configure`` does at the start of a run
    monitor.restart(remote)
    assert monitor.status() == LinkStatus("connected, no calls yet", warning=False)
    remote.play(answered=2)
    assert monitor.status() == LinkStatus("connected, 2 answers", warning=False)


# --- the session, with the real dispatcher and a stand-in board ---------------------------------


@pytest.fixture
def board() -> Iterator[FakeEsp32]:
    with FakeEsp32(default=answer("E1")) as server:
        yield server


def _runtime(port: int, method: str = "Remote") -> RuntimeConfig:
    return parse_runtime_config(
        {
            "dispatcher": {"name": method},
            "esp32": {"host": "127.0.0.1", "port": port, "timeout_ms": 200},
        }
    )


def _session(runtime: RuntimeConfig) -> RunSession:
    source = RunSource(Path(EXAMPLE_CONFIG))
    cars = CarList.from_document(json.loads(EXAMPLE_CONFIG.read_text(encoding="utf-8")))
    built = build_engine_and_dispatcher(source, cars, runtime.dispatcher.name, runtime)
    return RunSession(source, runtime, cars, built.engine, built.dispatcher)


def _call(session: RunSession, count: int = 1) -> None:
    """Add passengers and advance, so every call is assigned."""
    for _ in range(count):
        assert session.add_passenger(0, 5).ok
    if session.state.value == "PAUSED":
        assert session.start().ok
    assert session.advance(0.05).ok


def _text(session: RunSession) -> str:
    status = session.link_status()
    assert status is not None
    return status.text


def test_session_counts_the_boards_answers(board: FakeEsp32) -> None:
    session = _session(_runtime(board.port))
    assert _text(session) == "connected, no calls yet"
    _call(session, 3)
    assert _text(session) == "connected, 3 answers"
    assert board.requests_seen == 3
    assert session.reset().ok
    assert _text(session) == "connected, no calls yet"
    session.close()


def test_session_without_a_board(free_port: int) -> None:
    session = _session(_runtime(free_port))
    _call(session)
    status = session.link_status()
    assert status == LinkStatus("not connected, PC decides", warning=True)
    session.close()


@pytest.mark.parametrize(
    ("failure", "text"),
    [
        (close(), "disconnected, 1 of 2 answered"),
        (silent(), "no valid answer, 1 of 2 answered"),
    ],
)
def test_session_when_the_board_fails(failure: Behaviour, text: str) -> None:
    with FakeEsp32([answer("E1"), failure]) as server:
        session = _session(_runtime(server.port))
        _call(session)
        assert _text(session) == "connected, 1 answer"
        _call(session)
        assert _text(session) == text
        session.close()


def test_changing_the_method_starts_or_ends_the_status(board: FakeEsp32) -> None:
    session = _session(_runtime(board.port, "FCFS"))
    assert session.link_status() is None
    assert session.choose_method(DispatcherName.REMOTE, confirmed=True).ok
    _call(session)
    assert _text(session) == "connected, 1 answer"
    assert session.choose_method(DispatcherName.SCAN, confirmed=True).ok
    assert session.link_status() is None
    session.close()


@pytest.fixture
def free_port() -> int:
    """A port nobody listens on."""
    with FakeEsp32() as server:
        port = server.port
    return port


# --- the panel ------------------------------------------------------------------------------------


@pytest.mark.gui
def test_the_panel_shows_the_row_only_with_remote(
    tk_root: tkinter.Toplevel, board: FakeEsp32
) -> None:
    session = _session(_runtime(board.port, "FCFS"))
    app = App(tk_root, session, theme=DARK)
    try:
        assert app.figures.link_text() == ""
        assert session.choose_method(DispatcherName.REMOTE).ok
        app.refresh()
        assert app.figures.link_text() == "connected, no calls yet"
        _call(session)
        app.refresh()
        assert app.figures.link_text() == "connected, 1 answer"
        assert session.choose_method(DispatcherName.FCFS, confirmed=True).ok
        app.refresh()
        assert app.figures.link_text() == ""
    finally:
        app.close()


@pytest.mark.gui
def test_the_row_uses_the_warning_colour_and_keeps_the_controls_visible(
    tk_root: tkinter.Toplevel, free_port: int
) -> None:
    session = _session(_runtime(free_port))
    tk_root.geometry(f"{START_SIZE[0]}x{START_SIZE[1]}")
    app = App(tk_root, session, theme=DARK)
    try:
        assert app.last_frame is not None
        assert app.figures.link_text() == "not connected, PC decides"
        assert app.figures.link_style() == "Warning.TLabel"
        app.figures.update(app.last_frame.panel)
        tk_root.update_idletasks()
        width = app.panel.winfo_reqwidth()
        longest = LinkStatus("no valid answer, 1000 of 1200 answered", warning=True)
        app.figures.update(app.last_frame.panel, longest)
        tk_root.update_idletasks()
        assert app.panel.winfo_reqwidth() == width  # the row never widens the panel
        assert app.panel.winfo_reqheight() <= START_SIZE[1]
    finally:
        app.close()
