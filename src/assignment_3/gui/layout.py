"""Pure mapping from floors and cars to canvas coordinates (FR-011, research R4).

The layout is display-free: it knows pixels, not Tk. The lowest floor is at the bottom and the
highest at the top. Floors are spaced linearly by floor number, so a fractional position and a gap
in an explicit floor list map to a proportional height. A new canvas size gives a new ``Layout``.

From left to right: the floor labels, the waiting passengers, then one shaft per car. The header
above the highest floor holds the car ids.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from assignment_3.model import Floors

__all__ = [
    "MAX_FIGURES",
    "SHAFT_PAD",
    "STOP_REACH",
    "CabinParts",
    "Layout",
    "cabin_parts",
    "figure_slots",
]

SHAFT_PAD = 2.0
"""The shaft is this much wider than the car on each side."""

STOP_REACH = 12.0
"""Planned-stop marks end at most this far right of the car."""

MAX_FIGURES = 8
"""Waiting figures that fit next to each other on one floor."""

_MAX_LEFT = 190.0
_LEFT_FRACTION = 0.26
_MAX_LABEL_X = 34.0
_LABEL_FRACTION = 0.07
_LABEL_GAP = 10.0
_COUNT_WIDTH_FRACTION = 0.17
_OVERFLOW_WIDTH_FRACTION = 0.18
_SIDE_MARGIN = 8.0
_MAX_HEADER = 30.0
_HEADER_FRACTION = 0.06
_MAX_BOTTOM = 12.0
_BOTTOM_FRACTION = 0.03
_CAR_WIDTH_FRACTION = 0.7
_MAX_CAR_WIDTH = 72.0
_CAR_HEIGHT_FRACTION = 0.9
_MAX_FIGURE_HEIGHT = 22.0
_FIGURE_FRACTION = 0.62
_MIN_FIGURE_BAND = 16.0
_MIN_FIGURE_STEP = 8.0
_MAX_FIGURE_STEP = 14.0


@dataclass(frozen=True, slots=True)
class Layout:
    """Canvas geometry for one building and one number of cars.

    Build it with :meth:`build`; rebuild it when the canvas is resized.

    Attributes:
        width: Canvas width in pixels (> 0).
        height: Canvas height in pixels (> 0).
        floors: The floors of the building (the bounds give the vertical scale).
        cars: Number of cars, one shaft each, in config order (>= 1).
    """

    width: int
    height: int
    floors: Floors
    cars: int

    def __post_init__(self) -> None:
        """Reject a non-positive canvas size or car count.

        Raises:
            ValueError: If ``width``, ``height`` or ``cars`` is not positive.
        """
        if self.width <= 0 or self.height <= 0:
            raise ValueError(f"canvas size must be positive, got {self.width}x{self.height}")
        if self.cars < 1:
            raise ValueError(f"a layout needs at least one car, got {self.cars}")

    @classmethod
    def build(cls, width: int, height: int, floors: Floors, cars: int) -> Layout:
        """Create a layout for a canvas size, the building floors and the number of cars.

        Args:
            width: Canvas width in pixels.
            height: Canvas height in pixels.
            floors: Floors of the building.
            cars: Number of cars.

        Returns:
            The new layout.

        Raises:
            ValueError: If ``width``, ``height`` or ``cars`` is not positive.
        """
        return cls(width, height, floors, cars)

    @property
    def _levels(self) -> int:
        return self.floors.highest - self.floors.lowest + 1

    @property
    def header(self) -> float:
        """Height of the strip above the highest floor (car ids)."""
        return min(_MAX_HEADER, self.height * _HEADER_FRACTION)

    @property
    def _bottom(self) -> float:
        return min(_MAX_BOTTOM, self.height * _BOTTOM_FRACTION)

    @property
    def band_height(self) -> float:
        """Height in pixels of one floor band."""
        return (self.height - self.header - self._bottom) / self._levels

    @property
    def _left(self) -> float:
        return min(_MAX_LEFT, self.width * _LEFT_FRACTION)

    @property
    def label_x(self) -> float:
        """Right edge of the floor labels."""
        return min(_MAX_LABEL_X, self.width * _LABEL_FRACTION)

    @property
    def waiting_span(self) -> tuple[float, float]:
        """Left and right edge of the column where passengers wait."""
        gap = min(_LABEL_GAP, self.width * _LABEL_FRACTION / 3)
        return (self.label_x + gap, self._left)

    @property
    def figure_step(self) -> float:
        """Horizontal distance between two waiting figures."""
        x0, x1 = self.waiting_span
        room = (x1 - x0) * (1 - _COUNT_WIDTH_FRACTION - _OVERFLOW_WIDTH_FRACTION)
        return min(_MAX_FIGURE_STEP, room / MAX_FIGURES)

    def waiting_x(self, index: int) -> float:
        """Return the x of the centre of waiting figure ``index`` (left to right).

        Args:
            index: ``0 <= index < MAX_FIGURES``.

        Returns:
            The x coordinate in pixels.
        """
        x0, x1 = self.waiting_span
        return x0 + (x1 - x0) * _COUNT_WIDTH_FRACTION + (index + 0.5) * self.figure_step

    @property
    def overflow_x(self) -> float:
        """Left edge of the ``+N`` text, right of the last figure."""
        return self.waiting_x(MAX_FIGURES - 1) + self.figure_step / 2 + 1

    @property
    def free_spans(self) -> tuple[tuple[float, float], ...]:
        """The ``(x0, x1)`` gaps right of each shaft's stop marks where nothing is drawn."""
        lefts = [self.car_rect(i, 0.0)[0] - SHAFT_PAD for i in range(1, self.cars)]
        starts = [self.car_rect(i, 0.0)[2] + STOP_REACH for i in range(self.cars)]
        ends = [*lefts, float(self.width)]
        return tuple((x0, x1) for x0, x1 in zip(starts, ends, strict=True) if x0 < x1)

    @property
    def figure_height(self) -> float:
        """Height in pixels of a passenger figure."""
        return min(_MAX_FIGURE_HEIGHT, self.band_height * _FIGURE_FRACTION)

    @property
    def shows_figures(self) -> bool:
        """Whether floors are big enough for figures; otherwise dots are drawn."""
        return self.band_height >= _MIN_FIGURE_BAND and self.figure_step >= _MIN_FIGURE_STEP

    @property
    def _column_width(self) -> float:
        return max(1.0, (self.width - self._left - _SIDE_MARGIN) / self.cars)

    def floor_y(self, floor: int) -> float:
        """Return the y of the centre line of ``floor`` (the lowest floor is at the bottom).

        Args:
            floor: A floor number; it need not be a floor of the building.

        Returns:
            The y coordinate in pixels.
        """
        return self.position_y(float(floor))

    def position_y(self, position: float) -> float:
        """Return the y of a (fractional) car position, linear in the floor number.

        Args:
            position: Position in floors, for example 3.5 between floors 3 and 4.

        Returns:
            The y coordinate in pixels.
        """
        return self.header + (self.floors.highest - position + 0.5) * self.band_height

    def shaft_x(self, index: int) -> float:
        """Return the x of the centre of shaft ``index`` (config order, left to right).

        Args:
            index: Car index, ``0 <= index < cars``.

        Returns:
            The x coordinate in pixels.

        Raises:
            IndexError: If ``index`` is outside ``0..cars-1``.
        """
        if not 0 <= index < self.cars:
            raise IndexError(f"car index {index} out of range for {self.cars} cars")
        return self._left + (index + 0.5) * self._column_width

    def car_rect(self, index: int, position: float) -> tuple[float, float, float, float]:
        """Return the drawn rectangle of a car as ``(x0, y0, x1, y1)``.

        Args:
            index: Car index.
            position: Car position in floors.

        Returns:
            The left, top, right and bottom pixel edges.

        Raises:
            IndexError: If ``index`` is outside ``0..cars-1``.
        """
        half_w = min(_MAX_CAR_WIDTH, self._column_width * _CAR_WIDTH_FRACTION) / 2
        half_h = self.band_height * _CAR_HEIGHT_FRACTION / 2
        x = self.shaft_x(index)
        y = self.position_y(position)
        return (x - half_w, y - half_h, x + half_w, y + half_h)

    def floor_at(self, y: float) -> int | None:
        """Return the building floor whose band contains ``y``.

        Args:
            y: A canvas y coordinate.

        Returns:
            The floor, or ``None`` outside the floor bands or on a floor the building lacks.
        """
        offset = (y - self.header) / self.band_height
        if offset < 0 or offset >= self._levels:
            return None
        floor = self.floors.highest - math.floor(offset)
        return floor if floor in self.floors else None

    def car_at(self, x: float, y: float, positions: Sequence[float]) -> int | None:
        """Return the index of the car whose drawn rectangle contains ``(x, y)``.

        Args:
            x: Canvas x coordinate.
            y: Canvas y coordinate.
            positions: Car positions in floors, in config order; extra entries are ignored.

        Returns:
            The car index, or ``None`` if no car is there.
        """
        for index, position in enumerate(positions[: self.cars]):
            x0, y0, x1, y1 = self.car_rect(index, position)
            if x0 <= x <= x1 and y0 <= y <= y1:
                return index
        return None


