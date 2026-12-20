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
        # Enough manual traffic that even x64 (about 213 simulated seconds) stays busy.
        for k in range(40):
            session.add_passenger(k % 13, 12 - k % 13 if k % 13 != 6 else 0)
        session.speed.factor = speed
        session.start()
        durations = []
        for frame in range(FRAMES):
            if frame % 20 == 0:  # top up the traffic between frames, outside the timing
                session.add_passenger(0, 12)
            begin = time.perf_counter()
            app.step()
            tk_root.update_idletasks()
            durations.append(time.perf_counter() - begin)
        # The frames measured are busy ones: the run is still going at the end.
        assert not session.snapshot().finished
        median = statistics.median(durations)
        print(f"\n{source.config_path.name} x{speed:g}: median {median * 1000:.2f} ms")
        assert median < MEDIAN_LIMIT_S
    finally:
        app.close()
