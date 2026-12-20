"""Regenerate the parity vectors (feature 004, T016; item 11; FR-021, research R9).

Run from the repository root:

    uv run python scripts/regenerate_parity_vectors.py [--out DIR]

Writes the 15 files of the scenario table in
``specs/004-dispatchers/contracts/parity-vectors.md`` to ``DIR`` (default ``parity/vectors``):
11 strict files (the parity building or hand-built ``custom`` buildings, every number a
multiple of 1/8 or, in soak files, of 1/1024) and 4 real files on the example building. The
answers come from the registry's local dispatchers; each ``Response`` is followed by the
``score_gap`` of the dispatcher's ``last_decision()``. Soak files are built from the committed
``parity/inputs`` files only. This script never imports ``assignment_3.engine``, so an engine
change cannot change the vectors.
"""

import argparse
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Final, Literal

from assignment_3.dispatch.parity import (
    InputsLine,
    ScoreGap,
    VectorHeader,
    VectorLine,
    parity_config,
    read_inputs,
)
from assignment_3.dispatch.registry import create_dispatcher
from assignment_3.model import (
    DispatcherName,
    DispatcherParams,
    ElevatorState,
    Request,
    SimulationConfig,
    load_simulation_config,
    parse_simulation_config,
)

# scripts/parity_files.py sits next to this file; the folder is not on sys.path when the
# script is run with runpy or from another working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from parity_files import write_vector  # noqa: E402

ROOT: Final = Path(__file__).resolve().parents[1]
DEFAULT_OUT: Final = ROOT / "parity" / "vectors"
INPUTS: Final = ROOT / "parity" / "inputs"
EXAMPLE_CONFIG: Final = ROOT / "contracts" / "example.config.json"

FCFS: Final = DispatcherName.FCFS
SCAN: Final = DispatcherName.SCAN
COST: Final = DispatcherName.COST_INSERTION

Building = Literal["parity", "custom", "example"]
Stream = list[InputsLine]


# ------------------------------------------------------------------------------ builders


def elevator(
    elevator_id: str,
    floors: tuple[int, int] | list[int],
    *,
    initial_floor: int = 0,
    door_open: float = 1.0,
) -> dict[str, Any]:
    """Build one contract elevator dict; every number is a multiple of 1/8.

    A tuple gives the ``{"min", "max"}`` form, a list the explicit form. 8 persons, 640 kg,
    speed 2 floors/s, acceleration 1 floor/s^2, doors close in 1 s, boarding mean 0.5 s.
    """
    shape: dict[str, int] | list[int] = (
        {"min": floors[0], "max": floors[1]} if isinstance(floors, tuple) else list(floors)
    )
    return {
        "id": elevator_id,
        "floors": shape,
        "initial_floor": initial_floor,
        "max_weight_kg": 640.0,
        "max_persons": 8,
        "door_open_s": door_open,
        "door_close_s": 1.0,
        "max_speed_floors_per_s": 2.0,
        "acceleration_floors_per_s2": 1.0,
        "boarding_time_s": {"mean": 0.5, "std": 0.25, "min": 0.25},
    }


def custom(
    name: str, elevators: Sequence[dict[str, Any]], floors: tuple[int, int]
) -> SimulationConfig:
    """Build a validated hand-made configuration, keeping the elevator order."""
    document = {
        "seed": 1,
        "building": {
            "name": name,
            "floors": {"min": floors[0], "max": floors[1]},
            "elevators": list(elevators),
        },
    }
    return parse_simulation_config(document)


def st(
    elevator_id: str,
    time_s: float,
    floor: int,
    queue: Sequence[int] = (),
    persons: int = 0,
    load_kg: float = 0.0,
) -> ElevatorState:
    """Build an ``ElevatorState`` with ``persons`` and ``load_kg`` filled, as the engine does."""
    return ElevatorState(elevator_id, time_s, floor, tuple(queue), persons, load_kg)


def step(
    states: Iterable[ElevatorState], request_id: str, time_s: float, src: int, dst: int
) -> Stream:
    """One protocol step: the states, then the request."""
    return [*states, Request(request_id, time_s, src, dst)]


# ------------------------------------------------------------------------------ the streams


