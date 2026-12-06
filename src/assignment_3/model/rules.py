"""Semantic rules the contract schema cannot check (contract section 13, research.md R6).

Rules 1-5 and 7 run on the raw ``config.json`` dict after it passed the schema and before model
objects are built, so each violation carries a JSON path. To avoid follow-on errors, rules 2 and 3
skip an elevator whose own floor range failed rule 4, and rules 2 and 7 skip checks against a
building range that failed rule 4. Integer fields are converted with ``int()``: the schema already
requires JSON integers, which may only be whole-number floats such as ``10.0``. Rules 6 and 8
check run-time messages (Request, Response) against a built Building.
"""

from collections.abc import Iterable, Iterator, Mapping
from itertools import chain, islice
from typing import Any

from assignment_3.model.building import Building
from assignment_3.model.errors import Violation
from assignment_3.model.floors import Floors, FloorsForm
from assignment_3.model.messages import Request, Response

MAX_LISTED_FLOORS = 10
NO_RULE_LAST = 1_000  # sorts violations without a rule number after every numbered rule


def _violation(rule: int, path: str, message: str) -> Violation:
    return Violation("semantic", rule, path, message)


def _path_key(path: str) -> tuple[tuple[int, int | str], ...]:
    """Sort key that orders list indices numerically (``/2`` before ``/10``)."""
    parts = path.split("/")[1:]
    return tuple((0, int(part)) if part.isdigit() else (1, part) for part in parts)


def _sort_key(violation: Violation) -> tuple[int, tuple[tuple[int, int | str], ...]]:
    """Sort by rule number (unnumbered last), then by path with numeric list indices."""
    rule = NO_RULE_LAST if violation.rule is None else violation.rule
    return (rule, _path_key(violation.path))


def _floors_or_reversed(data: Any, path: str) -> tuple[Floors | None, Violation | None]:
    """Build Floors from raw contract data, or report rule 4 for a reversed range."""
    if isinstance(data, Mapping):
        low, high = int(data["min"]), int(data["max"])
        if high < low:
            return None, _violation(4, path, f"floors max {high} is below min {low}")
        return Floors.from_range(low, high), None
    return Floors.from_list(int(floor) for floor in data), None


def _count_inside(floors: Floors, container: Floors) -> int:
    if container.form is FloorsForm.RANGE and floors.form is FloorsForm.RANGE:
        return max(
            0, min(floors.highest, container.highest) - max(floors.lowest, container.lowest) + 1
        )
    smaller, larger = (
        (container, floors) if container.form is FloorsForm.LIST else (floors, container)
    )
    return sum(1 for floor in smaller if floor in larger)


def _describe_missing(floors: Floors, container: Floors) -> str | None:
    """Describe the floors of ``floors`` outside ``container`` without expanding huge ranges."""
    missing_count = len(floors) - _count_inside(floors, container)
    if missing_count == 0:
        return None
    outside: Iterator[int]
    if floors.form is FloorsForm.RANGE and container.form is FloorsForm.RANGE:
        below = range(floors.lowest, min(floors.highest, container.lowest - 1) + 1)
        above = range(max(floors.lowest, container.highest + 1), floors.highest + 1)
        outside = chain(below, above)
    else:  # one side is a list, so a miss is found within len(list) + 1 steps
        outside = (floor for floor in floors if floor not in container)
    shown = ", ".join(str(floor) for floor in islice(outside, MAX_LISTED_FLOORS))
    more = missing_count - min(missing_count, MAX_LISTED_FLOORS)
    suffix = f" and {more} more" if more else ""
    return f"floors {shown}{suffix} are not building floors"


def _elevator_violations(
    position: int, elevator: Mapping[str, Any], building_floors: Floors | None
) -> Iterable[Violation]:
    base = f"/building/elevators/{position}"
    floors, reversed_range = _floors_or_reversed(elevator["floors"], f"{base}/floors")
    if reversed_range is not None:
        yield reversed_range
    if floors is not None and building_floors is not None:
        missing = _describe_missing(floors, building_floors)
        if missing is not None:
            yield _violation(2, f"{base}/floors", missing)
    if floors is not None:
        initial = int(elevator["initial_floor"])
        if initial not in floors:
            message = f"initial_floor {initial} is not one of the elevator's floors"
            yield _violation(3, f"{base}/initial_floor", message)
    boarding = elevator["boarding_time_s"]
    if boarding["min"] > boarding["mean"]:
        message = f"boarding_time_s min {boarding['min']} is above mean {boarding['mean']}"
        yield _violation(5, f"{base}/boarding_time_s/min", message)


