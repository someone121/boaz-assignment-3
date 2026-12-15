"""Smoke tests of the tkinter layer (T013 canvas, T014 app, T015 panel); they need a Tk root."""

from __future__ import annotations

import tkinter
from pathlib import Path

import pytest
from tests.gui.conftest import EXAMPLE_CONFIG, FakeEngine, car_view, rider, snapshot, waiting

from assignment_3.engine import Direction, DoorState, Snapshot
from assignment_3.gui.app import App
from assignment_3.gui.canvas_view import CanvasView
from assignment_3.gui.cars import CarList
from assignment_3.gui.layout import Layout
from assignment_3.gui.pace import MAX_SPEED, FrameClock
from assignment_3.gui.session import RunSession, RunSource, RunState
from assignment_3.gui.theme import DARK
from assignment_3.gui.view_model import ViewState, frame_view, not_served_floors
from assignment_3.model import SimulationConfig, load_simulation_config, parse_runtime_config

pytestmark = pytest.mark.gui

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "contracts" / "example.config.json"


@pytest.fixture(scope="module")
def config() -> SimulationConfig:
    return load_simulation_config(EXAMPLE)


def _state(config: SimulationConfig) -> ViewState:
    return ViewState(config, "FCFS", "RUNNING", 1.0, "×1")


def _frames(count: int) -> list[Snapshot]:
    """Changing snapshots: cars move, doors and queues change, waiting crowds grow and shrink."""
    snaps = []
    for i in range(count):
        crowd = [waiting(f"R{i}-{k}", src=i % 5, dst=10, elevator_id="E1") for k in range(i % 13)]
        snaps.append(
            snapshot(
                time_s=float(i),
                elevators=[
                    car_view(
                        "E1",
                        position=(i % 20) * 0.5,
                        floor=(i % 20) // 2,
                        direction=Direction.UP if i % 2 else Direction.DOWN,
                        door=DoorState.OPEN if i % 3 == 0 else DoorState.CLOSED,
                        riders=[rider(f"Q{k}") for k in range(i % 4)],
                        queue=list(range(1, 1 + i % 6)),
                    ),
                    car_view("E2", position=10.0 + (i % 7), floor=10, queue=[0] if i % 2 else []),
                ],
                waiting_by_floor={i % 5: crowd},
            )
        )
    return snaps


def _canvas(root: tkinter.Tk) -> tkinter.Canvas:
    canvas = tkinter.Canvas(root, width=900, height=700)
    canvas.pack()
    return canvas


def test_paint_moves_items_and_never_creates_new_ones(
    tk_root: tkinter.Toplevel, config: SimulationConfig
) -> None:
    canvas = _canvas(tk_root)
    layout = Layout.build(900, 700, config.building.floors, 2)
    view = CanvasView(canvas)
    view.draw_static(layout, config, DARK)
    snaps = _frames(50)
    view.paint(frame_view(snaps[0], layout, DARK, _state(config)))
    after_first = len(canvas.find_all())
    for snap in snaps[1:]:
        frame = frame_view(snap, layout, DARK, _state(config))
        view.paint(frame)
        assert len(canvas.find_all()) == after_first
        for car in frame.cars:
            body = view.car_body(car.elevator_id)
            assert canvas.coords(body) == pytest.approx([car.x0, car.y_top, car.x1, car.y_bottom])


def test_not_served_marks_follow_the_config(
    tk_root: tkinter.Toplevel, config: SimulationConfig
) -> None:
    canvas = _canvas(tk_root)
    view = CanvasView(canvas)
    view.draw_static(Layout.build(900, 700, config.building.floors, 2), config, DARK)
    expected = sum(len(floors) for _, floors in not_served_floors(config))
    assert len(canvas.find_withtag(CanvasView.NOT_SERVED_TAG)) == expected == 11


