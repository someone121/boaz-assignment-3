"""Generate the US5 traffic fixtures for ``four_cars.config.json`` (T024).

Run once from the repository root, then commit the output:

    uv run python tests/engine/fixtures/make_traffic.py

The tests never regenerate the committed files; they call ``write_all`` into a temporary folder
and compare the bytes. All randomness comes from ``SimulationRandom(seed).stream("fixtures")``.

Each file has ``COUNT`` requests R1..R{COUNT}. R1 and R2 share the first ``time_s`` (FR-031,
research R2.1) and start 3 floors from the idle cars E1 (floor 0) and E2 (floor 10). FCFS gives
them to E1 and E2 (equally free: configuration order), so those two cars arrive together.
Every later time is strictly greater than the one before it.
"""

from __future__ import annotations

import random
from pathlib import Path

from assignment_3.model import SimulationRandom

HERE = Path(__file__).parent
HEADER = "request_id,time_s,src,dst\n"
COUNT = 200
RATE_PER_S = 0.5
LOWEST, HIGHEST, LOBBY = 0, 19, 0
# (name, seed, share of trips from the lobby, share of trips to the lobby); the rest are
# between two other floors.
PROFILES = (
    ("up_peak_requests", 101, 0.85, 0.05),
    ("down_peak_requests", 102, 0.05, 0.85),
    ("mixed_requests", 103, 1 / 3, 1 / 3),
)
# R1 and R2: the same instant, 3 floors from E1 (at 0) and from E2 (at 10).
FIRST_PAIR = ((3, 8), (13, 18))


def _other_floor(rng: random.Random, *avoid: int) -> int:
    while True:
        floor = rng.randint(LOWEST, HIGHEST)
        if floor not in avoid:
            return floor


def _trip(rng: random.Random, from_lobby: float, to_lobby: float) -> tuple[int, int]:
    kind = rng.random()
    if kind < from_lobby:
        return LOBBY, _other_floor(rng, LOBBY)
    if kind < from_lobby + to_lobby:
        return _other_floor(rng, LOBBY), LOBBY
    src = _other_floor(rng, LOBBY)
    return src, _other_floor(rng, LOBBY, src)


def traffic(seed: int, from_lobby: float, to_lobby: float) -> list[tuple[str, int, int, int]]:
    """Return ``(request_id, time in hundredths, src, dst)`` rows for one profile."""
    rng = SimulationRandom(seed).stream("fixtures")
    hundredths = round(rng.expovariate(RATE_PER_S) * 100)
    rows = [
        ("R1", hundredths, *FIRST_PAIR[0]),
        ("R2", hundredths, *FIRST_PAIR[1]),
    ]
    seconds = hundredths / 100
    for number in range(3, COUNT + 1):
        seconds += rng.expovariate(RATE_PER_S)
        hundredths = max(round(seconds * 100), hundredths + 1)
        rows.append((f"R{number}", hundredths, *_trip(rng, from_lobby, to_lobby)))
    return rows


def write_all(folder: Path) -> None:
    """Write the three traffic files into ``folder`` (UTF-8, LF line endings)."""
    for name, seed, from_lobby, to_lobby in PROFILES:
        lines = [HEADER]
        for request_id, hundredths, src, dst in traffic(seed, from_lobby, to_lobby):
            lines.append(f"{request_id},{hundredths // 100}.{hundredths % 100:02d},{src},{dst}\n")
        (folder / f"{name}.csv").write_bytes("".join(lines).encode("utf-8"))


if __name__ == "__main__":
    write_all(HERE)
