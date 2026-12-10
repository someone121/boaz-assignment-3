"""Schema checks of config.json against the frozen contract (FR-010, T012)."""

import pytest

from assignment_3.model.contract import MessageKind, schema_violations

E0 = "/building/elevators/0"


def _violations(data: dict) -> list[tuple[str, str]]:
    return [(v.path, v.message) for v in schema_violations(MessageKind.SIMULATION_CONFIG, data)]


def test_example_is_valid(example_config_dict: dict) -> None:
    assert _violations(example_config_dict) == []


@pytest.mark.parametrize(
    "parent",
    [
        "",
        "/building",
        "/building/metadata",
        E0,
        f"{E0}/boarding_time_s",
        "/building/floors",
        f"{E0}/floors",
    ],
)
def test_unknown_key_is_rejected_and_named(example_config_dict: dict, mutate, parent: str) -> None:
    data = mutate(example_config_dict, f"{parent}/surprise_key", 1)
    ((path, message),) = _violations(data)
    assert path == parent
    assert "surprise_key" in message


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (f"{E0}/initial_floor", 1.5),
        (f"{E0}/max_persons", True),
        ("/seed", False),
        ("/building/name", ""),
        ("/building/elevators", []),
        ("/building/metadata/building_type", "castle"),
        ("/building/metadata/occupants", -1),
        (f"{E0}/max_speed_floors_per_s", 0),
        (f"{E0}/boarding_time_s/std", -0.1),
        ("/building/floors", []),
        ("/building/floors", [1, 1]),
    ],
)
def test_wrong_values_are_rejected_at_their_path(
    example_config_dict: dict, mutate, path: str, value: object
) -> None:
    violations = _violations(mutate(example_config_dict, path, value))
    assert violations, f"{path}={value!r} should be rejected"
    assert all(found_path == path for found_path, _ in violations), violations


@pytest.mark.parametrize("missing", ["/seed", "/building", "/building/name", f"{E0}/floors"])
def test_missing_required_key_is_rejected(example_config_dict: dict, delete, missing: str) -> None:
    parent, _, key = missing.rpartition("/")
    ((path, message),) = _violations(delete(example_config_dict, missing))
    assert path == parent
    assert key in message


def test_integer_value_in_number_field_is_accepted(example_config_dict: dict, mutate) -> None:
    assert _violations(mutate(example_config_dict, f"{E0}/door_open_s", 2)) == []
