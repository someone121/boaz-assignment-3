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
        background: Canvas background behind the scene.
        panel: Control panel background.
        text: Main text colour.
        muted: Secondary text colour.
        floor_line: Floor separator lines (decoration, not text).
        not_served: Marks for floors a car does not stop at.
        door: The light inside a cabin, seen through its open doors.
        warning: Warning message colour.
        error: Error message colour.
        sky: The sky bands, top to bottom.
        skyline: The distant buildings.
        lit_window: Dim windows, where text or markers may lie on them.
        bright_window: Bright windows, only where nothing else is drawn.
        shaft: Inside of an elevator shaft.
        card: Background of stat cards, fields and the request list.
        disabled: Text of a control that cannot be used now.
        accent: The one highlighted control.
        ink: Dark text and figures on the accent, a car colour or the cabin light.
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
    sky: tuple[str, ...]
    skyline: str
    lit_window: str
    bright_window: str
    shaft: str
    card: str
    disabled: str
    accent: str
    ink: str
    car_colours: tuple[str, ...]


DARK = Theme(
    background="#0b1026",
    panel="#141b3a",
    text="#f3f1e7",
    muted="#b4bde0",
    floor_line="#3a4780",
    not_served="#8f9bd0",
    door="#ffe3a3",
    warning="#ffb454",
    error="#ff8f8f",
    sky=(
        "#0b1026",
        "#0d132b",
        "#0f1631",
        "#121936",
        "#141c3c",
        "#172042",
        "#192347",
        "#1c264d",
        "#1e2a53",
        "#212d58",
        "#23305e",
        "#263463",
    ),
    skyline="#10173a",
    lit_window="#4a4530",
    bright_window="#d9a94f",
    shaft="#080d20",
    card="#1f2a55",
    disabled="#838db8",
    accent="#ffc65c",
    ink="#14110a",
    car_colours=(
        "#ffc65c",
        "#7cc7ff",
        "#7fe0b0",
        "#ffa38a",
        "#c9b0ff",
        "#ffa6d0",
        "#d4e87a",
        "#7ae4e6",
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


def shade(colour: str, factor: float) -> str:
    """Return ``colour`` darkened by multiplying each channel.

    Args:
        colour: Colour as ``#rrggbb``.
        factor: From 0 (black) to 1 (unchanged).

    Returns:
        The darker colour as ``#rrggbb``.

    Raises:
        ValueError: If ``colour`` is not ``#rrggbb`` or ``factor`` is outside 0 to 1.
    """
    if not _HEX_COLOUR.fullmatch(colour):
        raise ValueError(f"colour must look like '#rrggbb', got {colour!r}")
    if not 0.0 <= factor <= 1.0:
        raise ValueError(f"factor must be between 0 and 1, got {factor}")
    channels = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(value * factor):02x}" for value in channels)
