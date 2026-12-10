"""Tests for the contract messages Request, Response and ElevatorState (T015, SC-005)."""

import dataclasses

import pytest

from assignment_3.model.errors import ContractValidationError
from assignment_3.model.messages import ElevatorState, Request, Response

REQUEST = {"request_id": "R17", "time_s": 12.5, "src": 0, "dst": 15}
RESPONSE = {"request_id": "R17", "elevator_id": "E2"}
STATE_FULL = {
    "elevator_id": "E1",
    "time_s": 3.0,
    "floor": 4,
    "queue": [7, 2],
    "persons": 3,
    "load_kg": 210.5,
}
STATE_MINIMAL = {"elevator_id": "E2", "time_s": 0, "floor": 10, "queue": []}


@pytest.mark.parametrize(
    ("cls", "data"),
    [
        (Request, REQUEST),
        (Response, RESPONSE),
        (ElevatorState, STATE_FULL),
        (ElevatorState, STATE_MINIMAL),
        (ElevatorState, {**STATE_MINIMAL, "persons": 0}),
        (ElevatorState, {**STATE_MINIMAL, "load_kg": 0}),
    ],
)
def test_round_trip_is_unchanged(cls: type, data: dict) -> None:
    out = cls.from_contract(data).to_contract()
    assert out == data
    assert out.keys() == data.keys()


def test_request_fields() -> None:
    request = Request.from_contract(REQUEST)
    assert (request.request_id, request.time_s, request.src, request.dst) == ("R17", 12.5, 0, 15)
    assert type(request.time_s) is float


def test_response_fields() -> None:
    assert Response.from_contract(RESPONSE) == Response(request_id="R17", elevator_id="E2")


def test_absent_optionals_are_none_and_omitted() -> None:
    state = ElevatorState.from_contract(STATE_MINIMAL)
    assert state.persons is None and state.load_kg is None
    assert "persons" not in state.to_contract() and "load_kg" not in state.to_contract()


def test_queue_is_a_tuple_in_given_order() -> None:
    state = ElevatorState.from_contract(STATE_FULL)
    assert state.queue == (7, 2)
    assert isinstance(state.queue, tuple)
    assert type(state.load_kg) is float


def test_is_idle() -> None:
    assert ElevatorState.from_contract(STATE_MINIMAL).is_idle
    assert not ElevatorState.from_contract(STATE_FULL).is_idle


@pytest.mark.parametrize(
    ("cls", "data"),
    [
        (Request, {**REQUEST, "extra": 1}),
        (Request, {**REQUEST, "time_s": -1}),
        (Request, {"request_id": "R1", "time_s": 0, "src": 0}),
        (Request, {**REQUEST, "src": 1.5}),
        (Response, {**RESPONSE, "extra": 1}),
        (Response, {"request_id": "R1"}),
        (ElevatorState, {**STATE_FULL, "extra": 1}),
        (ElevatorState, {**STATE_FULL, "persons": -1}),
        (ElevatorState, {**STATE_FULL, "queue": [1.5]}),
    ],
)
def test_invalid_dicts_raise(cls: type, data: dict) -> None:
    with pytest.raises(ContractValidationError):
        cls.from_contract(data)


def test_whole_number_floats_in_integer_fields_become_int() -> None:
    request = Request.from_contract({**REQUEST, "src": 0.0, "dst": 15.0})
    assert type(request.src) is int and type(request.dst) is int
    state = ElevatorState.from_contract(
        {**STATE_FULL, "floor": 4.0, "queue": [7.0], "persons": 3.0}
    )
    assert [type(v) for v in (state.floor, *state.queue, state.persons)] == [int, int, int]


@pytest.mark.parametrize(
    "obj",
    [
        Request.from_contract(REQUEST),
        Response.from_contract(RESPONSE),
        ElevatorState.from_contract(STATE_FULL),
    ],
)
def test_messages_are_frozen(obj: object) -> None:
    first_field = dataclasses.fields(obj)[0].name
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(obj, first_field, "x")


def test_from_contract_does_not_keep_or_change_its_input() -> None:
    data = {**STATE_FULL, "queue": [7, 2]}
    state = ElevatorState.from_contract(data)
    data["queue"].append(9)
    assert state.queue == (7, 2)
    assert state.to_contract()["queue"] == [7, 2]


def test_direct_construction_with_a_list_queue_stores_a_tuple() -> None:
    state = ElevatorState(elevator_id="E1", time_s=0.0, floor=0, queue=[1, 2])  # type: ignore[arg-type]
    assert state.queue == (1, 2)
    assert hash(state) == hash(ElevatorState("E1", 0.0, 0, (1, 2)))


# --- review follow-ups ------------------------------------------------------------------------


def test_request_with_same_src_and_dst_is_schema_valid() -> None:
    data = {**REQUEST, "dst": 0}
    assert Request.from_contract(data).to_contract() == data  # rule 6 is checked separately


@pytest.mark.parametrize(
    ("cls", "data", "keys"),
    [
        (Request, REQUEST, ["request_id", "time_s", "src", "dst"]),
        (Response, RESPONSE, ["request_id", "elevator_id"]),
        (
            ElevatorState,
            STATE_FULL,
            ["elevator_id", "time_s", "floor", "queue", "persons", "load_kg"],
        ),
    ],
)
def test_to_contract_key_order_is_fixed(cls: type, data: dict, keys: list[str]) -> None:
    assert list(cls.from_contract(data).to_contract()) == keys


@pytest.mark.parametrize(
    ("cls", "data"), [(Request, REQUEST), (Response, RESPONSE), (ElevatorState, STATE_FULL)]
)
def test_round_trip_objects_are_equal_and_hashable(cls: type, data: dict) -> None:
    first = cls.from_contract(data)
    second = cls.from_contract(first.to_contract())
    assert first == second
    assert hash(first) == hash(second)


@pytest.mark.parametrize(
    ("cls", "data"),
    [
        (Request, {**REQUEST, "time_s": float("inf")}),
        (Request, {**REQUEST, "time_s": float("nan")}),
        (ElevatorState, {**STATE_FULL, "time_s": float("inf")}),
        (ElevatorState, {**STATE_FULL, "load_kg": float("inf")}),
    ],
)
def test_non_finite_numbers_are_rejected(cls: type, data: dict) -> None:
    with pytest.raises(ContractValidationError, match="finite"):
        cls.from_contract(data)
