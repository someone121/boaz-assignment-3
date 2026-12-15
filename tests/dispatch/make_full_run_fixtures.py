"""Generate the committed request fixtures of the full engine runs (feature 004, T024).

Run by hand only, from the repository root:

    uv run python tests/dispatch/make_full_run_fixtures.py

It writes ``tests/dispatch/fixtures/example.requests.csv`` (for ``contracts/example.config.json``)
and ``tests/dispatch/fixtures/four_cars.requests.csv`` (for ``four_cars.config.json`` next to it).
Each stream comes from its own ``random.Random(seed)``, so the output is byte-identical on every
run; ``test_full_runs.py`` checks that. The streams stand in for 002's generator until its CLI
exists (see the follow-ups in ``docs/pr-004-notes.md``).

Trips: 40% up from the lobby (floor 0), 35% down to it, 25% between two other floors. Every trip
is served by ``E1`` of either building, so every request is valid there.
"""

import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final

FIXTURES: Final = Path(__file__).resolve().parent / "fixtures"
HEADER: Final = "request_id,time_s,src,dst"
LOBBY: Final = 0


@dataclass(frozen=True)
class StreamSpec:
    """One request fixture.

    Attributes:
        file_name: File written under ``FIXTURES``.
        seed: Seed of the stream's own random generator.
        count: Number of requests.
        floors: The building's floors other than the lobby.
        gap_eighths: Smallest and largest gap between two calls, in 1/8 s.
        prefix: Request id prefix.
    """

    file_name: str
    seed: int
    count: int
    floors: tuple[int, ...]
    gap_eighths: tuple[int, int]
    prefix: str


SPECS: Final = (
    StreamSpec(
        "example.requests.csv",
        seed=4041,
        count=300,
        floors=tuple(f for f in range(-2, 21) if f != LOBBY),
        gap_eighths=(16, 112),
        prefix="X",
    ),
    StreamSpec(
        "four_cars.requests.csv",
        seed=4042,
        count=400,
        floors=tuple(range(1, 20)),
        gap_eighths=(8, 48),
        prefix="F",
    ),
)


def make_rows(spec: StreamSpec) -> list[tuple[str, float, int, int]]:
    """Return ``(request_id, time_s, src, dst)`` rows, sorted by time then id.

    Times are multiples of 1/8 s, so they are exact in binary and print exactly with 3 decimals.
    """
    rng = random.Random(spec.seed)
    t = 0.0
    rows = []
    for i in range(1, spec.count + 1):
        t += rng.randint(*spec.gap_eighths) / 8
        roll = rng.random()
        if roll < 0.40:
            src, dst = LOBBY, rng.choice(spec.floors)
        elif roll < 0.75:
            src, dst = rng.choice(spec.floors), LOBBY
        else:
            src = rng.choice(spec.floors)
            dst = rng.choice([f for f in spec.floors if f != src])
        rows.append((f"{spec.prefix}{i:03d}", t, src, dst))
    return rows


def render(spec: StreamSpec) -> str:
    """Return the fixture's text: header and one line per request, ``\\n`` line ends."""
    lines = [HEADER, *(f"{rid},{t:.3f},{src},{dst}" for rid, t, src, dst in make_rows(spec))]
    return "\n".join(lines) + "\n"


def write_all(folder: Path = FIXTURES) -> list[Path]:
    """Write every fixture into ``folder`` and return their paths."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for spec in SPECS:
        path = folder / spec.file_name
        path.write_bytes(render(spec).encode("utf-8"))
        paths.append(path)
    return paths


def main() -> int:
    """Write the fixtures and print their paths."""
    for path in write_all():
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
