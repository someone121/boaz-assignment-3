"""The simulation engine: loading, the event loop, stops and boarding (research R2, R4, R6).

``SimulationEngine`` implements ``EngineApi`` (contracts/engine-api.md). It is single-threaded
and deterministic: the same configuration, requests and manual requests give the same run,
whatever the step sizes passed to ``advance``.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path

from assignment_3.dispatch import Dispatcher, create_dispatcher
from assignment_3.engine.api import RequestFileError, RowProblem
from assignment_3.engine.car import Car
from assignment_3.engine.requests_io import parse_request_rows, request_sequence_problems
from assignment_3.model import (
    Building,
    Request,
    RuntimeConfig,
    SimulationConfig,
    SimulationRandom,
    WeightDistribution,
    load_runtime_config,
    load_simulation_config,
    parse_simulation_config,
    passenger_weight,
    request_violations,
)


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
        self._start_run()

    def _start_run(self) -> None:
        """Put the run at time 0: cars at their initial floors, nobody in it, dispatcher set."""
        self._time_s = 0.0
        self._next_request = 0
        self._cars = tuple(
            Car(elevator, index) for index, elevator in enumerate(self._config.building.elevators)
        )
        self._manual_counter = 1
        self._dispatcher.configure(self._config)

    @property
    def config(self) -> SimulationConfig:
        """The configuration of the current run (read-only)."""
        return self._config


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