def test_redraw_after_resize_replaces_the_static_items(
    tk_root: tkinter.Toplevel, config: SimulationConfig
) -> None:
    canvas = _canvas(tk_root)
    view = CanvasView(canvas)
    view.draw_static(Layout.build(900, 700, config.building.floors, 2), config, DARK)
    view.paint(
        frame_view(
            _frames(1)[0], Layout.build(900, 700, config.building.floors, 2), DARK, _state(config)
        )
    )
    old = set(canvas.find_withtag(CanvasView.STATIC_TAG))
    total = len(canvas.find_all())
    bigger = Layout.build(1200, 900, config.building.floors, 2)
    view.draw_static(bigger, config, DARK)
    new = set(canvas.find_withtag(CanvasView.STATIC_TAG))
    assert old.isdisjoint(new)
    assert len(new) == len(old)
    view.paint(frame_view(_frames(1)[0], bigger, DARK, _state(config)))
    assert len(canvas.find_all()) == total


def test_waiting_overflow_shows_plus_n(tk_root: tkinter.Toplevel, config: SimulationConfig) -> None:
    canvas = _canvas(tk_root)
    layout = Layout.build(900, 700, config.building.floors, 2)
    view = CanvasView(canvas)
    view.draw_static(layout, config, DARK)
    crowd = [waiting(f"R{k}", src=3, dst=0, elevator_id="E2") for k in range(11)]
    snap = snapshot(elevators=[car_view("E1"), car_view("E2")], waiting_by_floor={3: crowd})
    view.paint(frame_view(snap, layout, DARK, _state(config)))
    assert canvas.itemcget(view.overflow_text(3), "text") == "+3"
    assert canvas.itemcget(view.overflow_text(3), "state") != "hidden"
    view.paint(
        frame_view(
            snapshot(elevators=[car_view("E1"), car_view("E2")]), layout, DARK, _state(config)
        )
    )
    assert canvas.itemcget(view.overflow_text(3), "state") == "hidden"


# --- T014: the window -----------------------------------------------------------------------


class FakeNow:
    """A hand-driven time source for the frame clock."""

    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


def _session() -> tuple[RunSession, FakeEngine]:
    import json

    document = json.loads(Path(EXAMPLE_CONFIG).read_text(encoding="utf-8"))
    cars = CarList.from_document(document)
    engine = FakeEngine(cars.config)
    runtime = parse_runtime_config({})
    return RunSession(RunSource(Path(EXAMPLE_CONFIG)), runtime, cars, engine), engine


def test_loop_advances_by_clock_delta_times_speed_only_while_running(
    tk_root: tkinter.Toplevel,
) -> None:
    session, engine = _session()
    now = FakeNow()
    app = App(tk_root, session, clock=FrameClock(now), theme=DARK)
    try:
        for _ in range(3):
            now.t += 0.05
            app.step()
        assert engine.advance_steps == []
        session.start()
        session.speed.faster()
        now.t += 5.0  # paused time: the first tick after start counts nothing
        app.step()
        assert engine.advance_steps == []
        for delta in (0.02, 0.04, 0.1):
            now.t += delta
            app.step()
        assert engine.advance_steps == pytest.approx([0.04, 0.08, 0.2])
    finally:
        app.close()


def test_closing_cancels_the_loop_and_closes_the_session_once(tk_root: tkinter.Toplevel) -> None:
    session, _ = _session()
    closes: list[int] = []
    original = session.close

    def close() -> object:
        closes.append(1)
        return original()

    session.close = close  # type: ignore[method-assign]
    app = App(tk_root, session, theme=DARK)
    app.schedule()
    assert app.pending is not None
    pending = app.pending
    app.close()
    app.close()
    assert app.pending is None
    assert pending not in tk_root.tk.call("after", "info")
    assert closes == [1]


def test_configure_event_redraws_the_static_layer(tk_root: tkinter.Toplevel) -> None:
    session, _ = _session()
    app = App(tk_root, session, theme=DARK)
    try:
        before = set(app.canvas.find_withtag(CanvasView.STATIC_TAG))
        app.on_configure(_Event(1000, 800))
        after = set(app.canvas.find_withtag(CanvasView.STATIC_TAG))
        assert before and after and before.isdisjoint(after)
        assert (app.layout.width, app.layout.height) == (1000, 800)
    finally:
        app.close()


