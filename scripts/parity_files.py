"""Write parity vector and soak inputs files (feature 004; moved here after the PR 004 review).

The ``assignment_3.dispatch`` package never writes files (constitution III; guarded by
``tests/engine/test_layering.py``). It computes the exact text (``vector_text``, ``inputs_text``,
which validate first); this module only writes that text to disk. It is used by
``regenerate_parity_vectors.py``, ``capture_soak_inputs.py`` and the parity tests.
"""

from collections.abc import Sequence
from pathlib import Path

from assignment_3.dispatch.parity import (
    InputsHeader,
    InputsLine,
    VectorHeader,
    VectorLine,
    inputs_text,
    vector_text,
)


def write_vector(path: Path, header: VectorHeader, lines: Sequence[VectorLine]) -> None:
    """Write a parity vector file: UTF-8, LF line endings, byte-stable.

    Args:
        path: The file to create or overwrite.
        header: The header; validated before anything is written.
        lines: The stream in protocol order.

    Raises:
        ValueError: As ``vector_text``; nothing is written then.
    """
    path.write_bytes(vector_text(header, lines).encode("utf-8"))


def write_inputs(path: Path, header: InputsHeader, lines: Sequence[InputsLine]) -> None:
    """Write a soak inputs file: UTF-8, LF line endings, byte-stable.

    Args:
        path: The file to create or overwrite.
        header: The header; validated before anything is written.
        lines: ``SimulationConfig``, ``ElevatorState`` and ``Request`` lines in protocol order.

    Raises:
        ValueError: As ``inputs_text``; nothing is written then.
    """
    path.write_bytes(inputs_text(header, lines).encode("utf-8"))
