"""The control panel: live figures, trend chart, controls and the request list (FR-013 - FR-018).

Start / Pause / Resume share one button whose text and action follow ``ControlStates``;
Faster and Slower change ``RunSession.speed`` and the label shows ``SpeedControl.label``.
The figures and the request list copy the frame's ``PanelView`` and ``RequestRow``s.
"""

from __future__ import annotations

import math
import tkinter
import tkinter.font
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from tkinter import ttk

from assignment_3.model import DispatcherName

from .link import LinkStatus
from .session import METHOD_NAMES, CommandResult, RunSession
from .theme import Theme
from .trend import Trend, chart_points
from .view_model import ControlStates, PanelView, RequestRow, avg_wait_text

__all__ = [
    "RESTART_TEXT",
    "RESTART_TITLE",
    "Ask",
    "CarButtons",
    "FileButtons",
    "FiguresPanel",
    "MessageArea",
    "MethodSelector",
    "PaceControls",
    "PassengerControls",
    "PickPath",
    "RequestList",
    "TrendChart",
    "confirmed_command",
    "result_lines",
]


def _set_enabled(button: ttk.Button, enabled: bool) -> None:
    """Enable or disable a ttk button."""
    button.state(["!disabled"] if enabled else ["disabled"])


def _show_line(label: ttk.Label, text: str) -> None:
    """Show ``text`` in ``label``; an empty text takes no room in the panel."""
    label.configure(text=text)
    if text:
        label.pack(side="top", fill="x")
    else:
        label.pack_forget()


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
        self.frame.pack(side="top", fill="x", pady=(10, 0))
        self.run_button = ttk.Button(
            self.frame, text="Start", style="Accent.TButton", command=self._on_run
        )
        self.run_button.pack(side="top", fill="x", pady=(0, 6))
        row = ttk.Frame(self.frame)
        row.pack(side="top", fill="x")
        self.slower_button = ttk.Button(row, text="Slower", width=8, command=self._on_slower)
        self.slower_button.pack(side="left")
        self.speed_label = ttk.Label(
            row, text=session.speed.label, style="Speed.TLabel", anchor="center"
        )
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


def result_lines(result: CommandResult) -> str:
    """Return the text shown after an add-passenger command: the new id or the refusal.

    Args:
        result: The command's result.

    Returns:
        One or more lines.
    """
    if result.ok:
        return f"Added {result.value}"
    if result.message is None:
        return "Not possible now."
    return "\n".join((result.message.title, *result.message.lines))


class PassengerControls:
    """Source and destination pickers with an Add passenger button (FR-020 - FR-022).

    Attributes:
        frame: The frame holding the controls.
        src_picker: The source floor (building floors only).
        dst_picker: The destination floor (building floors only).
        add_button: Adds the passenger.
    """

    def __init__(
        self,
        parent: ttk.Frame,
        session: RunSession,
        floors: Sequence[int],
        on_change: Callable[[], object],
    ) -> None:
        """Build the controls inside ``parent``.

        Args:
            parent: The panel frame.
            session: The run the passengers are added to.
            floors: The building floors, lowest first.
            on_change: Called after an accepted passenger, to repaint the window.
        """
        self._session = session
        self._on_change = on_change
        names = [str(floor) for floor in floors]
        self.frame = ttk.Frame(parent)
        self.frame.pack(side="top", fill="x", pady=(10, 0))
        row = ttk.Frame(self.frame)
        row.pack(side="top", fill="x")
        ttk.Label(row, text="From", style="Muted.TLabel").pack(side="left")
        self.src_picker = ttk.Combobox(row, values=names, width=4, state="readonly")
        self.src_picker.pack(side="left", padx=(4, 6))
        ttk.Label(row, text="To", style="Muted.TLabel").pack(side="left")
        self.dst_picker = ttk.Combobox(row, values=names, width=4, state="readonly")
        self.dst_picker.pack(side="left", padx=(4, 6))
        if names:
            self.src_picker.set(names[0])
            self.dst_picker.set(names[-1])
        self.add_button = ttk.Button(row, text="Add passenger", command=self._on_add)
        self.add_button.pack(side="left", fill="x", expand=True)
        self._result = ttk.Label(self.frame, text="", wraplength=270)

    def update(self, controls: ControlStates) -> None:
        """Enable or disable the button for the current state.

        Args:
            controls: Which controls are enabled.
        """
        _set_enabled(self.add_button, controls.add_passenger)

    def result_text(self) -> str:
        """Return the text shown after the last Add (the new id or the refusal)."""
        return str(self._result.cget("text"))

    def _on_add(self) -> None:
        """Add the chosen passenger and show the new id or the refusal."""
        result = self._session.add_passenger(int(self.src_picker.get()), int(self.dst_picker.get()))
        _show_line(self._result, result_lines(result))
        if result.ok:
            self._on_change()


