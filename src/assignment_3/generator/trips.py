"""Trip kinds, the fixed profile shares and the table of servable floor pairs (item 7).

Research R5–R7 of ``specs/002-request-generator``: the lobby is the metadata's ``lobby_floor``,
else floor 0, else the lowest floor; a pair ``(src, dst)`` is servable when at least one elevator
stops at both floors (contract section 13, rule 6); each trip kind's pairs are kept sorted so that
choosing by index is deterministic.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from itertools import permutations
from types import MappingProxyType

from assignment_3.model import Building, TrafficProfile

Pair = tuple[int, int]


class TripKind(StrEnum):
    """Which trips a call may make, relative to the lobby."""

    FROM_LOBBY = "from_lobby"
    TO_LOBBY = "to_lobby"
    BETWEEN = "between"
    ANY = "any"


PROFILE_SHARES: Mapping[TrafficProfile, tuple[tuple[TripKind, float], ...]] = MappingProxyType(
    {
        TrafficProfile.UP_PEAK: (
            (TripKind.FROM_LOBBY, 0.85),
            (TripKind.TO_LOBBY, 0.05),
            (TripKind.BETWEEN, 0.10),
        ),
        TrafficProfile.DOWN_PEAK: (
            (TripKind.FROM_LOBBY, 0.05),
            (TripKind.TO_LOBBY, 0.85),
            (TripKind.BETWEEN, 0.10),
        ),
        TrafficProfile.LUNCH: (
            (TripKind.FROM_LOBBY, 0.45),
            (TripKind.TO_LOBBY, 0.45),
            (TripKind.BETWEEN, 0.10),
        ),
        TrafficProfile.INTER_FLOOR: ((TripKind.ANY, 1.0),),
    }
)
"""The share of each trip kind per profile (spec FR-008), in the fixed order used for drawing."""


def lobby_floor(building: Building) -> int:
    """Return the lobby: the metadata's ``lobby_floor``, else floor 0 if any, else the lowest."""
    if building.lobby_floor is not None:
        return building.lobby_floor
    if 0 in building.floors:
        return 0
    return building.floors.lowest


def _kind_of(pair: Pair, lobby: int) -> TripKind:
    if pair[0] == lobby:
        return TripKind.FROM_LOBBY
    if pair[1] == lobby:
        return TripKind.TO_LOBBY
    return TripKind.BETWEEN


@dataclass(frozen=True, slots=True, eq=False)
class TripTable:
    """The servable floor pairs of a building, split by trip kind (compared and hashed by identity).

    Attributes:
        lobby: The lobby floor (``lobby_floor``).
        pairs: For every ``TripKind``, its pairs sorted by ``(src, dst)``; ``ANY`` holds them all.
    """

    lobby: int
    pairs: Mapping[TripKind, tuple[Pair, ...]]

    @classmethod
    def for_building(cls, building: Building) -> TripTable:
        """Build the table from each elevator's own floors (never the building's full range).

        Cost is O(sum of each elevator's floors squared), fine for buildings of hundreds of floors.
        """
        servable: set[Pair] = set()
        for elevator in building.elevators:
            servable.update(permutations(elevator.floors, 2))
        everything = tuple(sorted(servable))
        lobby = lobby_floor(building)
        split: dict[TripKind, tuple[Pair, ...]] = {
            kind: tuple(pair for pair in everything if _kind_of(pair, lobby) is kind)
            for kind in (TripKind.FROM_LOBBY, TripKind.TO_LOBBY, TripKind.BETWEEN)
        }
        split[TripKind.ANY] = everything
        return cls(lobby, MappingProxyType(split))

    @property
    def is_empty(self) -> bool:
        """Whether the building has no servable pair at all."""
        return not self.pairs[TripKind.ANY]
