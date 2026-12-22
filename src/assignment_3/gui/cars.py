"""The window's list of cars and the edits the user may make to it (FR-026 - FR-028, FR-032, R2).

A ``CarList`` holds the parsed ``config.json`` document next to its ``SimulationConfig``. Every
edit builds a new document and runs it through ``parse_simulation_config`` (the class schema and
the semantic rules of feature 001), so a ``CarList`` never holds an invalid building. The user's
files are never written. This module is display-free: it never imports tkinter.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from assignment_3.model import (
    ContractValidationError,
    SimulationConfig,
    parse_simulation_config,
)

MIN_CARS: int = 1
MAX_CARS: int = 8

_ID_PATTERN = re.compile(r"E([1-9][0-9]*)")


class CarEditRefused(Exception):  # noqa: N818 - name fixed by the session API
    """An edit of the car list was refused; the old ``CarList`` is unchanged.

    Attributes:
        lines: One readable reason per line, naming the broken rule where there is one.
    """

    def __init__(self, lines: Iterable[str]) -> None:
        """Create the refusal.

        Args:
            lines: The readable reasons, in the order to show them.
        """
        self.lines: tuple[str, ...] = tuple(lines)
        super().__init__("; ".join(self.lines))


@dataclass(frozen=True, slots=True)
class CarDraft:
    """What the add/edit dialog edits.

    Attributes:
        elevator_id: ``next_car_id`` for a new car, the car's own id when editing.
        served_floors: Non-empty, ascending floors the car stops at.
        template_id: The car whose other parameters are copied (the first car for Add).
    """

    elevator_id: str
    served_floors: tuple[int, ...]
    template_id: str


def next_car_id(existing_ids: Iterable[str]) -> str:
    """Return ``E<n>`` with the smallest ``n >= 1`` that no car uses.

    Args:
        existing_ids: The ids in use; ids not of the form ``E<n>`` are ignored.

    Returns:
        The new id.
    """
    used = {int(m.group(1)) for i in existing_ids if (m := _ID_PATTERN.fullmatch(i))}
    number = 1
    while number in used:
        number += 1
    return f"E{number}"


def _floor_set(floors: Any) -> frozenset[int]:
    """Expand a contract ``floors`` value (range object or list) into a set."""
    if isinstance(floors, Mapping):
        return frozenset(range(floors["min"], floors["max"] + 1))
    return frozenset(floors)


def _floors_value(served: frozenset[int]) -> dict[str, int] | list[int]:
    """Write served floors as ``{"min", "max"}`` when contiguous, else as a sorted list."""
    low, high = min(served), max(served)
    if len(served) == high - low + 1:
        return {"min": low, "max": high}
    return sorted(served)


def _parse(document: Mapping[str, Any]) -> SimulationConfig:
    """Parse a document, turning contract errors into a refusal with readable lines."""
    try:
        return parse_simulation_config(document)
    except ContractValidationError as error:
        raise CarEditRefused(str(v) for v in error.violations) from error


def _checked_floors(served_floors: Iterable[int] | None) -> frozenset[int]:
    """Return the chosen floors as a set (duplicates merge), refusing a bad or empty choice."""
    try:
        chosen = list(served_floors)  # type: ignore[arg-type]
    except TypeError:
        raise CarEditRefused(("served floors must be a collection of floors",)) from None
    if not chosen:
        raise CarEditRefused(("an elevator must serve at least one floor",))
    bad = [f for f in chosen if not isinstance(f, int) or isinstance(f, bool)]
    if bad:
        raise CarEditRefused((f"floors must be whole numbers, not {bad[0]!r}",))
    return frozenset(chosen)


def _same_building(left: Mapping[str, Any], right: Mapping[str, Any]) -> bool:
    """Compare two documents, ignoring how each car's served floors are written."""

    def normal(document: Mapping[str, Any]) -> dict[str, Any]:
        copied = copy.deepcopy(dict(document))
        for car in copied["building"]["elevators"]:
            car["floors"] = _floor_set(car["floors"])
        return copied

    return normal(left) == normal(right)


