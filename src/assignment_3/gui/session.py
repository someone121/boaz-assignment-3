"""The run session: building and controlling the engine of a run (FR-001, FR-013, FR-018, R1, R6).

This module is display-free: it never imports tkinter. It only uses the package roots of the
engine, dispatch and model layers.
"""

from __future__ import annotations

import json
import logging
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import NamedTuple

from assignment_3.dispatch import Dispatcher, create_dispatcher
from assignment_3.engine import (
    Direction,
    DoorState,
    ElevatorView,
    EngineApi,
    EngineError,
    LiveMetrics,
    RequestFileError,
    RequestRejectedError,
    SimulationEngine,
    Snapshot,
    load_engine,
)
from assignment_3.model import (
    ContractValidationError,
    DispatcherName,
    DispatcherParams,
    RuntimeConfig,
    SimulationConfig,
    load_runtime_config,
    load_simulation_config,
)

from .cars import CarDraft, CarEditRefused, CarList
from .link import LinkMonitor, LinkStatus
from .messages import UiMessage, message_for
from .pace import FrameClock, SpeedControl
from .view_model import ViewState

__all__ = [
    "DEMO_CONFIG_PATH",
    "METHOD_NAMES",
    "BuiltEngine",
    "CommandResult",
    "RunSession",
    "RunSource",
    "RunState",
    "UiMessage",
    "build_engine",
    "build_engine_and_dispatcher",
    "open_session",
]

METHOD_NAMES: tuple[str, ...] = tuple(name.value for name in DispatcherName)
"""The selectable dispatchers, in the selector's order (FR-023)."""

DEMO_CONFIG_PATH: Path = Path(__file__).resolve().parents[3] / "config" / "demo_3cars.config.json"


@dataclass(frozen=True, slots=True)
class RunSource:
    """Where a run comes from.

    Attributes:
        config_path: The configuration file (the demo building when none was chosen).
        requests_path: The request file, or ``None`` for no file requests.
        runtime_path: The runtime settings file, or ``None`` for the defaults.
    """

    config_path: Path
    requests_path: Path | None = None
    runtime_path: Path | None = None

    @classmethod
    def from_args(
        cls, config: Path | None, requests: Path | None, runtime: Path | None
    ) -> RunSource:
        """Build a source from command-line values; a missing config is the demo (FR-002).

        Args:
            config: The ``--config`` file, or ``None``.
            requests: The request file, or ``None``.
            runtime: The runtime settings file, or ``None``.

        Returns:
            The source with ``config_path`` always set.
        """
        return cls(DEMO_CONFIG_PATH if config is None else config, requests, runtime)


class BuiltEngine(NamedTuple):
    """A freshly built engine with the dispatcher it uses.

    Attributes:
        engine: The engine at time 0.
        dispatcher: The dispatcher inside the engine; the session closes it (R1 step 5).
    """

    engine: EngineApi
    dispatcher: Dispatcher


def build_engine(
    source: RunSource, cars: CarList, method: DispatcherName, runtime: RuntimeConfig
) -> EngineApi:
    """Build a fresh engine for the building the window shows (research R1).

    Same as ``build_engine_and_dispatcher`` but drops the dispatcher handle.

    Args:
        source: Where the files come from.
        cars: The current building.
        method: The dispatcher to use.
        runtime: The runtime settings.

    Returns:
        The engine at time 0.
    """
    return build_engine_and_dispatcher(source, cars, method, runtime).engine


def build_engine_and_dispatcher(
    source: RunSource, cars: CarList, method: DispatcherName, runtime: RuntimeConfig
) -> BuiltEngine:
    """Build a fresh engine and dispatcher for the building the window shows (research R1).

    Args:
        source: Where the files come from.
        cars: The current building (possibly edited; never written over the user's files).
        method: The dispatcher to use.
        runtime: The runtime settings (alpha, fallback, ESP32 link). Used for the dispatcher
            and for the engine without requests; file-based runs reload the runtime from
            ``source.runtime_path`` (research R1).

    Returns:
        The engine at time 0 and its dispatcher.

    Raises:
        RequestFileError: A request file problem, listing every row.
        Exception: The loaders' and the registry's errors, unchanged.
    """
    params = DispatcherParams(method, runtime.dispatcher.alpha, runtime.dispatcher.fallback)
    dispatcher = create_dispatcher(params, esp32=runtime.esp32)
    try:
        return BuiltEngine(_make_engine(source, cars, runtime, dispatcher), dispatcher)
    except BaseException:
        try:
            _close_dispatcher(dispatcher)
        except Exception as close_error:  # noqa: BLE001 - keep the build error, not this one
            _LOG.warning("closing the dispatcher after a failed build failed", exc_info=close_error)
        raise