Ask = Callable[[str, str], bool]
"""Asks the user a yes/no question ``(title, text)``; injected so tests need no dialog."""

RESTART_TITLE = "Restart the run?"
RESTART_TEXT = "This change restarts the simulation at 0:00. Continue?"


def confirmed_command(
    command: Callable[[bool], CommandResult], ask: Ask
) -> tuple[CommandResult, bool]:
    """Run a restarting command, asking the user first when the session needs it.

    Args:
        command: Calls the session command with ``confirmed``.
        ask: The yes/no question.

    Returns:
        The final result and whether the user declined the restart.
    """
    result = command(False)
    if not result.needs_confirmation:
        return result, False
    if not ask(RESTART_TITLE, RESTART_TEXT):
        return result, True
    return command(True), False


class MethodSelector:
    """A read-only combobox with the four dispatchers (FR-023, FR-025).

    Attributes:
        frame: The frame holding the selector.
        picker: The combobox; it always shows the session's method between commands.
    """

    def __init__(
        self,
        parent: ttk.Frame,
        session: RunSession,
        ask: Ask,
        on_change: Callable[[], object],
    ) -> None:
        """Build the selector inside ``parent``.

        Args:
            parent: The panel frame.
            session: The run whose dispatcher is switched.
            ask: Asks before restarting a started run.
            on_change: Called after every command, to repaint the window.
        """
        self._session = session
        self._ask = ask
        self._on_change = on_change
        self.frame = ttk.Frame(parent)
        self.frame.pack(side="top", fill="x", pady=(10, 0))
        ttk.Label(self.frame, text="Method", style="Muted.TLabel").pack(side="left")
        self.picker = ttk.Combobox(self.frame, values=list(METHOD_NAMES), state="readonly")
        self.picker.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.picker.set(str(session.method))
        self.picker.bind("<<ComboboxSelected>>", self.on_selected)

    def update(self, controls: ControlStates) -> None:
        """Enable the selector per the state and show the session's method.

        Args:
            controls: Which controls are enabled.
        """
        self.picker.state(["readonly", "!disabled"] if controls.choose_method else ["disabled"])
        if self.picker.get() != str(self._session.method):
            self.picker.set(str(self._session.method))

    def on_selected(self, _event: object = None) -> None:
        """Switch to the chosen method; a refusal or a declined restart restores the old one."""
        name = DispatcherName(self.picker.get())
        session = self._session
        result, _declined = confirmed_command(
            lambda confirmed: session.choose_method(name, confirmed=confirmed), self._ask
        )
        if not result.ok and result.message is not None:
            session.message = result.message
        self.picker.set(str(session.method))
        self._on_change()