@dataclass(frozen=True, slots=True)
class CabinParts:
    """Where the parts of one cabin are drawn, inside the car's rectangle.

    Attributes:
        doorway: ``(x0, y0, x1, y1)`` of the opening that the door leaves cover.
        info_x: Centre of the column right of the doorway (direction and count).
        arrow_y: Centre of the direction arrow.
        count_y: Centre of the person count.
        persons_y: Top of the persons bar.
        load_y: Top of the load bar.
        bar: Height of each bar.
    """

    doorway: tuple[float, float, float, float]
    info_x: float
    arrow_y: float
    count_y: float
    persons_y: float
    load_y: float
    bar: float


def cabin_parts(x0: float, y0: float, x1: float, y1: float) -> CabinParts:
    """Divide a car's rectangle into doorway, direction, count and capacity bars.

    Args:
        x0: Left edge of the car.
        y0: Top edge.
        x1: Right edge.
        y1: Bottom edge.

    Returns:
        The parts.
    """
    width, height = x1 - x0, y1 - y0
    pad_x, pad_y = min(3.0, width * 0.08), min(3.0, height * 0.1)
    bar = min(4.0, height * 0.09)
    load_y = y1 - pad_y / 2 - bar
    persons_y = load_y - bar - min(1.0, height * 0.03)
    top, bottom = y0 + pad_y, persons_y - min(1.0, height * 0.03)
    right = x0 + width * 0.66
    return CabinParts(
        doorway=(x0 + pad_x, top, right, bottom),
        info_x=(right + x1) / 2,
        arrow_y=top + (bottom - top) * 0.16,
        count_y=top + (bottom - top) * 0.72,
        persons_y=persons_y,
        load_y=load_y,
        bar=bar,
    )


def figure_slots(x0: float, x1: float, step: float, count: int) -> tuple[float, ...]:
    """Return the centres of the figures that fit side by side, centred in a span.

    Args:
        x0: Left edge of the span.
        x1: Right edge.
        step: Distance between two figures.
        count: How many figures are wanted.

    Returns:
        At most ``count`` x coordinates, left to right.
    """
    shown = max(0, min(count, math.floor((x1 - x0) / step)))
    start = (x0 + x1) / 2 - (shown - 1) * step / 2
    return tuple(start + index * step for index in range(shown))
