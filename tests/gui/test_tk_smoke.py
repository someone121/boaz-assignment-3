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
        session.start()
        with caplog.at_level("ERROR", logger="assignment_3.gui.app"):
            app._loop()
        assert app.pending is not None
        assert "Unexpected problem" in app.message_text()
        assert any(r.exc_info for r in caplog.records)
        assert session.state is RunState.PAUSED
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


# --- T018: live figures, request list and inspector -------------------------------------------


def _scripted_session(*snaps: Snapshot) -> tuple[RunSession, FakeEngine]:
    import json

    document = json.loads(Path(EXAMPLE_CONFIG).read_text(encoding="utf-8"))
    cars = CarList.from_document(document)
    engine = FakeEngine(cars.config, snaps)
    runtime = parse_runtime_config({})
    return RunSession(RunSource(Path(EXAMPLE_CONFIG)), runtime, cars, engine), engine


def _busy_snapshot() -> Snapshot:
    return snapshot(
        time_s=75.0,
        elevators=[
            car_view("E1", position=2.0, floor=2, riders=[rider("R2", src=0, dst=5)]),
            car_view("E2", position=12.0, floor=12),
        ],
        waiting_by_floor={3: [waiting("R5", src=3, dst=0, elevator_id="E2", call_time_s=9.0)]},
        pending_requests=4,
    )


def _centre(app: App, index: int, position: float) -> tuple[float, float]:
    x0, y0, x1, y1 = app.layout.car_rect(index, position)
    return (x0 + x1) / 2, (y0 + y1) / 2


def test_panel_labels_show_the_panel_view(tk_root: tkinter.Toplevel) -> None:
    session, _ = _scripted_session(_busy_snapshot())
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    try:
        frame = app.step()
        figures = app.figures
        assert figures.text("time") == frame.panel.time_text == "01:15"
        assert figures.text("state") == "Paused"
        assert figures.text("method") == str(session.method)
        assert figures.text("waiting") == "1"
        assert figures.text("riding") == "1"
        assert figures.text("pending") == "4"
        assert figures.text("avg_wait") == "—"
    finally:
        app.close()


def test_request_list_has_one_row_per_request_row(tk_root: tkinter.Toplevel) -> None:
    session, _ = _scripted_session(_busy_snapshot())
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    try:
        frame = app.step()
        tree = app.requests.tree
        items = tree.get_children()
        assert len(items) == len(frame.requests) == 2
        assert [tree.item(i, "values")[0] for i in items] == ["R5", "R2"]
        assert tree.item(items[0], "values")[4] == "waiting"
    finally:
        app.close()


def test_clicking_a_car_opens_its_inspector(tk_root: tkinter.Toplevel) -> None:
    session, _ = _scripted_session(_busy_snapshot())
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    try:
        app.step()
        x, y = _centre(app, 1, 12.0)
        app.on_canvas_click(x, y)
        assert session.inspected == "E2"
        assert app.inspector is not None
        assert app.inspector.elevator_id == "E2"
        assert "E2" in app.inspector.text()
    finally:
        app.close()


def test_clicking_another_car_replaces_the_inspector(tk_root: tkinter.Toplevel) -> None:
    session, _ = _scripted_session(_busy_snapshot())
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    try:
        app.step()
        app.on_canvas_click(*_centre(app, 0, 2.0))
        first = app.inspector
        assert first is not None and first.elevator_id == "E1"
        app.on_canvas_click(*_centre(app, 1, 12.0))
        assert session.inspected == "E2"
        assert app.inspector is not None and app.inspector.elevator_id == "E2"
        assert not first.window.winfo_exists()
    finally:
        app.close()


def test_clicking_empty_canvas_keeps_the_choice(tk_root: tkinter.Toplevel) -> None:
    session, _ = _scripted_session(_busy_snapshot())
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    try:
        session.inspect("E1")
        app.step()
        app.on_canvas_click(1.0, 1.0)
        assert session.inspected == "E1"
    finally:
        app.close()


def test_closing_the_inspector_clears_the_choice(tk_root: tkinter.Toplevel) -> None:
    session, _ = _scripted_session(_busy_snapshot())
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    try:
        session.inspect("E1")
        app.step()
        assert app.inspector is not None
        app.inspector.close()
        assert session.inspected is None
        app.step()
        assert app.inspector is None
    finally:
        app.close()


def test_inspector_closes_when_its_car_is_gone(tk_root: tkinter.Toplevel) -> None:
    session, _ = _scripted_session(_busy_snapshot())
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    try:
        session.inspect("E2")
        app.step()
        assert app.inspector is not None
        session.cars = session.cars.remove_last()
        session._drop_missing_inspection()
        app.step()
        assert app.inspector is None
    finally:
        app.close()


