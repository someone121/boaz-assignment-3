"""Seeded, order-independent randomness (items 7 and 8, research.md R7). Shared [S] module.

One ``SimulationRandom(config.seed)`` is created per run and passed explicitly; no code uses the
global ``random`` stream. Per-passenger values are *keyed*: they depend only on
(seed, purpose, original request id), never on call order, the elevator or the dispatcher:

    digest = SHA-256(f"{seed}|{purpose}|{key}")
    k = first 8 bytes, big-endian unsigned, >> 11      (53 bits)
    u = (k + 0.5) / 2**53, capped at 1 - 2**-53        (strictly inside (0, 1))
    z = NormalDist().inv_cdf(u)                        (|z| < ~8.3, always finite)

Boarding time is ``max(min, mean + std * z_boarding)`` (censored, not redrawn) and weight is
``min(max, max(min, mean + std * z_weight))``. Sequential needs (e.g. the request generator) get a
named sub-stream ``random.Random`` seeded from ``SHA-256(f"{seed}|stream|{name}")``.
"""

from __future__ import annotations

import hashlib
import random
from statistics import NormalDist

from assignment_3.model.building import BoardingTimeParams
from assignment_3.model.runtime_config import WeightDistribution

BOARDING_PURPOSE = "boarding"
WEIGHT_PURPOSE = "weight"
STREAM_PURPOSE = "stream"  # reserved: stream(name) hashes f"{seed}|stream|{name}"
_UNIFORM_BITS = 53
_UNIFORM_TOP = 1 - 2**-_UNIFORM_BITS
_STANDARD_NORMAL = NormalDist()


def _uniform_from_bits(k: int) -> float:
    """Map a 53-bit integer to a float strictly inside (0, 1) (research.md R7).

    ``(k + 0.5) / 2**53`` is exact for every k except the top one: ``(2**53 - 1) + 0.5`` needs 54
    bits and rounds up to ``2**53``, which would give 1.0 and make ``inv_cdf`` fail. Only that
    single value is capped; every other k gives exactly R7's u.
    """
    return min((k + 0.5) / 2**_UNIFORM_BITS, _UNIFORM_TOP)


def _require_str(name: str, value: object) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a str, got {type(value).__name__}")


def _digest(text: str) -> bytes:
    return hashlib.sha256(text.encode("utf-8")).digest()


class SimulationRandom:
    """The single seeded source of randomness for a run. Create once from config.seed."""

    __slots__ = ("_seed",)

    def __init__(self, seed: int) -> None:
        """Create the source.

        Args:
            seed: The run's seed (any int, negative and arbitrarily large included).

        Raises:
            TypeError: If ``seed`` is not an int (a bool is rejected too).
        """
        if not isinstance(seed, int) or isinstance(seed, bool):
            raise TypeError(f"seed must be an int, got {type(seed).__name__}")
        self._seed = seed

    @property
    def seed(self) -> int:
        """The run's seed."""
        return self._seed

    def keyed_normal(self, purpose: str, key: str) -> float:
        """Return a standard normal value that depends only on (seed, purpose, key).

        Args:
            purpose: What the value is for (e.g. ``"boarding"``, ``"weight"``); different
                purposes give independent values for the same key.
            key: The passenger's ORIGINAL request id.

        Returns:
            A finite float; the same in every call, run, process and machine.

        Raises:
            TypeError: If ``purpose`` or ``key`` is not a str.
            ValueError: If ``purpose`` contains ``|`` or is the reserved ``"stream"``, which
                could make two different (purpose, key) pairs hash the same text.
        """
        _require_str("purpose", purpose)
        _require_str("key", key)
        if "|" in purpose or purpose == STREAM_PURPOSE:
            raise ValueError(f"purpose {purpose!r} must not contain '|' or be {STREAM_PURPOSE!r}")
        digest = _digest(f"{self._seed}|{purpose}|{key}")
        k = int.from_bytes(digest[:8], "big") >> (64 - _UNIFORM_BITS)
        return _STANDARD_NORMAL.inv_cdf(_uniform_from_bits(k))

    def stream(self, name: str) -> random.Random:
        """Return a new sequential generator for ``name``, always starting from the same state.

        The caller owns the returned generator; using it never changes keyed values.

        Raises:
            TypeError: If ``name`` is not a str.
        """
        _require_str("name", name)
        digest = _digest(f"{self._seed}|{STREAM_PURPOSE}|{name}")
        return random.Random(int.from_bytes(digest, "big"))

    def __repr__(self) -> str:
        """Show the seed."""
        return f"SimulationRandom(seed={self._seed})"


def boarding_time(
    rng: SimulationRandom, passenger_original_id: str, params: BoardingTimeParams
) -> float:
    """Boarding (and alighting) time in seconds for one passenger at one elevator.

    ``max(params.min, params.mean + params.std * z)``, with ``z`` keyed on the original request
    id, so the same passenger gets the same ``z`` at every elevator (clarification Q1).
    """
    z = rng.keyed_normal(BOARDING_PURPOSE, passenger_original_id)
    return max(params.min, params.mean + params.std * z)


def passenger_weight(
    rng: SimulationRandom, original_request_id: str, dist: WeightDistribution
) -> float:
    """Passenger weight in kg: Normal(mean, std) clamped to [min, max] (clarification Q3)."""
    z = rng.keyed_normal(WEIGHT_PURPOSE, original_request_id)
    return min(dist.max, max(dist.min, dist.mean + dist.std * z))