class CarButtons:
    """Add, Edit, Remove and Reset (FR-026 - FR-031).

    Add and Edit open the car dialog through the callbacks; Remove and Reset command the
    session directly, asking before a restart.

    Attributes:
        frame: The frame holding the buttons.
        add_button: Opens the dialog for a new car.
        edit_button: Opens the dialog for the inspected car.
        remove_button: Removes the last car.
        reset_button: Restarts the run at 0.
    """

    def __init__(
        self,
        parent: ttk.Frame,
        session: RunSession,
        ask: Ask,
        on_add: Callable[[], object],
        on_edit: Callable[[], object],
        on_change: Callable[[], object],
    ) -> None:
        """Build the buttons inside ``parent``.

        Args:
            parent: The panel frame.
            session: The run whose cars change.
            ask: Asks before restarting a started run.
            on_add: Opens the add dialog.
            on_edit: Opens the edit dialog for the inspected car.
            on_change: Called after every command, to repaint the window.
        """
        self._session = session
        self._ask = ask
        self._on_change = on_change
        self.frame = ttk.Frame(parent)
        self.frame.pack(side="top", fill="x", pady=(10, 0))
        for column in range(2):
            self.frame.columnconfigure(column, weight=1)
        self.add_button = ttk.Button(self.frame, text="Add elevator", command=on_add)
        self.edit_button = ttk.Button(self.frame, text="Edit elevator", command=on_edit)
        self.remove_button = ttk.Button(self.frame, text="Remove elevator", command=self._on_remove)
        self.reset_button = ttk.Button(self.frame, text="Reset", command=self._on_reset)
        buttons = (self.add_button, self.edit_button, self.remove_button, self.reset_button)
        for index, button in enumerate(buttons):
            button.grid(row=index // 2, column=index % 2, sticky="ew", padx=2, pady=2)

    def update(self, controls: ControlStates) -> None:
        """Enable the buttons per the state.

        Args:
            controls: Which controls are enabled.
        """
        _set_enabled(self.add_button, controls.add_car)
        _set_enabled(self.edit_button, controls.edit_car)
        _set_enabled(self.remove_button, controls.remove_car)
        _set_enabled(self.reset_button, controls.reset)

    def _on_remove(self) -> None:
        """Remove the last car, asking first on a started run."""
        session = self._session
        result, _ = confirmed_command(
            lambda confirmed: session.remove_car(confirmed=confirmed), self._ask
        )
        if not result.ok and result.message is not None:
            session.message = result.message
        self._on_change()

    def _on_reset(self) -> None:
        """Restart the run at 0."""
        self._session.reset()
        self._on_change()


PickPath = Callable[[], str]
"""Asks the user for a file or folder; returns ``""`` when cancelled (injected for tests)."""


class FileButtons:
    """Load requests and Save results (FR-033, FR-034).

    Attributes:
        frame: The frame holding the buttons.
        load_button: Chooses a request file and restarts the run with it.
        save_button: Chooses a folder and writes the three output files there.
    """

    def __init__(
        self,
        parent: ttk.Frame,
        session: RunSession,
        ask: Ask,
        open_file: PickPath,
        choose_folder: PickPath,
        on_change: Callable[[], object],
    ) -> None:
        """Build the buttons inside ``parent``.

        Args:
            parent: The panel frame.
            session: The run.
            ask: Asks before restarting a started run.
            open_file: Asks for a request file.
            choose_folder: Asks for an output folder.
            on_change: Called after every command, to repaint the window.
        """
        self._session = session
        self._ask = ask
        self._open_file = open_file
        self._choose_folder = choose_folder
        self._on_change = on_change
        self.frame = ttk.Frame(parent)
        self.frame.pack(side="top", fill="x", pady=(10, 0))
        row = ttk.Frame(self.frame)
        row.pack(side="top", fill="x")
        self.load_button = ttk.Button(row, text="Load requests", command=self._on_load)
        self.load_button.pack(side="left", fill="x", expand=True, padx=(0, 2))
        self.save_button = ttk.Button(row, text="Save results", command=self._on_save)
        self.save_button.pack(side="left", fill="x", expand=True, padx=(2, 0))
        self._result = ttk.Label(self.frame, text="", wraplength=270)

    def update(self, controls: ControlStates) -> None:
        """Enable the buttons per the state.

        Args:
            controls: Which controls are enabled.
        """
        _set_enabled(self.load_button, controls.load_requests)
        _set_enabled(self.save_button, controls.save_results)

    def result_text(self) -> str:
        """Return the text shown after the last save (the folder or the error)."""
        return str(self._result.cget("text"))

    def _on_load(self) -> None:
        """Ask for a request file and restart the run with it; a cancel changes nothing."""
        chosen = self._open_file()
        if not chosen:
            return
        session = self._session
        path = Path(chosen)
        result, _ = confirmed_command(
            lambda confirmed: session.load_requests(path, confirmed=confirmed), self._ask
        )
        if result.ok:
            _show_line(self._result, "")  # an earlier "Saved to" no longer describes this run
        elif result.message is not None:
            session.message = result.message
        self._on_change()

    def _on_save(self) -> None:
        """Ask for a folder and write the output files there; a cancel changes nothing."""
        chosen = self._choose_folder()
        if not chosen:
            return
        result = self._session.save_results(Path(chosen))
        if result.ok:
            _show_line(self._result, f"Saved to {result.value}")
        else:
            _show_line(self._result, result_lines(result))
        self._on_change()


# (key, caption) of the stat cards and of the smaller figures below them (FR-016, FR-017).
_CARDS: tuple[tuple[str, str], ...] = (
    ("waiting", "Waiting"),
    ("riding", "Riding"),
    ("delivered", "Delivered"),
)
_DETAILS: tuple[tuple[str, str], ...] = (
    ("method", "Method"),
    ("avg_wait", "Average wait"),
    ("pending", "Still to come"),
    ("failed", "Failed attempts"),
)


class FiguresPanel:
    """The live figures: a large time, three cards and four smaller figures (FR-016, FR-017).

    Attributes:
        frame: The frame holding the figures.
    """

    def __init__(self, parent: ttk.Frame) -> None:
        """Build one caption and one value label per figure inside ``parent``.

        Args:
            parent: The panel frame.
        """
        self.frame = ttk.Frame(parent)
        self.frame.pack(side="top", fill="x")
        self._values: dict[str, ttk.Label] = {}
        top = ttk.Frame(self.frame)
        top.pack(side="top", fill="x")
        self._values["time"] = ttk.Label(top, text="", style="Time.TLabel")
        self._values["time"].pack(side="left")
        self._values["state"] = ttk.Label(top, text="", style="State.TLabel")
        self._values["state"].pack(side="right")
        self._build_cards()
        self._build_details()

    def _build_cards(self) -> None:
        """Build the three stat cards side by side."""
        cards = ttk.Frame(self.frame)
        cards.pack(side="top", fill="x", pady=(4, 0))
        for column, (key, caption) in enumerate(_CARDS):
            cards.columnconfigure(column, weight=1, uniform="cards")
            card = ttk.Frame(cards, style="Card.TFrame", padding=(8, 4))
            card.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 6, 0))
            ttk.Label(card, text=caption, style="CardCaption.TLabel").pack(side="top", anchor="w")
            self._values[key] = ttk.Label(card, text="", style="CardValue.TLabel")
            self._values[key].pack(side="top", anchor="w")

    def _build_details(self) -> None:
        """Build the smaller figures, one per row."""
        details = ttk.Frame(self.frame)
        details.pack(side="top", fill="x", pady=(6, 0))
        details.columnconfigure(1, weight=1)
        for row, (key, caption) in enumerate(_DETAILS):
            ttk.Label(details, text=caption, style="Muted.TLabel").grid(
                row=row, column=0, sticky="w"
            )
            self._values[key] = ttk.Label(details, text="", anchor="e")
            self._values[key].grid(row=row, column=1, sticky="e")
        self._link_row = ttk.Frame(details)
        ttk.Label(self._link_row, text="ESP32", style="Muted.TLabel").pack(side="left")
        self._link_value = ttk.Label(self._link_row, text="", anchor="e")
        self._link_value.pack(side="right")
        self._link: LinkStatus | None = None

    def update(self, panel: PanelView, link: LinkStatus | None = None) -> None:
        """Show the figures of one frame.

        Args:
            panel: The panel figures.
            link: The ESP32 status, or ``None`` to hide its row.
        """
        self._show_link(link)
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

    def _show_link(self, link: LinkStatus | None) -> None:
        """Show the ESP32 row below the other figures; without a status it takes no room."""
        if link == self._link:
            return
        self._link = link
        if link is None:
            self._link_row.grid_remove()
            return
        self._link_value.configure(
            text=link.text, style="Warning.TLabel" if link.warning else "TLabel"
        )
        self._link_row.grid(row=len(_DETAILS), column=0, columnspan=2, sticky="ew")

    def link_text(self) -> str:
        """Return the shown ESP32 status, or an empty string while its row is hidden."""
        return str(self._link_value.cget("text")) if self._link_row.winfo_manager() else ""

    def link_style(self) -> str:
        """Return the ttk style of the ESP32 status (``Warning.TLabel`` for a warning)."""
        return str(self._link_value.cget("style"))

    def text(self, key: str) -> str:
        """Return the shown value of one figure (``time``, ``state``, ``avg_wait``, ...)."""
        return str(self._values[key].cget("text"))


