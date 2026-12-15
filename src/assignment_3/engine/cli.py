"""The headless simulator command (contracts/files.md "Command line"; FR-023, FR-024, FR-025).

``python -m assignment_3.engine --config CONFIG --requests REQUESTS [--runtime R] [--out DIR]``
runs a whole simulation, writes the three output files and prints a summary. Any failure prints
every problem to stderr, writes nothing, and exits with status 1; wrong options exit with 2.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from assignment_3.dispatch import UnknownDispatcherError
from assignment_3.engine.api import EngineError, MetricsSummary, TimeStats
from assignment_3.engine.engine import load_engine
from assignment_3.model import ConfigError

DEFAULT_OUT = Path("data")


def _parser() -> argparse.ArgumentParser:
    """The command's options (files.md "Command line")."""
    parser = argparse.ArgumentParser(
        prog="python -m assignment_3.engine",
        description="Run a headless elevator simulation and write output.csv, "
        "failed_requests.csv and metrics.json.",
    )
    parser.add_argument("--config", required=True, type=Path, help="config.json (contract)")
    parser.add_argument("--requests", required=True, type=Path, help="requests.csv")
    parser.add_argument(
        "--runtime",
        type=Path,
        default=None,
        help="runtime_config.json; missing keys come from config/runtime_config.default.json",
    )
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help="output folder (default: data/)"
    )
    return parser


def _stats_row(name: str, stats: TimeStats) -> str:
    """One time row of the summary, or ``no data`` when nobody was delivered."""
    if stats.avg is None or stats.max is None or stats.p95 is None:
        return f"{name:<6}{'no data':>9}"
    return f"{name:<6}{stats.avg:>9.2f}{stats.max:>9.2f}{stats.p95:>9.2f}"


def format_summary(summary: MetricsSummary) -> str:
    """The summary printed after a successful run (files.md layout)."""
    lines = [
        f"dispatcher {summary.dispatcher} | seed {summary.seed} | "
        f"profile {summary.traffic_profile} | end {summary.end_time_s:.2f} s",
        f"requests {summary.requests} (manual {summary.manual_requests}) | "
        f"delivered {summary.delivered} | failed attempts {summary.failed_attempts}",
        f"{'':<6}{'avg':>9}{'max':>9}{'p95':>9}",
        _stats_row("wait", summary.wait),
        _stats_row("ride", summary.ride),
        _stats_row("total", summary.total),
    ]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command.

    Args:
        argv: The arguments without the program name; ``None`` reads ``sys.argv``.

    Returns:
        0 on success, 1 on any failure (the problems are printed to stderr).

    Raises:
        SystemExit: With status 2 for wrong options (argparse), or 0 for ``--help``.
    """
    _tolerate_narrow_consoles()
    args = _parser().parse_args(argv)
    try:
        engine = load_engine(args.config, args.requests, args.runtime)
        summary = engine.run_to_completion()
        engine.write_outputs(args.out)
    except (ConfigError, EngineError, UnknownDispatcherError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except Exception as error:  # a bug or a dispatcher's own error: still one readable line
        print(f"error: internal error: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    sys.stdout.write(format_summary(summary))
    return 0


def _tolerate_narrow_consoles() -> None:
    """Escape characters a console cannot show (e.g. '→' on cp1252) instead of crashing."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="backslashreplace")
