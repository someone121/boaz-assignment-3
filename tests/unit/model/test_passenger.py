"""Tests for Passenger and Stop (data-model.md Run-time domain entities, T016)."""

import dataclasses

import pytest

from assignment_3.model.messages import Request
from assignment_3.model.passenger import Passenger, Stop

P = Passenger(original_request_id="R17", original_time_s=12.5, src=0, dst=15, weight_kg=81.2)


def test_first_attempt_uses_the_original_id() -> None:
    assert P.attempt == 1
    assert P.current_request_id == "R17"


def test_retries_append_the_attempt_number() -> None:
    second = P.retry()
    third = second.retry()
    assert (second.attempt, second.current_request_id) == (2, "R17-2")
    assert (third.attempt, third.current_request_id) == (3, "R17-3")
    assert P.attempt == 1  # retry returns a new passenger


def test_retry_keeps_everything_else() -> None:
    retried = P.retry().retry()
    assert (retried.original_request_id, retried.original_time_s) == ("R17", 12.5)
    assert (retried.src, retried.dst, retried.weight_kg) == (0, 15, 81.2)


def test_to_request_uses_current_id_and_given_time() -> None:
    assert P.to_request(12.5) == Request(request_id="R17", time_s=12.5, src=0, dst=15)
    assert P.retry().to_request(40.0) == Request("R17-2", 40.0, 0, 15)


def test_original_id_with_dash_is_never_parsed() -> None:
    odd = dataclasses.replace(P, original_request_id="A-3")
    assert odd.current_request_id == "A-3"
    assert odd.retry().current_request_id == "A-3-2"


@pytest.mark.parametrize("attempt", [0, -1])
def test_attempt_below_one_is_rejected(attempt: int) -> None:
    with pytest.raises(ValueError, match="attempt"):
        dataclasses.replace(P, attempt=attempt)


def test_stop_defaults_to_empty_tuples() -> None:
    stop = Stop(floor=3)
    assert (stop.boarding, stop.alighting) == ((), ())


def test_stop_stores_lists_as_tuples() -> None:
    stop = Stop(4, boarding=["R1"], alighting=["R2", "R3-2"])  # type: ignore[arg-type]
    assert stop.boarding == ("R1",)
    assert stop.alighting == ("R2", "R3-2")
    assert hash(stop) == hash(Stop(4, ("R1",), ("R2", "R3-2")))


@pytest.mark.parametrize("obj", [P, Stop(1)])
def test_classes_are_frozen(obj: object) -> None:
    first_field = dataclasses.fields(obj)[0].name
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(obj, first_field, 0)


@pytest.mark.parametrize("attempt", [True, 2.0, "2"])
def test_attempt_must_be_an_integer(attempt: object) -> None:
    with pytest.raises(TypeError, match="attempt"):
        dataclasses.replace(P, attempt=attempt)


@pytest.mark.parametrize("field", ["boarding", "alighting"])
def test_stop_rejects_a_bare_string(field: str) -> None:
    with pytest.raises(TypeError, match=field):
        Stop(1, **{field: "R1"})
