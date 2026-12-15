"""Reading ``requests.csv`` (contract section 11, contracts/files.md, research R6 and R8).

``parse_request_rows`` is lenient: it returns the well-formed rows with their line numbers plus
every row problem, so the engine can add the building checks (rule 6, too heavy) and report
everything at once. ``read_requests`` is the strict public reader.
"""

from __future__ import annotations

import csv
import io
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from assignment_3.engine.api import RequestFileError, RowProblem
from assignment_3.model import Request

HEADER = ("request_id", "time_s", "src", "dst")

# Plain ASCII only: no '+', no exponent, no inf/nan, no Unicode digits (ESP32 parity).
_DECIMAL = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
_INTEGER = re.compile(r"-?[0-9]{1,9}")
_MANUAL_ID = re.compile(r"M[0-9]+")
_RE_REQUEST_ID = re.compile(r"(?P<base>.+)-(?P<k>[2-9]|[1-9][0-9]+)")
_ECHO_LIMIT = 20


def _echo(text: str) -> str:
    """The field as shown in a message, shortened when long."""
    return text if len(text) <= _ECHO_LIMIT else text[: _ECHO_LIMIT - 3] + "..."


@dataclass
class _Parse:
    """Working state of one parse: good rows, problems and the ids seen."""

    rows: list[tuple[int, Request]] = field(default_factory=list)
    problems: list[RowProblem] = field(default_factory=list)
    first_line: dict[str, int] = field(default_factory=dict)
    ids: list[tuple[int, str]] = field(default_factory=list)
    previous: tuple[int, Request] | None = None

    def problem(self, line: int, request_id: str | None, message: str) -> None:
        self.problems.append(RowProblem(line, request_id, message))


def _read_records(path: Path, state: _Parse) -> list[tuple[int, list[str]]]:
    """Read every CSV record with the physical line it starts on.

    An unreadable file (not UTF-8, or a field csv cannot read) becomes one problem.
    """
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        state.problem(0, None, f"file is not valid UTF-8 (byte {error.start})")
        return []
    reader = csv.reader(io.StringIO(text, newline=""))
    records: list[tuple[int, list[str]]] = []
    line = 1
    try:
        for fields in reader:
            records.append((line, fields))
            line = reader.line_num + 1
    except csv.Error as error:
        state.problem(line, None, f"cannot read the CSV: {error}")
    while records and not records[-1][1]:  # a blank last line is ignored
        records.pop()
    return records


def _parse_time(state: _Parse, line: int, request_id: str, text: str) -> float | None:
    value = float(text) if _DECIMAL.fullmatch(text) else math.nan
    if not math.isfinite(value):
        state.problem(line, request_id, f"time_s '{_echo(text)}' is not a number")
        return None
    if value < 0:
        state.problem(line, request_id, f"time_s '{_echo(text)}' is negative")
        return None
    return value + 0.0  # -0.0 becomes 0.0


def _parse_floor(state: _Parse, line: int, request_id: str, name: str, text: str) -> int | None:
    if not _INTEGER.fullmatch(text):
        state.problem(line, request_id, f"{name} '{_echo(text)}' is not an integer")
        return None
    return int(text)


def _id_problem(request_id: str) -> str | None:
    if not request_id:
        return "request_id is empty"
    if request_id != request_id.strip():
        return "request_id has leading or trailing spaces"
    if any(ord(char) < 32 or ord(char) == 127 for char in request_id):
        return "request_id contains a control character"
    return None


def _register_id(state: _Parse, line: int, request_id: str) -> None:
    """Duplicate and reserved-id checks; every row with a usable id takes part."""
    if request_id in state.first_line:
        first = state.first_line[request_id]
        state.problem(line, request_id, f"duplicate request_id, first on line {first}")
    else:
        state.first_line[request_id] = line
    if _MANUAL_ID.fullmatch(request_id):
        state.problem(line, request_id, "ids of the form M<n> are reserved for manual requests")
    state.ids.append((line, request_id))