def config_rule_violations(data: Mapping[str, Any]) -> tuple[Violation, ...]:
    """Check rules 1-5 and 7 on a ``config.json`` document that already passed the schema.

    Args:
        data: The parsed document (it is not changed).

    Returns:
        Every violation, sorted by rule number and then path; empty when the config complies.
    """
    building = data["building"]
    found: list[Violation] = []
    building_floors, reversed_range = _floors_or_reversed(building["floors"], "/building/floors")
    if reversed_range is not None:
        found.append(reversed_range)

    first_position: dict[str, int] = {}
    for position, elevator in enumerate(building["elevators"]):
        elevator_id = elevator["id"]
        if elevator_id in first_position:
            earlier = f"/building/elevators/{first_position[elevator_id]}"
            message = f"elevator id {elevator_id!r} is already used by {earlier}"
            found.append(_violation(1, f"/building/elevators/{position}/id", message))
        else:
            first_position[elevator_id] = position
        found.extend(_elevator_violations(position, elevator, building_floors))

    lobby = building.get("metadata", {}).get("lobby_floor")
    if lobby is not None and building_floors is not None and int(lobby) not in building_floors:
        message = f"lobby_floor {lobby} is not a building floor"
        found.append(_violation(7, "/building/metadata/lobby_floor", message))

    return tuple(sorted(found, key=_sort_key))


def request_violations(request: Request, building: Building) -> tuple[Violation, ...]:
    """Check rule 6: ``src != dst`` and at least one elevator stops at both floors.

    Paths are relative to the Request message: ``/src`` or ``/dst`` when no elevator stops at that
    floor, the root ``""`` when each floor is served but no single elevator serves both.

    Args:
        request: The request to check.
        building: The building it is made in.

    Returns:
        The violations, sorted by path; empty when the request can be served.
    """
    found: list[Violation] = []
    if request.src == request.dst:
        found.append(_violation(6, "/dst", f"src and dst are the same floor {request.dst}"))
    ends = [("src", request.src)]
    if request.dst != request.src:  # one floor is checked once, not reported twice
        ends.append(("dst", request.dst))
    unserved = [
        (name, floor)
        for name, floor in ends
        if not any(elevator.stops_at(floor) for elevator in building.elevators)
    ]
    for name, floor in unserved:
        found.append(_violation(6, f"/{name}", f"no elevator stops at floor {floor}"))
    if not unserved and not building.eligible_elevators(request.src, request.dst):
        message = f"no single elevator stops at both {request.src} and {request.dst}"
        found.append(_violation(6, "", message))
    return tuple(sorted(found, key=_sort_key))


def response_violations(
    response: Response, request: Request, building: Building
) -> tuple[Violation, ...]:
    """Check rule 8 for a dispatcher's answer, plus that it answers this request.

    Rule 8: the assigned elevator exists and stops at both ``src`` and ``dst`` (path
    ``/elevator_id``). A ``request_id`` that differs from the request's is reported without a
    rule number (path ``/request_id``). Paths are relative to the Response message.

    Args:
        response: The dispatcher's answer.
        request: The request it answers.
        building: The building.

    Returns:
        The violations, rule 8 first; empty when the response is acceptable.
    """
    found: list[Violation] = []
    if not building.has_elevator(response.elevator_id):
        message = f"unknown elevator id {response.elevator_id!r}"
        found.append(_violation(8, "/elevator_id", message))
    elif not building.elevator(response.elevator_id).serves(request.src, request.dst):
        message = (
            f"elevator {response.elevator_id!r} does not stop at both "
            f"{request.src} and {request.dst}"
        )
        found.append(_violation(8, "/elevator_id", message))
    if response.request_id != request.request_id:
        message = (
            f"response is for {response.request_id!r}, but the request is {request.request_id!r}"
        )
        found.append(Violation("semantic", None, "/request_id", message))
    return tuple(sorted(found, key=_sort_key))
