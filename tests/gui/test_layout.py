"""Tests for the display-free canvas layout (tasks T005, FR-011, research R4)."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from assignment_3.gui.layout import SHAFT_PAD, STOP_REACH, Layout, cabin_parts, figure_slots
from assignment_3.model import Floors, load_simulation_config

EXAMPLE = Path(__file__).resolve().parents[2] / "contracts" / "example.config.json"


def _example_layout(width: int = 900, height: int = 600) -> Layout:
    building = load_simulation_config(EXAMPLE).building
    return Layout.build(width, height, building.floors, len(building.elevators))


def test_example_building_fits_and_floor_ys_distinct() -> None:
    layout = _example_layout()
    floors = load_simulation_config(EXAMPLE).building.floors
    assert floors.lowest == -2 and floors.highest == 20
    ys = [layout.floor_y(f) for f in floors.values]
    assert len(set(ys)) == len(ys)
    assert all(0 < y < layout.height for y in ys)


def test_lowest_floor_bottom_highest_top() -> None:
    layout = _example_layout()
    assert layout.floor_y(-2) > layout.floor_y(0) > layout.floor_y(20)
    assert layout.floor_y(-2) < layout.height
    assert layout.floor_y(20) > 0


def test_thirty_floors_fit() -> None:
    layout = Layout.build(800, 500, Floors.from_range(0, 29), 3)
    ys = [layout.floor_y(f) for f in range(30)]
    assert len(set(ys)) == 30
    assert min(ys) > 0 and max(ys) < 500


def test_position_y_halfway_between_floors() -> None:
    layout = Layout.build(800, 500, Floors.from_range(0, 10), 2)
    assert layout.position_y(3.0) == pytest.approx(layout.floor_y(3))
    mid = (layout.floor_y(3) + layout.floor_y(4)) / 2
    assert layout.position_y(3.5) == pytest.approx(mid)


def test_position_y_across_gap_in_explicit_list() -> None:
    layout = Layout.build(800, 500, Floors.from_list([0, 1, 5, 6]), 2)
    assert layout.position_y(3.5) == pytest.approx((layout.floor_y(3) + layout.floor_y(4)) / 2)
    assert layout.position_y(5) < layout.position_y(1)


def test_shafts_in_order_and_not_overlapping_for_eight_cars() -> None:
    layout = Layout.build(900, 600, Floors.from_range(0, 9), 8)
    xs = [layout.shaft_x(i) for i in range(8)]
    assert xs == sorted(xs) and len(set(xs)) == 8
    for i in range(7):
        assert layout.car_rect(i, 0)[2] < layout.car_rect(i + 1, 0)[0]
    assert layout.car_rect(7, 0)[2] <= layout.width
    assert layout.car_rect(0, 0)[0] >= 0


def test_shaft_x_rejects_bad_index() -> None:
    layout = Layout.build(900, 600, Floors.from_range(0, 9), 3)
    with pytest.raises(IndexError):
        layout.shaft_x(3)
    with pytest.raises(IndexError):
        layout.shaft_x(-1)


def test_floor_at_returns_band_floor_and_none_outside() -> None:
    layout = Layout.build(800, 500, Floors.from_range(0, 9), 2)
    for floor in range(10):
        y = layout.floor_y(floor)
        assert layout.floor_at(y) == floor
        assert layout.floor_at(y + 0.4) == floor
    assert layout.floor_at(-5) is None
    assert layout.floor_at(layout.height + 5) is None


def test_floor_at_none_on_gap_floor() -> None:
    layout = Layout.build(800, 500, Floors.from_list([0, 1, 5, 6]), 2)
    assert layout.floor_at(layout.floor_y(3)) is None
    assert layout.floor_at(layout.floor_y(5)) == 5


def test_car_at_finds_car_by_rectangle() -> None:
    layout = Layout.build(900, 600, Floors.from_range(0, 9), 3)
    positions = [0.0, 4.5, 9.0]
    for index, position in enumerate(positions):
        x = layout.shaft_x(index)
        y = layout.position_y(position)
        assert layout.car_at(x, y, positions) == index
    assert layout.car_at(layout.shaft_x(0), layout.position_y(5.0), positions) is None
    assert layout.car_at(-10, -10, positions) is None


def test_car_at_ignores_positions_beyond_car_count() -> None:
    layout = Layout.build(900, 600, Floors.from_range(0, 9), 2)
    assert layout.car_at(layout.shaft_x(0), layout.position_y(1), [1.0, 2.0, 3.0]) == 0


def test_new_size_gives_new_layout_old_unchanged() -> None:
    first = _example_layout(900, 600)
    y_before = first.floor_y(0)
    second = Layout.build(1200, 800, first.floors, first.cars)
    assert second is not first and second.height == 800
    assert first.height == 600 and first.floor_y(0) == y_before
    assert second.floor_y(0) != y_before


def test_layout_is_frozen() -> None:
    layout = _example_layout()
    with pytest.raises(dataclasses.FrozenInstanceError):
        layout.width = 1  # type: ignore[misc]


@pytest.mark.parametrize("width,height,cars", [(0, 100, 1), (100, 0, 1), (100, 100, 0)])
def test_invalid_sizes_rejected(width: int, height: int, cars: int) -> None:
    with pytest.raises(ValueError):
        Layout.build(width, height, Floors.from_range(0, 3), cars)


@pytest.mark.parametrize("width,height,cars", [(0, 0, 0), (-1, 5, 1), (5, -1, 1), (5, 5, -2)])
def test_direct_constructor_validates(width: int, height: int, cars: int) -> None:
    with pytest.raises(ValueError):
        Layout(width, height, Floors.from_range(0, 3), cars)


def test_tiny_canvas_car_rect_never_inverted() -> None:
    layout = Layout.build(8, 100, Floors.from_range(0, 9), 8)
    for index in range(8):
        x0, y0, x1, y1 = layout.car_rect(index, 0)
        assert x0 <= x1 and y0 <= y1


def test_floor_at_edges_for_thirty_floors() -> None:
    layout = Layout.build(800, 500, Floors.from_range(0, 29), 2)
    half = 0.49 * layout.band_height
    for floor in range(30):
        y = layout.position_y(floor)
        assert layout.floor_at(y - half) == floor
        assert layout.floor_at(y + half) == floor
    top = layout.floor_y(29) - layout.band_height / 2
    assert layout.floor_at(top) == 29
    bottom = layout.floor_y(0) + layout.band_height / 2
    assert layout.floor_at(bottom) is None


def test_car_at_edges_and_short_positions() -> None:
    layout = Layout.build(900, 600, Floors.from_range(0, 9), 3)
    x0, y0, x1, y1 = layout.car_rect(1, 4.0)
    positions = [0.0, 4.0, 9.0]
    assert layout.car_at(x1 - 0.01, y1 - 0.01, positions) == 1
    assert layout.car_at(x1 + 0.01, (y0 + y1) / 2, positions) is None
    assert layout.car_at((x0 + x1) / 2, y1 + 0.01, positions) is None
    assert layout.car_at(layout.shaft_x(2), layout.position_y(9), [0.0, 4.0]) is None


def test_floor_y_absolute_value() -> None:
    layout = Layout.build(800, 500, Floors.from_range(0, 9), 2)
    assert layout.floor_y(9) == pytest.approx(30 + layout.band_height / 2)  # 6% header


SIZES = [(800, 760, 23, 2), (800, 760, 30, 8), (1600, 1000, 10, 3), (500, 400, 30, 8)]


@pytest.mark.parametrize("width,height,floors,cars", SIZES)
def test_columns_run_label_waiting_shafts_without_overlap(
    width: int, height: int, floors: int, cars: int
) -> None:
    """007 SC-005: labels, waiting figures and shafts each keep to their own column."""
    layout = Layout.build(width, height, Floors.from_range(0, floors - 1), cars)
    x0, x1 = layout.waiting_span
    assert 0 < layout.label_x < x0 < x1 <= layout.car_rect(0, 0)[0]
    assert 0 < layout.header < layout.car_rect(0, floors - 1)[1]
    xs = [layout.waiting_x(i) for i in range(8)]
    assert xs == sorted(xs) and len(set(xs)) == 8
    assert x0 < xs[0] and xs[-1] + layout.figure_step / 2 <= layout.overflow_x < x1


def test_figures_need_a_high_enough_floor() -> None:
    """007 FR-005: low floors show dots instead of figures."""
    roomy = Layout.build(800, 760, Floors.from_range(0, 22), 2)
    flat = Layout.build(800, 300, Floors.from_range(0, 29), 2)
    assert roomy.shows_figures and roomy.figure_height < roomy.band_height
    assert not flat.shows_figures


@pytest.mark.parametrize("width,height,floors,cars", SIZES)
def test_cabin_parts_stay_inside_the_car(width: int, height: int, floors: int, cars: int) -> None:
    """007 FR-004: doorway, bars and count never leave the cabin or cover each other."""
    layout = Layout.build(width, height, Floors.from_range(0, floors - 1), cars)
    x0, y0, x1, y1 = layout.car_rect(cars - 1, 3.4)
    parts = cabin_parts(x0, y0, x1, y1)
    dx0, dy0, dx1, dy1 = parts.doorway
    assert x0 < dx0 < dx1 < parts.info_x < x1
    assert y0 < dy0 < dy1 <= parts.persons_y < parts.load_y < parts.load_y + parts.bar <= y1
    assert y0 < parts.arrow_y < parts.count_y < y1


def test_figure_slots_are_centred_and_limited_by_the_width() -> None:
    """007 edge case: at most as many riders as fit; the count shows the rest."""
    assert figure_slots(10.0, 40.0, 10.0, 0) == ()
    assert figure_slots(10.0, 40.0, 10.0, 1) == (25.0,)
    assert figure_slots(10.0, 40.0, 10.0, 2) == (20.0, 30.0)
    assert figure_slots(10.0, 40.0, 10.0, 9) == (15.0, 25.0, 35.0)
    assert figure_slots(10.0, 14.0, 10.0, 5) == ()


@pytest.mark.parametrize("width,height,floors,cars", SIZES)
def test_free_spans_hold_no_shaft_and_no_stop_mark(
    width: int, height: int, floors: int, cars: int
) -> None:
    """007 SC-003: bright decoration is only allowed where no text or marker is drawn."""
    layout = Layout.build(width, height, Floors.from_range(0, floors - 1), cars)
    for x0, x1 in layout.free_spans:
        assert layout.waiting_span[1] <= x0 < x1 <= width
        for index in range(cars):
            left, _, right, _ = layout.car_rect(index, 0)
            assert x1 <= left - SHAFT_PAD or x0 >= right + STOP_REACH


def test_a_building_with_few_cars_has_free_spans() -> None:
    """Two cars leave room for the lit skyline next to each shaft."""
    layout = Layout.build(800, 760, Floors.from_range(0, 22), 2)
    assert len(layout.free_spans) >= 2
