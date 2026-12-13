"""The control panel's pace controls (FR-013, FR-014, FR-015).

Start / Pause / Resume share one button whose text and action follow ``ControlStates``;
Faster and Slower change ``RunSession.speed`` and the label shows ``SpeedControl.label``.
Later stories add their controls to the same panel.
"""

from __future__ import annotations

from collections.abc import Callable
from tkinter import ttk

from .session import RunSession
from .view_model import ControlStates

__all__ = ["PaceControls"]


def _set_enabled(button: ttk.Button, enabled: bool) -> None:
    """Enable or disable a ttk button."""
    button.state(["!disabled"] if enabled else ["disabled"])


class PaceControls:
    """Run button, Faster, Slower and the speed label.

    Attributes:
        frame: The frame holding the controls.
        run_button: Start, Pause or Resume.
        faster_button: Doubles the speed.
        slower_button: Halves the speed.
        speed_label: Shows the speed factor, such as ``×1/8``.
    """

    def __init__(
        self,
        parent: ttk.Frame,
        session: RunSession,
        on_change: Callable[[], object],
    ) -> None:
        """Build the controls inside ``parent``.

        Args:
            parent: The panel frame.
            session: The run the controls command.
            on_change: Called after every accepted command, to repaint the window.
        """
        self._session = session
        self._on_change = on_change
        self._run_pauses = False
        self.frame = ttk.Frame(parent)
        self.frame.pack(side="top", fill="x")
        self.run_button = ttk.Button(self.frame, text="Start", command=self._on_run)
        self.run_button.pack(side="top", fill="x", pady=(0, 6))
        row = ttk.Frame(self.frame)
        row.pack(side="top", fill="x")
        self.slower_button = ttk.Button(row, text="Slower", width=8, command=self._on_slower)
        self.slower_button.pack(side="left")
        self.speed_label = ttk.Label(row, text=session.speed.label, anchor="center")
        self.speed_label.pack(side="left", fill="x", expand=True)
        self.faster_button = ttk.Button(row, text="Faster", width=8, command=self._on_faster)
        self.faster_button.pack(side="right")

    def update(self, controls: ControlStates, speed_text: str) -> None:
        """Show the current control states and speed.

        Args:
            controls: Which controls are enabled and the run button's text.
            speed_text: The speed label text.
        """
        self._run_pauses = controls.run_pauses
        self.run_button.configure(text=controls.run_text)
        _set_enabled(self.run_button, controls.run_enabled)
        _set_enabled(self.faster_button, controls.faster)
        _set_enabled(self.slower_button, controls.slower)
        self.speed_label.configure(text=speed_text)

    def _on_run(self) -> None:
        """Pause a running run; otherwise start or resume it."""
        session = self._session
        if self._run_pauses:
            result = session.pause()
        elif session.snapshot().time_s > 0:
            result = session.resume()
        else:
            result = session.start()
        if result.ok:
            self._on_change()

    def _on_faster(self) -> None:
        """Double the speed."""
        if self._session.faster().ok:
            self._on_change()

    def _on_slower(self) -> None:
        """Halve the speed."""
        if self._session.slower().ok:
            self._on_change()
