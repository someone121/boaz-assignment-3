"""Frame-time check (T028, SC-002): one window frame stays well under 40 ms.

A frame is ``App.step()``: ``session.advance`` + ``frame_view`` + painting the canvas and the
panel. Run with ``uv run --no-sync pytest -m slow tests/gui/test_frame_time.py -s`` to see
the medians.
"""

from __future__ import annotations

import statistics
import time
import tkinter
from pathlib import Path

import pytest
from tests.gui.conftest import EXAMPLE_CONFIG, EXAMPLE_REQUESTS

from assignment_3.gui.app import App
from assignment_3.gui.pace import FrameClock
from assignment_3.gui.session import RunSource, open_session
from assignment_3.gui.theme import DARK

pytestmark = [pytest.mark.gui, pytest.mark.slow]

FRAMES = 200
FRAME_S = 1 / 60
MEDIAN_LIMIT_S = 0.040


class _StepClock:
    """A frame clock source that moves exactly one frame per tick."""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        self.t += FRAME_S
        return self.t


@pytest.mark.parametrize("speed", [1.0, 64.0], ids=["x1", "x64"])
@pytest.mark.parametrize(
    "source",
    [
        RunSource(Path(EXAMPLE_CONFIG), Path(EXAMPLE_REQUESTS), None),
        RunSource.from_args(None, None, None),
    ],
    ids=["example", "demo"],
)
def test_median_frame_time_is_under_40_ms(
    tk_root: tkinter.Toplevel, source: RunSource, speed: float
) -> None:
    session = open_session(source)
    app = App(tk_root, session, clock=FrameClock(_StepClock()), theme=DARK)
    try:
        for src, dst in ((0, 9), (9, 0), (3, 12), (12, 1)):
            session.add_passenger(src, dst)
        session.speed.factor = speed
        session.start()
        durations = []
        for _ in range(FRAMES):
            begin = time.perf_counter()
            app.step()
            tk_root.update_idletasks()
            durations.append(time.perf_counter() - begin)
        median = statistics.median(durations)
        print(f"\n{source.config_path.name} x{speed:g}: median {median * 1000:.2f} ms")
        assert median < MEDIAN_LIMIT_S
    finally:
        app.close()