# --- T020: manual passengers ----------------------------------------------------------------------


def _demo_app(tk_root: tkinter.Toplevel) -> tuple[App, RunSession]:
    from assignment_3.gui.session import open_session

    session = open_session(RunSource.from_args(None, None, None))
    return App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK), session


def test_passenger_pickers_list_the_building_floors(tk_root: tkinter.Toplevel) -> None:
    app, session = _demo_app(tk_root)
    try:
        floors = [str(f) for f in session.cars.config.building.floors]
        assert list(app.passengers.src_picker.cget("values")) == floors
        assert list(app.passengers.dst_picker.cget("values")) == floors
    finally:
        app.close()


def test_panel_add_passenger_shows_the_new_id(tk_root: tkinter.Toplevel) -> None:
    app, session = _demo_app(tk_root)
    try:
        app.passengers.src_picker.set("3")
        app.passengers.dst_picker.set("9")
        app.passengers.add_button.invoke()
        assert "M1" in app.passengers.result_text()
        assert [w.request_id for w in session.snapshot().waiting_at(3)] == ["M1"]
    finally:
        app.close()


def test_clicking_a_floor_opens_the_passenger_dialog(tk_root: tkinter.Toplevel) -> None:
    app, session = _demo_app(tk_root)
    try:
        app.step()
        app.on_canvas_click(2.0, app.layout.floor_y(3))
        dialog = app.passenger_dialog
        assert dialog is not None
        assert dialog.src == 3
        dialog.dst_picker.set("9")
        dialog.confirm()
        assert not dialog.window.winfo_exists()
        assert app.passenger_dialog is None
        assert [w.request_id for w in session.snapshot().waiting_at(3)] == ["M1"]
    finally:
        app.close()


def test_refused_passenger_dialog_shows_the_reason_and_adds_nothing(
    tk_root: tkinter.Toplevel,
) -> None:
    app, session = _demo_app(tk_root)
    try:
        app.step()
        app.on_canvas_click(2.0, app.layout.floor_y(3))
        dialog = app.passenger_dialog
        assert dialog is not None
        dialog.dst_picker.set("3")
        dialog.confirm()
        assert dialog.window.winfo_exists()
        assert "Passenger refused" in dialog.error_text()
        assert session.snapshot().waiting_at(3) == ()
    finally:
        app.close()


def test_cancelling_the_passenger_dialog_forgets_it(tk_root: tkinter.Toplevel) -> None:
    app, session = _demo_app(tk_root)
    try:
        app.step()
        app.on_canvas_click(2.0, app.layout.floor_y(3))
        dialog = app.passenger_dialog
        assert dialog is not None
        dialog.cancel()
        assert app.passenger_dialog is None
        assert not dialog.window.winfo_exists()
        assert session.snapshot().waiting_at(3) == ()
    finally:
        app.close()


def test_second_floor_click_replaces_the_dialog(tk_root: tkinter.Toplevel) -> None:
    app, _ = _demo_app(tk_root)
    try:
        app.step()
        app.on_canvas_click(2.0, app.layout.floor_y(3))
        first = app.passenger_dialog
        app.on_canvas_click(2.0, app.layout.floor_y(7))
        assert first is not None and not first.window.winfo_exists()
        assert app.passenger_dialog is not None and app.passenger_dialog.src == 7
    finally:
        app.close()


def test_closing_the_app_closes_the_passenger_dialog(tk_root: tkinter.Toplevel) -> None:
    app, _ = _demo_app(tk_root)
    app.step()
    app.on_canvas_click(2.0, app.layout.floor_y(3))
    dialog = app.passenger_dialog
    assert dialog is not None
    app.close()
    assert not dialog.window.winfo_exists()


def test_panel_refusal_is_shown(tk_root: tkinter.Toplevel) -> None:
    app, _ = _demo_app(tk_root)
    try:
        app.passengers.src_picker.set("4")
        app.passengers.dst_picker.set("4")
        app.passengers.add_button.invoke()
        assert "Passenger refused" in app.passengers.result_text()
    finally:
        app.close()


def test_floor_click_in_failed_opens_no_dialog(tk_root: tkinter.Toplevel) -> None:
    app, session = _demo_app(tk_root)
    try:
        session.state = RunState.FAILED
        app.step()
        app.on_canvas_click(2.0, app.layout.floor_y(3))
        assert app.passenger_dialog is None
    finally:
        app.close()


# --- T022: method selector ---------------------------------------------------------------------


