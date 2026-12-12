"""Common dispatch rules shared by every algorithm (feature 004, T003).

Covers assignment items 3 (dispatch algorithms), 4 (capacity) and 11 (deterministic dispatcher
behaviour), and spec FR-002 to FR-007: capacity (FR-002), eligibility (FR-003), the all-full
fallback (FR-004), tie-break by config order (FR-005), the states check (FR-006) and the
direction rule (FR-007). Research R4.

This module imports only the standard library and ``assignment_3.model``.
"""

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, TypeVar

from assignment_3.model import Elevator, ElevatorState, Request, SimulationConfig

_T = TypeVar("_T")

NEAR_TIE_REL: Final[float] = 1e-9
"""Relative gap below which the two best scores count as a near-tie (diagnostic only)."""


class Direction(StrEnum):
    """Travel direction of an elevator, read from its queue."""

    UP = "up"
    DOWN = "down"
    NONE = "none"


class ElevatorStatesMismatchError(ValueError):
    """The states are not exactly one per configured elevator (FR-006)."""


@dataclass(frozen=True, slots=True)
class Candidate:
    """An elevator that may serve a request, with its current state.

    Attributes:
        elevator: The configured elevator.
        index: Its position in the config's elevator order.
        state: Its current state.
    """

    elevator: Elevator
    index: int
    state: ElevatorState


@dataclass(frozen=True, slots=True)
class Decision:
    """Read-only diagnostic of one ``assign``; it never affects a choice.

    Attributes:
        request_id: The request decided.
        chosen: The elevator id answered.
        scores: ``(elevator_id, score)`` of the deciding step, in config order.
        best: The smallest score.
        second: The second smallest score (``None`` with one score); equals ``best`` on a tie.
        relative_gap: ``(second - best) / max(abs(best), abs(second))``; ``0.0`` when both are
            ``0.0``; ``None`` with one score.
        near_tie: ``relative_gap is not None and relative_gap < NEAR_TIE_REL``.
    """

    request_id: str
    chosen: str
    scores: tuple[tuple[str, float], ...]
    best: float
    second: float | None
    relative_gap: float | None
    near_tie: bool


def index_states(
    config: SimulationConfig, elevator_states: Iterable[ElevatorState]
) -> tuple[ElevatorState, ...]:
    """Order the states by the config's elevator order (FR-006).

    Args:
        config: The active configuration.
        elevator_states: One state per configured elevator, in any order.

    Returns:
        The states in config order.

    Raises:
        ElevatorStatesMismatchError: On an unknown id, a duplicate id or a missing elevator;
            the message names the id.
    """
    by_id: dict[str, ElevatorState] = {}
    known = {e.id for e in config.building.elevators}
    for item in elevator_states:
        if item.elevator_id not in known:
            raise ElevatorStatesMismatchError(f"unknown elevator id in states: {item.elevator_id}")
        if item.elevator_id in by_id:
            raise ElevatorStatesMismatchError(
                f"duplicate elevator id in states: {item.elevator_id}"
            )
        by_id[item.elevator_id] = item
    ordered: list[ElevatorState] = []
    for elevator in config.building.elevators:
        if elevator.id not in by_id:
            raise ElevatorStatesMismatchError(f"missing state for elevator: {elevator.id}")
        ordered.append(by_id[elevator.id])
    return tuple(ordered)


def has_room(elevator: Elevator, state: ElevatorState) -> bool:
    """Return whether the elevator can take one more passenger (FR-002).

    Args:
        elevator: The configured elevator.
        state: Its state; a ``None`` ``persons`` or ``load_kg`` counts as room.

    Returns:
        ``False`` if persons or load has reached its limit, else ``True``.
    """
    if state.persons is not None and state.persons >= elevator.max_persons:
        return False
    return not (state.load_kg is not None and state.load_kg >= elevator.max_weight_kg)


def direction(state: ElevatorState) -> Direction:
    """Return the travel direction: the first queue entry different from the floor decides.

    Args:
        state: The elevator state.

    Returns:
        ``UP`` or ``DOWN``; ``NONE`` for an empty queue or one holding only the current floor.
    """
    for target in state.queue:
        if target > state.floor:
            return Direction.UP
        if target < state.floor:
            return Direction.DOWN
    return Direction.NONE


def candidates(
    config: SimulationConfig, request: Request, elevator_states: Iterable[ElevatorState]
) -> tuple[Candidate, ...]:
    """List the elevators that may take the request, in config order (FR-002 to FR-006).

    Only elevators that stop at both ``src`` and ``dst`` are eligible. Eligible elevators
    without room are dropped when at least one eligible elevator has room; when all eligible
    elevators are full, every eligible one is returned (recorded 003 deviation). When no
    elevator serves the pair (contract rule 6 forbids such requests), the result is empty.

    Args:
        config: The active configuration.
        request: The request to place.
        elevator_states: One state per configured elevator, in any order.

    Returns:
        The candidates in config order.

    Raises:
        ElevatorStatesMismatchError: If the states do not match the configured elevators.
    """
    states = index_states(config, elevator_states)
    eligible = tuple(
        Candidate(elevator=e, index=i, state=states[i])
        for i, e in enumerate(config.building.elevators)
        if e.serves(request.src, request.dst)
    )
    with_room = tuple(c for c in eligible if has_room(c.elevator, c.state))
    return with_room if with_room else eligible


def pick_min(items: Iterable[_T], key: Callable[[_T], float]) -> _T:
    """Return the first item with the smallest key (the first wins ties; ids are not compared).

    Args:
        items: The items, in tie-break order.
        key: Maps an item to its score.

    Returns:
        The first item whose key is smallest.

    Raises:
        ValueError: If ``items`` is empty.
    """
    iterator = iter(items)
    try:
        best = next(iterator)
    except StopIteration:
        raise ValueError("pick_min of an empty sequence") from None
    best_key = key(best)
    for item in iterator:
        item_key = key(item)
        if item_key < best_key:
            best, best_key = item, item_key
    return best


def make_decision(request_id: str, chosen: str, scores: Sequence[tuple[str, float]]) -> Decision:
    """Build the diagnostic ``Decision`` of one ``assign``.

    Args:
        request_id: The request decided.
        chosen: The elevator id answered; must be one of the scored ids.
        scores: ``(elevator_id, score)`` pairs in config order; every score must be finite.

    Returns:
        The decision record.

    Raises:
        ValueError: If ``scores`` is empty, a score is not finite, or ``chosen`` is not among
            the ids.
    """
    if not scores:
        raise ValueError("scores must not be empty")
    for elevator_id, score in scores:
        if not math.isfinite(score):
            raise ValueError(f"score for {elevator_id} must be finite, got {score}")
    if chosen not in {elevator_id for elevator_id, _ in scores}:
        raise ValueError(f"chosen elevator {chosen} is not among the scores")
    ordered = sorted(score for _, score in scores)
    best = ordered[0]
    second: float | None = ordered[1] if len(ordered) > 1 else None
    relative_gap: float | None = None
    if second is not None:
        scale = max(abs(best), abs(second))
        relative_gap = 0.0 if scale == 0.0 else (second - best) / scale
    return Decision(
        request_id=request_id,
        chosen=chosen,
        scores=tuple(scores),
        best=best,
        second=second,
        relative_gap=relative_gap,
        near_tie=relative_gap is not None and relative_gap < NEAR_TIE_REL,
    )
