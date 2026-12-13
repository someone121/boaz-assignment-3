"""Smoke tests of the tkinter layer (T013 canvas, T014 app, T015 panel); they need a Tk root."""

from __future__ import annotations

import tkinter
from pathlib import Path

import pytest
from tests.gui.conftest import car_view, rider, snapshot, waiting

from assignment_3.engine import Direction, DoorState, Snapshot
from assignment_3.gui.canvas_view import CanvasView
from assignment_3.gui.layout import Layout
from assignment_3.gui.theme import DARK
from assignment_3.gui.view_model import ViewState, frame_view, not_served_floors
from assignment_3.model import SimulationConfig, load_simulation_config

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