def _close_dispatcher(dispatcher: object | None) -> None:
    """Call ``close()`` on a dispatcher that has one."""
    close = getattr(dispatcher, "close", None)
    if callable(close):
        close()


def _make_engine(
    source: RunSource, cars: CarList, runtime: RuntimeConfig, dispatcher: Dispatcher
) -> EngineApi:
    """Build the engine for ``build_engine`` (R1 steps 2 to 4)."""
    if source.requests_path is None:
        return SimulationEngine(cars.config, (), runtime, dispatcher)
    if not cars.edited:
        return load_engine(
            source.config_path, source.requests_path, source.runtime_path, dispatcher=dispatcher
        )
    with tempfile.TemporaryDirectory() as folder:
        edited_path = Path(folder) / "config.json"
        edited_path.write_text(json.dumps(cars.document), encoding="utf-8")
        return load_engine(
            edited_path, source.requests_path, source.runtime_path, dispatcher=dispatcher
        )


class RunState(StrEnum):
    """The state of a run (data-model.md "RunState and RunSession")."""

    PAUSED = "PAUSED"
    RUNNING = "RUNNING"
    FINISHED = "FINISHED"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class CommandResult:
    """What a session command returns; commands never raise for engine or user problems.

    Attributes:
        ok: ``False`` for a refusal or an error.
        needs_confirmation: Only for restarting commands on a started run.
        message: A message to show, or ``None``.
        value: For example a new manual id or a save folder.
    """

    ok: bool
    needs_confirmation: bool = False
    message: UiMessage | None = None
    value: str | None = None


_LOG = logging.getLogger(__name__)

# Errors `engine.reset` raises before it touches the dispatcher (engine-api.md `reset`).
_VALIDATION_ERRORS = (RequestFileError, ContractValidationError)

_FAILED_REFUSAL = UiMessage(
    "warning", "Run failed", ("The run has stopped.", "Press Reset to start again.")
)


