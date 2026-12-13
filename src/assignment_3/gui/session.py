"""Building the engine of a run: where it comes from and how it is (re)built (FR-001, FR-002, R1).

This module is display-free: it never imports tkinter. It only uses the package roots of the
engine, dispatch and model layers.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from assignment_3.dispatch import Dispatcher, create_dispatcher
from assignment_3.engine import EngineApi, SimulationEngine, load_engine
from assignment_3.model import (
    DispatcherName,
    DispatcherParams,
    RuntimeConfig,
    load_runtime_config,
    load_simulation_config,
)

from .cars import CarList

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


# TODO(T010): replace OpenedRun with RunSession
class OpenedRun(NamedTuple):
    """What ``open_session`` loaded (the ``RunSession`` core of T010 will wrap these).

    Attributes:
        source: The source that was opened.
        runtime: The runtime settings.
        cars: The unedited building.
        engine: The first engine, built with the runtime's method.
    """

    source: RunSource
    runtime: RuntimeConfig
    cars: CarList
    engine: EngineApi


def build_engine(
    source: RunSource, cars: CarList, method: DispatcherName, runtime: RuntimeConfig
) -> EngineApi:
    """Build a fresh engine and dispatcher for the building the window shows (research R1).

    Args:
        source: Where the files come from.
        cars: The current building (possibly edited; never written over the user's files).
        method: The dispatcher to use.
        runtime: The runtime settings (alpha, fallback, ESP32 link). Used for the dispatcher
            and for the engine without requests; file-based runs reload the runtime from
            ``source.runtime_path`` (research R1).

    Returns:
        The engine at time 0.

    Raises:
        RequestFileError: A request file problem, listing every row.
        Exception: The loaders' and the registry's errors, unchanged.
    """
    params = DispatcherParams(method, runtime.dispatcher.alpha, runtime.dispatcher.fallback)
    dispatcher = create_dispatcher(params, esp32=runtime.esp32)
    try:
        return _make_engine(source, cars, runtime, dispatcher)
    except BaseException:
        close = getattr(dispatcher, "close", None)
        if callable(close):
            close()
        raise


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


def open_session(source: RunSource) -> OpenedRun:
    """Load the files of a run and build its first engine with the runtime's method.

    Args:
        source: Where the run comes from; ``config_path=None`` selects the demo building.

    Returns:
        The resolved source, runtime, building and engine.

    Raises:
        Exception: The loaders' errors, unchanged (``ConfigFileError``,
            ``ContractValidationError``, ``RuntimeConfigError``, ``RequestFileError``).
    """
    runtime = load_runtime_config(source.runtime_path)
    # Validates the file; the read below sees the same bytes, so it cannot fail on content.
    load_simulation_config(source.config_path)
    document = json.loads(source.config_path.read_text(encoding="utf-8-sig"))
    cars = CarList.from_document(document)
    engine = build_engine(source, cars, runtime.dispatcher.name, runtime)
    return OpenedRun(source, runtime, cars, engine)
