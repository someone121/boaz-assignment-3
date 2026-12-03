"""Strict JSON reading for configuration files (research.md R4).

Stricter than :func:`json.load`: a UTF-8 BOM is tolerated, but duplicate keys and the
non-standard constants ``NaN``/``Infinity`` are rejected. Every failure becomes a
:class:`ConfigFileError`. Files are only ever opened for reading.
"""

import json
import math
from pathlib import Path
from typing import Any

from assignment_3.model.errors import ConfigFileError, Violation


class _StrictJsonError(ValueError):
    """Internal signal raised from the json hooks; converted to ConfigFileError."""


def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _StrictJsonError(f"duplicate key '{key}' (ambiguous JSON)")
        result[key] = value
    return result


def _reject_constant(name: str) -> Any:
    raise _StrictJsonError(f"non-standard number {name} is not allowed")


def _finite_float(literal: str) -> float:
    value = float(literal)
    if not math.isfinite(value):
        raise _StrictJsonError(f"number {literal} is not finite")
    return value


def _fail(message: str, source: Path | None) -> ConfigFileError:
    return ConfigFileError([Violation("parse", None, "", message)], path=source)


def parse_json_text(text: str, source: Path | None = None) -> Any:
    """Parse JSON text strictly.

    Args:
        text: The JSON document.
        source: The file the text came from, recorded in errors.

    Returns:
        The parsed value, built from plain dicts, lists, str, int, float, bool and None.

    Raises:
        ConfigFileError: If the text is not valid JSON, repeats a key in one object, uses
            ``NaN``/``Infinity`` or a number that overflows to infinity, has an integer too
            long to convert, or is nested too deeply.
    """
    try:
        return json.loads(
            text.removeprefix("﻿"),
            object_pairs_hook=_reject_duplicates,
            parse_constant=_reject_constant,
            parse_float=_finite_float,
        )
    except _StrictJsonError as error:
        raise _fail(str(error), source) from error
    except json.JSONDecodeError as error:
        detail = f"invalid JSON: {error.msg} at line {error.lineno} column {error.colno}"
        raise _fail(detail, source) from error
    except ValueError as error:  # e.g. an integer longer than the int conversion limit
        raise _fail(f"invalid number: {error}", source) from error
    except RecursionError as error:
        raise _fail("JSON nesting too deep", source) from error


def read_json(path: Path | str) -> Any:
    """Read and strictly parse a UTF-8 JSON file (a leading BOM is allowed).

    Args:
        path: The file to read. It is opened read-only.

    Returns:
        The parsed value (see :func:`parse_json_text`).

    Raises:
        ConfigFileError: If the file is missing, unreadable, not UTF-8, or not strict JSON.
    """
    file_path = Path(path)
    try:
        raw = file_path.read_bytes()
    except FileNotFoundError as error:
        raise _fail("file not found", file_path) from error
    except OSError as error:
        raise _fail(f"cannot read file: {error.strerror or error}", file_path) from error
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise _fail(f"file is not valid UTF-8 (byte {error.start})", file_path) from error
    return parse_json_text(text, source=file_path)
