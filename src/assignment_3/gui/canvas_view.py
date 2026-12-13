"""The building canvas: a static layer drawn once and dynamic items moved each frame (R4).

``draw_static`` draws the floor lines and labels, the shafts, the car ids and the not-served
marks once per run and on every resize or rebuild. ``paint`` copies a ``FrameView`` onto the
canvas: each car's items and each floor's waiting markers are created once (after a static
redraw) and then only moved, reconfigured or hidden, so a frame never creates new items.
"""

from __future__ import annotations

import tkinter

from assignment_3.engine import Direction, DoorState
from assignment_3.model import SimulationConfig

from .layout import Layout
from .theme import Theme
from .view_model import MAX_MARKERS, CarView, FloorView, FrameView, not_served_floors

__all__ = ["CanvasView"]

_ARROWS = {Direction.UP: "▲", Direction.DOWN: "▼", Direction.NONE: ""}
_OPEN_DOORS = (DoorState.OPEN, DoorState.OPENING, DoorState.CLOSING)
_BAR_HEIGHT_FRACTION = 0.12
_MARKER_RADIUS = 3.0
_STOP_HALF_WIDTH = 4.0


class _CarItems:
    """The canvas item ids of one car."""

    def __init__(self, canvas: tkinter.Canvas, theme: Theme, stops: int) -> None:
        tag = CanvasView.DYNAMIC_TAG
        self.body = canvas.create_rectangle(0, 0, 0, 0, width=2, tags=tag)
        self.door = canvas.create_line(0, 0, 0, 0, width=3, tags=tag)
        self.arrow = canvas.create_text(0, 0, fill=theme.text, tags=tag)
        self.persons_bar = canvas.create_rectangle(
            0, 0, 0, 0, fill=theme.text, outline="", tags=tag
        )
        self.load_bar = canvas.create_rectangle(
            0, 0, 0, 0, fill=theme.warning, outline="", tags=tag
        )
        self.stops = [
            canvas.create_line(0, 0, 0, 0, width=2, state="hidden", tags=tag) for _ in range(stops)
        ]


class _FloorItems:
    """The canvas item ids of one floor's waiting markers."""

    def __init__(self, canvas: tkinter.Canvas, theme: Theme) -> None:
        tag = CanvasView.DYNAMIC_TAG
        self.markers = [
            canvas.create_oval(0, 0, 0, 0, outline="", state="hidden", tags=tag)
            for _ in range(MAX_MARKERS)
        ]
        self.overflow = canvas.create_text(
            0, 0, anchor="w", fill=theme.text, state="hidden", tags=tag
        )