class RunSession:
    """The display-free control logic of one run (research R6).

    Attributes:
        source: Where the run comes from.
        runtime: The runtime settings, never changed by the window.
        cars: The building the window shows.
        method: The dispatcher in use.
        engine: The engine of the run.
        state: The current ``RunState``.
        speed: The speed factor.
        clock: The frame clock; restarted by ``start`` and ``resume``.
        inspected: Id of the inspected car, or ``None``.
        message: The last message to show, or ``None``.
        dispatcher: The dispatcher inside ``engine``, closed by ``close``.
    """

    def __init__(
        self,
        source: RunSource,
        runtime: RuntimeConfig,
        cars: CarList,
        engine: EngineApi,
        dispatcher: object | None = None,
        *,
        method: DispatcherName | None = None,
    ) -> None:
        """Create a session in ``PAUSED`` at time 0.

        Args:
            source: Where the run comes from.
            runtime: The runtime settings.
            cars: The building.
            engine: The engine built for ``cars``.
            dispatcher: The engine's dispatcher, if it may need closing.
            method: The dispatcher name; defaults to the runtime's.
        """
        self.source: RunSource = source
        self.runtime: RuntimeConfig = runtime
        self.cars: CarList = cars
        self.method: DispatcherName = runtime.dispatcher.name if method is None else method
        self.engine: EngineApi = engine
        self.dispatcher: object | None = dispatcher
        self.state: RunState = RunState.PAUSED
        self.speed: SpeedControl = SpeedControl(runtime.gui.speed_factor)
        self.clock: FrameClock = FrameClock()
        self.inspected: str | None = None
        self.message: UiMessage | None = None
        self._closed = False
        self._fresh = False
        self._manual_added = False
        self._link = LinkMonitor()
        self._link.restart(dispatcher)
        self._last_snapshot: Snapshot = _idle_snapshot(cars.config)
        self._refresh_snapshot()

    def snapshot(self) -> Snapshot:
        """Return the engine's snapshot of the run now; never raises.

        The snapshot taken by the last ``advance`` (or at construction) is returned once without
        asking the engine again, so a frame costs one ``engine.snapshot()``. A command that
        changes the engine (add passenger, reset, rebuild; later tasks) must call
        ``_refresh_snapshot`` so the cache is not stale. If the engine fails, the last good
        snapshot is returned, the run moves to ``FAILED`` and ``message`` is set. In ``FAILED``
        the engine is not asked again: the last good snapshot is returned until a reset.
        """
        if self._fresh or self.state is RunState.FAILED:
            self._fresh = False
            return self._last_snapshot
        self._refresh_snapshot()
        self._fresh = False
        return self._last_snapshot

    def view_state(self) -> ViewState:
        """Return what ``frame_view`` needs from the session (building, method, state, speed)."""
        return ViewState(
            config=self.cars.config,
            method=str(self.method),
            state=self.state.value,
            speed_factor=self.speed.factor,
            speed_text=self.speed.label,
            inspected=self.inspected,
        )

    def link_status(self) -> LinkStatus | None:
        """Return the ESP32 status of this run, or ``None`` without the Remote method (009)."""
        return self._link.status()

    def start(self) -> CommandResult:
        """Start the run (accepted in ``PAUSED``)."""
        return self._to_running()

    def resume(self) -> CommandResult:
        """Resume the run (accepted in ``PAUSED``)."""
        return self._to_running()

    def pause(self) -> CommandResult:
        """Pause the run (accepted in ``RUNNING`` and ``FINISHED``)."""
        if (refused := self._refused()) is not None:
            return refused
        if self.state in (RunState.RUNNING, RunState.FINISHED):
            self.state = RunState.PAUSED
            return CommandResult(ok=True)
        return CommandResult(ok=False)

    def advance(self, real_dt: float) -> CommandResult:
        """Advance the engine by ``min(real_dt, clock.max_step_s) x speed`` while running (R3).

        A no-op in ``PAUSED`` and ``FINISHED``, and for a ``real_dt`` that is not above zero.
        Engine errors never escape (R6). An ``EngineError`` (FR-036) or an ``OSError`` (the
        ESP32 link) moves the run to ``FAILED`` and sets ``message``. Any other exception is a
        bug: the run moves to ``FAILED`` too, because the engine may be half-advanced, and the
        traceback is logged.

        Args:
            real_dt: Real seconds since the previous frame.

        Returns:
            ``ok=False`` with the error message on a failure or in ``FAILED``.
        """
        if (refused := self._refused()) is not None:
            return refused
        if self.state is not RunState.RUNNING or not real_dt > 0:
            return CommandResult(ok=True)
        step = min(real_dt, self.clock.max_step_s) * self.speed.factor
        try:
            self.engine.advance(step)
            snapshot = self.engine.snapshot()
        except Exception as error:  # noqa: BLE001 - R6: nothing escapes the session
            return self._fail(error)
        self._last_snapshot = snapshot
        self._fresh = True
        if snapshot.finished:
            self.state = RunState.FINISHED
        return CommandResult(ok=True)

    def close(self) -> CommandResult:
        """Close the dispatcher if it has ``close()``; safe to call twice."""
        if self._closed:
            return CommandResult(ok=True)
        self._closed = True
        try:
            _close_dispatcher(self.dispatcher)
        except Exception as error:  # noqa: BLE001 - R6: nothing escapes the session
            message = message_for(error)
            self.message = message
            return CommandResult(ok=False, message=message)
        return CommandResult(ok=True)

    def faster(self) -> CommandResult:
        """Double the speed, up to ``MAX_SPEED`` (accepted in any state but ``FAILED``)."""
        if (refused := self._refused()) is not None:
            return refused
        self.speed.faster()
        return CommandResult(ok=True)

    def slower(self) -> CommandResult:
        """Halve the speed, down to ``MIN_SPEED`` (accepted in any state but ``FAILED``)."""
        if (refused := self._refused()) is not None:
            return refused
        self.speed.slower()
        return CommandResult(ok=True)

    def add_passenger(self, src: int, dst: int) -> CommandResult:
        """Add a manual passenger (accepted in ``PAUSED``, ``RUNNING`` and ``FINISHED``).

        A ``FINISHED`` run goes back to ``RUNNING``; a ``PAUSED`` one stays paused. The
        snapshot is refreshed at once, so the next frame shows the passenger (SC-004).

        Args:
            src: Source floor.
            dst: Destination floor.

        Returns:
            ``value`` = the new id (``M1``, ``M2``, ...); a ``RequestRejectedError`` is a
            refusal carrying the engine's reasons, the run unchanged. Any other engine error
            moves the run to ``FAILED``.
        """
        if (refused := self._refused()) is not None:
            return refused
        try:
            request_id = self.engine.add_request(src, dst)
        except RequestRejectedError as error:
            return CommandResult(ok=False, message=message_for(error))
        except Exception as error:  # noqa: BLE001 - R6: nothing escapes the session
            return self._fail(error)
        self._refresh_snapshot()
        if self.state is RunState.FAILED:
            return CommandResult(ok=False, message=self.message)
        self._manual_added = True
        if self.state is RunState.FINISHED:
            self.state = RunState.RUNNING
            self.clock.restart()
        return CommandResult(ok=True, value=request_id)

    def choose_method(self, name: DispatcherName, confirmed: bool = False) -> CommandResult:
        """Switch the dispatcher; the run restarts at 0 (accepted in any state but ``FAILED``).

        The same method is a no-op. A started run needs ``confirmed``. The new engine is
        built for the current building (an edited building stays edited); the old dispatcher
        is closed only after the build succeeded (research R1, FR-023 - FR-025).

        Args:
            name: The dispatcher to use.
            confirmed: The user agreed to restart a started run.

        Returns:
            ``needs_confirmation`` for a started run without ``confirmed``; a build error is
            a refusal and keeps the old engine and method.
        """
        if (refused := self._refused()) is not None:
            return refused
        if name == self.method:
            return CommandResult(ok=True)
        if self._started() and not confirmed:
            return CommandResult(ok=False, needs_confirmation=True)
        try:
            built = build_engine_and_dispatcher(self.source, self.cars, name, self.runtime)
        except Exception as error:  # noqa: BLE001 - R6: a build error is a refusal
            return CommandResult(ok=False, message=message_for(error))
        self.method = name
        return self._install(built)

    def add_car(self, draft: CarDraft, confirmed: bool = False) -> CommandResult:
        """Add a copy of the first car serving ``draft.served_floors`` (FR-026, FR-028).

        Args:
            draft: The dialog's values (the new id is chosen by ``CarList.add``).
            confirmed: The user agreed to restart a started run.

        Returns:
            As ``_change_cars``.
        """
        return self._change_cars(lambda cars: cars.add(draft.served_floors), confirmed)

    def edit_car(self, draft: CarDraft, confirmed: bool = False) -> CommandResult:
        """Change the floors ``draft.elevator_id`` serves (FR-029).

        Args:
            draft: The dialog's values.
            confirmed: The user agreed to restart a started run.

        Returns:
            As ``_change_cars``.
        """
        return self._change_cars(
            lambda cars: cars.with_floors(draft.elevator_id, draft.served_floors), confirmed
        )

    def remove_car(self, confirmed: bool = False) -> CommandResult:
        """Remove the last car; refused with one car left (FR-028, FR-030).

        Args:
            confirmed: The user agreed to restart a started run.

        Returns:
            As ``_change_cars``.
        """
        return self._change_cars(lambda cars: cars.remove_last(), confirmed)

    def reset(self) -> CommandResult:
        """Restart the run at 0 for the current building (the only command in ``FAILED``).

        Manual ids restart at ``M1``. A failing ``engine.reset`` keeps the state and shows
        the error (FR-031, FR-036).

        Returns:
            ``ok=False`` with the error message if the engine refused the reset.
        """
        if self._closed:
            return CommandResult(ok=False)
        try:
            self.engine.reset(self.cars.config)
        except Exception as error:  # noqa: BLE001 - R6: nothing escapes the session
            message = message_for(error)
            self.message = message
            return CommandResult(ok=False, message=message)
        return self._restarted()

    def _change_cars(self, change: Callable[[CarList], CarList], confirmed: bool) -> CommandResult:
        """Apply a car-list change and reset the engine to it, restarting ``PAUSED`` at 0.

        Args:
            change: Builds the new ``CarList`` (raises ``CarEditRefused`` on a rule).
            confirmed: The user agreed to restart a started run.

        Returns:
            ``needs_confirmation`` on a started run without ``confirmed``; a refusal with the
            broken rules or the engine's request rows, the old cars and engine kept.
        """
        if (refused := self._refused()) is not None:
            return refused
        if self._started() and not confirmed:
            return CommandResult(ok=False, needs_confirmation=True)
        try:
            cars = change(self.cars)
        except CarEditRefused as error:
            return CommandResult(
                ok=False, message=UiMessage("warning", "Elevator change refused", error.lines)
            )
        try:
            self.engine.reset(cars.config)
        except _VALIDATION_ERRORS as error:
            # Raised before the dispatcher is touched: the old run is intact.
            return CommandResult(ok=False, message=message_for(error))
        except Exception as error:  # noqa: BLE001 - R6: nothing escapes the session
            return self._resync_after_failed_reset(error)
        self.cars = cars
        return self._restarted()

    def _resync_after_failed_reset(self, error: Exception) -> CommandResult:
        """Undo a reset that failed after validation (engine-api: "reset again").

        The dispatcher may already be configured for the refused building, so the engine
        is reset to the building the window still shows. If that fails too, the run moves
        to ``FAILED`` and only Reset is offered.
        """
        try:
            self.engine.reset(self.cars.config)
        except Exception:  # noqa: BLE001 - R6: the first error is the one to show
            return self._fail(error)
        self._restarted()
        return CommandResult(ok=False, message=message_for(error))

    def _restarted(self) -> CommandResult:
        """Record that the engine restarted at 0: ``PAUSED``, no message, fresh snapshot.

        Returns:
            ``ok=True``, or the failure if the first snapshot moved the run to ``FAILED``.
        """
        self.state = RunState.PAUSED
        self.message = None
        self._manual_added = False
        self._link.restart(self.dispatcher)
        self._drop_missing_inspection()
        self._refresh_snapshot()
        if self.state is RunState.FAILED:
            return CommandResult(ok=False, message=self.message)
        return CommandResult(ok=True)

    def load_requests(self, path: Path, confirmed: bool = False) -> CommandResult:
        """Run a new request file; the run restarts at 0 (FR-033, research R1).

        The file is checked against the building the window shows, edited or not.

        Args:
            path: The request file.
            confirmed: The user agreed to restart a started run.

        Returns:
            ``needs_confirmation`` on a started run without ``confirmed``; any load error is a
            refusal listing every problem, the old source and engine kept.
        """
        if (refused := self._refused()) is not None:
            return refused
        if self._started() and not confirmed:
            return CommandResult(ok=False, needs_confirmation=True)
        source = replace(self.source, requests_path=path)
        try:
            built = build_engine_and_dispatcher(source, self.cars, self.method, self.runtime)
        except Exception as error:  # noqa: BLE001 - R6: a load error is a refusal
            return CommandResult(ok=False, message=message_for(error))
        self.source = source
        return self._install(built)

    def save_results(self, folder: Path) -> CommandResult:
        """Write ``output.csv``, ``failed_requests.csv`` and ``metrics.json`` (FR-034).

        Args:
            folder: The output folder.

        Returns:
            ``value`` = the folder; a write error is shown and the run goes on unchanged.
        """
        if (refused := self._refused()) is not None:
            return refused
        try:
            self.engine.write_outputs(folder)
        except Exception as error:  # noqa: BLE001 - R6: nothing escapes the session
            return CommandResult(ok=False, message=message_for(error))
        return CommandResult(ok=True, value=str(folder))

    def _started(self) -> bool:
        """Return whether a restart would lose work: time has moved or a passenger was added."""
        return self._last_snapshot.time_s > 0 or self._manual_added

    def _install(self, built: BuiltEngine) -> CommandResult:
        """Adopt a freshly built engine: close the old dispatcher, restart ``PAUSED`` at 0.

        A failing ``close()`` of the old dispatcher does not undo the switch; its message
        is shown.
        """
        old, self.engine, self.dispatcher = self.dispatcher, built.engine, built.dispatcher
        restarted = self._restarted()
        try:
            _close_dispatcher(old)
        except Exception as error:  # noqa: BLE001 - R6: nothing escapes the session
            _LOG.warning("closing the previous dispatcher failed", exc_info=error)
            if restarted.ok:
                self.message = message_for(error)
        return CommandResult(ok=restarted.ok, message=self.message)

    def inspect(self, elevator_id: str | None) -> CommandResult:
        """Set or clear the inspected car (accepted in every state, FR-019).

        Args:
            elevator_id: A car of the building, or ``None`` to close the inspector.

        Returns:
            ``ok=False`` with a message for a car that is not in the building; the
            previous choice is kept then.
        """
        if elevator_id is not None and elevator_id not in self._car_ids():
            return CommandResult(
                ok=False,
                message=UiMessage(
                    "warning",
                    "No such elevator",
                    (f"Elevator {elevator_id} is not in the building.",),
                ),
            )
        self.inspected = elevator_id
        return CommandResult(ok=True)

    def _car_ids(self) -> tuple[str, ...]:
        """Return the ids of the building's cars, in config order."""
        return tuple(e.id for e in self.cars.config.building.elevators)

    def _drop_missing_inspection(self) -> None:
        """Clear the inspected car when a rebuild removed it from the building."""
        if self.inspected is not None and self.inspected not in self._car_ids():
            self.inspected = None

    def _to_running(self) -> CommandResult:
        """Move ``PAUSED`` to ``RUNNING`` and restart the frame clock."""
        if (refused := self._refused()) is not None:
            return refused
        if self.state is not RunState.PAUSED:
            return CommandResult(ok=False)
        self.state = RunState.RUNNING
        self.clock.restart()
        return CommandResult(ok=True)

    def _refresh_snapshot(self) -> None:
        """Take a snapshot from the engine into the cache; an error moves to ``FAILED``."""
        try:
            self._last_snapshot = self.engine.snapshot()
        except Exception as error:  # noqa: BLE001 - R6: nothing escapes the session
            self._fail(error)
        else:
            self._fresh = True

    def _fail(self, error: Exception) -> CommandResult:
        """Record an engine error: show its message and move to ``FAILED``.

        An error that is neither an ``EngineError`` nor an ``OSError`` is a bug, so its
        traceback is logged as well.
        """
        if not isinstance(error, EngineError | OSError):
            _LOG.error("unexpected error from the engine", exc_info=error)
        message = message_for(error)
        self.message = message
        self.state = RunState.FAILED
        return CommandResult(ok=False, message=message)

    def _refused(self) -> CommandResult | None:
        """Return the refusal for a closed or failed session, or ``None`` when allowed."""
        if self._closed:
            return CommandResult(ok=False)
        if self.state is RunState.FAILED:
            return CommandResult(ok=False, message=_FAILED_REFUSAL)
        return None


