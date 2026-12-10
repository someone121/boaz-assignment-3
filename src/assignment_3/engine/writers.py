"""The output files: ``output.csv``, ``failed_requests.csv``, ``metrics.json`` (files.md, R9).

All three are UTF-8 without BOM, with LF line endings and times as ``f"{t:.2f}"``. They are
replaced together or not at all (FR-025): each is written to a temporary file in the target
folder first, then moved into place with ``os.replace``; if anything fails, the files already
moved are rolled back from a per-call backup folder and every temporary file is removed.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import tempfile
from collections.abc import Iterable, Mapping
from pathlib import Path

from assignment_3.engine.api import MetricsSummary, OutputFiles, OutputWriteError
from assignment_3.engine.records import EventRecord, FailedAttempt

OUTPUT_CSV = "output.csv"
FAILED_CSV = "failed_requests.csv"
METRICS_JSON = "metrics.json"
OUTPUT_HEADER = "request_id,time_s,src,dst,elevator_id,event,floor"
FAILED_HEADER = "request_id,time_s,src,dst,elevator_id,fail_time_s,reason,new_request_id"


def _lines(header: str, rows: Iterable[str]) -> str:
    return "".join(f"{line}\n" for line in (header, *rows))


def output_csv_text(rows: Iterable[EventRecord]) -> str:
    """The text of ``output.csv`` for rows already in file order (``EventLog.rows()``)."""
    return _lines(
        OUTPUT_HEADER,
        (
            f"{r.request_id},{r.time_s:.2f},{r.src},{r.dst},{r.elevator_id},{r.event},{r.floor}"
            for r in rows
        ),
    )


def failed_csv_text(attempts: Iterable[FailedAttempt]) -> str:
    """The text of ``failed_requests.csv``, rows sorted by fail time then request id."""
    ordered = sorted(attempts, key=lambda a: (a.fail_time_s, a.request_id))
    return _lines(
        FAILED_HEADER,
        (
            f"{a.request_id},{a.time_s:.2f},{a.src},{a.dst},{a.elevator_id},"
            f"{a.fail_time_s:.2f},{a.reason},{a.new_request_id}"
            for a in ordered
        ),
    )


def metrics_json_text(summary: MetricsSummary) -> str:
    """The text of ``metrics.json``: ``json.dumps(..., indent=2)`` plus a final newline."""
    return json.dumps(summary.to_dict(), indent=2) + "\n"


def write_output_files(
    folder: Path,
    rows: Iterable[EventRecord],
    attempts: Iterable[FailedAttempt],
    summary: MetricsSummary,
) -> OutputFiles:
    """Write the three files into ``folder`` (created if missing), all or none.

    Args:
        folder: The output folder.
        rows: The ``output.csv`` rows, in file order.
        attempts: The failed attempts, in any order.
        summary: The metrics.

    Returns:
        The paths of the three files.

    Raises:
        OutputWriteError: If any file cannot be written; the folder's previous files are kept
            and no temporary file is left.
    """
    texts = {
        OUTPUT_CSV: output_csv_text(rows),
        FAILED_CSV: failed_csv_text(attempts),
        METRICS_JSON: metrics_json_text(summary),
    }
    temps: dict[str, Path] = {}
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for name, text in texts.items():
            temps[name] = _write_temp(folder, name, text)
        _swap_in(folder, temps)
    except OSError as error:
        raise OutputWriteError(folder, str(error)) from error
    finally:
        for temp in temps.values():
            with contextlib.suppress(OSError):
                temp.unlink(missing_ok=True)
    return OutputFiles(folder / OUTPUT_CSV, folder / FAILED_CSV, folder / METRICS_JSON)


def _write_temp(folder: Path, name: str, text: str) -> Path:
    """Write ``text`` as UTF-8 bytes to a new temporary file next to ``name``.

    On failure the temporary file is closed and removed, and the original error is raised.
    """
    handle, raw_path = tempfile.mkstemp(dir=folder, prefix=f".{name}.", suffix=".tmp")
    path = Path(raw_path)
    try:
        try:
            file = os.fdopen(handle, "wb")
        except BaseException:
            os.close(handle)  # fdopen did not take ownership of the handle
            raise
        with file:
            file.write(text.encode("utf-8"))
    except BaseException:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
        raise
    return path


def _swap_in(folder: Path, temps: Mapping[str, Path]) -> None:
    """Move every temporary file into place; on failure, put the previous files back.

    The previous versions are moved into a new, uniquely named backup folder inside ``folder``,
    so a backup left by an earlier crash is never overwritten. The backup folder is removed
    unless a previous file could not be restored.

    Raises:
        OSError: The first failure; if some previous file could not be restored, the message
            names it and the backup folder that still holds it.
    """
    backups = Path(tempfile.mkdtemp(dir=folder, prefix=".backup-"))
    moved: list[tuple[Path, Path | None]] = []  # (target, backup of its previous version)
    try:
        for name, temp in temps.items():
            target, backup = folder / name, None
            if target.exists():
                backup = backups / name
                os.replace(target, backup)
            moved.append((target, backup))
            os.replace(temp, target)
    except OSError as error:
        lost = _roll_back(moved)
        if lost:
            raise OSError(
                f"{error}; could not restore {', '.join(lost)} (previous versions kept in "
                f"{backups})"
            ) from error
        shutil.rmtree(backups, ignore_errors=True)
        raise
    shutil.rmtree(backups, ignore_errors=True)


def _roll_back(moved: list[tuple[Path, Path | None]]) -> list[str]:
    """Restore the previous files; return the names of those that could not be restored."""
    lost: list[str] = []
    for target, backup in reversed(moved):
        try:
            if backup is None:
                target.unlink(missing_ok=True)
            else:
                os.replace(backup, target)
        except OSError:
            lost.append(target.name)
    return lost
