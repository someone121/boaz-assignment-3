"""The set of floors a building or elevator serves (research.md R2, data-model.md Floors)."""

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TypeGuard


class FloorsForm(StrEnum):
    """How the contract wrote the floors: an inclusive ``{min, max}`` range or an explicit list."""

    RANGE = "range"
    LIST = "list"


def _is_floor(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _require_floors(values: Iterable[object]) -> None:
    bad = [value for value in values if not _is_floor(value)]
    if bad:
        raise TypeError(f"floors must be integers (not bool), got {bad[0]!r}")


@dataclass(frozen=True, slots=True)
class Floors:
    """An immutable set of integer floors that remembers its contract form.

    A range is never expanded for membership or subset checks, so huge ranges stay cheap.
    A list is kept ascending, with a frozenset for O(1) membership.

    Attributes:
        form: Range or list, as written in the contract.
        lowest: The lowest floor.
        highest: The highest floor.
    """

    form: FloorsForm
    lowest: int
    highest: int
    _listed: tuple[int, ...] | None = field(default=None, repr=False)
    _lookup: frozenset[int] | None = field(default=None, repr=False, compare=False, hash=False)

    def __post_init__(self) -> None:
        """Reject inconsistent objects; prefer the ``from_*`` constructors.

        Raises:
            TypeError: If a bound or listed floor is not an integer.
            ValueError: If the bounds are reversed or do not match the form and listed floors.
        """
        _require_floors((self.lowest, self.highest))
        if self.highest < self.lowest:
            raise ValueError(f"floors max {self.highest} is below min {self.lowest}")
        if self.form is FloorsForm.RANGE:
            if self._listed is not None or self._lookup is not None:
                raise ValueError("a floors range has no listed floors")
            return
        if not self._listed:
            raise ValueError("a floors list needs its listed floors")
        _require_floors(self._listed)
        if list(self._listed) != sorted(set(self._listed)):
            raise ValueError("listed floors must be ascending without repeats")
        if (self._listed[0], self._listed[-1]) != (self.lowest, self.highest):
            raise ValueError("floors bounds do not match the listed floors")
        if self._lookup is None:
            object.__setattr__(self, "_lookup", frozenset(self._listed))

    @classmethod
    def from_range(cls, min_floor: int, max_floor: int) -> "Floors":
        """Create an inclusive range of floors.

        Raises:
            TypeError: If a bound is not an integer (``bool`` is not a floor).
            ValueError: If ``max_floor`` is below ``min_floor``.
        """
        return cls(FloorsForm.RANGE, min_floor, max_floor)

    @classmethod
    def from_list(cls, floors: Iterable[int]) -> "Floors":
        """Create an explicit set of floors (any order; exposed ascending).

        Raises:
            TypeError: If a floor is not an integer (``bool`` is not a floor).
            ValueError: If the list is empty or repeats a floor.
        """
        given = tuple(floors)
        _require_floors(given)
        listed = tuple(sorted(given))
        if not listed:
            raise ValueError("floors list must not be empty")
        lookup = frozenset(listed)
        if len(lookup) != len(listed):
            raise ValueError("floors list must not repeat a floor")
        return cls(FloorsForm.LIST, listed[0], listed[-1], listed, lookup)

    @classmethod
    def from_contract(cls, data: Mapping[str, int] | Sequence[int]) -> "Floors":
        """Create from the contract's JSON form: ``{"min": a, "max": b}`` or ``[f1, f2, ...]``.

        The data is assumed to have passed schema validation already.
        """
        if isinstance(data, Mapping):
            return cls.from_range(data["min"], data["max"])
        return cls.from_list(data)

    def to_contract(self) -> dict[str, int] | list[int]:
        """Return the contract's JSON form, keeping range or list (a list comes out ascending)."""
        if self._listed is None:
            return {"min": self.lowest, "max": self.highest}
        return list(self._listed)

    @property
    def values(self) -> tuple[int, ...]:
        """All floors, ascending (expands a range: avoid on huge ranges)."""
        return tuple(self)

    def __contains__(self, floor: object) -> bool:
        """Return whether ``floor`` is an integer floor of this set (O(1) in both forms)."""
        if not _is_floor(floor):
            return False
        if self._lookup is None:
            return self.lowest <= floor <= self.highest
        return floor in self._lookup

    def __iter__(self) -> Iterator[int]:
        """Iterate the floors in ascending order."""
        if self._listed is None:
            return iter(range(self.lowest, self.highest + 1))
        return iter(self._listed)

    def __len__(self) -> int:
        """Return the number of floors."""
        if self._listed is None:
            return self.highest - self.lowest + 1
        return len(self._listed)

    def issubset(self, other: "Floors") -> bool:
        """Return whether every floor of this set is also in ``other``."""
        if self.lowest < other.lowest or self.highest > other.highest:
            return False
        if other._listed is None:
            return True
        if len(self) > len(other):
            return False
        return all(floor in other for floor in self)

    def missing_from(self, other: "Floors") -> tuple[int, ...]:
        """Return the floors of this set that are not in ``other``, ascending.

        Two ranges are compared by their bounds, without expanding the shared part.
        """
        if self._listed is None and other._listed is None:
            below = range(self.lowest, min(self.highest, other.lowest - 1) + 1)
            above = range(max(self.lowest, other.highest + 1), self.highest + 1)
            return (*below, *above)
        return tuple(floor for floor in self if floor not in other)
