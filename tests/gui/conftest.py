"""Shared helpers for the GUI tests (tasks T002).

* ``FakeEngine``: a hand-written ``EngineApi`` that returns scripted snapshots and records calls.
* ``rider`` / ``car_view`` / ``waiting`` / ``snapshot``: snapshot value builders.
* ``recorded_run``: snapshots of a real engine run (skips until feature 003 has ``snapshot``).
* ``tk_root``: a withdrawn Tk root (skips when Tk cannot start, see research R9).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from assignment_3.engine import (
    Direction,
    DoorState,
    ElevatorView,
    EngineFailedError,
    FloorWaiting,
    LiveMetrics,
    MetricsSummary,
    OutputFiles,
    RiderView,
    SimulationEngine,
    Snapshot,
    WaitingView,
    load_engine,
)
from assignment_3.model import SimulationConfig, load_simulation_config

if TYPE_CHECKING:
    import tkinter

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_CONFIG = ROOT / "contracts" / "example.config.json"
EXAMPLE_REQUESTS = ROOT / "tests" / "dispatch" / "fixtures" / "example.requests.csv"
SNAPSHOT_STEP_S = 5.0
MAX_RECORDED_STEPS = 10_000

TK_SKIP_REASON = (
    "Tk cannot start (research R9: a stale TCL_LIBRARY points to another Python's Tcl); "
    "see quickstart section 0: Remove-Item Env:TCL_LIBRARY"
)
ENGINE_SKIP_REASON = (
    "needs 003 T019-T021 (SimulationEngine.snapshot/add_request/reset), not on origin yet"
)

_FAILABLE = ("advance", "snapshot", "add_request", "reset", "run_to_completion", "write_outputs")


def rider(
    request_id: str = "R1",
    *,
    src: int = 0,
    dst: int = 3,
    weight_kg: float = 75.0,
    original_request_id: str | None = None,
) -> RiderView:
    """Build a ``RiderView``; the original id defaults to ``request_id``."""
    return RiderView(
        request_id=request_id,
        original_request_id=request_id if original_request_id is None else original_request_id,
        src=src,
        dst=dst,
        weight_kg=weight_kg,
    )


def car_view(
    elevator_id: str = "A",
    *,
    position: float | None = None,
    floor: int = 0,
    direction: Direction = Direction.NONE,
    door: DoorState = DoorState.CLOSED,
    riders: Iterable[RiderView] = (),
    persons: int | None = None,
    load_kg: float | None = None,
    queue: Iterable[int] = (),
) -> ElevatorView:
    """Build an ``ElevatorView``; an idle, closed car on ``floor`` by default.

    ``position`` defaults to ``floor``; ``persons`` and ``load_kg`` default to what ``riders``
    imply (count and summed weight).
    """
    rider_tuple = tuple(riders)
    return ElevatorView(
        elevator_id=elevator_id,
        position=float(floor) if position is None else position,
        floor=floor,
        direction=direction,
        door=door,
        riders=rider_tuple,
        persons=len(rider_tuple) if persons is None else persons,
        load_kg=sum(r.weight_kg for r in rider_tuple) if load_kg is None else load_kg,
        queue=tuple(queue),
    )


def waiting(
    request_id: str = "R1",
    *,
    src: int = 0,
    dst: int = 3,
    elevator_id: str = "A",
    call_time_s: float = 0.0,
    original_request_id: str | None = None,
    original_time_s: float | None = None,
) -> WaitingView:
    """Build a ``WaitingView``; the original id and time default to the current ones."""
    return WaitingView(
        request_id=request_id,
        original_request_id=request_id if original_request_id is None else original_request_id,
        src=src,
        dst=dst,
        elevator_id=elevator_id,
        call_time_s=call_time_s,
        original_time_s=call_time_s if original_time_s is None else original_time_s,
    )


def snapshot(
    *,
    time_s: float = 0.0,
    elevators: Sequence[ElevatorView] | None = None,
    waiting_by_floor: Mapping[int, Sequence[WaitingView]] | None = None,
    metrics: LiveMetrics | None = None,
    pending_requests: int = 0,
    finished: bool = False,
) -> Snapshot:
    """Build a ``Snapshot``; one idle car "A" and nobody waiting by default.

    ``waiting_by_floor`` maps a floor to its waiting passengers; floors are sorted ascending and
    empty floors dropped. Default ``metrics`` count the waiting and riding passengers.
    """
    cars = (car_view(),) if elevators is None else tuple(elevators)
    by_floor = waiting_by_floor or {}
    floors = tuple(
        FloorWaiting(floor, tuple(people)) for floor, people in sorted(by_floor.items()) if people
    )
    if metrics is None:
        metrics = LiveMetrics(
            avg_wait_s=None,
            avg_total_s=None,
            waiting=sum(len(f.waiting) for f in floors),
            riding=sum(c.persons for c in cars),
            delivered=0,
            failed_attempts=0,
        )
    return Snapshot(time_s, cars, floors, metrics, pending_requests, finished)


class FakeEngine:
    """An ``EngineApi`` stand-in: scripted snapshots, recorded calls, one-shot scheduled errors.

    Satisfies the protocol structurally (no base class). ``snapshot`` returns the scripted
    snapshots in order and repeats the last; with no script it returns an idle snapshot with
    one stopped car per configured elevator. Scripted snapshots ignore the fake clock, and
    ``reset`` restarts the script from its first snapshot.

    Simplifications: ``add_request`` validates nothing (use ``fail_next`` for a rejection) and
    manual passengers never appear in snapshots; ``reset`` does not validate the config.
    ``fail_engine`` mimics the contract's failed state: ``advance``, ``add_request`` and
    ``run_to_completion`` raise ``EngineFailedError`` until ``reset``.
    """

    def __init__(self, config: SimulationConfig, snapshots: Iterable[Snapshot] = ()) -> None:
        """Create the fake.

        Args:
            config: The configuration reported by ``config``.
            snapshots: Snapshots to return from ``snapshot()``, in order.
        """
        self._config = config
        self._script: list[Snapshot] = list(snapshots)
        self._next = 0
        self._time_s = 0.0
        self._manual_count = 0
        self._failures: dict[str, list[Exception]] = {}
        self._failed = False
        self.advance_steps: list[float] = []
        self.added_requests: list[tuple[int, int]] = []
        self.reset_configs: list[SimulationConfig | None] = []
        self.written_folders: list[Path | str] = []
        self.snapshot_calls = 0
        self.run_to_completion_calls = 0
        self.summary: MetricsSummary | None = None
        self.outputs: OutputFiles | None = None

    @property
    def config(self) -> SimulationConfig:
        """The configuration of the current run."""
        return self._config

    def fail_next(self, method_name: str, error: Exception) -> None:
        """Make the next call of ``method_name`` raise ``error`` once (the call is still recorded).

        Raises:
            ValueError: If ``method_name`` is not an ``EngineApi`` method.
        """
        if method_name not in _FAILABLE:
            raise ValueError(f"cannot schedule an error for {method_name!r}; use {_FAILABLE}")
        self._failures.setdefault(method_name, []).append(error)

    def fail_engine(self) -> None:
        """Put the fake in the contract's failed state until the next successful ``reset``."""
        self._failed = True

    def _maybe_fail(self, method_name: str, *, blocked_when_failed: bool = False) -> None:
        """Raise the oldest scheduled error of ``method_name``, or the failed-state error."""
        queued = self._failures.get(method_name)
        if queued:
            raise queued.pop(0)
        if blocked_when_failed and self._failed:
            raise EngineFailedError()

    def advance(self, dt_s: float) -> None:
        """Record the step and move the fake clock.

        Raises:
            ValueError: If ``dt_s`` is not a finite number above zero (the clock does not move).
        """
        self.advance_steps.append(dt_s)
        self._maybe_fail("advance", blocked_when_failed=True)
        if not (math.isfinite(dt_s) and dt_s > 0):
            raise ValueError(f"dt_s must be finite and > 0, got {dt_s!r}")
        self._time_s += dt_s

    def snapshot(self) -> Snapshot:
        """Return the next scripted snapshot (the last one repeats)."""
        self.snapshot_calls += 1
        self._maybe_fail("snapshot")
        if not self._script:
            cars = tuple(
                car_view(e.id, floor=e.initial_floor) for e in self._config.building.elevators
            )
            return snapshot(time_s=self._time_s, elevators=cars)
        index = min(self._next, len(self._script) - 1)
        self._next += 1
        return self._script[index]

    def add_request(self, src: int, dst: int) -> str:
        """Record the request and return ``M1``, ``M2``, ..."""
        self.added_requests.append((src, dst))
        self._maybe_fail("add_request", blocked_when_failed=True)
        self._manual_count += 1
        return f"M{self._manual_count}"

    def reset(self, config: SimulationConfig | None = None) -> None:
        """Record the config, adopt it if given, clear a failure, restart clock and script."""
        self.reset_configs.append(config)
        self._maybe_fail("reset")
        if config is not None:
            self._config = config
        self._time_s = 0.0
        self._next = 0
        self._manual_count = 0
        self._failed = False

    def run_to_completion(self) -> MetricsSummary:
        """Record the call and return ``summary`` (set it first when a test needs it)."""
        self.run_to_completion_calls += 1
        self._maybe_fail("run_to_completion", blocked_when_failed=True)
        if self.summary is None:
            raise NotImplementedError("set FakeEngine.summary first")
        return self.summary

    def write_outputs(self, folder: Path | str) -> OutputFiles:
        """Record the folder and return ``outputs`` (set it first when a test needs it)."""
        self.written_folders.append(folder)
        self._maybe_fail("write_outputs")
        if self.outputs is None:
            base = Path(folder)
            return OutputFiles(
                base / "output.csv", base / "failed_requests.csv", base / "metrics.json"
            )
        return self.outputs


