"""Open the GUI window against a scripted fake engine (dev aid, not a test).

The real engine drives the window through ``python -m assignment_3.gui``; this script is for
looking at the drawing without a request file. It animates the demo building with a
``FakeEngine`` whose snapshots are computed from its clock: each car shuttles over the floors
it serves, opening its door at every stop, and a few passengers wait on changing floors. Press
Start, Pause, Faster and Slower to try the pace controls.

Run from the repository root::

    uv run --no-sync python -m tests.gui.show_fake_window
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from tests.gui.conftest import FakeEngine, car_view, rider, snapshot, waiting

from assignment_3.engine import Direction, DoorState, Snapshot
from assignment_3.gui.app import run_window
from assignment_3.gui.cars import CarList
from assignment_3.gui.session import DEMO_CONFIG_PATH, RunSession, RunSource
from assignment_3.model import SimulationConfig, parse_runtime_config

SPEED_FLOORS_PER_S = 1.0
DOOR_OPEN_S = 2.0
RUN_LENGTH_S = 600.0
"""The fake run reports ``finished`` after this many simulated seconds."""


class _Route:
    """One car's back-and-forth trip over its served floors."""

    def __init__(self, stops: list[int], phase_s: float) -> None:
        self.legs = list(zip(stops, stops[1:], strict=False))
        self.legs += [(b, a) for a, b in reversed(self.legs)]
        self.phase_s = phase_s
        self.period_s = sum(abs(b - a) / SPEED_FLOORS_PER_S + DOOR_OPEN_S for a, b in self.legs)

    def at(self, time_s: float) -> tuple[float, Direction, DoorState]:
        """Return the position, direction and door at ``time_s``."""
        if not self.legs:
            return 0.0, Direction.NONE, DoorState.OPEN
        t = (time_s + self.phase_s) % self.period_s
        for start, end in self.legs:
            if t < DOOR_OPEN_S:
                return float(start), Direction.NONE, DoorState.OPEN
            t -= DOOR_OPEN_S
            travel = abs(end - start) / SPEED_FLOORS_PER_S
            if t < travel:
                step = 1 if end > start else -1
                direction = Direction.UP if step > 0 else Direction.DOWN
                return start + step * t * SPEED_FLOORS_PER_S, direction, DoorState.CLOSED
            t -= travel
        return float(self.legs[0][0]), Direction.NONE, DoorState.OPEN


class DemoEngine(FakeEngine):
    """A ``FakeEngine`` whose snapshots move with its clock."""

    def __init__(self, config: SimulationConfig) -> None:
        super().__init__(config)
        building = config.building
        self._floors = sorted(building.floors)
        self._routes = [
            (car.id, _Route(sorted(f for f in self._floors if f in car.floors), 7.0 * index))
            for index, car in enumerate(building.elevators)
        ]

    def snapshot(self) -> Snapshot:
        """Return the animated state at the current fake time."""
        time_s = self._time_s
        cars = []
        for index, (car_id, route) in enumerate(self._routes):
            position, direction, door = route.at(time_s)
            riders = [
                rider(f"{car_id}-{n}", src=0, dst=self._floors[-1])
                for n in range(int(3 + 3 * math.sin(time_s / 9 + index)))
            ]
            cars.append(
                car_view(
                    car_id,
                    position=position,
                    floor=round(position),
                    direction=direction,
                    door=door,
                    riders=riders,
                )
            )
        crowd: dict[int, list] = {}
        for n in range(14):
            floor = self._floors[(n * 5 + int(time_s / 4)) % len(self._floors)]
            car_id = self._routes[n % len(self._routes)][0]
            crowd.setdefault(floor, []).append(
                waiting(f"W{n}", src=floor, dst=self._floors[0], elevator_id=car_id)
            )
        return snapshot(
            time_s=time_s,
            elevators=cars,
            waiting_by_floor=crowd,
            finished=time_s >= RUN_LENGTH_S,
        )


def main() -> None:
    """Open the window on the demo building with the animated fake engine."""
    document = json.loads(Path(DEMO_CONFIG_PATH).read_text(encoding="utf-8"))
    cars = CarList.from_document(document)
    runtime = parse_runtime_config({})
    session = RunSession(RunSource(DEMO_CONFIG_PATH), runtime, cars, DemoEngine(cars.config))
    run_window(session)


if __name__ == "__main__":
    main()