def _parse_row(state: _Parse, line: int, fields: list[str]) -> Request | None:
    """Checks of one row; returns the request when every field is well-formed."""
    if len(fields) != len(HEADER):
        state.problem(line, None, f"expected {len(HEADER)} fields, found {len(fields)}")
        return None
    request_id, time_text, src_text, dst_text = fields
    id_problem = _id_problem(request_id)
    if id_problem is not None:
        state.problem(line, request_id or None, id_problem)
        return None
    _register_id(state, line, request_id)
    time_s = _parse_time(state, line, request_id, time_text)
    src = _parse_floor(state, line, request_id, "src", src_text)
    dst = _parse_floor(state, line, request_id, "dst", dst_text)
    if time_s is None or src is None or dst is None:
        return None
    return Request(request_id, time_s, src, dst)


def _check_order(state: _Parse, line: int, request: Request) -> None:
    """Rows are sorted by ``(time_s, request_id)``, ids compared as text."""
    if state.previous is not None:
        previous_line, previous = state.previous
        if (request.time_s, request.request_id) < (previous.time_s, previous.request_id):
            state.problem(
                line,
                request.request_id,
                f"out of order after line {previous_line} ({previous.request_id})",
            )
    state.previous = (line, request)


def _check_re_request_clashes(state: _Parse) -> None:
    """An id ``<base>-<k>`` (k >= 2) clashes with the re-request ids of row ``<base>`` (R6)."""
    for line, request_id in state.ids:
        match = _RE_REQUEST_ID.fullmatch(request_id)
        if match and match["base"] in state.first_line:
            base = match["base"]
            state.problem(
                line,
                request_id,
                f"clashes with the re-request id of {base} (line {state.first_line[base]})",
            )


def parse_request_rows(
    path: Path,
) -> tuple[tuple[tuple[int, Request], ...], tuple[RowProblem, ...]]:
    """Parse ``requests.csv`` leniently.

    Applies every row check of contracts/files.md except rule 6 and the too-heavy check, which
    need the building and run when the engine is built.

    Args:
        path: The request file (UTF-8, a BOM is accepted).

    Returns:
        ``(rows, problems)``: the rows whose fields are well-formed, as ``(line, Request)`` in file
        order (line = the physical line the row starts on; header = 1), and every problem found,
        sorted by line. The rows may still have duplicate, reserved or out-of-order ids (those are
        reported in ``problems``). A file that is not UTF-8 or cannot be read as CSV gives one
        problem.

    Raises:
        OSError: If the file cannot be opened.
    """
    state = _Parse()
    records = _read_records(path, state)
    if state.problems and not records:  # unreadable file
        return (), tuple(state.problems)
    if not records or tuple(records[0][1]) != HEADER:
        state.problem(1, None, f"header must be {','.join(HEADER)}")
    for line, fields in records[1:]:
        request = _parse_row(state, line, fields)
        if request is not None:
            _check_order(state, line, request)
            state.rows.append((line, request))
    _check_re_request_clashes(state)
    problems = sorted(state.problems, key=lambda problem: problem.line)  # stable within a line
    return tuple(state.rows), tuple(problems)


def request_sequence_problems(requests: Sequence[Request]) -> tuple[RowProblem, ...]:
    """Apply the id, time and order checks of ``parse_request_rows`` to requests built in code.

    Each request gets the line it would have in ``requests.csv`` (index + 2, after the header),
    so the messages read the same as for a file.

    Args:
        requests: The requests, in run order.

    Returns:
        Every problem found, sorted by line; empty when the sequence is valid.
    """
    state = _Parse()
    for line, request in enumerate(requests, start=2):
        id_problem = _id_problem(request.request_id)
        if id_problem is not None:
            state.problem(line, request.request_id or None, id_problem)
            continue
        _register_id(state, line, request.request_id)
        if not math.isfinite(request.time_s):
            state.problem(line, request.request_id, f"time_s {request.time_s} is not a number")
        elif request.time_s < 0:
            state.problem(line, request.request_id, f"time_s {request.time_s} is negative")
        else:
            _check_order(state, line, request)
    _check_re_request_clashes(state)
    return tuple(sorted(state.problems, key=lambda problem: problem.line))


def read_requests(path: Path) -> tuple[Request, ...]:
    """Read and check ``requests.csv``.

    Args:
        path: The request file.

    Returns:
        The requests in file order.

    Raises:
        RequestFileError: Listing every row problem with its line number (FR-019).
        OSError: If the file cannot be opened.
    """
    rows, problems = parse_request_rows(path)
    if problems:
        raise RequestFileError(problems, path)
    return tuple(request for _, request in rows)
