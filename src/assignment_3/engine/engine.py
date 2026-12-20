"""The simulation engine: loading, the event loop, stops and boarding (research R2, R4, R6).

``SimulationEngine`` implements ``EngineApi`` (contracts/engine-api.md). It is single-threaded
and deterministic: the same configuration, requests and manual requests give the same run,
whatever the step sizes passed to ``advance``.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Iterable, Sequence
from pathlib import Path

from assignment_3.dispatch import Dispatcher, create_dispatcher
from assignment_3.engine.api import (
    Direction,
    DispatcherAnswerError,
    ElevatorView,
    EngineFailedError,
    FloorWaiting,
    LiveMetrics,
    MetricsSummary,
    OutputFiles,
    RequestFileError,
    RequestRejectedError,
    RiderView,
    RowProblem,
    Snapshot,
    WaitingView,
)
from assignment_3.engine.car import Car, CarState
from assignment_3.engine.metrics import Journey, build_summary
from assignment_3.engine.records import (
    EventKind,
    EventLog,
    FailReason,
    PassengerRun,
    PassengerStatus,
)
from assignment_3.engine.requests_io import parse_request_rows, request_sequence_problems
from assignment_3.engine.route import Call
from assignment_3.engine.writers import write_output_files
from assignment_3.model import (
    Building,
    Passenger,
    Request,
    RuntimeConfig,
    SimulationConfig,
    SimulationRandom,
    WeightDistribution,
    boarding_time,
    load_runtime_config,
    load_simulation_config,
    parse_simulation_config,
    passenger_weight,
    request_violations,
    response_violations,
)

# Phase ends at one instant are bounded in a valid run; this only stops a bug from hanging.
_MAX_STEPS_PER_INSTANT = 100_000


def _building_problems(
    rows: Iterable[tuple[int, Request]],
    building: Building,
    rng: SimulationRandom,
    weights: WeightDistribution,
) -> list[RowProblem]:
    """Check requests against a building: rule 6, and a passenger too heavy for it (R6).

    Args:
        rows: ``(line, request)`` pairs.
        building: The building the requests are made in.
        rng: The run's random generator (weights are keyed on the request id).
        weights: The passenger weight distribution.

    Returns:
        One problem per broken rule, in row order.
    """
    found: list[RowProblem] = []
    for line, request in rows:
        violations = request_violations(request, building)
        if violations:
            found.extend(RowProblem(line, request.request_id, v.message) for v in violations)
            continue
        weight = passenger_weight(rng, request.request_id, weights)
        serving = building.eligible_elevators(request.src, request.dst)
        if all(weight > elevator.max_weight_kg for elevator in serving):
            message = (
                f"passenger weight {weight:.2f} kg exceeds every elevator serving "
                f"{request.src}→{request.dst}"
            )
            found.append(RowProblem(line, request.request_id, message))
    return found


def _by_line(problems: Iterable[RowProblem]) -> tuple[RowProblem, ...]:
    """Sort problems by line, keeping their order within a line."""
    return tuple(sorted(problems, key=lambda problem: problem.line))


class SimulationEngine:
    """One simulation run, driven by ``advance`` (implements ``EngineApi``)."""

    def __init__(
        self,
        config: SimulationConfig,
        requests: Sequence[Request],
        runtime: RuntimeConfig,
        dispatcher: Dispatcher,
    ) -> None:
        """Validate the run, then start it at time 0.

        The configuration is validated again (it may have been built in code), and every
        request is checked: ids, times and order as in ``requests.csv``, rule 6 and too-heavy
        passengers, against this building. Request lines are the ones the requests would have in
        a file (index + 2). Only then the cars are placed at their initial floors with doors
        closed and ``dispatcher.configure(config)`` is called, once.

        Args:
            config: The building and seed.
            requests: The file requests, sorted by ``(time_s, request_id)``.
            runtime: The runtime parameters (passenger weights, traffic profile, dispatcher).
            dispatcher: The dispatcher to use; it is configured here.

        Raises:
            ContractValidationError: If the configuration breaks the contract schema or rules.
            RequestFileError: Listing every request problem.
        """
        parse_simulation_config(config.to_contract())
        rng = SimulationRandom(config.seed)
        requests = tuple(requests)
        rows = tuple(enumerate(requests, start=2))
        problems = [
            *request_sequence_problems(requests),
            *_building_problems(rows, config.building, rng, runtime.passenger_weight_kg),
        ]
        if problems:
            raise RequestFileError(_by_line(problems))
        self._config = config
        self._runtime = runtime
        self._dispatcher = dispatcher
        self._rng = rng
        self._requests = requests
        dispatcher.configure(config)
        self._start_run()

    def _start_run(self) -> None:
        """Put the run at time 0: cars at their initial floors, nobody in it.

        The dispatcher must already be configured for ``self._config``.
        """
        self._time_s = 0.0
        self._next_request = 0
        self._cars = tuple(
            Car(elevator, index) for index, elevator in enumerate(self._config.building.elevators)
        )
        self._manual_counter = 1
        self._passengers: dict[str, PassengerRun] = {}
        self._undelivered = 0  # passengers waiting or riding (keeps the finished check O(cars))
        self._retries: deque[PassengerRun] = deque()  # re-requests to call at this instant
        self._events = EventLog()
        self._failed: DispatcherAnswerError | None = None
        self._end_time_s: float | None = None
        self._snapshot: Snapshot | None = None  # cached until the next event or time change
        self._update_finished(0.0)

    @property
    def config(self) -> SimulationConfig:
        """The configuration of the current run (read-only)."""
        return self._config

    # --- time ---------------------------------------------------------------------------------

    def advance(self, dt_s: float) -> None:
        """Move simulated time forward by exactly ``dt_s``, handling every event on the way.

        Events are processed at their exact times (R2), so the run does not depend on how time
        is split into calls.

        Args:
            dt_s: The step in seconds, finite and > 0.

        Raises:
            ValueError: If ``dt_s`` is not finite and > 0; nothing changes.
            EngineFailedError: If an earlier dispatcher answer was invalid.
            DispatcherAnswerError: If the dispatcher answers invalidly now; the engine is then
                failed at that instant.
        """
        if not (math.isfinite(dt_s) and dt_s > 0):
            raise ValueError(f"dt_s must be finite and > 0, got {dt_s}")
        self._check_not_failed()
        self._advance_to(self._time_s + dt_s)

    def _check_not_failed(self) -> None:
        if self._failed is not None:
            raise EngineFailedError()

    def _advance_to(self, target: float) -> None:
        """Process every event up to and including ``target``, then set the time to it."""
        self._snapshot = None
        while (event_time := self._next_event_time()) is not None and event_time <= target:
            self._time_s = event_time
            self._process_instant(event_time)
        self._time_s = max(self._time_s, target)  # a dt below float resolution moves nothing

    def _next_event_time(self) -> float | None:
        """The earliest pending event: a car's phase end or the next file request's call."""
        times = [car.phase_end_s for car in self._cars if car.phase_end_s is not None]
        if self._next_request < len(self._requests):
            times.append(self._requests[self._next_request].time_s)
        return min(times, default=None)

    def _process_instant(self, t: float) -> None:
        """Handle everything due at ``t`` in the order of R2.1, until nothing is left at ``t``.

        One event at a time, always the most urgent first, so an event created at ``t`` (a zero
        door time, a car re-planned by a call) is handled before anything of lower priority:

        1. a car phase ending at ``t``, the first car in configuration order;
        2. a re-request created at ``t``, in the order they were created;
        3. the next file request due at ``t``, in file order.

        Raises:
            RuntimeError: If events at one instant never run out. This is a bug, not an input
                error; the engine is then unusable and must be reset.
        """
        for _ in range(_MAX_STEPS_PER_INSTANT):
            car = self._first_due_car(t)
            if car is not None:
                self._end_phase(car, t)
            elif self._retries:
                self._call(self._retries[0], t)
                self._retries.popleft()  # consumed only once it was assigned
            elif self._file_request_due(t):
                request = self._requests[self._next_request]
                self._call(self._new_passenger(request), t)
                self._next_request += 1  # consumed only once it was assigned
            else:
                self._update_finished(t)
                return
        raise RuntimeError(f"events at t={t} never ran out")

    def _first_due_car(self, t: float) -> Car | None:
        """The first car, in configuration order, whose phase ends at or before ``t``."""
        for car in self._cars:
            if car.phase_end_s is not None and car.phase_end_s <= t:
                return car
        return None

    def _file_request_due(self, t: float) -> bool:
        """Whether the next file request's call time has come."""
        return (
            self._next_request < len(self._requests)
            and self._requests[self._next_request].time_s <= t
        )

    def _end_phase(self, car: Car, t: float) -> None:
        """End the car's current phase at ``t``; at doors fully open, serve the stop."""
        opening = car.state is CarState.DOORS_OPENING
        car.finish_phase(t)
        if opening:
            self._serve_stop(car, t)

    # --- stops --------------------------------------------------------------------------------

    def _serve_stop(self, car: Car, t: float) -> None:
        """Doors are fully open at ``t``: drop-offs, the departure direction, then boarding (R4).

        Riders for this floor alight in boarding order (DROPOFF). Then the departure direction
        is fixed (R5), and the passengers waiting here for this car who go that way try to board
        in call order: those who fit board (PICKUP), the others fail and re-request (R6). The
        dwell is the sum of the keyed boarding times of everyone who alighted or boarded.
        """
        floor = car.target
        dwell: list[float] = []
        for rider in car.alight_all_for(floor):
            run = self._run_of(rider)
            run.status, run.dropoff_s = PassengerStatus.DELIVERED, t
            self._undelivered -= 1
            self._events.record(run, EventKind.DROPOFF, t, floor)
            dwell.append(self._boarding_time(car, run))
        direction = car.fix_departure_direction()
        boarding = sorted(
            (
                self._run_of(waiting)
                for waiting in car.assigned_waiting
                if waiting.src == floor
                and Call(waiting.src, waiting.dst).direction is direction
                and not car.is_held(waiting)
            ),
            key=lambda run: run.call_order,
        )
        for run in boarding:
            reason = self._capacity_problem(car, run)
            if reason is None:
                dwell.append(self._board(car, run, t))
            else:
                self._fail(car, run, t, reason)
        car.extend_dwell(math.fsum(dwell))

    @staticmethod
    def _capacity_problem(car: Car, run: PassengerRun) -> FailReason | None:
        """Why the passenger does not fit now, persons first (FR-012, FR-013), or ``None``."""
        if car.persons + 1 > car.elevator.max_persons:
            return FailReason.FULL_PERSONS
        if car.load_kg + run.weight_kg > car.elevator.max_weight_kg:
            return FailReason.FULL_WEIGHT
        return None

    def _fail(self, car: Car, run: PassengerRun, t: float, reason: FailReason) -> None:
        """Record a failed attempt at ``t`` and queue the re-request for this instant (R6).

        The attempt's ASSIGN leaves ``output.csv`` for ``failed_requests.csv``. The passenger
        calls again as ``<original>-k`` at ``t`` and is not tried again by this car on this
        visit (``Car.hold``).
        """
        car.remove_waiting(run)
        car.hold(run)
        retry = run.passenger.retry()
        self._events.fail(run, t, reason, retry.current_request_id)
        run.passenger, run.call_time_s, run.elevator_id = retry, t, None
        self._retries.append(run)

    def _board(self, car: Car, run: PassengerRun, t: float) -> float:
        """Move a waiting passenger into the car at ``t`` (PICKUP); return their boarding time."""
        car.remove_waiting(run)
        car.board(run)
        run.status, run.pickup_s = PassengerStatus.RIDING, t
        self._events.record(run, EventKind.PICKUP, t, run.src)
        return self._boarding_time(car, run)

    def _boarding_time(self, car: Car, run: PassengerRun) -> float:
        """Keyed boarding (and alighting) time with this elevator's parameters."""
        return boarding_time(self._rng, run.original_request_id, car.elevator.boarding_time_s)

    def _can_join(self, car: Car, run: PassengerRun) -> bool:
        """Open doors (not closing) at the call floor, leaving the passenger's way or idle (R6).

        A passenger who already failed on this visit does not join (same-visit rule).
        """
        return (
            car.state is CarState.DOORS_OPEN
            and car.target == run.src
            and car.direction in (Call(run.src, run.dst).direction, Direction.NONE)
            and not car.is_held(run)
        )

    @staticmethod
    def _run_of(passenger: object) -> PassengerRun:
        """The engine record of a car's passenger (cars only ever hold ``PassengerRun``s)."""
        if not isinstance(passenger, PassengerRun):
            raise TypeError(f"unexpected passenger {passenger!r}")
        return passenger

    # --- requests -----------------------------------------------------------------------------

    def _new_passenger(self, request: Request, *, manual: bool = False) -> PassengerRun:
        """The run record of a new call, with its keyed weight."""
        weight = passenger_weight(self._rng, request.request_id, self._runtime.passenger_weight_kg)
        passenger = Passenger(request.request_id, request.time_s, request.src, request.dst, weight)
        return PassengerRun(passenger, request.time_s, manual=manual)

    def _call(self, run: PassengerRun, t: float) -> None:
        """Assign the passenger's current call through the dispatcher at ``t`` (R2.1, R12).

        Every car's ``ElevatorState`` is sent first, in configuration order (FR-009). The answer
        is checked (rule 8); a valid one is recorded (ASSIGN), and the car re-plans.

        Raises:
            DispatcherAnswerError: If the answer is invalid; the passenger is not added and the
                engine is failed.
        """
        self._snapshot = None
        request = run.to_request()
        states = tuple(car.to_state(t) for car in self._cars)
        response = self._dispatcher.assign(request, states)
        building = self._config.building
        violations = response_violations(response, request, building)
        if violations:
            self._failed = DispatcherAnswerError(request, response, violations)
            raise self._failed
        car = self._cars[building.index_of(response.elevator_id)]
        run.elevator_id = response.elevator_id
        if run.original_request_id not in self._passengers:  # a re-request is the same passenger
            self._passengers[run.original_request_id] = run
            self._undelivered += 1
        self._events.record(run, EventKind.ASSIGN, run.call_time_s, run.src)
        car.add_waiting(run)
        if not self._can_join(car, run):
            car.replan(t)
        elif (reason := self._capacity_problem(car, run)) is not None:
            self._fail(car, run, t, reason)  # a joiner who does not fit fails at the call time
        else:  # joins open doors: PICKUP at the call time (FR-017)
            dwell = self._board(car, run, t)
            car.fix_departure_direction()
            car.extend_dwell(dwell)

    def add_request(self, src: int, dst: int) -> str:
        """Add a passenger at the current time and assign them at once (FR-028, R2.1).

        The request is checked with rule 6 and too-heavy first; a refused one changes nothing
        and uses no id. An accepted one gets the next id ``M1``, ``M2``, ... and is assigned
        after every event of the current instant (R2.1): those are handled first, which matters
        at time 0 before the first ``advance`` and right after a reset. It is allowed on a
        finished run, which is then unfinished until the passenger is delivered.

        If the dispatcher answers the manual request itself invalidly, the id is not used. If a
        later event of the same instant fails (for example the re-request of a joiner who does
        not fit), the id is used: the passenger is part of the run and of its output files.

        Args:
            src: The floor the passenger calls from.
            dst: The destination floor.

        Returns:
            The new request id.

        Raises:
            EngineFailedError: If an earlier dispatcher answer was invalid.
            RequestRejectedError: If ``src == dst``, no elevator stops at both floors, or the
                passenger is heavier than every elevator that does.
            DispatcherAnswerError: If the dispatcher answers invalidly now; the engine is then
                failed.
            RuntimeError: If events at this instant never run out (a bug, as in ``advance``).
        """
        self._check_not_failed()
        t = self._time_s
        request = Request(f"M{self._manual_counter}", t, src, dst)
        problems = _building_problems(
            ((0, request),), self._config.building, self._rng, self._runtime.passenger_weight_kg
        )
        if problems:
            raise RequestRejectedError(src, dst, (problem.message for problem in problems))
        self._snapshot = None
        self._process_instant(t)  # events due now come first (time 0, or just after a reset)
        self._call(self._new_passenger(request, manual=True), t)
        self._manual_counter += 1
        self._process_instant(t)  # a joiner's re-request, or a door phase of zero length
        return request.request_id

    def reset(self, config: SimulationConfig | None = None) -> None:
        """Restart the run from time 0, with ``config`` or the current configuration (FR-029, R13).

        ``config`` is validated first (schema and rules, as for a file), then every file request
        is checked against its building (rule 6, too-heavy). Then ``dispatcher.configure(config)``
        is called, and only then the run state is thrown away: time 0, cars at their initial
        floors with doors closed, manual ids from ``M1``. The same requests and runtime are used.
        A failed engine is usable again afterwards.

        Args:
            config: The new configuration, possibly with other elevators; ``None`` keeps the
                current one.

        Raises:
            ContractValidationError: If the configuration is invalid; nothing changes.
            RequestFileError: If a file request cannot be served by the new building; nothing
                changes.
            Exception: Whatever ``dispatcher.configure`` raises. The run is kept as it was,
                but the dispatcher may now be set up for ``config``: reset again before going
                on.
        """
        new = self._config if config is None else config
        parse_simulation_config(new.to_contract())
        rng = SimulationRandom(new.seed)
        rows = tuple(enumerate(self._requests, start=2))
        problems = _building_problems(rows, new.building, rng, self._runtime.passenger_weight_kg)
        if problems:
            raise RequestFileError(_by_line(problems))
        self._dispatcher.configure(new)
        self._config = new
        self._rng = rng
        self._start_run()

    # --- snapshots ----------------------------------------------------------------------------

    def snapshot(self) -> Snapshot:
        """Return the run at the current time (FR-027, R15).

        The snapshot is built once and reused until the next event or time change, so taking
        it changes nothing and costs almost nothing when repeated. It also works on a failed
        engine.

        Returns:
            The frozen picture of the run now.
        """
        if self._snapshot is None:
            self._snapshot = self._build_snapshot()
        return self._snapshot

    def _build_snapshot(self) -> Snapshot:
        """Build the frozen views of the cars, the waiting passengers and the metrics."""
        t = self._time_s
        return Snapshot(
            time_s=t,
            elevators=tuple(self._car_view(car, t) for car in self._cars),
            floors=self._floor_views(),
            metrics=self._live_metrics(),
            pending_requests=len(self._requests) - self._next_request,
            finished=self._is_finished(),
        )

    def _car_view(self, car: Car, t: float) -> ElevatorView:
        """One car at ``t``: position, last floor, direction, doors, riders and queue."""
        riders = tuple(
            RiderView(
                request_id=run.request_id,
                original_request_id=run.original_request_id,
                src=run.src,
                dst=run.dst,
                weight_kg=run.weight_kg,
            )
            for run in map(self._run_of, car.riders)
        )
        return ElevatorView(
            elevator_id=car.elevator_id,
            position=car.position(t),
            floor=car.last_floor(t),
            direction=car.direction,
            door=car.door_state,
            riders=riders,
            persons=car.persons,
            load_kg=car.load_kg,
            queue=car.route(t),
        )

    def _floor_views(self) -> tuple[FloorWaiting, ...]:
        """Passengers assigned and waiting, per floor ascending, each floor in call order."""
        by_floor: dict[int, list[PassengerRun]] = {}
        for car in self._cars:
            for run in map(self._run_of, car.assigned_waiting):
                by_floor.setdefault(run.src, []).append(run)
        return tuple(
            FloorWaiting(
                floor=floor,
                waiting=tuple(
                    self._waiting_view(run)
                    for run in sorted(by_floor[floor], key=lambda run: run.call_order)
                ),
            )
            for floor in sorted(by_floor)
        )

    @staticmethod
    def _waiting_view(run: PassengerRun) -> WaitingView:
        """The view of one assigned, waiting passenger."""
        if run.elevator_id is None:  # only assigned passengers are in a car's waiting list
            raise RuntimeError(f"{run.request_id} waits without an assigned elevator")
        return WaitingView(
            request_id=run.request_id,
            original_request_id=run.original_request_id,
            src=run.src,
            dst=run.dst,
            elevator_id=run.elevator_id,
            call_time_s=run.call_time_s,
            original_time_s=run.original_time_s,
        )

    def _live_metrics(self) -> LiveMetrics:
        """Figures so far, in one pass over the passengers (FR-022, R10).

        ``waiting`` counts every passenger not yet picked up. On a failed engine this includes a
        re-request whose call was refused, which no floor shows (it has no assigned elevator).
        """
        waits: list[float] = []
        totals: list[float] = []
        counts = dict.fromkeys(PassengerStatus, 0)
        for run in self._passengers.values():
            counts[run.status] += 1
            if run.pickup_s is not None:
                waits.append(run.pickup_s - run.original_time_s)
            if run.dropoff_s is not None:
                totals.append(run.dropoff_s - run.original_time_s)
        return LiveMetrics(
            avg_wait_s=math.fsum(waits) / len(waits) if waits else None,
            avg_total_s=math.fsum(totals) / len(totals) if totals else None,
            waiting=counts[PassengerStatus.WAITING],
            riding=counts[PassengerStatus.RIDING],
            delivered=counts[PassengerStatus.DELIVERED],
            failed_attempts=len(self._events.failed),
        )

    # --- end of the run -----------------------------------------------------------------------

    def run_to_completion(self) -> MetricsSummary:
        """Advance until the run is finished and return the final metrics (R14).

        The current time is then the end time. A finished run is left as it is, so calling this
        again returns the same summary.

        At the end the dispatcher's optional ``close()`` is called, so a dispatcher holding a
        resource (Remote's socket) releases it. A later manual request is still assigned (Remote
        answers from its fallback until the next ``configure``). ``advance`` never closes it: in
        the GUI a finished run goes on as soon as a passenger is added by hand.

        Returns:
            The final metrics.

        Raises:
            EngineFailedError: If an earlier dispatcher answer was invalid.
            DispatcherAnswerError: If the dispatcher answers invalidly now.
        """
        self._check_not_failed()
        while not self._is_finished():
            event_time = self._next_event_time()
            if event_time is None:
                raise RuntimeError(
                    "the run cannot finish: passengers still wait but nothing is pending "
                    "(was a passenger assigned to a car too light for them?)"
                )
            self._advance_to(event_time)
        self._close_dispatcher()
        return self._summary()

    def write_outputs(self, folder: Path | str) -> OutputFiles:
        """Write ``output.csv``, ``failed_requests.csv`` and ``metrics.json`` into ``folder``.

        Works at any time, also on a failed engine: the files hold everything so far, and a
        waiting passenger has only an ASSIGN row. All three are replaced together, or none is.

        Args:
            folder: The output folder; created if missing.

        Returns:
            The paths of the three files.

        Raises:
            OutputWriteError: If a file cannot be written (no partial files are left).
        """
        return write_output_files(
            Path(folder), self._events.rows(), self._events.failed, self._summary()
        )

    def _close_dispatcher(self) -> None:
        """Call the dispatcher's ``close()`` if it has one (not part of the protocol)."""
        close = getattr(self._dispatcher, "close", None)
        if callable(close):
            close()

    def _dispatcher_name(self) -> str:
        """The dispatcher's own ``name`` when it has one, else the runtime's dispatcher name."""
        name = getattr(self._dispatcher, "name", None)
        return str(name) if name is not None else self._runtime.dispatcher.name.value

    def _summary(self) -> MetricsSummary:
        """The metrics of the run so far (the end time is the current time if unfinished)."""
        finished = self._is_finished()
        end_time_s = self._end_time_s if finished and self._end_time_s is not None else self._time_s
        journeys = [
            Journey(run.original_time_s, run.pickup_s, run.dropoff_s)
            for run in self._passengers.values()
            if run.pickup_s is not None and run.dropoff_s is not None
        ]
        return build_summary(
            dispatcher=self._dispatcher_name(),
            seed=self._config.seed,
            traffic_profile=self._runtime.traffic.profile.value,
            finished=finished,
            end_time_s=end_time_s,
            requests=len(self._requests),
            manual_requests=self._manual_counter - 1,  # counts M1..Mn (T020)
            failed_attempts=len(self._events.failed),
            journeys=journeys,
        )

    def _is_finished(self) -> bool:
        """No file request to come, nobody waiting or riding, every car idle (R14)."""
        return (
            self._next_request == len(self._requests)
            and self._undelivered == 0
            and all(car.state is CarState.IDLE for car in self._cars)
        )

    def _update_finished(self, t: float) -> None:
        """Record ``t`` as the end time when the run has just become finished."""
        if not self._is_finished():
            self._end_time_s = None
        elif self._end_time_s is None:
            self._end_time_s = t