def basic_steps() -> Stream:
    """Ten requests on the parity building's ids and floors (E1: -2..20, E2: 0 and 10..20)."""
    e2_late = [12, 13, 14, 15, 18, 20, 10, 0]
    return [
        *step([st("E1", 0.0, 0), st("E2", 0.0, 10)], "B01", 0.0, 0, 15),
        *step([st("E1", 2.5, 0), st("E2", 2.5, 6, [0, 15])], "B02", 2.5, 0, 12),
        *step([st("E1", 5.0, 1, [7], 1, 75.5), st("E2", 5.0, 3, [0, 12, 15])], "B03", 5.0, 3, 7),
        *step(
            [st("E1", 7.25, 2, [3, 7], 1, 75.5), st("E2", 7.25, 1, [0, 12, 15])],
            "B04",
            7.25,
            18,
            0,
        ),
        *step(
            [st("E1", 9.5, 3, [3, 7], 1, 75.5), st("E2", 9.5, 0, [0, 12, 15, 18, 0], 2, 150.25)],
            "B05",
            9.5,
            11,
            -2,
        ),
        *step(
            [
                st("E1", 12.0, 3, [7, 11, -2], 2, 151.0),
                st("E2", 12.0, 2, [12, 15, 18, 0], 2, 150.25),
            ],
            "B06",
            12.0,
            0,
            20,
        ),
        *step(
            [
                st("E1", 15.5, 5, [7, 11, -2], 2, 151.0),
                st("E2", 15.5, 0, [0, 12, 15, 18, 20, 0], 2, 150.25),
            ],
            "B07",
            15.5,
            14,
            0,
        ),
        *step(
            [
                st("E1", 20.0, 7, [7, 11, -2], 2, 151.0),
                st("E2", 20.0, 9, [12, 14, 15, 18, 20, 0], 3, 230.5),
            ],
            "B08",
            20.0,
            10,
            13,
        ),
        *step(
            [st("E1", 24.125, 8, [11, -2], 1, 75.5), st("E2", 24.125, 11, e2_late, 3, 230.5)],
            "B09",
            24.125,
            19,
            -1,
        ),
        *step(
            [
                st("E1", 30.0, 11, [11, 19, -2, -1], 1, 75.5),
                st("E2", 30.0, 12, e2_late, 3, 230.5),
            ],
            "B10",
            30.0,
            0,
            16,
        ),
    ]


def fcfs_edge() -> Stream:
    """Partial floors, the E10/E2 config-order tie, all-full, weight-full, then a reset."""
    first = custom(
        "FCFS edge",
        [elevator("E10", (0, 10)), elevator("E2", (0, 10)), elevator("E3", [0, 2, 4, 6, 8])],
        (0, 10),
    )
    second = custom(
        "FCFS edge after reset",
        [elevator("E2", (0, 5)), elevator("E10", (0, 5), initial_floor=5)],
        (0, 5),
    )
    return [
        first,
        # E10 and E2 tie (E3 does not serve 1 or 3): config order, not text order, wins.
        *step([st("E10", 0.0, 0), st("E2", 0.0, 0), st("E3", 0.0, 0)], "F01", 0.0, 1, 3),
        # All three serve 2 and 8; the partial-floor E3 is free first.
        *step(
            [st("E10", 1.0, 0, [1, 3]), st("E2", 1.0, 5, [9], 1, 80.0), st("E3", 1.0, 0)],
            "F02",
            1.0,
            2,
            8,
        ),
        # E3 does not serve 3 or 5.
        *step(
            [st("E10", 2.0, 1, [1, 3]), st("E2", 2.0, 6, [9], 1, 80.0), st("E3", 2.0, 1, [2, 8])],
            "F03",
            2.0,
            3,
            5,
        ),
        # Both eligible elevators are full by persons: the answer is still one of them.
        *step(
            [
                st("E10", 3.0, 2, [3, 5], 8, 600.0),
                st("E2", 3.0, 7, [9], 8, 600.0),
                st("E3", 3.0, 2, [2, 8]),
            ],
            "F04",
            3.0,
            1,
            9,
        ),
        # E10 is full by weight.
        *step(
            [
                st("E10", 4.0, 3, [3, 5, 9], 5, 640.0),
                st("E2", 4.0, 8, [9, 1, 9], 2, 160.0),
                st("E3", 4.0, 2, [8], 1, 80.0),
            ],
            "F05",
            4.0,
            4,
            0,
        ),
        second,
        *step([st("E2", 0.0, 0), st("E10", 0.0, 5)], "F06", 0.0, 3, 1),
        *step([st("E2", 0.5, 1, [3, 1]), st("E10", 0.5, 5)], "F07", 0.5, 4, 0),
    ]


