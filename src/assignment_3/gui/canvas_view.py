"""The building canvas: a static night scene and dynamic items moved each frame (R4, 007).

``draw_static`` draws the sky, the skyline, the shafts, the floors, the car ids and the not-served
marks once per run and on every resize or rebuild. ``paint`` copies a ``FrameView`` onto the
canvas: each car's items and each floor's waiting figures are created once (after a static
redraw) and then only moved, reconfigured or hidden, so a frame never creates new items.

A cabin is a lit doorway with the riders' figures, covered by two door leaves that show the
engine's door state, next to the direction and the number of persons, above two capacity bars.
"""

from __future__ import annotations

import tkinter

from assignment_3.engine import Direction, DoorState
from assignment_3.model import SimulationConfig

from .layout import SHAFT_PAD, STOP_REACH, Layout, cabin_parts, figure_slots
from .scene import build_scene
from .theme import Theme, shade
from .view_model import MAX_MARKERS, CarView, FloorView, FrameView, not_served_floors

__all__ = ["CanvasView"]

_FONT = "Segoe UI"
_LEAF_COVER = {
    DoorState.CLOSED: 1.0,
    DoorState.OPENING: 0.5,
    DoorState.CLOSING: 0.5,
    DoorState.OPEN: 0.15,
}
"""The part of the doorway that the two door leaves cover, per door state."""

_LEAF_SHADE = 0.4
_MAX_RIDERS = 4
_RIDER_STEP = 0.56
_STOP_GAP = 4.0
_STOP_WIDTH = STOP_REACH - _STOP_GAP - 1.0
_DOT_RADIUS = 3.0


def _font(pixels: float, weight: str = "normal") -> tuple[str, int, str]:
    """Return a Tk font whose size is given in pixels (at least 6)."""
    return (_FONT, -max(6, round(pixels)), weight)


class _Figure:
    """One passenger: a head and a body, or only the head as a dot."""

    def __init__(self, canvas: tkinter.Canvas, colour: str) -> None:
        tag = CanvasView.DYNAMIC_TAG
        self._canvas = canvas
        self.head = canvas.create_oval(
            0, 0, 0, 0, fill=colour, outline="", state="hidden", tags=tag
        )
        self._body = canvas.create_polygon(
            0, 0, 0, 0, 0, 0, fill=colour, outline="", state="hidden", tags=tag
        )

    def stand(self, x: float, foot: float, height: float, colour: str | None = None) -> None:
        """Show the figure standing at ``(x, foot)``, optionally in a new colour."""
        canvas, radius, half = self._canvas, height * 0.19, height * 0.23
        canvas.coords(self.head, x - radius, foot - height, x + radius, foot - height + 2 * radius)
        shoulder, neck = foot - height * 0.42, foot - height * 0.57
        canvas.coords(
            self._body,
            *(x - half, foot, x - half, shoulder, x - half * 0.5, neck),
            *(x + half * 0.5, neck, x + half, shoulder, x + half, foot),
        )
        canvas.itemconfigure(self._body, state="normal")
        canvas.itemconfigure(self.head, state="normal")
        if colour is not None:
            canvas.itemconfigure(self.head, fill=colour)
            canvas.itemconfigure(self._body, fill=colour)

    def dot(self, x: float, y: float, radius: float, colour: str) -> None:
        """Show only a dot at ``(x, y)``."""
        self._canvas.coords(self.head, x - radius, y - radius, x + radius, y + radius)
        self._canvas.itemconfigure(self.head, fill=colour, state="normal")
        self._canvas.itemconfigure(self._body, state="hidden")

    def hide(self) -> None:
        """Hide the figure."""
        self._canvas.itemconfigure(self.head, state="hidden")
        self._canvas.itemconfigure(self._body, state="hidden")


class _CarItems:
    """The canvas item ids of one car, created back to front."""

    def __init__(self, canvas: tkinter.Canvas, theme: Theme, stops: int) -> None:
        tag = CanvasView.DYNAMIC_TAG

        def box(fill: str = "") -> int:
            return canvas.create_rectangle(0, 0, 0, 0, fill=fill, outline="", tags=tag)

        self.body = box()
        self.doorway = box(theme.door)
        self.riders = [_Figure(canvas, theme.ink) for _ in range(_MAX_RIDERS)]
        self.leaves = (box(), box())
        self.arrow = canvas.create_polygon(0, 0, 0, 0, 0, 0, fill=theme.ink, tags=tag)
        self.count = canvas.create_text(0, 0, fill=theme.ink, tags=tag)
        self.tracks = (box(theme.ink), box(theme.ink))
        self.bars = (box(theme.text), box(theme.warning))
        self.stops = [
            canvas.create_polygon(0, 0, 0, 0, 0, 0, state="hidden", tags=tag) for _ in range(stops)
        ]