def test_window_uses_the_dark_theme(tk_root: tkinter.Toplevel) -> None:
    from tkinter import ttk

    session, _ = _session()
    app = App(tk_root, session, theme=DARK)
    try:
        assert app.canvas.cget("background") == DARK.background
        style = ttk.Style(tk_root)
        assert style.lookup(".", "background") == DARK.panel
        assert style.lookup(".", "foreground") == DARK.text
    finally:
        app.close()


def test_session_message_is_shown(tk_root: tkinter.Toplevel) -> None:
    session, engine = _session()
    app = App(tk_root, session, theme=DARK)
    try:
        engine.fail_next("advance", RuntimeError("engine broke"))
        session.start()
        session.clock.restart()
        session.advance(0.1)
        app.step()
        assert "engine broke" in app.message_text()
    finally:
        app.close()


class _Event:
    """A stand-in for a ``<Configure>`` event."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height


# --- T015: pace controls ------------------------------------------------------------------


def test_start_button_runs_the_session_and_reads_pause(tk_root: tkinter.Toplevel) -> None:
    session, _ = _session()
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    try:
        assert app.controls.run_button.cget("text") == "Start"
        app.controls.run_button.invoke()
        assert session.state is RunState.RUNNING
        assert app.controls.run_button.cget("text") == "Pause"
        app.controls.run_button.invoke()
        assert session.state is RunState.PAUSED
        assert app.controls.run_button.cget("text") in ("Start", "Resume")
    finally:
        app.close()


def test_faster_and_slower_update_the_speed_label(tk_root: tkinter.Toplevel) -> None:
    session, _ = _session()
    session.speed.factor = 1.0
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    try:
        assert app.controls.speed_label.cget("text") == "×1"
        app.controls.faster_button.invoke()
        assert session.speed.factor == 2.0
        assert app.controls.speed_label.cget("text") == "×2"
        app.controls.slower_button.invoke()
        app.controls.slower_button.invoke()
        assert app.controls.speed_label.cget("text") == "×1/2"
    finally:
        app.close()


def test_pace_buttons_follow_the_control_states(tk_root: tkinter.Toplevel) -> None:
    session, _ = _session()
    session.speed.factor = MAX_SPEED
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    try:
        assert app.controls.faster_button.instate(["disabled"])
        assert not app.controls.slower_button.instate(["disabled"])
        session.state = RunState.FAILED
        app.step()
        for button in (app.controls.run_button, app.controls.faster_button):
            assert button.instate(["disabled"])
        assert app.controls.slower_button.instate(["disabled"])
    finally:
        app.close()


# --- frame loop robustness (review of T012-T016) ------------------------------------------------


def test_an_error_while_painting_keeps_the_loop_alive_and_shows_a_message(
    tk_root: tkinter.Toplevel, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    session, _ = _session()
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    try:

        def broken(frame: object) -> None:
            raise RuntimeError("paint bug")

        monkeypatch.setattr(app._canvas_view, "paint", broken)
        with caplog.at_level("ERROR", logger="assignment_3.gui.app"):
            app._loop()
        assert app.pending is not None
        assert "Unexpected problem" in app.message_text()
        assert any(r.exc_info for r in caplog.records)
    finally:
        app.close()


def test_close_still_closes_the_session_when_cancelling_fails(
    tk_root: tkinter.Toplevel, monkeypatch: pytest.MonkeyPatch
) -> None:
    session, _ = _session()
    closed: list[bool] = []
    monkeypatch.setattr(session, "close", lambda: closed.append(True))
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    app.schedule()

    def refuse(_id: str) -> None:
        raise tkinter.TclError("gone")

    monkeypatch.setattr(app.root, "after_cancel", refuse)
    with pytest.raises(tkinter.TclError):
        app.close()
    assert closed == [True]
    monkeypatch.undo()
    if app.pending is not None:
        tk_root.after_cancel(app.pending)
