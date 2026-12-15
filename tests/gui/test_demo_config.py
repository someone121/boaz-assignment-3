"""Tests for the default demonstration building (task T007, FR-002)."""

from __future__ import annotations

import json
from pathlib import Path

from assignment_3.model import load_simulation_config

DEMO_PATH = Path(__file__).resolve().parents[2] / "config" / "demo_3cars.config.json"


def test_demo_config_loads_under_schema_and_rules() -> None:
    """The file passes the class schema and the 8 semantic rules."""
    config = load_simulation_config(DEMO_PATH)
    assert config.building.floors.lowest == -1
    assert config.building.floors.highest == 15


def test_demo_config_has_three_cars_in_order() -> None:
    """Exactly E1, E2, E3 in that order."""
    config = load_simulation_config(DEMO_PATH)
    assert [e.id for e in config.building.elevators] == ["E1", "E2", "E3"]


def test_third_car_skips_floors_one_to_seven() -> None:
    """E3 serves 0 and 8-15 only; E1 and E2 serve every floor."""
    config = load_simulation_config(DEMO_PATH)
    e1, e2, e3 = config.building.elevators
    assert set(e3.floors) == {0, *range(8, 16)}
    every = set(range(-1, 16))
    assert set(e1.floors) == every
    assert set(e2.floors) == every


def test_top_level_has_only_seed_and_building() -> None:
    """config.json shape is frozen: only seed and building."""
    document = json.loads(DEMO_PATH.read_text(encoding="utf-8"))
    assert set(document) == {"seed", "building"}


def test_cars_copy_the_example_first_car_except_id_and_floors() -> None:
    """Every demo car equals the example's first car apart from id and floors."""
    example = Path(__file__).resolve().parents[2] / "contracts" / "example.config.json"
    first = json.loads(example.read_text(encoding="utf-8"))["building"]["elevators"][0]
    demo = json.loads(DEMO_PATH.read_text(encoding="utf-8"))["building"]["elevators"]
    skip = {"id", "floors"}
    expected = {k: v for k, v in first.items() if k not in skip}
    for car in demo:
        assert {k: v for k, v in car.items() if k not in skip} == expected