class CanvasView:
    """Draws a building and its run on a ``tkinter.Canvas``.

    Attributes:
        canvas: The canvas drawn on.
    """

    STATIC_TAG = "static"
    DYNAMIC_TAG = "dynamic"
    NOT_SERVED_TAG = "not_served"

    def __init__(self, canvas: tkinter.Canvas) -> None:
        """Create the painter for ``canvas`` (nothing is drawn until ``draw_static``).

        Args:
            canvas: The canvas to draw on.
        """
        self.canvas = canvas
        self._layout: Layout | None = None
        self._theme: Theme | None = None
        self._cars: dict[str, _CarItems] = {}
        self._floors: dict[int, _FloorItems] = {}

    def draw_static(self, layout: Layout, config: SimulationConfig, theme: Theme) -> None:
        """Draw the static layer; replaces any earlier drawing (call on resize and rebuild).

        The dynamic items are dropped too and created again by the next ``paint``.

        Args:
            layout: The canvas geometry.
            config: The building shown.
            theme: The colours.
        """
        self.canvas.delete(self.STATIC_TAG, self.DYNAMIC_TAG)
        self._cars.clear()
        self._floors.clear()
        self._layout = layout
        self._theme = theme
        self.canvas.configure(background=theme.background)
        self._draw_floors(layout, theme)
        self._draw_shafts(layout, config, theme)

    def paint(self, frame: FrameView) -> None:
        """Copy one frame onto the canvas, moving existing items only.

        Args:
            frame: What to draw.

        Raises:
            RuntimeError: If ``draw_static`` was never called.
        """
        if self._layout is None or self._theme is None:
            raise RuntimeError("draw_static must be called before paint")
        layout, theme = self._layout, self._theme
        if not self._floors:
            for car in frame.cars:
                self._cars[car.elevator_id] = _CarItems(self.canvas, theme, len(layout.floors))
            for floor in layout.floors:
                self._floors[floor] = _FloorItems(self.canvas, theme)
        for car in frame.cars:
            items = self._cars.get(car.elevator_id)
            if items is not None:
                self._paint_car(items, car, theme)
        waiting = {view.floor: view for view in frame.floors}
        for floor, items in self._floors.items():
            self._paint_floor(items, waiting.get(floor), layout.floor_y(floor), layout)

    def car_body(self, elevator_id: str) -> int:
        """Return the canvas id of a car's body rectangle.

        Args:
            elevator_id: The car's id.

        Returns:
            The item id.
        """
        return self._cars[elevator_id].body

    def overflow_text(self, floor: int) -> int:
        """Return the canvas id of a floor's ``+N`` text.

        Args:
            floor: A building floor.

        Returns:
            The item id.
        """
        return self._floors[floor].overflow

    def _draw_floors(self, layout: Layout, theme: Theme) -> None:
        """Draw one separator line and one label per building floor."""
        for floor in layout.floors:
            y = layout.floor_y(floor)
            line_y = y + layout.band_height / 2
            self.canvas.create_line(
                0, line_y, layout.width, line_y, fill=theme.floor_line, tags=self.STATIC_TAG
            )
            self.canvas.create_text(
                4, y, anchor="w", text=str(floor), fill=theme.muted, tags=self.STATIC_TAG
            )

    def _draw_shafts(self, layout: Layout, config: SimulationConfig, theme: Theme) -> None:
        """Draw each shaft with its car id and a dashed mark on every floor it skips."""
        top = layout.floor_y(layout.floors.highest) - layout.band_height / 2
        bottom = layout.floor_y(layout.floors.lowest) + layout.band_height / 2
        for index, (car_id, missing) in enumerate(not_served_floors(config)):
            x0, _, x1, _ = layout.car_rect(index, float(layout.floors.lowest))
            self.canvas.create_rectangle(
                x0 - 2, top, x1 + 2, bottom, outline=theme.floor_line, tags=self.STATIC_TAG
            )
            self.canvas.create_text(
                (x0 + x1) / 2,
                top,
                anchor="s",
                text=car_id,
                fill=theme.car_colours[index],
                tags=self.STATIC_TAG,
            )
            for floor in missing:
                y = layout.floor_y(floor)
                self.canvas.create_line(
                    x0,
                    y,
                    x1,
                    y,
                    fill=theme.not_served,
                    dash=(3, 3),
                    tags=(self.STATIC_TAG, self.NOT_SERVED_TAG),
                )

    def _paint_car(self, items: _CarItems, car: CarView, theme: Theme) -> None:
        """Move and reconfigure one car's items."""
        canvas = self.canvas
        canvas.coords(items.body, car.x0, car.y_top, car.x1, car.y_bottom)
        canvas.itemconfigure(items.body, outline=car.colour)
        middle = (car.x0 + car.x1) / 2
        door_open = car.door in _OPEN_DOORS
        canvas.coords(items.door, middle, car.y_top + 2, middle, car.y_bottom - 2)
        canvas.itemconfigure(
            items.door, fill=theme.door if door_open else car.colour, width=6 if door_open else 2
        )
        canvas.coords(items.arrow, middle, (car.y_top + car.y_bottom) / 2)
        canvas.itemconfigure(items.arrow, text=_ARROWS[car.direction])
        bar = max(2.0, (car.y_bottom - car.y_top) * _BAR_HEIGHT_FRACTION)
        width = car.x1 - car.x0
        canvas.coords(
            items.persons_bar,
            car.x0,
            car.y_bottom - 2 * bar,
            car.x0 + width * car.persons_fraction,
            car.y_bottom - bar,
        )
        canvas.coords(
            items.load_bar,
            car.x0,
            car.y_bottom - bar,
            car.x0 + width * car.load_fraction,
            car.y_bottom,
        )
        for index, stop in enumerate(items.stops):
            if index < len(car.stop_ys):
                y = car.stop_ys[index]
                canvas.coords(stop, car.x1 + 2, y, car.x1 + 2 + 2 * _STOP_HALF_WIDTH, y)
                canvas.itemconfigure(stop, fill=car.colour, state="normal")
            else:
                canvas.itemconfigure(stop, state="hidden")

    def _paint_floor(
        self, items: _FloorItems, view: FloorView | None, y: float, layout: Layout
    ) -> None:
        """Show a floor's waiting markers and ``+N``, or hide them."""
        canvas = self.canvas
        marker_y = y + layout.band_height / 4
        step = 2 * _MARKER_RADIUS + 2
        colours = view.markers if view is not None else ()
        for index, marker in enumerate(items.markers):
            if index < len(colours):
                x = 4 + _MARKER_RADIUS + index * step
                canvas.coords(
                    marker,
                    x - _MARKER_RADIUS,
                    marker_y - _MARKER_RADIUS,
                    x + _MARKER_RADIUS,
                    marker_y + _MARKER_RADIUS,
                )
                canvas.itemconfigure(marker, fill=colours[index], state="normal")
            else:
                canvas.itemconfigure(marker, state="hidden")
        if view is not None and view.overflow > 0:
            canvas.coords(items.overflow, 4 + MAX_MARKERS * step, marker_y)
            canvas.itemconfigure(items.overflow, text=f"+{view.overflow}", state="normal")
        else:
            canvas.itemconfigure(items.overflow, state="hidden")
