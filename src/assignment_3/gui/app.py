"""The window: canvas, panel and the frame loop (FR-006, FR-011, FR-012, FR-015, research R3).

Each frame: ``clock.tick()`` -> ``session.advance()`` -> ``frame_view()`` -> ``canvas.paint()``,
scheduled with ``after()`` every 16 ms. The static layer is redrawn on ``<Configure>`` and
whenever the session's building changes. Every widget uses the night theme (007).
"""

from __future__ import annotations

import logging
import math
import tkinter
from collections.abc import Callable
from tkinter import filedialog, messagebox, ttk

from .canvas_view import CanvasView
from .cars import CarDraft, CarEditRefused
from .dialogs import CarDialog, InspectorPanel, PassengerDialog
from .layout import Layout
from .messages import message_for
from .pace import FrameClock
from .panel import (
    Ask,
    CarButtons,
    FiguresPanel,
    FileButtons,
    MessageArea,
    MethodSelector,
    PaceControls,
    PassengerControls,
    PickPath,
    RequestList,
    TrendChart,
    confirmed_command,
)
from .session import CommandResult, RunSession, RunState
from .theme import DARK, Theme, shade
from .trend import Trend
from .view_model import FrameView, InspectorView, frame_view

__all__ = ["FRAME_MS", "START_SIZE", "App", "apply_theme", "run_window"]

FRAME_MS = 16
"""Period of the frame loop in milliseconds."""

_LOG = logging.getLogger(__name__)

START_SIZE = (1100, 760)
"""Width and height of the window when it opens."""

_PANEL_WIDTH = 300
_FONT = "Segoe UI"  # Tk falls back to its default font where it is missing


def apply_theme(widget: tkinter.Misc, theme: Theme) -> ttk.Style:
    """Build a ``ttk.Style`` from ``theme`` for every ttk widget of ``widget``'s interpreter.

    Args:
        widget: Any widget of the window.
        theme: The colours.

    Returns:
        The configured style.
    """
    style = ttk.Style(widget)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    style.configure(
        ".",
        background=theme.panel,
        foreground=theme.text,
        fieldbackground=theme.card,
        bordercolor=theme.floor_line,
        lightcolor=theme.panel,
        darkcolor=theme.panel,
        troughcolor=theme.panel,
        focuscolor=theme.muted,
        font=(_FONT, 9),
    )
    _style_labels(style, theme)
    _style_controls(style, theme)
    # The drop-down list of a Combobox is a plain Tk listbox without a ttk style.
    for option, colour in (
        ("background", theme.card),
        ("foreground", theme.text),
        ("selectBackground", theme.accent),
        ("selectForeground", theme.ink),
    ):
        widget.option_add(f"*TCombobox*Listbox.{option}", colour)
    return style


def _style_labels(style: ttk.Style, theme: Theme) -> None:
    """Style the captions, the figures, the cards and the messages."""
    style.configure("Muted.TLabel", foreground=theme.muted)
    style.configure("Warning.TLabel", foreground=theme.warning)
    style.configure("Error.TLabel", foreground=theme.error)
    style.configure("Time.TLabel", font=(_FONT, 22, "bold"))
    style.configure("State.TLabel", font=(_FONT, 10, "bold"), foreground=theme.accent)
    style.configure("Speed.TLabel", font=(_FONT, 11, "bold"))
    style.configure("Card.TFrame", background=theme.card)
    style.configure("CardCaption.TLabel", background=theme.card, foreground=theme.muted)
    style.configure("CardValue.TLabel", background=theme.card, font=(_FONT, 15, "bold"))


