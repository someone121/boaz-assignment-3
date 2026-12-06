"""Self-tests for the shared fixtures in tests/conftest.py."""

import json
from pathlib import Path

import pytest


def test_repo_root_contains_the_contract(repo_root: Path) -> None:
    assert (repo_root / "contracts" / "elevator-contract.schema.json").is_file()


def test_example_config_dict_is_the_contract_example(
    example_config_dict: dict, repo_root: Path
) -> None:
    raw = (repo_root / "contracts" / "example.config.json").read_text(encoding="utf-8")
    assert example_config_dict == json.loads(raw)


def test_load_example_config_returns_a_fresh_copy_each_call(load_example_config) -> None:
    first = load_example_config()
    first["seed"] = -1
    assert load_example_config()["seed"] == 42


def test_mutate_sets_nested_value_and_leaves_original_untouched(
    example_config_dict: dict, mutate
) -> None:
    changed = mutate(example_config_dict, "/building/elevators/1/initial_floor", 25)
    assert changed["building"]["elevators"][1]["initial_floor"] == 25
    assert example_config_dict["building"]["elevators"][1]["initial_floor"] == 10


def test_mutate_can_add_a_new_key(example_config_dict: dict, mutate) -> None:
    changed = mutate(example_config_dict, "/building/color", "blue")
    assert changed["building"]["color"] == "blue"
    assert "color" not in example_config_dict["building"]


def test_mutate_root_path_replaces_whole_document(example_config_dict: dict, mutate) -> None:
    assert mutate(example_config_dict, "", {"x": 1}) == {"x": 1}


def test_delete_removes_key_and_list_item(example_config_dict: dict, delete) -> None:
    without_meta = delete(example_config_dict, "/building/metadata")
    assert "metadata" not in without_meta["building"]
    one_elevator = delete(example_config_dict, "/building/elevators/0")
    assert [e["id"] for e in one_elevator["building"]["elevators"]] == ["E2"]
    assert "metadata" in example_config_dict["building"]
    assert len(example_config_dict["building"]["elevators"]) == 2


def test_mutate_deep_copies_the_value(example_config_dict: dict, mutate) -> None:
    value = {"min": 0, "max": 5}
    changed = mutate(example_config_dict, "/building/floors", value)
    value["max"] = 99
    assert changed["building"]["floors"] == {"min": 0, "max": 5}


@pytest.mark.parametrize(
    ("bad_path", "error"),
    [
        ("building/name", ValueError),
        ("/building/nope/x", KeyError),
        ("/building/elevators/9/id", IndexError),
        ("/building/elevators/-1/id", ValueError),
        ("/building/name/x", KeyError),
    ],
)
def test_mutate_rejects_bad_paths(example_config_dict: dict, mutate, bad_path, error) -> None:
    with pytest.raises(error):
        mutate(example_config_dict, bad_path, 1)


@pytest.mark.parametrize(
    ("bad_path", "error"),
    [
        ("", ValueError),
        ("/building/missing", KeyError),
        ("/building/elevators/9", IndexError),
        ("/building/elevators/-1", ValueError),
        ("/building/name/x", KeyError),
    ],
)
def test_delete_rejects_bad_paths(example_config_dict: dict, delete, bad_path, error) -> None:
    with pytest.raises(error):
        delete(example_config_dict, bad_path)
