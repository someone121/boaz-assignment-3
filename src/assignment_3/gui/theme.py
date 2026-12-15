"""Display-free dark theme and WCAG contrast check (FR-012, SC-007, research R8).

This module holds plain colour strings only and never imports tkinter, so the
contrast rules can be tested without a display.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_HEX_COLOUR = re.compile(r"#[0-9a-fA-F]{6}")


@dataclass(frozen=True)
class Theme:
    """Named colours of the window, as ``#rrggbb`` strings.

    Attributes:
        background: Canvas background.
        panel: Control panel background.
        text: Main text colour.
        muted: Secondary text colour.
        floor_line: Floor separator lines (decoration, not text).
        not_served: Marks for floors a car does not stop at.
        door: Door indicator colour.
        warning: Warning message colour.
        error: Error message colour.
        car_colours: One distinct colour per possible car (8 entries).
    """

    background: str
    panel: str
    text: str
    muted: str
    floor_line: str
    not_served: str
    door: str
    warning: str
    error: str
    car_colours: tuple[str, ...]


DARK = Theme(
    background="#14171c",
    panel="#1f242b",
    text="#e8eaed",
    muted="#a3abb5",
    floor_line="#4b535e",
    not_served="#d08770",
    door="#f2d16b",
    warning="#ffb454",
    error="#ff7b7b",
    car_colours=(
        "#4fc3f7",
        "#81c784",
        "#ffb74d",
        "#ba68c8",
        "#f06292",
        "#4db6ac",
        "#dce775",
        "#9fa8da",
    ),
)


def _channel(value: int) -> float:
    """Convert one 0-255 sRGB channel to its linear value.

    Args:
        value: Channel value from 0 to 255.

    Returns:
        The linearised channel in the range 0 to 1.
    """
    c = value / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _luminance(colour: str) -> float:
    """Return the WCAG 2.x relative luminance of a ``#rrggbb`` colour.

    Args:
        colour: Colour as ``#rrggbb``.

    Returns:
        Relative luminance from 0 (black) to 1 (white).

    Raises:
        ValueError: If ``colour`` is not ``#rrggbb``.
    """
    if not _HEX_COLOUR.fullmatch(colour):
        raise ValueError(f"colour must look like '#rrggbb', got {colour!r}")
    r, g, b = (_channel(int(colour[i : i + 2], 16)) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg: str, bg: str) -> float:
    """Return the WCAG 2.x contrast ratio between two colours.

    Args:
        fg: Foreground colour as ``#rrggbb``.
        bg: Background colour as ``#rrggbb``.

    Returns:
        A ratio from 1.0 to 21.0; the order of the arguments does not matter.

    Raises:
        ValueError: If either colour is not ``#rrggbb``.
    """
    a, b = _luminance(fg), _luminance(bg)
    lighter, darker = max(a, b), min(a, b)
    return (lighter + 0.05) / (darker + 0.05)
