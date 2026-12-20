"""Generate the requests of one run: Poisson arrivals and servable trips (item 7).

Research R2, R4, R6 and R8 of ``specs/002-request-generator``. All randomness comes from the
sub-stream ``SimulationRandom(seed).stream(STREAM_NAME)``, drawn per call in this fixed order:
the exponential gap, then (for the lobby profiles) the trip kind, then the pair's index. Times are
kept as integer hundredths so that they are strictly increasing and written with two decimals.
"""

from __future__ import annotations

from math import fsum
from typing import Final

from assignment_3.generator.trips import PROFILE_SHARES, TripKind, TripTable
from assignment_3.model import Request, SimulationConfig, SimulationRandom, TrafficParams

STREAM_NAME: Final = "generator.requests"
MAX_EXPECTED_REQUESTS: Final = 1_000_000

Thresholds = tuple[tuple[TripKind, float], ...]


class RequestGenerationError(Exception):
    """The requests cannot be generated: too many expected, or no servable floor pair."""


def _kind_thresholds(table: TripTable, traffic: TrafficParams) -> Thresholds:
    """Cumulative shares of the profile's kinds that have pairs, renormalized to end at 1 (R6)."""
    shares = PROFILE_SHARES[traffic.profile]
    available = [(kind, share) for kind, share in shares if table.pairs[kind]]
    total = fsum(share for _, share in available)
    thresholds: list[tuple[TripKind, float]] = []
    running = 0.0
    for kind, share in available:
        running += share
        thresholds.append((kind, running / total))
    return tuple(thresholds)


def _choose_kind(thresholds: Thresholds, u: float) -> TripKind:
    """Return the first kind whose cumulative share exceeds ``u`` (the last one if none does)."""
    for kind, cumulative in thresholds:
        if u < cumulative:
            return kind
    return thresholds[-1][0]


def _check_load(traffic: TrafficParams) -> None:
    """Refuse a run whose expected number of requests is above ``MAX_EXPECTED_REQUESTS``."""
    expected = traffic.arrival_rate_per_s * traffic.duration_s
    if expected > MAX_EXPECTED_REQUESTS:
        raise RequestGenerationError(
            f"arrival_rate_per_s {traffic.arrival_rate_per_s:g} x duration_s "
            f"{traffic.duration_s:g} expects {expected:,.0f} requests, above the limit of "
            f"{MAX_EXPECTED_REQUESTS:,}"
        )


def generate_requests(config: SimulationConfig, traffic: TrafficParams) -> tuple[Request, ...]:
    """Return the run's requests ``R1, R2, ...`` in time order (spec FR-003 to FR-012).

    Pure and deterministic: the result depends only on ``config.seed``, ``config.building`` and
    ``traffic``. Every request has a two-decimal ``time_s`` in ``[0, traffic.duration_s)``,
    strictly increasing, and a ``(src, dst)`` pair that at least one elevator serves.

    Raises:
        RequestGenerationError: ``arrival_rate_per_s * duration_s`` is above
            ``MAX_EXPECTED_REQUESTS`` (checked first), or no elevator serves any floor pair.
    """
    _check_load(traffic)
    table = TripTable.for_building(config.building)
    if table.is_empty:
        raise RequestGenerationError(
            f"building {config.building.name!r} has no floor pair that any elevator serves"
        )
    thresholds = _kind_thresholds(table, traffic)
    draw_kind = len(PROFILE_SHARES[traffic.profile]) > 1
    rng = SimulationRandom(config.seed).stream(STREAM_NAME)
    rate, duration = traffic.arrival_rate_per_s, traffic.duration_s

    requests: list[Request] = []
    t, previous = 0.0, -1
    while True:
        t += rng.expovariate(rate)
        if t >= duration:
            break
        kind = _choose_kind(thresholds, rng.random()) if draw_kind else TripKind.ANY
        pairs = table.pairs[kind]
        src, dst = pairs[rng.randrange(len(pairs))]
        hundredths = max(round(t * 100), previous + 1)
        if hundredths / 100 >= duration:
            break
        previous = hundredths
        requests.append(Request(f"R{len(requests) + 1}", hundredths / 100, src, dst))
    return tuple(requests)
