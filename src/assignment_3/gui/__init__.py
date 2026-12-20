"""Feature 005: the graphical front end (assignment items 8, 10 and 12).

The GUI shares the engine with the headless run. Display-free modules hold all rules
and never import tkinter; only the Tk modules paint and forward clicks.

Display-free modules (see specs/005-gui/contracts/session-api.md):
    session: RunSession, RunState, build_engine, open_session.
    messages: UiMessage, message_for.
    cars: CarList, CarDraft, next_car_id.
    pace: SpeedControl, FrameClock.
    layout: Layout (floor/shaft/position to pixels).
    theme: Theme, DARK, contrast_ratio.
    view_model: frame_view, FrameView.
    cli: argument parsing and exit statuses.

Tk-only modules:
    canvas_view, panel, dialogs, app.
"""

__all__: list[str] = []
