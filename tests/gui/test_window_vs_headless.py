"""The window gives the same results as the headless run (T016; SC-003, items 8, 10, 12).

A ``RunSession`` is driven like the frame loop drives it, with irregular real frame times, two
pauses and speed changes up to x64, until ``FINISHED``. Its ``output.csv`` and
``failed_requests.csv`` must equal, byte for byte, those of
``load_engine(...).run_to_completion()``.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest
from tests.gui.conftest import EXAMPLE_CONFIG, EXAMPLE_REQUESTS

from assignment_3.dispatch import create_dispatcher
from assignment_3.engine import SimulationEngine, load_engine
from assignment_3.gui.cars import CarList
from assignment_3.gui.pace import MAX_SPEED, FrameClock
from assignment_3.gui.session import RunSession, RunSource, RunState, build_engine_and_dispatcher
from assignment_3.model import DispatcherName, DispatcherParams, parse_runtime_config

pytestmark = pytest.mark.skipif(
    not hasattr(SimulationEngine, "snapshot"),
    reason="needs 003 T019-T021 (SimulationEngine.snapshot/add_request/reset), not on origin yet",
)

METHODS = (DispatcherName.FCFS, DispatcherName.SCAN, DispatcherName.COST_INSERTION)
RUNTIME = parse_runtime_config({})
MAX_FRAMES = 2_000_000
"""Safety stop so a session that never finishes fails the test instead of hanging."""


class _ScriptedNow:
    """A clock whose time moves only when the test says so."""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def _drive_window_like(session: RunSession, seed: int) -> None:
    """Run ``session`` to ``FINISHED`` the way the frame loop does, with irregular frames."""
    rng = random.Random(seed)
    now = _ScriptedNow()
    session.clock = FrameClock(now)
    assert session.start().ok
    pause_at = {200, 900}
    frames = 0
    while session.state is not RunState.FINISHED:
        assert session.state is not RunState.FAILED, session.message
        frames += 1
        assert frames < MAX_FRAMES, "the session never finished"
        if frames in pause_at:
            assert session.pause().ok
            now.t += rng.uniform(0.5, 5.0)  # paused time must not count
            assert session.resume().ok
        if frames % 50 == 0 and session.speed.factor < MAX_SPEED:
            assert session.faster().ok
        if frames % 170 == 0:
            assert session.slower().ok
        now.t += rng.uniform(0.001, 0.25)
        session.advance(session.clock.tick())


def _headless(method: DispatcherName, folder: Path) -> None:
    """Write the outputs of the headless run of the same inputs into ``folder``."""
    params = DispatcherParams(method, RUNTIME.dispatcher.alpha, RUNTIME.dispatcher.fallback)
    dispatcher = create_dispatcher(params, esp32=RUNTIME.esp32)
    try:
        engine = load_engine(EXAMPLE_CONFIG, EXAMPLE_REQUESTS, dispatcher=dispatcher)
        engine.run_to_completion()
        engine.write_outputs(folder)
    finally:
        close = getattr(dispatcher, "close", None)
        if callable(close):
            close()


@pytest.mark.parametrize("method", METHODS, ids=str)
def test_window_run_equals_headless_run(method: DispatcherName, tmp_path: Path) -> None:
    source = RunSource(EXAMPLE_CONFIG, EXAMPLE_REQUESTS)
    cars = CarList.from_document(json.loads(EXAMPLE_CONFIG.read_text(encoding="utf-8")))
    built = build_engine_and_dispatcher(source, cars, method, RUNTIME)
    session = RunSession(source, RUNTIME, cars, built.engine, built.dispatcher, method=method)
    try:
        _drive_window_like(session, seed=2025)
        session.engine.write_outputs(tmp_path / "window")
    finally:
        session.close()
    _headless(method, tmp_path / "headless")

    for name in ("output.csv", "failed_requests.csv"):
        window = (tmp_path / "window" / name).read_bytes()
        headless = (tmp_path / "headless" / name).read_bytes()
        assert window == headless, f"{name} differs for {method}"