@dataclass(frozen=True, slots=True)
class CarList:
    """The building the window shows: a valid document, its model and the loaded file's document.

    Build one with ``CarList.from_document`` (the dataclass constructor is private: it trusts
    that its documents already passed ``parse_simulation_config``). Every operation returns a
    new ``CarList``; the documents are only reachable as deep copies, so a list never changes.

    Attributes:
        config: ``parse_simulation_config(document)``; config order is drawing order.
    """

    _document: dict[str, Any] = field(repr=False, compare=False)
    _file_document: dict[str, Any] = field(repr=False, compare=False)
    config: SimulationConfig

    @classmethod
    def from_document(cls, document: Mapping[str, Any]) -> CarList:
        """Create the list for a document just loaded from the user's file.

        Args:
            document: The parsed ``config.json`` (deep-copied, never changed).

        Returns:
            The unedited list.

        Raises:
            ContractValidationError: If the document breaks the contract.
        """
        own = copy.deepcopy(dict(document))
        return cls(own, copy.deepcopy(own), parse_simulation_config(own))

    @property
    def document(self) -> dict[str, Any]:
        """A deep copy of the current ``config.json`` document; always valid."""
        return copy.deepcopy(self._document)

    @property
    def file_document(self) -> dict[str, Any]:
        """A deep copy of the document as loaded; the same for the whole session."""
        return copy.deepcopy(self._file_document)

    @property
    def edited(self) -> bool:
        """Whether the building differs from the file's (floor notation is ignored)."""
        return not _same_building(self._document, self._file_document)

    @property
    def count(self) -> int:
        """The number of cars."""
        return len(self._document["building"]["elevators"])

    def _find(self, elevator_id: str) -> dict[str, Any]:
        for elevator in self._document["building"]["elevators"]:
            if elevator["id"] == elevator_id:
                return elevator
        raise CarEditRefused((f"there is no elevator {elevator_id!r}",))

    def _derive(self, document: dict[str, Any]) -> CarList:
        return CarList(document, self._file_document, _parse(document))

    def draft_for_add(self) -> CarDraft:
        """Return the dialog's start values for a new car: a copy of the FIRST car."""
        elevators = self._document["building"]["elevators"]
        floors = tuple(sorted(_floor_set(elevators[0]["floors"])))
        return CarDraft(next_car_id(e["id"] for e in elevators), floors, elevators[0]["id"])

    def draft_for_edit(self, elevator_id: str) -> CarDraft:
        """Return the dialog's start values for editing one car.

        Args:
            elevator_id: The car to edit.

        Raises:
            CarEditRefused: If there is no such car.
        """
        car = self._find(elevator_id)
        return CarDraft(elevator_id, tuple(sorted(_floor_set(car["floors"]))), elevator_id)

    def add(self, served_floors: Iterable[int] | None = None) -> CarList:
        """Append a copy of the first car with the smallest free id.

        Args:
            served_floors: Floors the new car serves (duplicates merge); ``None`` keeps the
                first car's floors.

        Returns:
            The new list.

        Raises:
            CarEditRefused: At ``MAX_CARS`` cars, or if the floors break a contract rule.
        """
        if self.count >= MAX_CARS:
            raise CarEditRefused((f"a building has at most {MAX_CARS} elevators",))
        chosen = None if served_floors is None else _checked_floors(served_floors)
        document = self.document
        elevators = document["building"]["elevators"]
        car = copy.deepcopy(elevators[0])
        car["id"] = next_car_id(e["id"] for e in elevators)
        if chosen is not None:
            car["floors"] = _floors_value(chosen)
        elevators.append(car)
        return self._derive(document)

    def with_floors(self, elevator_id: str, served_floors: Iterable[int]) -> CarList:
        """Replace the floors one car serves.

        A chosen set equal to the car's current set keeps the car's written form untouched.

        Args:
            elevator_id: The car to change.
            served_floors: The floors it serves (duplicates merge).

        Returns:
            The new list.

        Raises:
            CarEditRefused: If there is no such car or a contract rule is broken.
        """
        current = self._find(elevator_id)
        chosen = _checked_floors(served_floors)
        document = self.document
        car = next(e for e in document["building"]["elevators"] if e["id"] == elevator_id)
        if chosen != _floor_set(current["floors"]):
            car["floors"] = _floors_value(chosen)
        return self._derive(document)

    def remove_last(self) -> CarList:
        """Drop the last car.

        Raises:
            CarEditRefused: At ``MIN_CARS`` cars.
        """
        if self.count <= MIN_CARS:
            raise CarEditRefused((f"a building needs at least {MIN_CARS} elevator",))
        document = self.document
        del document["building"]["elevators"][-1]
        return self._derive(document)
