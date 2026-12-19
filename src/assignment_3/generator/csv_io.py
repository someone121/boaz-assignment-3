"""The ``requests.csv`` text and its all-or-nothing writer (item 7, CONTRACT.md section 11).

Research R9: the whole text is built in memory, written as UTF-8 bytes (no BOM, LF line endings)
to a temporary file in the target's folder, then moved onto the target with ``os.replace``. On any
failure the temporary file is removed and an existing target is left unchanged.
"""

from __future__ import annotations

import contextlib
import math
import os
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from assignment_3.model import Request

HEADER = "request_id,time_s,src,dst"
DEFAULT_OUTPUT: Final = Path("data/requests.csv")
_UNWRITABLE = frozenset(',"\r\n')


def _row(request: Request) -> str:
    """Format one row, rejecting values a plain (unquoted) CSV row cannot hold."""
    if not request.request_id or _UNWRITABLE.intersection(request.request_id):
        raise ValueError(
            f"request_id {request.request_id!r} cannot be written as a plain CSV field"
        )
    if not math.isfinite(request.time_s) or request.time_s < 0:
        raise ValueError(
            f"time_s of {request.request_id} must be finite and >= 0: {request.time_s}"
        )
    time_s = request.time_s + 0.0  # -0.0 -> 0.0
    return f"{request.request_id},{time_s:.2f},{request.src:d},{request.dst:d}"


def requests_csv_text(requests: Sequence[Request]) -> str:
    """Return the file text: the header, then one row per request in the given order.

    Times are written with exactly two decimals. Rows are not sorted.

    Raises:
        ValueError: A ``request_id`` is empty or holds a comma, quote or line break, or a
            ``time_s`` is negative or not finite.
    """
    rows = [HEADER]
    rows.extend(_row(request) for request in requests)
    return "\n".join(rows) + "\n"


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view) :]


def write_requests_csv(path: Path | str, requests: Sequence[Request]) -> Path:
    """Write ``requests`` to ``path`` atomically, creating missing parent folders.

    Returns:
        The path written.

    Raises:
        ValueError: A request cannot be written (see ``requests_csv_text``); nothing is created.
        OSError: The folder or file cannot be written; no partial file is left behind.
    """
    target = Path(path)
    data = requests_csv_text(requests).encode("utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    try:
        try:
            _write_all(fd, data)
        finally:
            os.close(fd)
        os.replace(temp, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise
    return target
