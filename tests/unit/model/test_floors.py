"""Tests for the Floors value (research.md R2, data-model.md Floors)."""

import dataclasses

import pytest

from assignment_3.model.floors import Floors, FloorsForm

BUILDING = Floors.from_range(-2, 20)
EXPRESS = Floors.from_list([20, 0, 10, 11])


def test_range_construction() -> None:
    assert BUILDING.form is FloorsForm.RANGE
    assert (BUILDING.lowest, BUILDING.highest) == (-2, 20)


def test_list_construction_is_exposed_ascending() -> None:
    assert EXPRESS.form is FloorsForm.LIST
    assert EXPRESS.values == (0, 10, 11, 20)
    assert list(EXPRESS) == [0, 10, 11, 20]
    assert (EXPRESS.lowest, EXPRESS.highest) == (0, 20)


@pytest.mark.parametrize(
    ("floor", "inside"), [(-3, False), (-2, True), (0, True), (20, True), (21, False)]
)
def test_range_membership(floor: int, inside: bool) -> None:
    assert (floor in BUILDING) is inside


@pytest.mark.parametrize(("floor", "inside"), [(0, True), (5, False), (11, True), (21, False)])
def test_list_membership(floor: int, inside: bool) -> None:
    assert (floor in EXPRESS) is inside


@pytest.mark.parametrize("other", ["0", 0.5, None, True])
def test_non_integers_are_not_members(other: object) -> None:
    assert other not in BUILDING
    assert other not in EXPRESS


def test_single_floor_range_is_accepted() -> None:
    one = Floors.from_range(3, 3)
    assert one.values == (3,)
    assert len(one) == 1


def test_range_with_max_below_min_is_rejected() -> None:
    with pytest.raises(ValueError, match="max"):
        Floors.from_range(5, 4)


@pytest.mark.parametrize("floors", [[], [1, 2, 1]])
def test_empty_or_duplicate_list_is_rejected(floors: list[int]) -> None:
    with pytest.raises(ValueError):
        Floors.from_list(floors)


def test_len_and_iter() -> None:
    assert len(BUILDING) == 23
    assert list(BUILDING) == list(range(-2, 21))
    assert len(EXPRESS) == 4


def test_issubset_and_missing_from() -> None:
    assert EXPRESS.issubset(BUILDING)
    assert not BUILDING.issubset(EXPRESS)
    outside = Floors.from_list([-3, 0, 21])
    assert outside.missing_from(BUILDING) == (-3, 21)
    assert EXPRESS.missing_from(BUILDING) == ()
    assert Floors.from_range(-2, 1).missing_from(EXPRESS) == (-2, -1, 1)


def test_range_subset_of_range_is_checked_by_bounds() -> None:
    assert Floors.from_range(0, 5).issubset(BUILDING)
    assert not Floors.from_range(0, 25).issubset(BUILDING)


@pytest.mark.parametrize(
    ("data", "form", "contract"),
    [
        ({"min": -2, "max": 20}, FloorsForm.RANGE, {"min": -2, "max": 20}),
        ([20, 0, 10], FloorsForm.LIST, [0, 10, 20]),
    ],
)
def test_to_contract_preserves_original_form(
    data: object, form: FloorsForm, contract: object
) -> None:
    floors = Floors.from_contract(data)  # type: ignore[arg-type]
    assert floors.form is form
    assert floors.to_contract() == contract
    assert Floors.from_contract(floors.to_contract()) == floors


def test_huge_range_is_not_expanded() -> None:
    huge = Floors.from_range(-(10**9), 10**9)
    assert 999_999_999 in huge
    assert 10**9 + 1 not in huge
    assert len(huge) == 2 * 10**9 + 1
    assert Floors.from_list([0, 10**9]).issubset(huge)
    assert Floors.from_range(-5, 5).issubset(huge)


def test_floors_is_frozen_and_equal_by_value() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        BUILDING.lowest = 0  # type: ignore[misc]
    assert Floors.from_range(-2, 20) == BUILDING
    assert Floors.from_list([11, 10, 0, 20]) == EXPRESS
    assert hash(Floors.from_list([11, 10, 0, 20])) == hash(EXPRESS)
    assert Floors.from_range(0, 2) != Floors.from_list([0, 1, 2])


# --- review follow-ups ------------------------------------------------------------------------


@pytest.mark.parametrize(("low", "high"), [(True, 5), (0, False), (1.5, 3), (0, "5")])
def test_from_range_rejects_non_integer_floors(low: object, high: object) -> None:
    with pytest.raises(TypeError):
        Floors.from_range(low, high)  # type: ignore[arg-type]


@pytest.mark.parametrize("floors", [[True, 2], [1.5], [0, "1"], [None]])
def test_from_list_rejects_non_integer_floors(floors: list) -> None:
    with pytest.raises(TypeError):
        Floors.from_list(floors)


def test_inconsistent_direct_construction_is_rejected() -> None:
    with pytest.raises(ValueError):
        Floors(FloorsForm.LIST, 0, 5)
    with pytest.raises(ValueError):
        Floors(FloorsForm.RANGE, 0, 5, _listed=(0, 5))
    with pytest.raises(ValueError):
        Floors(FloorsForm.RANGE, 5, 0)


@pytest.mark.parametrize("listed", [(5, 0), (0, 0, 5), (0, 3, 3, 5)])
def test_direct_list_must_be_ascending_without_repeats(listed: tuple[int, ...]) -> None:
    with pytest.raises(ValueError, match="ascending"):
        Floors(FloorsForm.LIST, 0, 5, _listed=listed)


def test_direct_list_bounds_must_match_the_listed_floors() -> None:
    with pytest.raises(ValueError, match="bounds"):
        Floors(FloorsForm.LIST, 0, 9, _listed=(0, 3, 5))


def test_direct_list_builds_its_lookup() -> None:
    floors = Floors(FloorsForm.LIST, 0, 5, _listed=(0, 3, 5))
    assert 3 in floors
    assert 4 not in floors
    assert floors == Floors.from_list([5, 0, 3])


def test_issubset_false_when_list_has_gaps_inside_the_bounds() -> None:
    assert not Floors.from_range(0, 5).issubset(Floors.from_list([0, 5]))
    assert not Floors.from_range(0, 2).issubset(Floors.from_list([0, 2, 5]))
    assert Floors.from_list([0, 2]).issubset(Floors.from_list([0, 2, 5]))


def test_missing_from_between_huge_ranges_is_not_expanded() -> None:
    huge = Floors.from_range(-(10**12), 10**12)
    assert huge.missing_from(Floors.from_range(-(10**12) + 2, 10**12)) == (
        -(10**12),
        -(10**12) + 1,
    )
    assert huge.missing_from(huge) == ()
    assert Floors.from_range(0, 3).missing_from(Floors.from_range(10, 20)) == (0, 1, 2, 3)
