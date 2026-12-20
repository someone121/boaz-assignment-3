"""Capture the soak inputs for the parity vectors (feature 004, T015; item 11; research R9).

Run by hand only, from the repository root:

    uv run python scripts/capture_soak_inputs.py

It runs 003's public engine API once per building (the parity building and the example
building) on the same seeded 200-request stream. A recording wrapper around the final
``FcfsDispatcher`` records every ``configure`` and ``assign`` input. The parity file's
``time_s`` and ``load_kg`` are rounded to multiples of 1/1024; the example file keeps the
engine's values. Re-capturing is a deliberate, reviewed change: the regeneration script reads
only these files, so a later engine change cannot change the vectors.
"""

import dataclasses
import random
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final, Literal

from assignment_3.dispatch import FcfsDispatcher
from assignment_3.dispatch.parity import InputsHeader, InputsLine, parity_config
from assignment_3.engine import SimulationEngine
from assignment_3.model import (
    DispatcherName,
    ElevatorState,
    Request,
    Response,
    SimulationConfig,
    load_runtime_config,
    load_simulation_config,
)

# scripts/parity_files.py sits next to this file; the folder is not on sys.path when the
# script is run with runpy or from another working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from parity_files import write_inputs  # noqa: E402

ROOT: Final = Path(__file__).resolve().parents[1]
OUT_DIR: Final = ROOT / "parity" / "inputs"
EXAMPLE_CONFIG: Final = ROOT / "contracts" / "example.config.json"
SEED: Final = 2026
COUNT: Final = 200
STEP: Final = 1024


class RecordingFcfs:
    """``FcfsDispatcher`` that records every input it receives, in protocol order."""

    name: DispatcherName = DispatcherName.FCFS

    def __init__(self) -> None:
        """Create the wrapper with an empty record."""
        self._inner = FcfsDispatcher()
        self.lines: list[InputsLine] = []

    def configure(self, config: SimulationConfig) -> None:
        """Record the configuration, then configure the wrapped dispatcher."""
        self.lines.append(config)
        self._inner.configure(config)

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Record the states and the request, then answer with the wrapped dispatcher."""
        self.lines.extend(elevator_states)
        self.lines.append(request)
        return self._inner.assign(request, elevator_states)


def make_requests(seed: int = SEED, count: int = COUNT) -> list[Request]:
    """Build the seeded stream: lobby up, lobby down and inter-floor trips, 2 to 14 s apart.

    Every time is a multiple of 1/8. Every trip is valid for both buildings (they have the same
    elevators and floors): E1 serves every floor from -2 to 20.
    """
    rng = random.Random(seed)
    floors = [f for f in range(-2, 21) if f != 0]
    t = 0.0
    out: list[Request] = []
    for i in range(1, count + 1):
        t += rng.randint(16, 112) / 8
        roll = rng.random()
        if roll < 0.4:
            src, dst = 0, rng.choice(floors)
        elif roll < 0.75:
            src, dst = rng.choice(floors), 0
        else:
            src = rng.choice(floors)
            dst = rng.choice([f for f in floors if f != src])
        out.append(Request(request_id=f"S{i:03d}", time_s=t, src=src, dst=dst))
    return out


def _to_grid(value: float) -> float:
    """Round to the nearest multiple of 1/1024 (exact in binary)."""
    return round(value * STEP) / STEP


def round_state(line: InputsLine) -> InputsLine:
    """Round an ``ElevatorState``'s ``time_s`` and ``load_kg`` to the 1/1024 grid."""
    if not isinstance(line, ElevatorState):
        return line
    load = None if line.load_kg is None else _to_grid(line.load_kg)
    return dataclasses.replace(line, time_s=_to_grid(line.time_s), load_kg=load)


def capture(config: SimulationConfig, requests: Sequence[Request]) -> list[InputsLine]:
    """Run the engine with the recording dispatcher and return what it received.

    Raises:
        RuntimeError: If a passenger re-requested or was not delivered, or a state shows a car
            over capacity. 003's engine does not enforce capacity yet (its T018), so the stream
            must never fill a car; a stream that never fills one also stays valid after T018.
    """
    recorder = RecordingFcfs()
    engine = SimulationEngine(config, requests, load_runtime_config(None), recorder)
    summary = engine.run_to_completion()
    if summary.failed_attempts or summary.delivered != len(requests):
        raise RuntimeError(
            f"capture is not clean: {summary.failed_attempts} re-requests, "
            f"{summary.delivered}/{len(requests)} delivered"
        )
    caps = {e.id: (e.max_persons, e.max_weight_kg) for e in config.building.elevators}
    for line in recorder.lines:
        if isinstance(line, ElevatorState):
            persons, weight = caps[line.elevator_id]
            if (line.persons or 0) > persons or (line.load_kg or 0.0) > weight:
                raise RuntimeError(f"capture is not clean: over capacity in {line}")
    return recorder.lines


def write(
    name: str,
    building: Literal["parity", "example"],
    config: SimulationConfig,
    requests: Sequence[Request],
    transform: Callable[[InputsLine], InputsLine],
) -> Path:
    """Capture one building and write its inputs file."""
    lines = [transform(line) for line in capture(config, requests)]
    source = (
        f"scripts/capture_soak_inputs.py: engine run, FCFS, {len(requests)} requests, "
        f"stream seed {SEED}"
        + ("; time_s and load_kg rounded to 1/1024" if building == "parity" else "")
    )
    path = OUT_DIR / f"{name}.jsonl"
    write_inputs(path, InputsHeader(1, name, building, source), lines)
    return path


def main() -> int:
    """Capture both files and print their paths."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    requests = make_requests()
    example = load_simulation_config(EXAMPLE_CONFIG)
    for path in (
        write("soak_200_parity", "parity", parity_config(), requests, round_state),
        write("soak_200_example", "example", example, requests, lambda line: line),
    ):
        print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
