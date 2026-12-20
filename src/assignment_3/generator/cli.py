"""Command line: ``python -m assignment_3.generator --config PATH [--runtime PATH] [--out PATH]``.

Item 7; research R10 and ``contracts/generator-api.md``. Exit codes: 0 when the file is written,
1 for invalid input, a generation error or a write error (one ``error: ...`` line per problem on
stderr, nothing written), 2 for bad arguments (argparse).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from assignment_3.generator.csv_io import DEFAULT_OUTPUT, write_requests_csv
from assignment_3.generator.generate import RequestGenerationError, generate_requests
from assignment_3.model import ConfigError, load_runtime_config, load_simulation_config


def _parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m assignment_3.generator",
        description="Generate requests.csv from config.json and runtime_config.json (item 7).",
    )
    parser.add_argument("--config", required=True, type=Path, help="config.json (seed, building)")
    parser.add_argument(
        "--runtime", type=Path, default=None, help="runtime_config.json (default: built-in)"
    )
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUTPUT, help=f"output file (default: {DEFAULT_OUTPUT})"
    )
    return parser


def _tolerate_narrow_consoles() -> None:
    """Escape characters a console cannot show (a Hebrew path on cp1252) instead of crashing."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="backslashreplace")


def _config_error_lines(error: ConfigError) -> list[str]:
    """One line per violation, naming the file when known."""
    where = f"{error.path}: " if error.path is not None else ""
    return [f"error: {where}{violation}" for violation in error.violations]


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and return its exit code (argparse exits with 2 on bad arguments)."""
    _tolerate_narrow_consoles()  # before parsing: usage errors may echo any argument
    args = _parser().parse_args(argv)
    try:
        config = load_simulation_config(args.config)
        traffic = load_runtime_config(args.runtime).traffic
        requests = generate_requests(config, traffic)
    except ConfigError as error:
        lines = _config_error_lines(error)
    except RequestGenerationError as error:
        lines = [f"error: {error}"]
    else:
        try:
            path = write_requests_csv(args.out, requests)
        except OSError as error:
            lines = [f"error: cannot write {args.out}: {error.strerror or error}"]
        else:
            print(f"wrote {len(requests)} requests ({traffic.profile}) to {path}")
            return 0
    for line in lines:
        print(line, file=sys.stderr)
    return 1
