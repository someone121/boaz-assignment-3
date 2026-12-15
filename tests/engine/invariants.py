"""Post-run invariant checker for engine tests (T009, SC-002, constitution V).

Works only from the written files and the run's inputs, so it checks any run the same way:

- every passenger is delivered (following re-request chains in failed_requests.csv);
- every served request has exactly ASSIGN, PICKUP, DROPOFF, in that order;
- no failed attempt keeps rows in output.csv;
- no capacity breach: persons and load per elevator are rebuilt from PICKUP/DROPOFF rows, with
  weights from ``passenger_weight`` keyed on the original id (at one time, DROPOFFs come first);
- every DROPOFF is later than the passenger's original call.

``check_floor_steps`` (T019) adds the floor-jump check: it drives an engine in small steps and
checks from its snapshots that each car's floor changes by at most 1 between two of them.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from assignment_3.engine import Snapshot
from assignment_3.model import (
    Request,
    RuntimeConfig,
    SimulationConfig,
    SimulationRandom,
    passenger_weight,
)


class _SteppedEngine(Protocol):
    """What ``check_floor_steps`` needs: ``EngineApi``'s ``advance`` and ``snapshot``."""

    def advance(self, dt_s: float) -> None:
        """Move time forward."""
        ...

    def snapshot(self) -> Snapshot:
        """The run now."""
        ...


_EXPECTED = ("ASSIGN", "PICKUP", "DROPOFF")
_WEIGHT_TOLERANCE_KG = 1e-9


def _read(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _chains(
    requests: Sequence[Request], failed: list[dict[str, str]]
) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """Follow each request's re-request chain, whatever the order of the failed rows.

    Returns:
        ``(original, final, problems)``: the original id of every attempt id, the last id of
        each original request's chain, and one problem per chain that loops.
    """
    next_id = {row["request_id"]: row["new_request_id"] for row in failed}
    original: dict[str, str] = {}
    final: dict[str, str] = {}
    problems = []
    for request in requests:
        current, seen = request.request_id, {request.request_id}
        original[current] = request.request_id
        while current in next_id:
            current = next_id[current]
            if current in seen:
                problems.append(f"{request.request_id}: re-request chain loops back to {current}")
                break
            seen.add(current)
            original[current] = request.request_id
        final[request.request_id] = current
    return original, final, problems


def _check_rows(by_id: dict[str, list[dict[str, str]]], failed_ids: set[str]) -> list[str]:
    problems = []
    for request_id, rows in by_id.items():
        if request_id in failed_ids:
            problems.append(f"{request_id}: failed attempt still has rows in output.csv")
            continue
        events = tuple(row["event"] for row in rows)
        if events != _EXPECTED:
            problems.append(
                f"{request_id}: rows {','.join(events)} (expected {','.join(_EXPECTED)})"
            )
            continue
        times = [float(row["time_s"]) for row in rows]
        if times != sorted(times):
            shown = ", ".join(f"{t:.2f}" for t in times)
            problems.append(f"{request_id}: times {shown} go backwards")
    return problems


def _check_delivery(
    requests: Sequence[Request],
    by_id: dict[str, list[dict[str, str]]],
    final: dict[str, str],
) -> list[str]:
    problems = []
    for request in requests:
        rows = by_id.get(final[request.request_id], [])
        dropoffs = [row for row in rows if row["event"] == "DROPOFF"]
        if not dropoffs:
            problems.append(f"{request.request_id}: not delivered")
            continue
        dropoff_s = float(dropoffs[0]["time_s"])
        if not dropoff_s > request.time_s:
            problems.append(
                f"{request.request_id}: DROPOFF at {dropoff_s:.2f} is not after the call at "
                f"{request.time_s:.2f}"
            )
    return problems


def _check_capacity(
    config: SimulationConfig,
    runtime: RuntimeConfig,
    rows: list[dict[str, str]],
    original: dict[str, str],
) -> list[str]:
    rng = SimulationRandom(config.seed)
    moves: dict[str, list[tuple[float, int, str]]] = defaultdict(list)
    for row in rows:
        if row["event"] in ("PICKUP", "DROPOFF"):
            order = 0 if row["event"] == "DROPOFF" else 1
            moves[row["elevator_id"]].append((float(row["time_s"]), order, row["request_id"]))
    problems = []
    for elevator in config.building.elevators:
        persons, load = 0, 0.0
        for time_s, order, request_id in sorted(moves[elevator.id]):
            root = original.get(request_id, request_id)
            weight = passenger_weight(rng, root, runtime.passenger_weight_kg)
            persons += 1 if order else -1
            load += weight if order else -weight
            if persons > elevator.max_persons:
                problems.append(
                    f"{elevator.id}: {persons} persons at {time_s:.2f} (max {elevator.max_persons})"
                )
            if load > elevator.max_weight_kg + _WEIGHT_TOLERANCE_KG:
                problems.append(
                    f"{elevator.id}: load {load:.2f} kg at {time_s:.2f} "
                    f"(max {elevator.max_weight_kg})"
                )
    return problems


def check_run(
    config: SimulationConfig,
    runtime: RuntimeConfig,
    requests: Sequence[Request],
    output_csv: Path,
    failed_csv: Path,
) -> list[str]:
    """Return every broken invariant of a finished run, as readable messages (empty if none).

    Args:
        config: The run's configuration.
        runtime: The run's runtime configuration (for the weight distribution).
        requests: Every request of the run (file and manual), with their original call times.
        output_csv: The written output.csv.
        failed_csv: The written failed_requests.csv; a missing file means no failed attempts.
    """
    rows = _read(output_csv)
    failed = _read(failed_csv)
    original, final, problems = _chains(requests, failed)
    by_id: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        by_id[row["request_id"]].append(row)
    elevators = {elevator.id for elevator in config.building.elevators}
    for rid in list(by_id):
        if rid not in original:
            problems.append(f"{rid}: not a request of this run")
            del by_id[rid]
            continue
        for bad in sorted({row["elevator_id"] for row in by_id[rid]} - elevators):
            problems.append(f"{rid}: unknown elevator {bad}")
    problems += _check_rows(by_id, {row["request_id"] for row in failed})
    problems += _check_delivery(requests, by_id, final)
    kept = [row for row in rows if row["request_id"] in by_id]
    problems += _check_capacity(config, runtime, kept, original)
    return problems


def check_floor_steps(
    engine: _SteppedEngine, *, step_s: float = 0.05, max_steps: int = 1_000_000
) -> list[str]:
    """Advance ``engine`` in ``step_s`` steps until finished; report every floor jump.

    The step must be short enough that no car covers a whole floor in one step (with top speeds
    of a few floors per second, 0.05 s is plenty). Each car's ``floor`` may change by at most 1
    between two consecutive snapshots (FR-005, constitution V).

    Args:
        engine: The engine to drive; left finished (or at ``max_steps``).
        step_s: The step in seconds.
        max_steps: Stops a run that never finishes.

    Returns:
        One message per jump, plus one if the run did not finish; empty if none.
    """
    problems: list[str] = []
    previous = engine.snapshot()
    for _ in range(max_steps):
        if previous.finished:
            return problems
        engine.advance(step_s)
        current = engine.snapshot()
        for before, after in zip(previous.elevators, current.elevators, strict=True):
            if abs(after.floor - before.floor) > 1:
                problems.append(
                    f"{after.elevator_id}: floor {before.floor} -> {after.floor} between "
                    f"{previous.time_s:.2f} and {current.time_s:.2f}"
                )
        previous = current
    problems.append(f"run not finished after {max_steps} steps")
    return problems