class _FloorItems:
    """The canvas items of one floor's waiting passengers."""

    def __init__(self, canvas: tkinter.Canvas, theme: Theme, layout: Layout) -> None:
        tag = CanvasView.DYNAMIC_TAG
        self.figures = [_Figure(canvas, theme.text) for _ in range(MAX_MARKERS)]
        size = min(13.0, layout.band_height * 0.6)
        self.total = canvas.create_text(
            0,
            0,
            anchor="w",
            fill=theme.text,
            font=_font(size, "bold"),
            state="hidden",
            tags=tag,
        )
        self.overflow = canvas.create_text(
            0, 0, anchor="w", fill=theme.text, font=_font(size * 0.85), state="hidden", tags=tag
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
        self._shown: dict[int, FloorView | None] = {}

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
        self._shown.clear()
        self._layout = layout
        self._theme = theme
        self.canvas.configure(background=theme.background)
        self._draw_scene(layout, theme)
        self._draw_shafts(layout, config, theme)
        self._draw_floors(layout, theme)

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
                self._floors[floor] = _FloorItems(self.canvas, theme, layout)
        for car in frame.cars:
            items = self._cars.get(car.elevator_id)
            if items is not None:
                self._paint_car(items, car, theme)
        waiting = {view.floor: view for view in frame.floors}
        for floor, items in self._floors.items():
            view = waiting.get(floor)
            if floor not in self._shown or self._shown[floor] != view:
                self._paint_floor(items, view, layout.floor_y(floor), layout)
                self._shown[floor] = view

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

    def door_leaves(self, elevator_id: str) -> tuple[int, int]:
        """Return the canvas ids of a car's left and right door leaf."""
        return self._cars[elevator_id].leaves

    def count_text(self, elevator_id: str) -> int:
        """Return the canvas id of a car's person count."""
        return self._cars[elevator_id].count

    def rider_figures(self, elevator_id: str) -> tuple[int, ...]:
        """Return the canvas ids of the heads of a car's rider figures."""
        return tuple(figure.head for figure in self._cars[elevator_id].riders)

    def waiting_figures(self, floor: int) -> tuple[int, ...]:
        """Return the canvas ids of the heads (or dots) of a floor's waiting figures."""
        return tuple(figure.head for figure in self._floors[floor].figures)

    def waiting_text(self, floor: int) -> int:
        """Return the canvas id of a floor's total of waiting passengers."""
        return self._floors[floor].total

    def _draw_scene(self, layout: Layout, theme: Theme) -> None:
        """Draw the sky, the stars and the skyline behind everything else."""
        canvas, tag = self.canvas, self.STATIC_TAG
        scene = build_scene(layout.width, layout.height, len(theme.sky))
        for (y0, y1), colour in zip(scene.bands, theme.sky, strict=True):
            canvas.create_rectangle(0, y0, layout.width, y1, fill=colour, outline="", tags=tag)
        for index, (x, y) in enumerate(scene.stars):
            size = 1 + (index % 5 == 0)
            canvas.create_rectangle(
                x, y, x + size, y + size, fill=theme.muted, outline="", tags=tag
            )
        for rect in scene.buildings:
            canvas.create_rectangle(*rect, fill=theme.skyline, outline="", tags=tag)
        for rect in scene.windows:
            x0, _, x1, _ = rect
            if x0 < layout.waiting_span[0]:
                continue  # keep the floor labels clear
            free = any(left <= x0 and x1 <= right for left, right in layout.free_spans)
            colour = theme.bright_window if free else theme.lit_window
            canvas.create_rectangle(*rect, fill=colour, outline="", tags=tag)

    def _draw_floors(self, layout: Layout, theme: Theme) -> None:
        """Draw one slab and one label per building floor."""
        left = layout.waiting_span[0] - 2
        font = _font(min(12.0, layout.band_height * 0.62))
        for floor in layout.floors:
            y = layout.floor_y(floor)
            line_y = y + layout.band_height / 2
            self.canvas.create_line(
                left, line_y, layout.width, line_y, fill=theme.floor_line, tags=self.STATIC_TAG
            )
            self.canvas.create_text(
                layout.label_x,
                y,
                anchor="e",
                text=str(floor),
                fill=theme.muted,
                font=font,
                tags=self.STATIC_TAG,
            )

    def _draw_shafts(self, layout: Layout, config: SimulationConfig, theme: Theme) -> None:
        """Draw each shaft with its car id and a slanted mark on every floor it skips."""
        half = layout.band_height / 2
        top = layout.floor_y(layout.floors.highest) - half
        bottom = layout.floor_y(layout.floors.lowest) + half
        for index, (car_id, missing) in enumerate(not_served_floors(config)):
            x0, _, x1, _ = layout.car_rect(index, float(layout.floors.lowest))
            self.canvas.create_rectangle(
                x0 - SHAFT_PAD,
                top,
                x1 + SHAFT_PAD,
                bottom,
                fill=theme.shaft,
                outline=theme.floor_line,
                tags=self.STATIC_TAG,
            )
            self.canvas.create_text(
                (x0 + x1) / 2,
                layout.header / 2,
                text=car_id,
                fill=theme.car_colours[index],
                font=_font(layout.header * 0.5, "bold"),
                tags=self.STATIC_TAG,
            )
            for floor in missing:
                y = layout.floor_y(floor)
                self.canvas.create_line(
                    x0 + (x1 - x0) * 0.2,
                    y + half * 0.6,
                    x1 - (x1 - x0) * 0.2,
                    y - half * 0.6,
                    fill=theme.not_served,
                    tags=(self.STATIC_TAG, self.NOT_SERVED_TAG),
                )

    def _paint_car(self, items: _CarItems, car: CarView, theme: Theme) -> None:
        """Move and reconfigure one car's items."""
        canvas = self.canvas
        parts = cabin_parts(car.x0, car.y_top, car.x1, car.y_bottom)
        canvas.coords(items.body, car.x0, car.y_top, car.x1, car.y_bottom)
        canvas.itemconfigure(items.body, fill=car.colour)
        self._paint_doorway(items, car, parts.doorway)
        self._paint_arrow(items.arrow, car.direction, parts.info_x, parts.arrow_y, car)
        canvas.coords(items.count, parts.info_x, parts.count_y)
        size = min(13.0, (car.y_bottom - car.y_top) * 0.4)
        canvas.itemconfigure(items.count, text=str(car.persons), font=_font(size, "bold"))
        left, right = parts.doorway[0], car.x1 - (parts.doorway[0] - car.x0)
        fractions = (car.persons_fraction, car.load_fraction)
        for track, bar, y, fraction in zip(
            items.tracks, items.bars, (parts.persons_y, parts.load_y), fractions, strict=True
        ):
            canvas.coords(track, left, y, right, y + parts.bar)
            canvas.coords(bar, left, y, left + (right - left) * fraction, y + parts.bar)
        for index, stop in enumerate(items.stops):
            if index < len(car.stop_ys):
                x, y = car.x1 + _STOP_GAP, car.stop_ys[index]
                canvas.coords(
                    stop,
                    x,
                    y,
                    x + _STOP_WIDTH,
                    y - _STOP_WIDTH / 2,
                    x + _STOP_WIDTH,
                    y + _STOP_WIDTH / 2,
                )
                canvas.itemconfigure(stop, fill=car.colour, state="normal")
            else:
                canvas.itemconfigure(stop, state="hidden")

    def _paint_doorway(
        self, items: _CarItems, car: CarView, doorway: tuple[float, float, float, float]
    ) -> None:
        """Draw the lit doorway, the riders that fit and the two door leaves."""
        canvas = self.canvas
        x0, y0, x1, y1 = doorway
        canvas.coords(items.doorway, x0, y0, x1, y1)
        height = min(22.0, (y1 - y0) * 0.92)
        slots = figure_slots(x0, x1, max(1.0, height * _RIDER_STEP), min(car.persons, _MAX_RIDERS))
        for index, figure in enumerate(items.riders):
            if index < len(slots):
                figure.stand(slots[index], y1, height)
            else:
                figure.hide()
        cover = (x1 - x0) / 2 * _LEAF_COVER[car.door]
        left, right = items.leaves
        canvas.coords(left, x0, y0, x0 + cover, y1)
        canvas.coords(right, x1 - cover, y0, x1, y1)
        for leaf in items.leaves:
            canvas.itemconfigure(leaf, fill=shade(car.colour, _LEAF_SHADE), outline=car.colour)

    def _paint_arrow(
        self, arrow: int, direction: Direction, x: float, y: float, car: CarView
    ) -> None:
        """Point the arrow up or down, or hide it for a car without a direction."""
        if direction is Direction.NONE:
            self.canvas.itemconfigure(arrow, state="hidden")
            return
        size = min(5.0, (car.y_bottom - car.y_top) * 0.16)
        tip = -size if direction is Direction.UP else size
        self.canvas.coords(arrow, x, y + tip, x - size, y - tip * 0.6, x + size, y - tip * 0.6)
        self.canvas.itemconfigure(arrow, state="normal")

    def _paint_floor(
        self, items: _FloorItems, view: FloorView | None, y: float, layout: Layout
    ) -> None:
        """Show a floor's waiting figures, their number and ``+N``, or hide them."""
        canvas = self.canvas
        colours = view.markers if view is not None else ()
        foot = y + layout.band_height / 2 - 1
        radius = min(_DOT_RADIUS, layout.figure_step * 0.35, layout.band_height * 0.3)
        for index, figure in enumerate(items.figures):
            if index >= len(colours):
                figure.hide()
            elif layout.shows_figures:
                figure.stand(layout.waiting_x(index), foot, layout.figure_height, colours[index])
            else:
                figure.dot(layout.waiting_x(index), y, radius, colours[index])
        if view is not None:
            canvas.coords(items.total, layout.waiting_span[0], y)
            canvas.itemconfigure(items.total, text=str(view.waiting), state="normal")
        else:
            canvas.itemconfigure(items.total, state="hidden")
        if view is not None and view.overflow > 0:
            canvas.coords(items.overflow, layout.overflow_x, y)
            canvas.itemconfigure(items.overflow, text=f"+{view.overflow}", state="normal")
        else:
            canvas.itemconfigure(items.overflow, state="hidden")
