"""Tests for the display-free dark theme and its WCAG contrast check (FR-012, SC-007)."""

from __future__ import annotations

import dataclasses
import re

import pytest

from assignment_3.gui.theme import DARK, Theme, contrast_ratio, shade

MIN_CONTRAST = 4.5
HEX = re.compile(r"^#[0-9a-f]{6}$")


def test_black_on_white_is_21() -> None:
    """The extreme pair gives the maximum WCAG ratio."""
    assert contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0, abs=0.01)


def test_contrast_is_symmetric() -> None:
    """Swapping foreground and background does not change the ratio."""
    assert contrast_ratio("#123456", "#fedcba") == contrast_ratio("#fedcba", "#123456")


def test_same_colour_is_one() -> None:
    """A colour against itself has ratio 1."""
    assert contrast_ratio("#336699", "#336699") == pytest.approx(1.0)


def test_mid_grey_on_white_reference() -> None:
    """The known reference pair #777777 on white is about 4.48."""
    assert contrast_ratio("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


def test_contrast_accepts_upper_case_hex() -> None:
    """Hex digits are case-insensitive."""
    assert contrast_ratio("#FFFFFF", "#000000") == pytest.approx(21.0, abs=0.01)


@pytest.mark.parametrize("bad", ["", "ffffff", "#fff", "#gggggg", "#1234567", "#ffffff\n"])
def test_contrast_rejects_malformed_colour(bad: str) -> None:
    """Anything but '#rrggbb' raises ValueError."""
    with pytest.raises(ValueError):
        contrast_ratio(bad, "#ffffff")
    with pytest.raises(ValueError):
        contrast_ratio("#ffffff", bad)


@pytest.mark.parametrize("name", ["text", "muted"])
@pytest.mark.parametrize("surface", ["background", "panel"])
def test_text_colours_readable_on_both_surfaces(name: str, surface: str) -> None:
    """Every text colour reaches 4.5:1 on the background and on the panel."""
    assert contrast_ratio(getattr(DARK, name), getattr(DARK, surface)) >= MIN_CONTRAST


@pytest.mark.parametrize("name", ["door", "not_served", "warning", "error"])
def test_marker_colours_readable_on_background(name: str) -> None:
    """Door, not-served, warning and error colours reach 4.5:1 on the background."""
    assert contrast_ratio(getattr(DARK, name), DARK.background) >= MIN_CONTRAST


def test_warning_and_error_readable_on_panel() -> None:
    """Messages may be shown on the panel, so they must read there as well."""
    assert contrast_ratio(DARK.warning, DARK.panel) >= MIN_CONTRAST
    assert contrast_ratio(DARK.error, DARK.panel) >= MIN_CONTRAST


def test_car_colours_are_eight_distinct_readable_colours() -> None:
    """One colour per possible car, all different, all readable on the background."""
    colours = DARK.car_colours
    assert len(colours) == 8
    assert len(set(colours)) == 8
    for colour in colours:
        assert contrast_ratio(colour, DARK.background) >= MIN_CONTRAST


def test_every_colour_is_lowercase_hex() -> None:
    """All colours are '#rrggbb' strings usable directly by tkinter."""
    values = [
        DARK.background,
        DARK.panel,
        DARK.text,
        DARK.muted,
        DARK.floor_line,
        DARK.not_served,
        DARK.door,
        DARK.warning,
        DARK.error,
        DARK.skyline,
        DARK.lit_window,
        DARK.bright_window,
        DARK.shaft,
        DARK.card,
        DARK.disabled,
        DARK.accent,
        DARK.ink,
        *DARK.sky,
        *DARK.car_colours,
    ]
    for value in values:
        assert HEX.match(value), value


def test_theme_is_frozen() -> None:
    """A Theme cannot be changed after it is built."""
    with pytest.raises(dataclasses.FrozenInstanceError):
        DARK.text = "#000000"  # type: ignore[misc]


def test_theme_is_a_value() -> None:
    """DARK is a Theme and equal themes compare equal."""
    assert isinstance(DARK, Theme)
    assert dataclasses.replace(DARK) == DARK


CANVAS_SURFACES = [*DARK.sky, DARK.skyline, DARK.lit_window, DARK.shaft]


@pytest.mark.parametrize("surface", CANVAS_SURFACES)
def test_canvas_text_and_markers_readable_on_every_part_of_the_scene(surface: str) -> None:
    """007 SC-003: labels, car ids, figures and stops may lie on any part of the night scene."""
    for colour in (DARK.text, DARK.muted, *DARK.car_colours):
        assert contrast_ratio(colour, surface) >= MIN_CONTRAST, colour


def test_not_served_marks_readable_in_the_shaft() -> None:
    """007 SC-003: the marks are drawn inside the shaft."""
    assert contrast_ratio(DARK.not_served, DARK.shaft) >= MIN_CONTRAST


def test_card_text_is_readable() -> None:
    """007 SC-003: the stat cards and the request list use the card colour."""
    for colour in (DARK.text, DARK.muted, DARK.accent, *DARK.car_colours):
        assert contrast_ratio(colour, DARK.card) >= MIN_CONTRAST, colour


def test_ink_is_readable_on_the_accent_the_cabin_light_and_every_car() -> None:
    """007 SC-003: button text, riders and the count on a cabin are drawn in ink."""
    for surface in (DARK.accent, DARK.door, *DARK.car_colours):
        assert contrast_ratio(DARK.ink, surface) >= MIN_CONTRAST, surface


def test_door_leaves_stand_out_from_the_cabin_light() -> None:
    """007 FR-003: closed and open doors are told apart by colour on every car."""
    for colour in DARK.car_colours:
        assert contrast_ratio(shade(colour, 0.4), DARK.door) >= MIN_CONTRAST, colour


def test_shade_darkens_each_channel() -> None:
    """``shade`` multiplies the channels and keeps the '#rrggbb' form."""
    assert shade("#ff8040", 0.5) == "#804020"
    assert shade("#ffffff", 0.0) == "#000000"
    assert shade("#123456", 1.0) == "#123456"


@pytest.mark.parametrize("colour,factor", [("red", 0.5), ("#ffffff", -0.1), ("#ffffff", 1.1)])
def test_shade_rejects_bad_input(colour: str, factor: float) -> None:
    """A malformed colour or a factor outside 0..1 raises ValueError."""
    with pytest.raises(ValueError):
        shade(colour, factor)


def test_disabled_text_is_readable_but_weaker() -> None:
    """007 SC-003, US2 scenario 3: a disabled control is dimmed, not hidden."""
    ratio = contrast_ratio(DARK.disabled, DARK.panel)
    assert MIN_CONTRAST <= ratio < contrast_ratio(DARK.muted, DARK.panel)