def scan_edge() -> Stream:
    """Idle cars, source at the reported floor, a passed down-call, all-full, then a reset."""
    first = custom("SCAN edge", [elevator("A", (0, 10)), elevator("B", (0, 10))], (0, 10))
    second = custom(
        "SCAN edge after reset",
        [elevator("P", [0, 3, 6, 9]), elevator("Q", (0, 10)), elevator("R", (0, 10))],
        (0, 10),
    )
    return [
        first,
        *step([st("A", 0.0, 2), st("B", 0.0, 7)], "S01", 0.0, 6, 1),
        *step([st("A", 1.0, 4, [8], 1, 80.0), st("B", 1.0, 7, [6, 1])], "S02", 1.0, 4, 9),
        *step([st("A", 2.0, 6, [8, 9], 2, 160.0), st("B", 2.0, 2, [1], 1, 80.0)], "S03", 2.0, 3, 1),
        *step([st("A", 3.0, 7, [8, 9], 2, 160.0), st("B", 3.0, 0)], "S04", 3.0, 9, 5),
        *step([st("A", 4.0, 8, [9], 8, 600.0), st("B", 4.0, 0, [3], 8, 600.0)], "S05", 4.0, 5, 2),
        second,
        *step([st("P", 0.0, 3), st("Q", 0.0, 8), st("R", 0.0, 2, [5])], "S06", 0.0, 6, 9),
        *step([st("P", 1.0, 4, [6, 9]), st("Q", 1.0, 8), st("R", 1.0, 3, [5])], "S07", 1.0, 3, 0),
    ]


#: Car B's door time in the cap segment: B's cost (2 * 200 + 3.5 = 403.5) lies between A's
#: cost with the hard cap (400.48...: the oldest passenger is forgotten) and without it
#: (406.65...), so the cap decides the answer to CAPX (tests/dispatch/test_parity_vectors.py).
CAP_DOOR_B: Final = 200.0


def cap_segment() -> Stream:
    """65 passengers only car A serves, so A's book passes 64; then CAPX, decided by the cap."""
    config = custom(
        "Hard cap",
        [elevator("A", (0, 10)), elevator("B", [0, 1], door_open=CAP_DOOR_B)],
        (0, 10),
    )
    lines: Stream = [config, *step([st("A", 0.0, 0), st("B", 0.0, 0)], "CAPK00", 0.0, 5, 10)]
    for i in range(1, 65):
        t = i / 8
        lines += step([st("A", t, 0, [2, 5, 9, 10]), st("B", t, 0)], f"CAPK{i:02d}", t, 2, 9)
    lines += step([st("A", 8.25, 0, [2, 5, 9, 10]), st("B", 8.25, 0)], "CAPX", 8.25, 0, 1)
    return lines


#: Long request ids (parity-vectors.md, C++ requirement 9: at most 63 bytes). A UUID plus a
#: re-request suffix (40 characters), and an id of exactly the limit. The firmware must
#: echo both whole in its Response.
LONG_ID: Final = "3f2b8c1e-9a4d-4e7b-b6c5-1d2e3f4a5b6c-123"
LIMIT_ID: Final = "L" * 63


def costins_edge() -> Stream:
    """Config-order tie, a ghost, all-full, long ids, a reset, the hard cap."""
    config = custom("CostInsertion edge", [elevator("A", (0, 10)), elevator("B", (0, 10))], (0, 10))
    return [
        config,
        *step([st("A", 0.0, 0), st("B", 0.0, 0)], "C01", 0.0, 0, 8),
        *step([st("A", 5.0, 3, [8], 1, 80.0), st("B", 5.0, 0)], "C02", 5.0, 10, 8),
        # C01 was delivered at 8, but 8 stays in the queue for C02: a ghost, which the
        # persons cap (persons 0) drops.
        *step([st("A", 12.0, 8, [10, 8]), st("B", 12.0, 0)], "C03", 12.0, 2, 6),
        *step(
            [st("A", 14.0, 9, [10, 8], 8, 600.0), st("B", 14.0, 1, [2, 6], 8, 600.0)],
            "C04",
            14.0,
            4,
            7,
        ),
        *step([st("A", 20.0, 7, [10]), st("B", 20.0, 6, [7])], LONG_ID, 20.0, 3, 9),
        *step([st("A", 21.0, 7, [10]), st("B", 21.0, 6, [7, 3, 9])], LIMIT_ID, 21.0, 1, 5),
        *cap_segment(),
    ]