class _Asker:
    """Records restart questions and gives a fixed answer."""

    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.asked: list[str] = []

    def __call__(self, title: str, text: str) -> bool:
        self.asked.append(title)
        return self.answer


def _select(app: App, name: str) -> None:
    app.method.picker.set(name)
    app.method.on_selected()


def test_method_picker_lists_the_four_methods(tk_root: tkinter.Toplevel) -> None:
    session, _ = _session()
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK, ask=_Asker(True))
    try:
        assert list(app.method.picker.cget("values")) == [
            "FCFS",
            "SCAN",
            "CostInsertion",
            "Remote",
        ]
        assert app.method.picker.get() == str(session.method)
    finally:
        app.close()


def test_choosing_a_method_at_time_zero_does_not_ask(tk_root: tkinter.Toplevel) -> None:
    session, _ = _session()
    asker = _Asker(False)
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK, ask=asker)
    try:
        _select(app, "FCFS")
        assert asker.asked == []
        assert str(session.method) == "FCFS"
        assert app.figures.text("method") == "FCFS"
    finally:
        app.close()


def test_choosing_after_start_asks_and_no_keeps_the_run(tk_root: tkinter.Toplevel) -> None:
    session, _ = _session()
    asker = _Asker(False)
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK, ask=asker)
    try:
        session.start()
        session.advance(0.1)
        engine = session.engine
        _select(app, "FCFS")
        assert len(asker.asked) == 1
        assert session.engine is engine
        assert app.method.picker.get() == str(session.method) == "CostInsertion"
    finally:
        app.close()


def test_choosing_after_start_and_yes_restarts(tk_root: tkinter.Toplevel) -> None:
    session, _ = _session()
    asker = _Asker(True)
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK, ask=asker)
    try:
        session.start()
        session.advance(0.1)
        _select(app, "SCAN")
        assert len(asker.asked) == 1
        assert str(session.method) == "SCAN"
        assert session.state is RunState.PAUSED
        assert app.figures.text("time") == "00:00"
    finally:
        app.close()


# --- T024: car dialog and car buttons ---------------------------------------------------------


def _demo_app_asking(tk_root: tkinter.Toplevel, answer: bool) -> tuple[App, RunSession, _Asker]:
    from assignment_3.gui.session import open_session

    session = open_session(RunSource.from_args(None, None, None))
    asker = _Asker(answer)
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK, ask=asker)
    return app, session, asker


def test_add_opens_the_dialog_with_the_first_cars_floors(tk_root: tkinter.Toplevel) -> None:
    app, session, _ = _demo_app_asking(tk_root, True)
    try:
        app.cars.add_button.invoke()
        dialog = app.car_dialog
        assert dialog is not None
        assert "E4" in dialog.window.title()
        first = session.cars.config.building.elevators[0]
        ticked = {floor for floor, var in dialog.floor_vars.items() if var.get()}
        assert ticked == set(first.floors)
        assert set(dialog.floor_vars) == set(session.cars.config.building.floors)
    finally:
        app.close()


def test_confirming_the_add_dialog_adds_a_shaft(tk_root: tkinter.Toplevel) -> None:
    app, session, _ = _demo_app_asking(tk_root, True)
    try:
        app.cars.add_button.invoke()
        dialog = app.car_dialog
        assert dialog is not None
        dialog.confirm()
        assert not dialog.window.winfo_exists()
        assert session.cars.count == 4
        assert app.layout.cars == 4
    finally:
        app.close()


def test_unticking_the_starting_floor_shows_rule_3_and_keeps_the_dialog(
    tk_root: tkinter.Toplevel,
) -> None:
    app, session, _ = _demo_app_asking(tk_root, True)
    try:
        app.cars.add_button.invoke()
        dialog = app.car_dialog
        assert dialog is not None
        dialog.floor_vars[0].set(False)
        dialog.confirm()
        assert dialog.window.winfo_exists()
        assert "rule 3" in dialog.error_text()
        assert session.cars.count == 3
    finally:
        app.close()


def test_edit_needs_an_inspected_car_and_edits_it(tk_root: tkinter.Toplevel) -> None:
    app, session, _ = _demo_app_asking(tk_root, True)
    try:
        app.step()
        assert app.cars.edit_button.instate(["disabled"])
        session.inspect("E2")
        app.step()
        assert not app.cars.edit_button.instate(["disabled"])
        app.cars.edit_button.invoke()
        dialog = app.car_dialog
        assert dialog is not None and "E2" in dialog.window.title()
        dialog.floor_vars[15].set(False)
        dialog.confirm()
        served = {e.id: e.floors for e in session.cars.config.building.elevators}
        assert 15 not in served["E2"]
        assert session.cars.edited
    finally:
        app.close()