class MessageArea:
    """The session's message at the bottom of the panel, with every line (FR-033, FR-035).

    It grows with the text up to ``MAX_LINES``; a longer text scrolls, so a file with many
    problems never pushes the controls out of the window. Empty, it takes no room.

    Attributes:
        frame: The frame holding the text.
        box: The read-only text widget.
    """

    MAX_LINES = 8

    def __init__(self, parent: ttk.Frame, theme: Theme, width: int) -> None:
        """Build the empty area at the bottom of ``parent``.

        Args:
            parent: The panel frame.
            theme: The colours.
            width: The panel's inner width in pixels, used to count wrapped lines.
        """
        self._width = width
        self._shown = ("", "")
        self.frame = ttk.Frame(parent)
        self.frame.pack(side="bottom", fill="x")
        self._font = tkinter.font.Font(parent, font=ttk.Style(parent).lookup(".", "font"))
        self.box = tkinter.Text(
            self.frame,
            width=1,
            height=1,
            wrap="word",
            font=self._font,
            background=theme.panel,
            borderwidth=0,
            highlightthickness=0,
            state="disabled",
        )
        self._scroll = ttk.Scrollbar(self.frame, orient="vertical", command=self.box.yview)
        self.box.configure(yscrollcommand=self._scroll.set)

    def show(self, text: str, colour: str) -> None:
        """Show ``text``; nothing is redrawn when it did not change.

        Args:
            text: The message, one problem per line, or an empty string.
            colour: The text colour.
        """
        if (text, colour) == self._shown:
            return
        self._shown = (text, colour)
        self._scroll.pack_forget()
        self.box.pack_forget()
        self.box.configure(state="normal", foreground=colour)
        self.box.delete("1.0", "end")
        self.box.insert("1.0", text)
        self.box.configure(state="disabled")
        if not text:
            self.frame.configure(height=1)  # an empty ttk frame keeps its last size otherwise
            return
        lines = sum(
            max(1, math.ceil(self._font.measure(line) * 1.1 / self._width))
            for line in text.split("\n")
        )
        if lines > self.MAX_LINES:
            self._scroll.pack(side="right", fill="y")
        self.box.configure(height=min(lines, self.MAX_LINES))
        self.box.pack(side="left", fill="both", expand=True, pady=(6, 0))

    def text(self) -> str:
        """Return the whole message, including the part scrolled out of view."""
        return self._shown[0]