def alpha_design() -> Stream:
    """The T011 stream: on r2, alpha 0 picks A and alpha 1 picks B."""
    config = custom("Alpha design", [elevator("A", (0, 10)), elevator("B", (0, 10))], (0, 10))
    return [
        config,
        *step([st("A", 0.0, 0), st("B", 0.0, 0)], "r1", 0.0, 0, 8),
        *step([st("A", 0.0, 4, [8], 1, 80.0), st("B", 0.0, 5)], "r2", 0.0, 4, 8),
    ]


# ------------------------------------------------------------------------------ answering


def answer(
    algorithm: DispatcherName, alpha: float, stream: Sequence[InputsLine]
) -> list[VectorLine]:
    """Answer a stream with a fresh dispatcher, adding each ``Response`` and ``score_gap``."""
    dispatcher = create_dispatcher(DispatcherParams(name=algorithm, alpha=alpha, fallback=FCFS))
    out: list[VectorLine] = []
    states: list[ElevatorState] = []
    for line in stream:
        out.append(line)
        if isinstance(line, SimulationConfig):
            dispatcher.configure(line)
            states = []
        elif isinstance(line, ElevatorState):
            states.append(line)
        else:
            assert isinstance(line, Request), line
            out.append(dispatcher.assign(line, tuple(states)))
            decision = dispatcher.last_decision()  # type: ignore[attr-defined]
            out.append(ScoreGap.from_decision(decision))
            states = []
    return out


def write(
    out_dir: Path,
    name: str,
    algorithm: DispatcherName,
    alpha: float | None,
    building: Building,
    stream: Sequence[InputsLine],
) -> None:
    """Answer ``stream`` and write it as ``<out_dir>/<name>.jsonl``."""
    lines = answer(algorithm, 1.0 if alpha is None else alpha, stream)
    near_ties = sum(1 for line in lines if isinstance(line, ScoreGap) and line.near_tie)
    header = VectorHeader(
        parity_vector=1,
        algorithm=algorithm,
        params={} if alpha is None else {"alpha": alpha},
        scenario=name,
        building=building,
        numbers="shortest" if building == "example" else "exact",
        near_ties=near_ties,
    )
    write_vector(out_dir / f"{name}.jsonl", header, lines)


def soak(name: str) -> Stream:
    """The lines of a committed soak inputs file."""
    _, lines = read_inputs(INPUTS / f"{name}.jsonl")
    return list(lines)


def regenerate(out_dir: Path) -> list[str]:
    """Write all 15 vectors to ``out_dir``; return their names in writing order."""
    out_dir.mkdir(parents=True, exist_ok=True)
    parity: Stream = [parity_config(), *basic_steps()]
    example: Stream = [load_simulation_config(EXAMPLE_CONFIG), *basic_steps()]
    jobs: list[tuple[str, DispatcherName, float | None, Building, Stream]] = [
        ("fcfs_basic", FCFS, None, "parity", parity),
        ("fcfs_edge", FCFS, None, "custom", fcfs_edge()),
        ("scan_basic", SCAN, None, "parity", parity),
        ("scan_edge", SCAN, None, "custom", scan_edge()),
        ("costins_a1_basic", COST, 1.0, "parity", parity),
        ("costins_a1_edge", COST, 1.0, "custom", costins_edge()),
        ("costins_a1_alpha_design", COST, 1.0, "custom", alpha_design()),
        ("costins_a0_alpha_design", COST, 0.0, "custom", alpha_design()),
        ("fcfs_soak", FCFS, None, "parity", soak("soak_200_parity")),
        ("scan_soak", SCAN, None, "parity", soak("soak_200_parity")),
        ("costins_a1_soak", COST, 1.0, "parity", soak("soak_200_parity")),
        ("fcfs_example", FCFS, None, "example", example),
        ("scan_example", SCAN, None, "example", example),
        ("costins_a1_example", COST, 1.0, "example", example),
        ("costins_a1_example_soak", COST, 1.0, "example", soak("soak_200_example")),
    ]
    for name, algorithm, alpha, building, stream in jobs:
        write(out_dir, name, algorithm, alpha, building, stream)
    return [job[0] for job in jobs]


def main(argv: Sequence[str] | None = None) -> int:
    """Parse ``--out`` and regenerate the vectors."""
    parser = argparse.ArgumentParser(description="Regenerate the parity vectors.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder")
    args = parser.parse_args(argv)
    for name in regenerate(args.out):
        print(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