def test_closing_the_app_closes_the_car_dialog(tk_root: tkinter.Toplevel) -> None:
    app, _, _ = _demo_app_asking(tk_root, True)
    app.cars.add_button.invoke()
    dialog = app.car_dialog
    assert dialog is not None
    app.close()
    assert not dialog.window.winfo_exists()


def test_remove_is_disabled_with_one_car(tk_root: tkinter.Toplevel) -> None:
    app, session, _ = _demo_app_asking(tk_root, True)
    try:
        app.cars.remove_button.invoke()
        app.cars.remove_button.invoke()
        assert session.cars.count == 1
        assert app.cars.remove_button.instate(["disabled"])
    finally:
        app.close()


def test_remove_on_a_started_run_asks_and_no_keeps_the_cars(tk_root: tkinter.Toplevel) -> None:
    app, session, asker = _demo_app_asking(tk_root, False)
    try:
        session.add_passenger(3, 9)
        session.start()
        session.advance(0.2)
        app.cars.remove_button.invoke()
        assert len(asker.asked) == 1
        assert session.cars.count == 3
    finally:
        app.close()


def test_reset_button_restarts_at_zero(tk_root: tkinter.Toplevel) -> None:
    app, session, _ = _demo_app_asking(tk_root, True)
    try:
        session.start()
        session.advance(0.2)
        app.cars.reset_button.invoke()
        assert session.state is RunState.PAUSED
        assert app.figures.text("time") == "00:00"
    finally:
        app.close()


# --- T026: load requests and save results --------------------------------------------------------


def _file_app(
    tk_root: tkinter.Toplevel, *, open_file: str = "", folder: str = ""
) -> tuple[App, RunSession]:
    from assignment_3.gui.session import open_session

    session = open_session(RunSource(Path(EXAMPLE_CONFIG), None, None))
    app = App(
        tk_root,
        session,
        clock=FrameClock(FakeNow()),
        theme=DARK,
        ask=_Asker(True),
        open_file=lambda: open_file,
        choose_folder=lambda: folder,
    )
    return app, session


def test_load_requests_button_rebuilds_the_run(tk_root: tkinter.Toplevel) -> None:
    from tests.gui.conftest import EXAMPLE_REQUESTS

    app, session = _file_app(tk_root, open_file=str(EXAMPLE_REQUESTS))
    try:
        engine = session.engine
        app.files.load_button.invoke()
        assert session.engine is not engine
        assert session.source.requests_path == Path(EXAMPLE_REQUESTS)
        assert int(app.figures.text("pending")) > 0
    finally:
        app.close()


def test_loading_clears_an_earlier_save_message(tk_root: tkinter.Toplevel, tmp_path: Path) -> None:
    from tests.gui.conftest import EXAMPLE_REQUESTS

    app, _ = _file_app(tk_root, open_file=str(EXAMPLE_REQUESTS), folder=str(tmp_path))
    try:
        app.files.save_button.invoke()
        assert "Saved to" in app.files.result_text()
        app.files.load_button.invoke()
        assert app.files.result_text() == ""
    finally:
        app.close()


def test_save_results_button_writes_the_files_and_shows_the_folder(
    tk_root: tkinter.Toplevel, tmp_path: Path
) -> None:
    app, session = _file_app(tk_root, folder=str(tmp_path))
    try:
        session.add_passenger(0, 5)
        app.files.save_button.invoke()
        names = {p.name for p in tmp_path.iterdir()}
        assert {"output.csv", "failed_requests.csv", "metrics.json"} <= names
        assert str(tmp_path) in app.files.result_text()
    finally:
        app.close()


def test_cancelling_the_file_dialogs_changes_nothing(
    tk_root: tkinter.Toplevel, tmp_path: Path
) -> None:
    app, session = _file_app(tk_root)
    try:
        engine, source = session.engine, session.source
        app.files.load_button.invoke()
        app.files.save_button.invoke()
        assert (session.engine, session.source) == (engine, source)
        assert app.files.result_text() == ""
    finally:
        app.close()


def test_closing_the_app_closes_the_inspector(tk_root: tkinter.Toplevel) -> None:
    session, _ = _scripted_session(_busy_snapshot())
    app = App(tk_root, session, clock=FrameClock(FakeNow()), theme=DARK)
    session.inspect("E1")
    app.step()
    inspector = app.inspector
    assert inspector is not None
    app.close()
    assert not inspector.window.winfo_exists()
