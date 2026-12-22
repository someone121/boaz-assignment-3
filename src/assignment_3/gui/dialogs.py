"""Windows opened from the main window: the car inspector and the passenger dialog.

They hold no rules: they show view-model values and call ``RunSession`` commands through
the callbacks they are given (FR-019 - FR-022).
"""

from __future__ import annotations

import tkinter
from collections.abc import Callable, Sequence
from tkinter import ttk

from .cars import CarDraft
from .panel import result_lines
from .session import CommandResult
from .theme import Theme
from .view_model import InspectorView

__all__ = ["CarDialog", "InspectorPanel", "PassengerDialog", "inspector_text"]


def inspector_text(view: InspectorView) -> str:
    """Return the inspector's text: position, doors, load, stops and riders (FR-019).

    Args:
        view: The inspected car.

    Returns:
        Several lines of plain text.
    """
    stops = ", ".join(str(floor) for floor in view.stops) or "none"
    lines = [
        f"Elevator {view.elevator_id}",
        f"Floor {view.floor}, direction {view.direction}, doors {view.door}",
        f"Load: {view.load_text}",
        f"Planned stops: {stops}",
        "Riders:" if view.riders else "Riders: none",
    ]
    lines.extend(f"  {r.request_id}: {r.src} → {r.dst}, {r.weight_kg:.1f} kg" for r in view.riders)
    return "\n".join(lines)


class PassengerDialog:
    """A small window to add a passenger from a clicked floor (FR-020 - FR-022).

    Attributes:
        window: The top-level window.
        src: The clicked floor, the passenger's source.
        dst_picker: The destination floor (building floors only).
    """

    def __init__(
        self,
        parent: tkinter.Misc,
        src: int,
        floors: Sequence[int],
        theme: Theme,
        on_confirm: Callable[[int, int], CommandResult],
        on_done: Callable[[], object],
    ) -> None:
        """Open the dialog for a passenger starting at ``src``.

        Args:
            parent: The main window.
            src: The clicked floor.
            floors: The building floors, lowest first.
            theme: The colours.
            on_confirm: Adds the passenger (``RunSession.add_passenger``).
            on_done: Called once when the window closes (accepted or cancelled).
        """
        self.src = src
        self._on_confirm = on_confirm
        self._on_done = on_done
        self.window = tkinter.Toplevel(parent)
        self.window.title(f"Passenger from floor {src}")
        self.window.configure(background=theme.panel)
        self.window.resizable(width=False, height=False)
        self.window.protocol("WM_DELETE_WINDOW", self.cancel)
        frame = ttk.Frame(self.window, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"From floor {src} to").pack(side="top", anchor="w")
        names = [str(floor) for floor in floors]
        self.dst_picker = ttk.Combobox(frame, values=names, width=6, state="readonly")
        self.dst_picker.pack(side="top", fill="x", pady=(4, 0))
        others = [name for name in names if name != str(src)]
        if others:
            self.dst_picker.set(others[-1])
        self._error = ttk.Label(frame, text="", style="Warning.TLabel", wraplength=220)
        self._error.pack(side="top", fill="x", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.pack(side="top", fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Add", command=self.confirm).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=self.cancel).pack(side="right")

    def confirm(self) -> None:
        """Add the passenger; close on success, otherwise show the refusal and stay open."""
        choice = self.dst_picker.get()
        if not choice:
            self._error.configure(text="Choose a destination floor.")
            return
        result = self._on_confirm(self.src, int(choice))
        if result.ok:
            self.cancel()
            return
        self._error.configure(text=result_lines(result))

    def error_text(self) -> str:
        """Return the refusal shown, or an empty string."""
        return str(self._error.cget("text"))

    def cancel(self) -> None:
        """Close the dialog."""
        self.destroy()
        self._on_done()

    def destroy(self) -> None:
        """Close the window without calling ``on_done`` (the app closes)."""
        if self.window.winfo_exists():
            self.window.destroy()


class CarDialog:
    """Choose the floors a car serves: one checkbox per building floor (FR-026, FR-029).

    A refusal (a broken contract rule or an unserved request) is shown in the dialog,
    which stays open.

    Attributes:
        window: The top-level window.
        draft: The values the dialog opened with.
        floor_vars: One ``BooleanVar`` per building floor, ticked when served.
    """

    def __init__(
        self,
        parent: tkinter.Misc,
        title: str,
        draft: CarDraft,
        floors: Sequence[int],
        theme: Theme,
        on_confirm: Callable[[CarDraft], CommandResult],
        on_done: Callable[[], object],
    ) -> None:
        """Open the dialog.

        Args:
            parent: The main window.
            title: The window title, for example ``Add elevator E4``.
            draft: The car's id and the floors to tick.
            floors: The building floors, lowest first.
            theme: The colours.
            on_confirm: Applies the chosen draft (asks before a restart when needed).
            on_done: Called once when the window closes.
        """
        self.draft = draft
        self._on_confirm = on_confirm
        self._on_done = on_done
        self.window = tkinter.Toplevel(parent)
        self.window.title(title)
        self.window.configure(background=theme.panel)
        self.window.protocol("WM_DELETE_WINDOW", self.cancel)
        frame = ttk.Frame(self.window, padding=10)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Floors this elevator stops at").pack(side="top", anchor="w")
        grid = ttk.Frame(frame)
        grid.pack(side="top", fill="x", pady=(4, 0))
        served = set(draft.served_floors)
        self.floor_vars: dict[int, tkinter.BooleanVar] = {}
        for index, floor in enumerate(sorted(floors, reverse=True)):
            var = tkinter.BooleanVar(self.window, value=floor in served)
            ttk.Checkbutton(grid, text=str(floor), variable=var).grid(
                row=index % 12, column=index // 12, sticky="w", padx=(0, 8)
            )
            self.floor_vars[floor] = var
        self._error = ttk.Label(frame, text="", style="Warning.TLabel", wraplength=300)
        self._error.pack(side="top", fill="x", pady=(6, 0))
        buttons = ttk.Frame(frame)
        buttons.pack(side="top", fill="x", pady=(8, 0))
        ttk.Button(buttons, text="OK", command=self.confirm).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=self.cancel).pack(side="right")

    def chosen(self) -> CarDraft:
        """Return the draft with the ticked floors, ascending."""
        floors = tuple(sorted(f for f, var in self.floor_vars.items() if var.get()))
        return CarDraft(self.draft.elevator_id, floors, self.draft.template_id)

    def confirm(self) -> None:
        """Apply the ticked floors; close on success, otherwise show why and stay open."""
        result = self._on_confirm(self.chosen())
        if result.ok:
            self.cancel()
            return
        if not result.needs_confirmation:  # a declined restart needs no explanation
            self._error.configure(text=result_lines(result))

    def error_text(self) -> str:
        """Return the refusal shown, or an empty string."""
        return str(self._error.cget("text"))

    def cancel(self) -> None:
        """Close the dialog."""
        self.destroy()
        self._on_done()

    def destroy(self) -> None:
        """Close the window without calling ``on_done`` (the app closes)."""
        if self.window.winfo_exists():
            self.window.destroy()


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
        self.window.title(f"Elevator {view.elevator_id}")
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
