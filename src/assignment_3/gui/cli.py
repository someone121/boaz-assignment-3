"""The GUI command (contracts/gui-cli.md; FR-001, FR-002, FR-003).

``python -m assignment_3.gui [--config PATH] [--requests PATH] [--runtime PATH]`` loads the
files, opens a run session and hands it to a launcher that shows the window. Exit statuses:
0 window closed (or ``--help``), 2 invalid command line or input files (nothing opened),
3 the windowing toolkit could not start.

This module is display-free: it never imports tkinter. A Tk start-up failure is recognised
by the type of the exception (a class named ``TclError`` defined in ``tkinter`` or
``_tkinter``), so the launcher may raise the real ``tkinter.TclError`` unchanged.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from assignment_3.dispatch import Esp32SettingsMissingError, UnknownDispatcherError
from assignment_3.engine import RequestFileError
from assignment_3.model import ConfigError

from .messages import UiMessage, message_for
from .session import RunSession, RunSource, open_session

__all__ = [
    "EXIT_INVALID_INPUT",
    "EXIT_OK",
    "EXIT_TK_UNAVAILABLE",
    "TK_HINT",
    "TK_MISSING_HINT",
    "main",
]

EXIT_OK = 0
EXIT_INVALID_INPUT = 2
EXIT_TK_UNAVAILABLE = 3

TK_HINT = (
    "error: the window could not start: {cause}\n"
    "hint: a TCL_LIBRARY variable pointing to another Python's Tcl is the usual cause "
    "(research R9). For this shell: Remove-Item Env:TCL_LIBRARY. Permanently: delete the "
    "user variable TCL_LIBRARY or point it to ...\\Python311\\tcl\\tcl8.6."
)

TK_MISSING_HINT = (
    "error: the window could not start: {cause}\n"
    "hint: tkinter is not installed for this Python; install Python with Tcl/Tk "
    "(on Windows, the python.org installer's 'tcl/tk and IDLE' option)."
)

_TK_MODULES = frozenset({"tkinter", "_tkinter"})

# Input problems the user can fix: printed as messages with exit status 2. Anything else is a
# bug and propagates with its traceback, so it is never mistaken for a bad input file.
_INPUT_ERRORS: tuple[type[Exception], ...] = (
    ConfigError,
    RequestFileError,
    UnknownDispatcherError,
    Esp32SettingsMissingError,
    OSError,
)


def _parser() -> argparse.ArgumentParser:
    """The command's options (gui-cli.md "Command")."""
    parser = argparse.ArgumentParser(
        prog="python -m assignment_3.gui",
        description="Open the elevator simulation window.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="config.json (contract); default: the 3-elevator demo building",
    )
    parser.add_argument("--requests", type=Path, default=None, help="requests.csv (optional)")
    parser.add_argument(
        "--runtime",
        type=Path,
        default=None,
        help="runtime_config.json; missing keys take the committed defaults",
    )
    return parser


def _default_launch(session: RunSession) -> None:
    """Show the real window (imports the Tk app only when it is needed).

    Args:
        session: The opened run session.
    """
    from .app import run_window

    run_window(session)


def _is_tk_failure(error: BaseException) -> bool:
    """Tell whether ``error`` is Tk's ``TclError`` without importing tkinter.

    Args:
        error: Any exception raised by a launcher.

    Returns:
        ``True`` for ``tkinter.TclError`` and its subclasses.
    """
    return any(
        cls.__name__ == "TclError" and cls.__module__.split(".")[0] in _TK_MODULES
        for cls in type(error).__mro__
    )


def _is_tk_missing(error: BaseException) -> bool:
    """Tell whether ``error`` says that tkinter itself cannot be imported.

    Args:
        error: Any exception raised by a launcher.

    Returns:
        ``True`` for an ``ImportError`` about the ``tkinter`` or ``_tkinter`` module.
    """
    if not isinstance(error, ImportError):
        return False
    return (error.name or "").split(".")[0] in _TK_MODULES


def _print_message(message: UiMessage) -> None:
    """Print a message to standard error, one problem per line."""
    print(f"error: {message.title}", file=sys.stderr)
    for line in message.lines:
        print(f"  {line}", file=sys.stderr)


def main(
    argv: Sequence[str] | None = None,
    *,
    launch: Callable[[RunSession], None] | None = None,
) -> int:
    """Run the command.

    Args:
        argv: The arguments without the program name; ``None`` reads ``sys.argv``.
        launch: Shows the window for an opened session; ``None`` uses the Tk window.
            Tests inject a recorder so no Tk is needed.

    Returns:
        0 when the window closed normally, 2 for invalid input files (every problem is
        printed to stderr and ``launch`` is not called), 3 when Tk could not start or
        tkinter is not installed. A failed ``close`` is printed but keeps the status.

    Raises:
        SystemExit: With status 2 for wrong options (argparse), or 0 for ``--help``.
    """
    args = _parser().parse_args(argv)
    source = RunSource.from_args(args.config, args.requests, args.runtime)
    try:
        session = open_session(source)
    except _INPUT_ERRORS as error:
        _print_message(message_for(error))
        return EXIT_INVALID_INPUT
    status = EXIT_OK
    try:
        (launch or _default_launch)(session)
    except Exception as error:
        if _is_tk_failure(error):
            print(TK_HINT.format(cause=error), file=sys.stderr)
        elif _is_tk_missing(error):
            print(TK_MISSING_HINT.format(cause=error), file=sys.stderr)
        else:
            raise
        status = EXIT_TK_UNAVAILABLE
    finally:
        closed = session.close()
        if not closed.ok and closed.message is not None:
            _print_message(closed.message)
    return status