def _style_controls(style: ttk.Style, theme: Theme) -> None:
    """Style the buttons, pickers, check boxes, the request list and its scroll bar."""
    flat = {"lightcolor": theme.card, "darkcolor": theme.card, "bordercolor": theme.card}
    style.configure("TButton", background=theme.card, padding=(6, 4), relief="flat", **flat)
    style.map(
        "TButton",
        background=[("disabled", theme.panel), ("active", theme.floor_line)],
        foreground=[("disabled", theme.disabled)],
        bordercolor=[("focus", theme.muted), ("disabled", theme.card)],
    )
    accent = dict.fromkeys(("background", "lightcolor", "darkcolor", "bordercolor"), theme.accent)
    style.configure("Accent.TButton", foreground=theme.ink, font=(_FONT, 11, "bold"), **accent)
    pressed = shade(theme.accent, 0.88)
    style.map(
        "Accent.TButton",
        background=[("disabled", theme.panel), ("active", pressed)],
        foreground=[("disabled", theme.disabled)],
        bordercolor=[("focus", theme.text), ("disabled", theme.card)],
    )
    style.configure("TCombobox", background=theme.card, arrowcolor=theme.text, padding=3, **flat)
    style.map(
        "TCombobox",
        fieldbackground=[("disabled", theme.panel), ("readonly", theme.card)],
        foreground=[("disabled", theme.disabled), ("readonly", theme.text)],
        background=[("active", theme.floor_line)],
        bordercolor=[("focus", theme.muted)],
        selectbackground=[("readonly", theme.card)],
        selectforeground=[("readonly", theme.text)],
    )
    style.configure("TCheckbutton", indicatorbackground=theme.card, indicatorforeground=theme.ink)
    style.map(
        "TCheckbutton",
        background=[("active", theme.panel)],
        indicatorbackground=[("selected", theme.accent)],
    )
    style.configure("Treeview", background=theme.card, rowheight=22, borderwidth=0, **flat)
    style.map("Treeview", background=[("selected", theme.floor_line)])
    style.configure(
        "Treeview.Heading", background=theme.panel, foreground=theme.muted, relief="flat"
    )
    style.map("Treeview.Heading", background=[("active", theme.panel)])
    style.configure("TScrollbar", background=theme.card, arrowcolor=theme.muted, **flat)
    style.map("TScrollbar", background=[("active", theme.floor_line), ("disabled", theme.panel)])


