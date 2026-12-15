"""Pure mapping from floors and cars to canvas coordinates (FR-011, research R4).

The layout is display-free: it knows pixels, not Tk. The lowest floor is at the bottom and the
highest at the top. Floors are spaced linearly by floor number, so a fractional position and a gap
in an explicit floor list map to a proportional height. A new canvas size gives a new ``Layout``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from assignment_3.model import Floors

__all__ = ["Layout"]

_MAX_LABEL_MARGIN = 60.0
_LABEL_FRACTION = 0.15
_SIDE_MARGIN = 8.0
_MAX_VERTICAL_MARGIN = 12.0
_VERTICAL_FRACTION = 0.05
_CAR_WIDTH_FRACTION = 0.7
_MAX_CAR_WIDTH = 60.0
_CAR_HEIGHT_FRACTION = 0.9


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
    def _top(self) -> float:
        return min(_MAX_VERTICAL_MARGIN, self.height * _VERTICAL_FRACTION)

    @property
    def band_height(self) -> float:
        """Height in pixels of one floor band."""
        return (self.height - 2 * self._top) / self._levels

    @property
    def _left(self) -> float:
        return min(_MAX_LABEL_MARGIN, self.width * _LABEL_FRACTION)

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
        return self._top + (self.floors.highest - position + 0.5) * self.band_height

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
        offset = (y - self._top) / self.band_height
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