def _idle_snapshot(config: SimulationConfig) -> Snapshot:
    """Return an empty snapshot at time 0 with one stopped car per configured elevator."""
    cars = tuple(
        ElevatorView(
            elevator_id=e.id,
            position=float(e.initial_floor),
            floor=e.initial_floor,
            direction=Direction.NONE,
            door=DoorState.CLOSED,
            riders=(),
            persons=0,
            load_kg=0.0,
            queue=(),
        )
        for e in config.building.elevators
    )
    metrics = LiveMetrics(
        avg_wait_s=None, avg_total_s=None, waiting=0, riding=0, delivered=0, failed_attempts=0
    )
    return Snapshot(0.0, cars, (), metrics, 0, False)


def open_session(source: RunSource) -> RunSession:
    """Load the files of a run and build its first engine with the runtime's method.

    Args:
        source: Where the run comes from.

    Returns:
        A ``PAUSED`` session at time 0.

    Raises:
        Exception: The loaders' errors, unchanged (``ConfigFileError``,
            ``ContractValidationError``, ``RuntimeConfigError``, ``RequestFileError``).
    """
    runtime = load_runtime_config(source.runtime_path)
    # Validates the file; the read below sees the same bytes, so it cannot fail on content.
    load_simulation_config(source.config_path)
    document = json.loads(source.config_path.read_text(encoding="utf-8-sig"))
    cars = CarList.from_document(document)
    built = build_engine_and_dispatcher(source, cars, runtime.dispatcher.name, runtime)
    return RunSession(source, runtime, cars, built.engine, built.dispatcher)