@pytest.fixture(scope="module")
def recorded_run() -> tuple[SimulationConfig, tuple[Snapshot, ...]]:
    """The real engine on the example files with FCFS, a snapshot every 5 s until finished."""
    if not hasattr(SimulationEngine, "snapshot"):
        pytest.skip(ENGINE_SKIP_REASON)
    from assignment_3.dispatch import FcfsDispatcher

    engine = load_engine(EXAMPLE_CONFIG, EXAMPLE_REQUESTS, dispatcher=FcfsDispatcher())
    snaps = [engine.snapshot()]
    for _ in range(MAX_RECORDED_STEPS):
        if snaps[-1].finished:
            break
        engine.advance(SNAPSHOT_STEP_S)
        snaps.append(engine.snapshot())
    else:
        pytest.fail("the example run did not finish within the safety bound")
    return load_simulation_config(EXAMPLE_CONFIG), tuple(snaps)


@pytest.fixture(scope="session")
def _tk_interpreter() -> Iterator[tkinter.Tk | None]:
    """One hidden Tk interpreter for the whole run (``None`` when Tk cannot start).

    Creating and destroying a ``tkinter.Tk`` per test is flaky on Windows (an occasional
    ``TclError`` on start-up), so the tests share one interpreter and get their own window.
    """
    try:
        import tkinter
    except ImportError:
        yield None
        return
    try:
        root = tkinter.Tk()
    except (tkinter.TclError, RuntimeError):
        yield None
        return
    root.withdraw()
    try:
        yield root
    finally:
        root.destroy()


@pytest.fixture
def tk_root(_tk_interpreter: tkinter.Tk | None) -> Iterator[tkinter.Toplevel]:
    """A withdrawn top-level window, destroyed after the test; skips when Tk cannot start.

    It belongs to one shared, hidden Tk interpreter; use it as the parent of the widgets
    under test (it has ``after``, ``bind`` and ``protocol`` like a root).
    """
    if _tk_interpreter is None:
        pytest.skip(TK_SKIP_REASON)
    import tkinter

    window = tkinter.Toplevel(_tk_interpreter)
    try:
        window.withdraw()
        yield window
    finally:
        window.destroy()