class App:
    """The simulation window around one ``RunSession``.

    Attributes:
        root: The top-level window.
        session: The run shown.
        theme: The colours.
        canvas: The building canvas.
        panel: The control panel frame.
        controls: The pace controls in the panel.
        trend: The samples behind the trend chart.
        chart: The trend chart in the panel.
        layout: The current canvas geometry.
        pending: The id of the scheduled frame, or ``None``.
        last_frame: The frame painted last, or ``None``.
    """

    def __init__(
        self,
        root: tkinter.Tk | tkinter.Toplevel,
        session: RunSession,
        *,
        clock: FrameClock | None = None,
        theme: Theme = DARK,
        ask: Ask | None = None,
        open_file: PickPath | None = None,
        choose_folder: PickPath | None = None,
    ) -> None:
        """Build the window for ``session`` and paint the first frame.

        ``schedule()`` starts the frame loop.

        Args:
            root: The top-level window.
            session: The run to show.
            clock: The frame clock; replaces ``session.clock`` (tests pass a fake one).
            theme: The colours.
            ask: The restart question; defaults to a ``messagebox.askyesno`` on ``root``.
            open_file: Asks for a request file; defaults to ``filedialog.askopenfilename``.
            choose_folder: Asks for an output folder; defaults to ``filedialog.askdirectory``.
        """
        self.ask: Ask = ask if ask is not None else self._ask_yes_no
        open_file = open_file if open_file is not None else self._ask_request_file
        choose_folder = choose_folder if choose_folder is not None else self._ask_folder
        self.root = root
        self.session = session
        self.theme = theme
        if clock is not None:
            session.clock = clock
        self.pending: str | None = None
        self.last_frame: FrameView | None = None
        self._closed = False
        self._loop_failed = False
        apply_theme(root, theme)
        root.configure(background=theme.panel)
        root.protocol("WM_DELETE_WINDOW", self.close)
        width, height = START_SIZE[0] - _PANEL_WIDTH, START_SIZE[1]
        self.canvas = tkinter.Canvas(
            root, width=width, height=height, background=theme.background, highlightthickness=0
        )
        self.canvas.pack(side="left", fill="both", expand=True)
        self.panel = ttk.Frame(root, width=_PANEL_WIDTH, padding=12)
        self.panel.pack(side="right", fill="y")
        self._message = MessageArea(self.panel, theme, _PANEL_WIDTH - 24)
        self.figures = FiguresPanel(self.panel)
        self.trend = Trend()
        self.chart = TrendChart(self.panel, theme)
        self.controls = PaceControls(self.panel, session, self._paint)
        self.method = MethodSelector(self.panel, session, self.ask, self.refresh)
        self.cars = CarButtons(
            self.panel,
            session,
            self.ask,
            self._open_add_dialog,
            self._open_edit_dialog,
            self.refresh,
        )
        self.car_dialog: CarDialog | None = None
        self.files = FileButtons(
            self.panel, session, self.ask, open_file, choose_folder, self.refresh
        )
        self.passengers = PassengerControls(
            self.panel, session, tuple(session.cars.config.building.floors), self._paint
        )
        self.requests = RequestList(self.panel)
        self.inspector: InspectorPanel | None = None
        self.passenger_dialog: PassengerDialog | None = None
        self._positions: tuple[float, ...] = ()
        self._shown_config = session.cars.config
        self.layout = self._layout_for(width, height)
        self._canvas_view = CanvasView(self.canvas)
        self._canvas_view.draw_static(self.layout, session.cars.config, theme)
        self.canvas.bind("<Configure>", self.on_configure)
        self.canvas.bind("<Button-1>", self._on_click_event)
        self.step()

    def schedule(self) -> None:
        """Schedule the next frame (no-op once closed)."""
        if not self._closed:
            self.pending = self.root.after(FRAME_MS, self._loop)

    def step(self) -> FrameView:
        """Run one frame: advance the session by the clock and paint the result.

        Returns:
            The frame painted.
        """
        session = self.session
        session.advance(session.clock.tick())
        if session.cars.config is not self._shown_config:
            self.redraw()
        return self._paint()

    def on_configure(self, event: object) -> None:
        """Rebuild the layout for the new canvas size and redraw the static layer.

        Args:
            event: A ``<Configure>`` event (only ``width`` and ``height`` are used).
        """
        width = int(getattr(event, "width", 0))
        height = int(getattr(event, "height", 0))
        if width <= 1 or height <= 1 or (width, height) == (self.layout.width, self.layout.height):
            return
        self.layout = self._layout_for(width, height)
        self.redraw()

    def redraw(self) -> None:
        """Redraw the static layer for the session's current building (resize or rebuild)."""
        config = self.session.cars.config
        if config is not self._shown_config:
            self._shown_config = config
            self.layout = self._layout_for(self.layout.width, self.layout.height)
        self._canvas_view.draw_static(self.layout, config, self.theme)
        if self.last_frame is not None:
            self._paint()

    def on_canvas_click(self, x: float, y: float) -> None:
        """Handle a click on the canvas: open a car's inspector or the passenger dialog.

        A car opens its inspector (FR-019); any other point of a floor band opens the
        passenger dialog with that floor as the source (FR-020).

        Args:
            x: Canvas x coordinate.
            y: Canvas y coordinate.
        """
        index = self.layout.car_at(x, y, self._positions)
        if index is not None:
            elevators = self.session.cars.config.building.elevators
            if self.session.inspect(elevators[index].id).ok:
                self._paint()
            return
        floor = self.layout.floor_at(y)
        controls = self.last_frame.controls if self.last_frame is not None else None
        if floor is None or controls is None or not controls.add_passenger:
            return
        self._open_passenger_dialog(floor)

    def refresh(self) -> FrameView:
        """Repaint after a command; redraw the static layer first if the building changed.

        Returns:
            The frame painted.
        """
        if self.session.cars.config is not self._shown_config:
            self.redraw()
            if self.last_frame is not None:
                return self.last_frame
        return self._paint()

    def _open_add_dialog(self) -> None:
        """Open the car dialog for a new car (a copy of the first car)."""
        draft = self.session.cars.draft_for_add()
        session = self.session
        self._open_car_dialog(
            f"Add elevator {draft.elevator_id}",
            draft,
            lambda chosen: self._apply_car_change(
                lambda confirmed: session.add_car(chosen, confirmed=confirmed)
            ),
        )

    def _open_edit_dialog(self) -> None:
        """Open the car dialog for the inspected car (Edit is disabled without one)."""
        elevator_id = self.session.inspected
        if elevator_id is None:
            return
        try:
            draft = self.session.cars.draft_for_edit(elevator_id)
        except CarEditRefused:
            return
        session = self.session
        self._open_car_dialog(
            f"Edit elevator {elevator_id}",
            draft,
            lambda chosen: self._apply_car_change(
                lambda confirmed: session.edit_car(chosen, confirmed=confirmed)
            ),
        )

    def _open_car_dialog(
        self, title: str, draft: CarDraft, on_confirm: Callable[[CarDraft], CommandResult]
    ) -> None:
        """Open (or reopen) the car dialog."""
        self._close_car_dialog()
        self.car_dialog = CarDialog(
            self.root,
            title,
            draft,
            tuple(self.session.cars.config.building.floors),
            self.theme,
            on_confirm,
            self._on_car_dialog_done,
        )

    def _apply_car_change(self, command: Callable[[bool], CommandResult]) -> CommandResult:
        """Run a car command, asking before a restart, and repaint on success."""
        result, _ = confirmed_command(command, self.ask)
        if result.ok:
            self.refresh()
        return result

    def _on_car_dialog_done(self) -> None:
        """The car dialog closed."""
        self.car_dialog = None

    def _close_car_dialog(self) -> None:
        """Close the car dialog, if one is open."""
        if self.car_dialog is not None:
            dialog, self.car_dialog = self.car_dialog, None
            dialog.destroy()

    def _open_passenger_dialog(self, floor: int) -> None:
        """Open (or reopen) the passenger dialog with ``floor`` as the source."""
        self._close_passenger_dialog()
        self.passenger_dialog = PassengerDialog(
            self.root,
            floor,
            tuple(self.session.cars.config.building.floors),
            self.theme,
            self._add_passenger_from_dialog,
            self._on_passenger_dialog_done,
        )

    def _add_passenger_from_dialog(self, src: int, dst: int) -> CommandResult:
        """Add the dialog's passenger and repaint on success."""
        result = self.session.add_passenger(src, dst)
        if result.ok:
            self._paint()
        return result

    def _on_passenger_dialog_done(self) -> None:
        """The passenger dialog closed."""
        self.passenger_dialog = None

    def _close_passenger_dialog(self) -> None:
        """Close the passenger dialog, if one is open."""
        if self.passenger_dialog is not None:
            dialog, self.passenger_dialog = self.passenger_dialog, None
            dialog.destroy()

    def message_text(self) -> str:
        """Return the text of the message line (empty when there is no message)."""
        return self._message.text()

    def close(self) -> None:
        """Stop the loop, close the session once and destroy a ``Tk`` root.

        The session is closed and the root destroyed even if cancelling the frame fails.
        """
        if self._closed:
            return
        self._closed = True
        try:
            self._close_inspector()
            self._close_passenger_dialog()
            self._close_car_dialog()
            if self.pending is not None:
                self.root.after_cancel(self.pending)
                self.pending = None
        finally:
            try:
                self.session.close()
            finally:
                if isinstance(self.root, tkinter.Tk):
                    self.root.destroy()

    def _paint(self) -> FrameView:
        """Build the frame from the session and paint it."""
        session = self.session
        view_state = session.view_state()
        snapshot = session.snapshot()
        self.trend.record(snapshot.time_s, snapshot.metrics.avg_total_s)
        position_of = {car.elevator_id: car.position for car in snapshot.elevators}
        self._positions = tuple(
            position_of.get(e.id, math.nan) for e in view_state.config.building.elevators
        )
        frame = frame_view(snapshot, self.layout, self.theme, view_state)
        self._canvas_view.paint(frame)
        self.controls.update(frame.controls, view_state.speed_text)
        self.passengers.update(frame.controls)
        self.method.update(frame.controls)
        self.cars.update(frame.controls)
        self.files.update(frame.controls)
        self.figures.update(frame.panel, session.link_status())
        self.chart.update(self.trend)
        self.requests.update(frame.requests, {car.elevator_id: car.colour for car in frame.cars})
        self._sync_inspector(frame.inspector)
        self._show_message()
        self.last_frame = frame
        return frame

    def _sync_inspector(self, view: InspectorView | None) -> None:
        """Open, update or close the inspector window to match the frame."""
        if view is None:
            self._close_inspector()
            return
        if self.inspector is not None and self.inspector.elevator_id != view.elevator_id:
            self._close_inspector()
        if self.inspector is None:
            self.inspector = InspectorPanel(self.root, view, self.theme, self._on_inspector_closed)
        else:
            self.inspector.show(view)

    def _close_inspector(self) -> None:
        """Close the inspector window, if one is open, without changing the session."""
        if self.inspector is not None:
            inspector, self.inspector = self.inspector, None
            inspector.destroy()

    def _on_inspector_closed(self) -> None:
        """The user closed the inspector: clear the session's choice."""
        self.inspector = None
        self.session.inspect(None)

    def _ask_yes_no(self, title: str, text: str) -> bool:
        """Ask a yes/no question in a dialog over the window."""
        return bool(messagebox.askyesno(title, text, parent=self.root))

    def _ask_request_file(self) -> str:
        """Ask for a request file (``""`` when cancelled)."""
        return str(
            filedialog.askopenfilename(
                parent=self.root,
                title="Load requests",
                filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            )
            or ""
        )

    def _ask_folder(self) -> str:
        """Ask for an output folder (``""`` when cancelled)."""
        return str(filedialog.askdirectory(parent=self.root, title="Save results") or "")

    def _on_click_event(self, event: tkinter.Event[tkinter.Misc]) -> None:
        """Forward a ``<Button-1>`` event to ``on_canvas_click``."""
        self.on_canvas_click(event.x, event.y)

    def _loop(self) -> None:
        """One scheduled frame, then schedule the next.

        An error while building or painting the frame is a bug: it is logged, shown on the
        message line, and a running run is paused so it does not go on unseen. The loop
        goes on so the window stays responsive.
        """
        self.pending = None
        if self._closed:
            return
        try:
            self.step()
        except Exception as error:  # noqa: BLE001 - a Tk callback must not kill the loop
            if not self._loop_failed:
                _LOG.error("error in the frame loop", exc_info=error)
                self._loop_failed = True
            if self.session.state is RunState.RUNNING:
                self.session.pause()
            self.session.message = message_for(error)
            self._show_message()
        else:
            self._loop_failed = False
        self.schedule()

    def _layout_for(self, width: int, height: int) -> Layout:
        """Return the layout of the session's building for a canvas size."""
        building = self.session.cars.config.building
        return Layout.build(width, height, building.floors, len(building.elevators))

    def _show_message(self) -> None:
        """Copy the session's message onto the message line, coloured by its level."""
        message = self.session.message
        if message is None:
            self._message.show("", self.theme.text)
            return
        colour = self.theme.error if message.level == "error" else self.theme.warning
        self._message.show("\n".join((message.title, *message.lines)), colour)


def run_window(session: RunSession) -> None:
    """Open the window for ``session`` and run it until it is closed (the CLI's launcher).

    Args:
        session: The opened run.

    Raises:
        tkinter.TclError: If Tk cannot start (the CLI turns it into exit status 3).
    """
    root = tkinter.Tk()
    root.title("Elevators or Not to Be")
    root.geometry(f"{START_SIZE[0]}x{START_SIZE[1]}")
    try:
        app = App(root, session)
    except BaseException:
        try:
            session.close()
        finally:
            root.destroy()
        raise
    try:
        app.schedule()
        root.mainloop()
    finally:
        try:
            app.close()
        except tkinter.TclError:
            pass  # the window was already destroyed
