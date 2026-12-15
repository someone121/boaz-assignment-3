"""Windows opened from the main window: the car inspector (FR-019).

They hold no rules: they show view-model values and call ``RunSession`` commands through
the callbacks they are given.
"""

from __future__ import annotations

import tkinter
from collections.abc import Callable
from tkinter import ttk

from .theme import Theme
from .view_model import InspectorView

__all__ = ["InspectorPanel", "inspector_text"]


def inspector_text(view: InspectorView) -> str:
    """Return the inspector's text: position, doors, load, stops and riders (FR-019).

    Args:
        view: The inspected car.

    Returns:
        Several lines of plain text.
    """
    stops = ", ".join(str(floor) for floor in view.stops) or "none"
    lines = [
        f"Car {view.elevator_id}",
        f"Floor {view.floor}, direction {view.direction}, doors {view.door}",
        f"Load: {view.load_text}",
        f"Planned stops: {stops}",
        "Riders:" if view.riders else "Riders: none",
    ]
    lines.extend(f"  {r.request_id}: {r.src} → {r.dst}, {r.weight_kg:.1f} kg" for r in view.riders)
    return "\n".join(lines)


class InspectorPanel:
    """A small window showing one car, updated every frame (FR-019).

    Attributes:
        window: The top-level window.
        elevator_id: The car shown.
    """

    def __init__(
        self,
        parent: tkinter.Misc,
        view: InspectorView,
        theme: Theme,
        on_close: Callable[[], object],
    ) -> None:
        """Open the inspector for ``view``'s car.

        Args:
            parent: The main window.
            view: The car to show.
            theme: The colours.
            on_close: Called once when the user closes the window (clears the session's choice).
        """
        self.elevator_id = view.elevator_id
        self._on_close = on_close
        self.window = tkinter.Toplevel(parent)
        self.window.configure(background=theme.panel)
        self.window.resizable(width=False, height=False)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        frame = ttk.Frame(self.window, padding=10)
        frame.pack(fill="both", expand=True)
        self._label = ttk.Label(frame, text="", justify="left")
        self._label.pack(side="top", fill="x")
        ttk.Button(frame, text="Close", command=self.close).pack(side="top", pady=(8, 0))
        self._shown: InspectorView | None = None
        self.show(view)

    def show(self, view: InspectorView) -> None:
        """Show the car's values of one frame (only redrawn when they changed).

        Args:
            view: The inspected car; it must be the car this window was opened for.
        """
        if view == self._shown:
            return
        self.window.title(f"Car {view.elevator_id}")
        self._label.configure(text=inspector_text(view))
        self._shown = view

    def text(self) -> str:
        """Return the shown text."""
        return str(self._label.cget("text"))

    def close(self) -> None:
        """Close the window at the user's request and tell the session."""
        self.destroy()
        self._on_close()

    def destroy(self) -> None:
        """Close the window without telling the session (its car is gone, or the app closes)."""
        if self.window.winfo_exists():
            self.window.destroy()
