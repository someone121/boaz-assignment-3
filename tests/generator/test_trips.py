"""Trip kinds, profile shares, the lobby and the servable-pair table (T002, item 7)."""

from itertools import permutations
from math import fsum
from pathlib import Path

import pytest

from assignment_3.generator.trips import PROFILE_SHARES, TripKind, TripTable, lobby_floor
from assignment_3.model import Building, TrafficProfile, load_simulation_config

REPO = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures"
EXAMPLE = REPO / "contracts" / "example.config.json"
LOBBY_KINDS = (TripKind.FROM_LOBBY, TripKind.TO_LOBBY, TripKind.BETWEEN)


def _building(path: Path) -> Building:
    return load_simulation_config(path).building


def _servable(building: Building) -> list[tuple[int, int]]:
    return sorted(
        (s, d)
        for s, d in permutations(building.floors.values, 2)
        if building.eligible_elevators(s, d)
    )


# --- lobby (research R7) -------------------------------------------------------------------


def test_lobby_comes_from_the_metadata() -> None:
    assert lobby_floor(_building(EXAMPLE)) == 0
    assert lobby_floor(_building(FIXTURES / "lobby_unserved.config.json")) == 0


def test_lobby_is_floor_zero_without_metadata() -> None:
    assert lobby_floor(_building(FIXTURES / "zero_floor.config.json")) == 0


def test_lobby_is_the_lowest_floor_without_metadata_or_zero() -> None:
    assert lobby_floor(_building(FIXTURES / "no_metadata.config.json")) == 1


# --- profile shares (FR-008) ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("profile", "shares"),
    [
        (TrafficProfile.UP_PEAK, (0.85, 0.05, 0.10)),
        (TrafficProfile.DOWN_PEAK, (0.05, 0.85, 0.10)),
        (TrafficProfile.LUNCH, (0.45, 0.45, 0.10)),
    ],
)
def test_lobby_profiles_have_the_spec_shares_in_order(
    profile: TrafficProfile, shares: tuple[float, ...]
) -> None:
    assert PROFILE_SHARES[profile] == tuple(zip(LOBBY_KINDS, shares, strict=True))


def test_inter_floor_uses_any_pair() -> None:
    assert PROFILE_SHARES[TrafficProfile.INTER_FLOOR] == ((TripKind.ANY, 1.0),)


def test_every_profile_has_shares_and_they_sum_to_one() -> None:
    assert set(PROFILE_SHARES) == set(TrafficProfile)
    for shares in PROFILE_SHARES.values():
        assert fsum(share for _, share in shares) == pytest.approx(1.0, abs=1e-12)


def test_profile_shares_cannot_be_changed() -> None:
    with pytest.raises(TypeError):
        PROFILE_SHARES[TrafficProfile.UP_PEAK] = ()  # type: ignore[index]


def test_trip_kind_values() -> None:
    assert [kind.value for kind in TripKind] == ["from_lobby", "to_lobby", "between", "any"]


# --- the pair table (research R5) ----------------------------------------------------------


def test_example_table_matches_eligible_elevators_exactly() -> None:
    building = _building(EXAMPLE)
    table = TripTable.for_building(building)
    assert table.lobby == 0
    assert list(table.pairs[TripKind.ANY]) == _servable(building)


def test_example_spot_pairs() -> None:
    any_pairs = set(TripTable.for_building(_building(EXAMPLE)).pairs[TripKind.ANY])
    assert (0, 15) in any_pairs  # both cars
    assert (-2, 15) in any_pairs  # only E1
    assert all(s != d for s, d in any_pairs)


def test_kinds_split_the_pairs_by_the_lobby() -> None:
    table = TripTable.for_building(_building(EXAMPLE))
    lobby, every = table.lobby, table.pairs[TripKind.ANY]
    assert table.pairs[TripKind.FROM_LOBBY] == tuple(p for p in every if p[0] == lobby)
    assert table.pairs[TripKind.TO_LOBBY] == tuple(p for p in every if p[1] == lobby)
    assert table.pairs[TripKind.BETWEEN] == tuple(p for p in every if lobby not in p)


def test_every_list_is_a_sorted_unique_tuple() -> None:
    table = TripTable.for_building(_building(EXAMPLE))
    assert set(table.pairs) == set(TripKind)
    for kind in TripKind:
        pairs = table.pairs[kind]
        assert isinstance(pairs, tuple)
        assert list(pairs) == sorted(set(pairs))


def test_lobby_unserved_has_no_lobby_trips() -> None:
    building = _building(FIXTURES / "lobby_unserved.config.json")
    table = TripTable.for_building(building)
    assert table.pairs[TripKind.FROM_LOBBY] == ()
    assert table.pairs[TripKind.TO_LOBBY] == ()
    assert table.pairs[TripKind.BETWEEN] == table.pairs[TripKind.ANY] == tuple(_servable(building))
    assert not table.is_empty


def test_no_pairs_table_is_empty() -> None:
    table = TripTable.for_building(_building(FIXTURES / "no_pairs.config.json"))
    assert table.is_empty
    assert all(table.pairs[kind] == () for kind in TripKind)


def test_two_floor_table() -> None:
    table = TripTable.for_building(_building(FIXTURES / "two_floors.config.json"))
    assert table.pairs[TripKind.ANY] == ((0, 1), (1, 0))
    assert table.pairs[TripKind.FROM_LOBBY] == ((0, 1),)
    assert table.pairs[TripKind.TO_LOBBY] == ((1, 0),)
    assert table.pairs[TripKind.BETWEEN] == ()


def test_table_is_frozen() -> None:
    table = TripTable.for_building(_building(EXAMPLE))
    with pytest.raises(AttributeError):
        table.lobby = 3  # type: ignore[misc]
    with pytest.raises(TypeError):
        table.pairs[TripKind.ANY] = ()  # type: ignore[index]


def test_table_is_hashable_by_identity() -> None:
    table = TripTable.for_building(_building(EXAMPLE))
    assert {table: 1}[table] == 1