def load_engine(
    config_path: Path | str,
    requests_path: Path | str,
    runtime_path: Path | str | None = None,
    *,
    dispatcher: Dispatcher | None = None,
) -> SimulationEngine:
    """Load the files of a run and build its engine.

    Every request problem is reported at once: the row checks of ``requests.csv`` and, on the
    well-formed rows, rule 6 and too-heavy passengers, sorted by line. The dispatcher is
    created only after everything is valid.

    Args:
        config_path: ``config.json``.
        requests_path: ``requests.csv``.
        runtime_path: ``runtime_config.json``, or ``None`` for the defaults.
        dispatcher: The dispatcher to use, or ``None`` to create the one the runtime names.

    Returns:
        The engine at time 0.

    Raises:
        ConfigFileError: A file is missing, unreadable or not strict JSON (feature 001).
        ContractValidationError: ``config.json`` breaks the contract (feature 001).
        RuntimeConfigError: ``runtime_config.json`` is invalid (feature 001).
        RequestFileError: Listing every request problem with its line number.
        UnknownDispatcherError: If the runtime names a dispatcher that does not exist yet.
        OSError: If the request file cannot be opened.
    """
    config = load_simulation_config(config_path)
    runtime = load_runtime_config(runtime_path)
    path = Path(requests_path)
    # Checked here with the file's own line numbers (a quoted field may span lines); the
    # constructor checks again, which costs little and keeps it safe for in-code runs.
    rows, problems = parse_request_rows(path)
    rng = SimulationRandom(config.seed)
    found = [
        *problems,
        *_building_problems(rows, config.building, rng, runtime.passenger_weight_kg),
    ]
    if found:
        raise RequestFileError(_by_line(found), path)
    if dispatcher is None:
        dispatcher = create_dispatcher(runtime.dispatcher, esp32=runtime.esp32)
    return SimulationEngine(config, [request for _, request in rows], runtime, dispatcher)