class TrendChart:
    """A small line of the engine's average total time over the run (007 FR-009).

    Attributes:
        frame: The frame holding the chart.
        canvas: The canvas with the line.
    """

    HEIGHT = 44
    _PAD = 3

    def __init__(self, parent: ttk.Frame, theme: Theme) -> None:
        """Build the caption, the value and the empty chart inside ``parent``.

        Args:
            parent: The panel frame.
            theme: The colours.
        """
        self.frame = ttk.Frame(parent)
        self.frame.pack(side="top", fill="x", pady=(6, 0))
        row = ttk.Frame(self.frame)
        row.pack(side="top", fill="x")
        ttk.Label(row, text="Average total time", style="Muted.TLabel").pack(side="left")
        self._value = ttk.Label(row, text="—")
        self._value.pack(side="right")
        self.canvas = tkinter.Canvas(
            self.frame, width=10, height=self.HEIGHT, background=theme.card, highlightthickness=0
        )
        self.canvas.pack(side="top", fill="x", pady=(2, 0))
        self._line = self.canvas.create_line(0, 0, 0, 0, fill=theme.accent, width=2, state="hidden")
        self._shown: tuple[object, int] | None = None
        self._points: tuple[float, ...] = ()

    def update(self, trend: Trend) -> None:
        """Show the trend; the line is redrawn only when a sample or the width changed.

        Args:
            trend: The samples of the current run.
        """
        text = avg_wait_text(trend.latest)
        if self._value.cget("text") != text:
            self._value.configure(text=text)
        shown = (trend.samples, self.canvas.winfo_width())
        if self._shown is not None and self._shown[0] is shown[0] and self._shown[1] == shown[1]:
            return
        self._shown = shown
        pad = self._PAD
        width = max(1, shown[1] - 2 * pad)
        points = chart_points(trend.samples, width, self.HEIGHT - 2 * pad)
        self._points = tuple(value + pad for value in points)
        if self._points:
            self.canvas.coords(self._line, *self._points)
        self.canvas.itemconfigure(self._line, state="normal" if self._points else "hidden")

    def value_text(self) -> str:
        """Return the shown current value (``—`` before the first delivery)."""
        return str(self._value.cget("text"))

    def line_points(self) -> tuple[float, ...]:
        """Return the drawn line as ``x, y, x, y, ...`` (empty when there is no line)."""
        return self._points


_REQUEST_COLUMNS: tuple[tuple[str, str, int], ...] = (
    ("id", "Request", 64),
    ("src", "From", 40),
    ("dst", "To", 40),
    ("car", "Elevator", 64),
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
        self.tree = ttk.Treeview(self.frame, columns=names, show="headings", height=6)
        for name, heading, width in _REQUEST_COLUMNS:
            self.tree.heading(name, text=heading)
            self.tree.column(name, width=width, anchor="center", stretch=True)
        scroll = ttk.Scrollbar(self.frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self._shown: tuple[RequestRow, ...] = ()
        self._colours: dict[str, str] = {}

    def update(self, rows: tuple[RequestRow, ...], colours: Mapping[str, str]) -> None:
        """Show ``rows``; the tree is rebuilt only when the rows changed.

        Args:
            rows: The request rows of one frame.
            colours: The colour of each car, by id.
        """
        if colours != self._colours:
            self._colours = dict(colours)
            for car_id, colour in colours.items():
                self.tree.tag_configure(f"car-{car_id}", foreground=colour)
        if rows == self._shown:
            return
        top = self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            values = (row.request_id, row.src, row.dst, row.elevator_id, row.status)
            self.tree.insert("", "end", values=values, tags=(f"car-{row.elevator_id}",))
        self.tree.yview_moveto(top)
        self._shown = rows
