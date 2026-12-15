"""The control panel: pace controls, live figures and the request list (FR-013 - FR-018).

Start / Pause / Resume share one button whose text and action follow ``ControlStates``;
Faster and Slower change ``RunSession.speed`` and the label shows ``SpeedControl.label``.
The figures and the request list copy the frame's ``PanelView`` and ``RequestRow``s.
"""

from __future__ import annotations

from collections.abc import Callable
from tkinter import ttk

from .session import RunSession
from .view_model import ControlStates, PanelView, RequestRow

__all__ = ["FiguresPanel", "PaceControls", "RequestList"]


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
        result = session.pause() if self._run_pauses else session.resume()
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


# (key, caption) of each live figure, in display order (FR-016, FR-017).
_FIGURES: tuple[tuple[str, str], ...] = (
    ("time", "Time"),
    ("state", "State"),
    ("method", "Method"),
    ("waiting", "Waiting"),
    ("riding", "Riding"),
    ("delivered", "Delivered"),
    ("failed", "Failed attempts"),
    ("pending", "Still to come"),
    ("avg_wait", "Average wait"),
)


class FiguresPanel:
    """The live figures: time, state, method, counts and the average wait (FR-016, FR-017).

    Attributes:
        frame: The frame holding the figures.
    """

    def __init__(self, parent: ttk.Frame) -> None:
        """Build one caption and one value label per figure inside ``parent``.

        Args:
            parent: The panel frame.
        """
        self.frame = ttk.Frame(parent)
        self.frame.pack(side="top", fill="x", pady=(10, 0))
        self.frame.columnconfigure(1, weight=1)
        self._values: dict[str, ttk.Label] = {}
        for row, (key, caption) in enumerate(_FIGURES):
            ttk.Label(self.frame, text=caption, style="Muted.TLabel").grid(
                row=row, column=0, sticky="w"
            )
            value = ttk.Label(self.frame, text="", anchor="e")
            value.grid(row=row, column=1, sticky="e")
            self._values[key] = value

    def update(self, panel: PanelView) -> None:
        """Show the figures of one frame.

        Args:
            panel: The panel figures.
        """
        texts = {
            "time": panel.time_text,
            "state": panel.state_text,
            "method": panel.method_text,
            "waiting": str(panel.waiting),
            "riding": str(panel.riding),
            "delivered": str(panel.delivered),
            "failed": str(panel.failed_attempts),
            "pending": str(panel.pending),
            "avg_wait": panel.avg_wait_text,
        }
        for key, text in texts.items():
            label = self._values[key]
            if label.cget("text") != text:
                label.configure(text=text)

    def text(self, key: str) -> str:
        """Return the shown value of one figure (``time``, ``state``, ``avg_wait``, ...)."""
        return str(self._values[key].cget("text"))


_REQUEST_COLUMNS: tuple[tuple[str, str, int], ...] = (
    ("id", "Request", 64),
    ("src", "From", 40),
    ("dst", "To", 40),
    ("car", "Car", 40),
    ("status", "Status", 60),
)


class RequestList:
    """The request list: one ``ttk.Treeview`` row per ``RequestRow`` (FR-018).

    Attributes:
        frame: The frame holding the list.
        tree: The tree view.
    """

    def __init__(self, parent: ttk.Frame) -> None:
        """Build the list inside ``parent``; it takes the remaining height.

        Args:
            parent: The panel frame.
        """
        self.frame = ttk.Frame(parent)
        self.frame.pack(side="top", fill="both", expand=True, pady=(10, 0))
        names = [name for name, _, _ in _REQUEST_COLUMNS]
        self.tree = ttk.Treeview(self.frame, columns=names, show="headings", height=8)
        for name, heading, width in _REQUEST_COLUMNS:
            self.tree.heading(name, text=heading)
            self.tree.column(name, width=width, anchor="center", stretch=True)
        scroll = ttk.Scrollbar(self.frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self._shown: tuple[RequestRow, ...] = ()

    def update(self, rows: tuple[RequestRow, ...]) -> None:
        """Show ``rows``; the tree is rebuilt only when the rows changed.

        Args:
            rows: The request rows of one frame.
        """
        if rows == self._shown:
            return
        top = self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            values = (row.request_id, row.src, row.dst, row.elevator_id, row.status)
            self.tree.insert("", "end", values=values)
        self.tree.yview_moveto(top)
        self._shown = rows
