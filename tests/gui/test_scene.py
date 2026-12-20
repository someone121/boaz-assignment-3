"""Tests for the fixed night background (007 FR-002)."""

from __future__ import annotations

import pytest

from assignment_3.gui.scene import Scene, build_scene

SIZES = [(800, 760), (1920, 1080), (320, 240), (1, 1)]


@pytest.mark.parametrize("width,height", SIZES)
def test_same_size_gives_the_same_scene(width: int, height: int) -> None:
    """The background never changes between runs or redraws."""
    assert build_scene(width, height, 6) == build_scene(width, height, 6)


@pytest.mark.parametrize("width,height", SIZES)
def test_bands_cover_the_height_without_gaps(width: int, height: int) -> None:
    """The sky fills the canvas from top to bottom, one band per colour."""
    bands = build_scene(width, height, 6).bands
    assert len(bands) == 6
    assert bands[0][0] == 0 and bands[-1][1] == height
    assert all(a[1] == b[0] for a, b in zip(bands, bands[1:], strict=False))


@pytest.mark.parametrize("width,height", SIZES)
def test_buildings_stand_on_the_ground_and_windows_are_inside(width: int, height: int) -> None:
    """Every window lies in a building and every building inside the canvas."""
    scene = build_scene(width, height, 6)
    for x0, y0, x1, y1 in scene.buildings:
        assert 0 <= x0 < x1 <= width and 0 <= y0 < y1 == height
    for x0, y0, x1, y1 in scene.windows:
        assert any(b[0] <= x0 < x1 <= b[2] and b[1] <= y0 < y1 <= b[3] for b in scene.buildings)


@pytest.mark.parametrize("width,height", SIZES)
def test_stars_are_above_every_building(width: int, height: int) -> None:
    """Stars are in the sky only."""
    scene = build_scene(width, height, 6)
    roof = min((b[1] for b in scene.buildings), default=height)
    assert all(0 <= x <= width and 0 <= y < roof for x, y in scene.stars)


def test_a_normal_window_has_a_skyline_with_lights_and_stars() -> None:
    """The start size shows every part of the scene."""
    scene = build_scene(800, 760, 6)
    assert isinstance(scene, Scene)
    assert len(scene.buildings) >= 5 and len(scene.windows) >= 20 and len(scene.stars) >= 20
    assert scene.buildings[0][0] == 0 and scene.buildings[-1][2] == 800


@pytest.mark.parametrize("width,height,bands", [(0, 10, 1), (10, 0, 1), (10, 10, 0)])
def test_invalid_sizes_are_rejected(width: int, height: int, bands: int) -> None:
    """A scene needs a positive size and at least one band."""
    with pytest.raises(ValueError):
        build_scene(width, height, bands)


def test_stars_are_scattered_not_lined_up() -> None:
    """Neighbouring stars do not follow a constant step (a lattice looks like drawn lines)."""
    stars = build_scene(800, 760, 6).stars
    steps = {
        (round(b[0] - a[0]), round(b[1] - a[1])) for a, b in zip(stars, stars[2:], strict=False)
    }
    assert len(steps) > len(stars) * 0.9
    for half in (0, 1):  # both halves of the sky have stars
        assert sum(half * 400 <= x < (half + 1) * 400 for x, _ in stars) >= len(stars) * 0.3
