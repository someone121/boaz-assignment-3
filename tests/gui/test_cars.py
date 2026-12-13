"""Tests for the car list the window edits (tasks T008; FR-026 - FR-028, FR-032, research R2)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from assignment_3.gui.cars import (
    MAX_CARS,
    MIN_CARS,
    CarDraft,
    CarEditRefused,
    CarList,
    next_car_id,
)
from assignment_3.model import ContractValidationError, parse_simulation_config

EXAMPLE = Path(__file__).resolve().parents[2] / "contracts" / "example.config.json"


def _document() -> dict[str, Any]:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def _cars() -> CarList:
    return CarList.from_document(_document())


def _ids(cars: CarList) -> list[str]:
    return [e["id"] for e in cars.document["building"]["elevators"]]


def _served(cars: CarList, elevator_id: str) -> tuple[int, ...]:
    """Floors of the PARSED config for one car (not the dict form)."""
    car = next(e for e in cars.config.building.elevators if e.id == elevator_id)
    return tuple(sorted(car.floors))


def _grown(count: int) -> CarList:
    cars = _cars()
    while cars.count < count:
        cars = cars.add()
    return cars


def test_limits() -> None:
    assert (MIN_CARS, MAX_CARS) == (1, 8)


def test_fresh_list_is_unedited_and_parsed() -> None:
    cars = _cars()
    assert cars.count == 2
    assert not cars.edited
    assert cars.document == cars.file_document == _document()
    assert cars.config == parse_simulation_config(_document())


def test_from_document_does_not_alias_the_input() -> None:
    raw = _document()
    cars = CarList.from_document(raw)
    raw["building"]["name"] = "changed"
    assert cars.document["building"]["name"] == "Ariel Tower"


def test_from_document_rejects_invalid_document() -> None:
    raw = _document()
    raw["building"]["elevators"][0]["initial_floor"] = 99
    with pytest.raises(ContractValidationError):
        CarList.from_document(raw)


def test_draft_for_add_copies_first_car() -> None:
    draft = _cars().draft_for_add()
    assert draft == CarDraft("E3", tuple(range(-2, 21)), "E1")


def test_draft_for_edit_uses_the_edited_car() -> None:
    draft = _cars().draft_for_edit("E2")
    assert draft == CarDraft("E2", (0, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20), "E2")


def test_draft_for_edit_unknown_car_refused() -> None:
    with pytest.raises(CarEditRefused) as info:
        _cars().draft_for_edit("E9")
    assert any("E9" in line for line in info.value.lines)


@pytest.mark.parametrize(
    ("ids", "expected"),
    [
        ([], "E1"),
        (["E1", "E2"], "E3"),
        (["E1", "E3"], "E2"),
        (["E2", "E3"], "E1"),
        (["E10", "E1"], "E2"),
        (["A", "e1", "E01", "E1x"], "E1"),
    ],
)
def test_next_car_id(ids: list[str], expected: str) -> None:
    assert next_car_id(ids) == expected


def test_add_appends_a_copy_of_the_first_car() -> None:
    cars = _cars()
    before = copy.deepcopy(cars.document)
    bigger = cars.add()
    assert bigger.count == 3
    assert bigger.edited
    assert _ids(bigger) == ["E1", "E2", "E3"]
    added = dict(bigger.document["building"]["elevators"][2])
    first = bigger.document["building"]["elevators"][0]
    assert added.pop("id") == "E3"
    expected = dict(first)
    expected.pop("id")
    assert added == expected
    assert cars.document == before
    assert cars.count == 2
    assert not cars.edited
    assert bigger.config == parse_simulation_config(bigger.document)


def test_add_does_not_share_nested_objects_with_the_first_car() -> None:
    bigger = _cars().add()
    elevators = bigger.document["building"]["elevators"]
    assert elevators[2]["boarding_time_s"] is not elevators[0]["boarding_time_s"]
    assert elevators[2]["floors"] is not elevators[0]["floors"]


def test_add_with_served_floors() -> None:
    bigger = _cars().add((0, 1, 2))
    assert bigger.document["building"]["elevators"][2]["floors"] == {"min": 0, "max": 2}


def test_add_fills_the_smallest_free_id() -> None:
    cars = _grown(3).with_floors("E2", (0, 10)).add()
    assert _ids(cars) == ["E1", "E2", "E3", "E4"]
    doc = copy.deepcopy(cars.document)
    del doc["building"]["elevators"][1]
    assert CarList.from_document(doc).add().document["building"]["elevators"][-1]["id"] == "E2"


def test_add_at_the_maximum_is_refused() -> None:
    full = _grown(MAX_CARS)
    assert full.count == 8
    with pytest.raises(CarEditRefused) as info:
        full.add()
    assert any("at most 8" in line for line in info.value.lines)
    assert full.count == 8


def test_with_floors_contiguous_run_is_written_as_range() -> None:
    raw = _document()
    raw["building"]["elevators"][0]["initial_floor"] = 5
    edited = CarList.from_document(raw).with_floors("E1", (9, 3, 4, 5, 6, 7, 8))
    assert edited.document["building"]["elevators"][0]["floors"] == {"min": 3, "max": 9}
    assert _served(edited, "E1") == (3, 4, 5, 6, 7, 8, 9)


def test_with_floors_gap_is_written_as_sorted_list() -> None:
    edited = _cars().with_floors("E1", (10, 0, 5))
    assert edited.document["building"]["elevators"][0]["floors"] == [0, 5, 10]
    assert _served(edited, "E1") == (0, 5, 10)


def test_with_floors_keeps_every_other_field_and_car() -> None:
    cars = _cars()
    edited = cars.with_floors("E2", (0, 10, 11))
    old, new = cars.document["building"]["elevators"], edited.document["building"]["elevators"]
    assert new[0] == old[0]
    assert {k: v for k, v in new[1].items() if k != "floors"} == {
        k: v for k, v in old[1].items() if k != "floors"
    }
    assert edited.document["seed"] == cars.document["seed"]
    assert edited.config == parse_simulation_config(edited.document)


def test_with_floors_back_to_the_original_is_not_edited() -> None:
    cars = _cars()
    edited = cars.with_floors("E1", (0, 1))
    assert edited.edited
    restored = edited.with_floors("E1", tuple(range(-2, 21)))
    assert not restored.edited
    assert restored.document == restored.file_document


def test_with_floors_outside_building_refused() -> None:
    cars = _cars()
    with pytest.raises(CarEditRefused) as info:
        cars.with_floors("E1", (0, 21))
    assert info.value.lines
    assert any("rule 2" in line for line in info.value.lines)
    assert cars.document == cars.file_document


def test_with_floors_without_start_floor_refused_naming_rule_3() -> None:
    cars = _cars()
    with pytest.raises(CarEditRefused) as info:
        cars.with_floors("E1", (5, 6))  # E1 starts at floor 0
    assert any("rule 3" in line for line in info.value.lines)
    assert not cars.edited


def test_with_floors_empty_refused() -> None:
    with pytest.raises(CarEditRefused) as info:
        _cars().with_floors("E1", ())
    assert any("at least one floor" in line for line in info.value.lines)


def test_with_floors_unknown_car_refused() -> None:
    with pytest.raises(CarEditRefused) as info:
        _cars().with_floors("E9", (0,))
    assert any("E9" in line for line in info.value.lines)


def test_with_floors_rejects_non_integers() -> None:
    with pytest.raises(CarEditRefused):
        _cars().with_floors("E1", (0, True))  # type: ignore[arg-type]


@pytest.mark.parametrize("bad", [None, 5, object()])
def test_with_floors_non_iterable_refused(bad: Any) -> None:
    with pytest.raises(CarEditRefused) as info:
        _cars().with_floors("E1", bad)
    assert any("floors" in line for line in info.value.lines)


def test_remove_last_drops_the_last_car() -> None:
    removed = _cars().remove_last()
    assert _ids(removed) == ["E1"]
    assert removed.edited
    assert removed.config == parse_simulation_config(removed.document)


def test_remove_last_at_the_minimum_refused() -> None:
    single = _cars().remove_last()
    with pytest.raises(CarEditRefused) as info:
        single.remove_last()
    assert any("at least 1" in line for line in info.value.lines)
    assert single.count == 1


def test_add_then_remove_is_not_edited() -> None:
    cars = _cars().add().remove_last()
    assert not cars.edited


def test_refusal_lines_are_readable_strings() -> None:
    refusal = CarEditRefused(("a", "b"))
    assert refusal.lines == ("a", "b")
    assert "a" in str(refusal)


def _gap_building() -> CarList:
    raw = _document()
    raw["building"]["floors"] = [0, 1, 2, 3, 4, 8, 9, 10, 11, 12]
    raw["building"]["metadata"]["lobby_floor"] = 0
    for car in raw["building"]["elevators"]:
        car["floors"] = [0, 1, 2, 3, 4, 8, 9, 10, 11, 12]
        car["initial_floor"] = 4
    return CarList.from_document(raw)


def test_gap_in_building_floors_is_not_a_contiguous_range() -> None:
    cars = _gap_building()
    across = cars.with_floors("E1", (4, 8))
    assert across.document["building"]["elevators"][0]["floors"] == [4, 8]
    assert _served(across, "E1") == (4, 8)
    inside = cars.with_floors("E1", (3, 4))
    assert inside.document["building"]["elevators"][0]["floors"] == {"min": 3, "max": 4}
    assert _served(inside, "E1") == (3, 4)


def test_duplicate_floors_are_merged() -> None:
    edited = _cars().with_floors("E1", (0, 0, 1, 1))
    assert _served(edited, "E1") == (0, 1)


def _explicit_contiguous_file() -> CarList:
    raw = _document()
    raw["building"]["elevators"][0]["floors"] = list(range(-2, 21))
    return CarList.from_document(raw)


def test_same_floor_set_keeps_the_written_form_and_stays_unedited() -> None:
    cars = _explicit_contiguous_file()
    same = cars.with_floors("E1", tuple(range(-2, 21)))
    assert same.document["building"]["elevators"][0]["floors"] == list(range(-2, 21))
    assert not same.edited
    e2 = cars.with_floors("E2", (0, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20))
    assert not e2.edited


def test_form_only_difference_never_counts_as_edited() -> None:
    cars = _explicit_contiguous_file()
    other = cars.with_floors("E1", (0, 1)).with_floors("E1", tuple(range(-2, 21)))
    assert not other.edited


def test_returned_documents_are_copies() -> None:
    cars = _cars()
    cars.document["seed"] = 999
    cars.document["building"]["elevators"].clear()
    cars.file_document["seed"] = 999
    assert cars.document == _document()
    assert cars.file_document == _document()
    assert cars.count == 2
    assert not cars.edited


def test_file_document_is_not_shared_with_derived_lists() -> None:
    cars = _cars()
    bigger = cars.add()
    bigger.file_document["seed"] = 1
    assert cars.file_document["seed"] == 42


def test_car_list_is_hashable() -> None:
    assert isinstance(hash(_cars()), int)


@pytest.mark.parametrize(
    "action",
    [
        lambda c: c.with_floors("E1", (0, 21)),
        lambda c: c.with_floors("E1", (5, 6)),
        lambda c: c.with_floors("E1", ()),
        lambda c: c.with_floors("E9", (0,)),
        lambda c: c.with_floors("E1", (0, True)),
        lambda c: c.with_floors("E1", None),
        lambda c: c.draft_for_edit("E9"),
        lambda c: _grown(MAX_CARS).add(),
        lambda c: c.remove_last().remove_last(),
    ],
    ids=["outside", "no-start", "empty", "unknown", "non-int", "none", "draft", "max", "min"],
)
def test_refusals_leave_the_old_list_unchanged(action: Any) -> None:
    cars = _cars()
    before = cars.document
    with pytest.raises(CarEditRefused):
        action(cars)
    assert cars.document == before
    assert cars.count == 2
