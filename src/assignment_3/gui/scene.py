"""The fixed night background: sky bands, stars and a distant skyline (007 FR-002).

Display-free: it returns coordinates only. The shapes come from fixed integer arithmetic, never
from a random source, so one canvas size always gives the same scene (constitution II).
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["Rect", "Scene", "build_scene"]

Rect = tuple[float, float, float, float]
"""``(x0, y0, x1, y1)`` in pixels."""

# Building width and height as parts of the canvas, left to right; the last one ends at the edge.
_SKYLINE: tuple[tuple[float, float], ...] = (
    (0.07, 0.34),
    (0.06, 0.52),
    (0.09, 0.27),
    (0.05, 0.61),
    (0.08, 0.40),
    (0.07, 0.22),
    (0.06, 0.48),
    (0.10, 0.31),
    (0.05, 0.57),
    (0.08, 0.25),
    (0.07, 0.44),
    (0.09, 0.36),
    (0.06, 0.63),
    (0.07, 0.29),
)
_WINDOW_W, _WINDOW_H = 4.0, 6.0
_WINDOW_STEP_X, _WINDOW_STEP_Y = 11.0, 16.0
_WINDOW_MARGIN = 6.0
_LIT_ONE_IN = 3
_STARS = 60


@dataclass(frozen=True, slots=True)
class Scene:
    """The background for one canvas size.

    Attributes:
        bands: ``(y0, y1)`` of each sky band, top to bottom.
        buildings: The distant buildings, left to right.
        windows: The lit windows.
        stars: Star positions, above every building.
    """

    bands: tuple[tuple[float, float], ...]
    buildings: tuple[Rect, ...]
    windows: tuple[Rect, ...]
    stars: tuple[tuple[float, float], ...]


def _scramble(value: int) -> int:
    """Return a fixed, well-spread 16-bit number for ``value``."""
    # Multiply and fold twice: one multiplication alone puts the stars on straight lines.
    for factor in (0x9E3779B1, 0x85EBCA77):
        value = value * factor % 2**32
        value ^= value >> 15
    return value >> 16


def _buildings(width: int, height: int) -> tuple[Rect, ...]:
    """Place the skyline side by side over the full width."""
    total = sum(part for part, _ in _SKYLINE)
    edges = [0.0]
    for part, _ in _SKYLINE:
        edges.append(edges[-1] + part / total * width)
    edges[-1] = float(width)
    return tuple(
        (edges[i], height * (1 - tall), edges[i + 1], float(height))
        for i, (_, tall) in enumerate(_SKYLINE)
    )


def _windows(buildings: tuple[Rect, ...]) -> tuple[Rect, ...]:
    """Light about one window in three of every building."""
    lit = []
    for number, (x0, y0, x1, y1) in enumerate(buildings):
        columns = int((x1 - x0 - 2 * _WINDOW_MARGIN) // _WINDOW_STEP_X)
        rows = int((y1 - y0 - 2 * _WINDOW_MARGIN) // _WINDOW_STEP_Y)
        for row in range(rows):
            for column in range(columns):
                if _scramble(number * 7919 + row * 131 + column) % _LIT_ONE_IN == 0:
                    x = x0 + _WINDOW_MARGIN + column * _WINDOW_STEP_X
                    y = y0 + _WINDOW_MARGIN + row * _WINDOW_STEP_Y
                    lit.append((x, y, x + _WINDOW_W, y + _WINDOW_H))
    return tuple(lit)


def build_scene(width: int, height: int, bands: int) -> Scene:
    """Build the background for a canvas size.

    Args:
        width: Canvas width in pixels.
        height: Canvas height in pixels.
        bands: Number of sky bands (one per sky colour).

    Returns:
        The scene; equal arguments give equal scenes.

    Raises:
        ValueError: If an argument is not positive.
    """
    if width <= 0 or height <= 0 or bands <= 0:
        raise ValueError(f"a scene needs positive sizes, got {width}x{height}, {bands} bands")
    buildings = _buildings(width, height)
    roof = min(y0 for _, y0, _, _ in buildings)
    return Scene(
        bands=tuple((height * i / bands, height * (i + 1) / bands) for i in range(bands)),
        buildings=buildings,
        windows=_windows(buildings),
        stars=tuple(
            (_scramble(2 * n + 1) / 2**16 * width, _scramble(2 * n + 2) / 2**16 * roof)
            for n in range(_STARS)
        ),
    )
