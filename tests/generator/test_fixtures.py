"""The generator's hand-made test buildings are valid configurations (T001, item 7)."""

import importlib
from pathlib import Path

import pytest

from assignment_3.model import load_simulation_config

FIXTURES = Path(__file__).parent / "fixtures"
NAMES = ("lobby_unserved", "no_metadata", "zero_floor", "no_pairs", "two_floors", "small_inter")


@pytest.mark.parametrize("name", NAMES)
def test_fixture_is_a_valid_config(name: str) -> None:
    config = load_simulation_config(FIXTURES / f"{name}.config.json")
    assert config.building.elevators


def test_lobby_unserved_has_a_lobby_no_car_stops_at() -> None:
    building = load_simulation_config(FIXTURES / "lobby_unserved.config.json").building
    assert building.lobby_floor == 0
    assert not any(car.stops_at(0) for car in building.elevators)


def test_no_pairs_has_no_servable_pair() -> None:
    building = load_simulation_config(FIXTURES / "no_pairs.config.json").building
    floors = building.floors.values
    assert not any(building.eligible_elevators(s, d) for s in floors for d in floors if s != d)


@pytest.mark.parametrize("name", ["no_metadata", "zero_floor"])
def test_fallback_lobby_fixtures_have_no_metadata(name: str) -> None:
    assert load_simulation_config(FIXTURES / f"{name}.config.json").building.metadata is None


def test_package_imports() -> None:
    module = importlib.import_module("assignment_3.generator")
    assert module.__doc__ and "item 7" in module.__doc__
