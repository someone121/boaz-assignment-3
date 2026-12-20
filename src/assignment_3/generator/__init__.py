"""Request generator: deterministic ``requests.csv`` from ``config.json`` and the traffic settings.

Assignment item 7 (a time-based request list and its auto-generator that takes the simulation JSON
as input). This package is the ``generator`` layer (constitution, Principle III): it depends only on
``assignment_3.model``. The public API is listed in
``specs/002-request-generator/contracts/generator-api.md``.
"""

from assignment_3.generator.csv_io import DEFAULT_OUTPUT, requests_csv_text, write_requests_csv
from assignment_3.generator.generate import (
    MAX_EXPECTED_REQUESTS,
    STREAM_NAME,
    RequestGenerationError,
    generate_requests,
)
from assignment_3.generator.trips import PROFILE_SHARES, TripKind, TripTable, lobby_floor

__all__ = [
    "DEFAULT_OUTPUT",
    "MAX_EXPECTED_REQUESTS",
    "PROFILE_SHARES",
    "STREAM_NAME",
    "RequestGenerationError",
    "TripKind",
    "TripTable",
    "generate_requests",
    "lobby_floor",
    "requests_csv_text",
    "write_requests_csv",
]
