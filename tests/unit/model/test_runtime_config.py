"""Runtime configuration loading (T021, User Story 4, research.md R9)."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from assignment_3.model.errors import ConfigFileError, RuntimeConfigError
from assignment_3.model.runtime_config import (
    DispatcherName,
    DispatcherParams,
    Esp32Params,
    GuiParams,
    RuntimeConfig,
    TrafficParams,
    TrafficProfile,
    WeightDistribution,
    load_runtime_config,
    parse_runtime_config,
)

DEFAULT_FILE = Path(__file__).resolve().parents[3] / "config" / "runtime_config.default.json"


@pytest.fixture
def default_dict() -> dict[str, Any]:
    return json.loads(DEFAULT_FILE.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def paths_of(error: RuntimeConfigError) -> list[str]:
    return [violation.path for violation in error.violations]


def rejected(data: Any) -> RuntimeConfigError:
    with pytest.raises(RuntimeConfigError) as info:
        parse_runtime_config(data)
    return info.value


# --- defaults -----------------------------------------------------------------------------


def test_no_path_gives_the_default_file(default_dict: dict[str, Any]) -> None:
    assert load_runtime_config().to_dict() == default_dict


@pytest.mark.parametrize("data", [None, {}])
def test_none_and_empty_object_give_the_defaults(data: Any) -> None:
    assert parse_runtime_config(data) == load_runtime_config()


def test_default_file_loaded_as_user_file_is_complete_and_valid() -> None:
    assert load_runtime_config(DEFAULT_FILE) == load_runtime_config()


def test_defaults_build_typed_objects() -> None:
    config = load_runtime_config()
    assert config == RuntimeConfig(
        traffic=TrafficParams(TrafficProfile.UP_PEAK, 0.2, 3600),
        passenger_weight_kg=WeightDistribution(mean=75, std=15, min=40, max=150),
        dispatcher=DispatcherParams(
            DispatcherName.COST_INSERTION, 1.0, DispatcherName.COST_INSERTION
        ),
        esp32=Esp32Params("192.168.4.1", 5000, 200),
        gui=GuiParams(1.0),
    )
    assert type(config.traffic.profile) is TrafficProfile
    assert type(config.dispatcher.name) is DispatcherName
    assert type(config.esp32.port) is int


def test_to_dict_keeps_the_default_file_text() -> None:
    text = json.dumps(load_runtime_config().to_dict(), indent=2) + "\n"
    assert text == DEFAULT_FILE.read_text(encoding="utf-8")


def test_to_dict_gives_plain_strings_for_enums() -> None:
    result = load_runtime_config().to_dict()
    assert type(result["traffic"]["profile"]) is str
    assert type(result["dispatcher"]["name"]) is str
    assert type(result["dispatcher"]["fallback"]) is str


def test_defaults_path_replaces_the_committed_defaults(
    tmp_path: Path, default_dict: dict[str, Any]
) -> None:
    custom = copy.deepcopy(default_dict)
    custom["gui"]["speed_factor"] = 4.0
    defaults = write_json(tmp_path / "defaults.json", custom)
    assert parse_runtime_config({}, defaults_path=defaults).gui.speed_factor == 4.0
    assert load_runtime_config(defaults_path=defaults).gui.speed_factor == 4.0


# --- partial overrides ----------------------------------------------------------------------


def test_partial_file_overrides_only_its_keys(tmp_path: Path) -> None:
    user = write_json(tmp_path / "runtime.json", {"traffic": {"arrival_rate_per_s": 0.5}})
    config = load_runtime_config(user)
    defaults = load_runtime_config()
    assert config.traffic == TrafficParams(TrafficProfile.UP_PEAK, 0.5, 3600)
    assert config.passenger_weight_kg == defaults.passenger_weight_kg
    assert config.dispatcher == defaults.dispatcher
    assert config.esp32 == defaults.esp32
    assert config.gui == defaults.gui


def test_override_in_several_sections() -> None:
    config = parse_runtime_config(
        {"dispatcher": {"name": "Remote", "alpha": 0.5}, "esp32": {"host": "10.0.0.7"}}
    )
    assert config.dispatcher == DispatcherParams(
        DispatcherName.REMOTE, 0.5, DispatcherName.COST_INSERTION
    )
    assert config.esp32 == Esp32Params("10.0.0.7", 5000, 200)


def test_empty_section_keeps_its_defaults() -> None:
    assert parse_runtime_config({"gui": {}}) == load_runtime_config()


def test_parse_does_not_change_its_input() -> None:
    data = {"traffic": {"profile": "lunch"}}
    before = copy.deepcopy(data)
    parse_runtime_config(data)
    assert data == before


# --- unknown keys and wrong shapes --------------------------------------------------------------


def test_unknown_top_level_key_is_rejected_and_named() -> None:
    error = rejected({"trafic": {"duration_s": 10}})
    assert paths_of(error) == ["/trafic"]
    assert "trafic" in error.violations[0].message
    assert error.violations[0].source == "runtime"


def test_unknown_key_in_section_is_rejected_and_named() -> None:
    error = rejected({"gui": {"zoom": 2}})
    assert paths_of(error) == ["/gui/zoom"]
    assert "zoom" in error.violations[0].message


def test_every_unknown_key_is_reported() -> None:
    error = rejected({"zzz": 1, "gui": {"zoom": 2}, "esp32": {"ssid": "x"}})
    assert paths_of(error) == ["/esp32/ssid", "/gui/zoom", "/zzz"]


@pytest.mark.parametrize("data", [[], "x", 5])
def test_non_object_document_is_rejected(data: Any) -> None:
    assert paths_of(rejected(data)) == [""]


def test_non_object_section_is_rejected() -> None:
    assert paths_of(rejected({"gui": 5})) == ["/gui"]


# --- out-of-range and wrong-type values --------------------------------------------------------


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        ("traffic", "arrival_rate_per_s", -0.1),
        ("traffic", "arrival_rate_per_s", 0),
        ("traffic", "duration_s", 0),
        ("traffic", "profile", "rush_hour"),
        ("passenger_weight_kg", "std", -1),
        ("passenger_weight_kg", "mean", 0),
        ("dispatcher", "name", "Random"),
        ("dispatcher", "fallback", "Remote"),
        ("dispatcher", "alpha", -0.5),
        ("esp32", "host", ""),
        ("esp32", "port", 0),
        ("esp32", "port", 70000),
        ("esp32", "port", 5000.5),
        ("esp32", "timeout_ms", 0),
        ("gui", "speed_factor", 0),
        ("gui", "speed_factor", True),
        ("gui", "speed_factor", "fast"),
    ],
)
def test_bad_value_is_rejected_naming_the_field(section: str, key: str, value: Any) -> None:
    error = rejected({section: {key: value}})
    assert paths_of(error) == [f"/{section}/{key}"]


def test_all_bad_values_are_reported_at_once() -> None:
    error = rejected({"esp32": {"port": 0}, "gui": {"speed_factor": 0}})
    assert paths_of(error) == ["/esp32/port", "/gui/speed_factor"]


def test_whole_number_float_port_is_accepted_as_int() -> None:
    port = parse_runtime_config({"esp32": {"port": 6000.0}}).esp32.port
    assert port == 6000
    assert type(port) is int


# --- cross-field checks --------------------------------------------------------------------------


def test_weight_min_above_mean_is_rejected() -> None:
    error = rejected({"passenger_weight_kg": {"min": 80}})
    assert paths_of(error) == ["/passenger_weight_kg/min"]
    assert "80" in error.violations[0].message


def test_weight_mean_above_max_is_rejected() -> None:
    error = rejected({"passenger_weight_kg": {"max": 70}})
    assert paths_of(error) == ["/passenger_weight_kg/max"]


def test_weight_min_equal_mean_equal_max_is_accepted() -> None:
    weights = {"mean": 75, "std": 0, "min": 75, "max": 75}
    config = parse_runtime_config({"passenger_weight_kg": weights})
    assert config.passenger_weight_kg == WeightDistribution(75, 0, 75, 75)


# --- files ---------------------------------------------------------------------------------------


def test_to_dict_round_trip_through_a_file(tmp_path: Path) -> None:
    config = parse_runtime_config({"traffic": {"profile": "lunch"}, "gui": {"speed_factor": 2}})
    written = write_json(tmp_path / "resolved.json", config.to_dict())
    assert load_runtime_config(written) == config


def test_duplicate_keys_raise_config_file_error(tmp_path: Path) -> None:
    user = tmp_path / "runtime.json"
    user.write_text('{"gui": {"speed_factor": 1, "speed_factor": 2}}', encoding="utf-8")
    with pytest.raises(ConfigFileError):
        load_runtime_config(user)


def test_bad_json_raises_config_file_error(tmp_path: Path) -> None:
    user = tmp_path / "runtime.json"
    user.write_text('{"gui": ', encoding="utf-8")
    with pytest.raises(ConfigFileError):
        load_runtime_config(user)


def test_missing_file_raises_config_file_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigFileError):
        load_runtime_config(tmp_path / "absent.json")


def test_broken_defaults_file_raises_config_file_error(tmp_path: Path) -> None:
    defaults = tmp_path / "defaults.json"
    defaults.write_text("not json", encoding="utf-8")
    with pytest.raises(ConfigFileError):
        parse_runtime_config({}, defaults_path=defaults)


def test_error_names_the_user_file(tmp_path: Path) -> None:
    user = write_json(tmp_path / "runtime.json", {"gui": {"speed_factor": 0}})
    with pytest.raises(RuntimeConfigError) as info:
        load_runtime_config(user)
    assert info.value.path == user


def test_loading_leaves_the_file_byte_identical(tmp_path: Path) -> None:
    user = tmp_path / "runtime.json"
    user.write_bytes(b'\xef\xbb\xbf{ "traffic" : { "profile" : "lunch" } }\r\n')
    before = user.read_bytes()
    load_runtime_config(user)
    assert user.read_bytes() == before
    assert [entry.name for entry in tmp_path.iterdir()] == ["runtime.json"]


# --- review follow-ups ---------------------------------------------------------------------------


def test_file_holding_json_null_is_rejected_not_treated_as_no_file(tmp_path: Path) -> None:
    user = write_json(tmp_path / "runtime.json", None)
    with pytest.raises(RuntimeConfigError) as info:
        load_runtime_config(user)
    assert paths_of(info.value) == [""]


def test_null_section_is_rejected() -> None:
    assert paths_of(rejected({"gui": None})) == ["/gui"]


def test_non_string_key_is_rejected() -> None:
    assert paths_of(rejected({5: {}})) == ["/5"]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_numbers_from_python_are_rejected(value: float) -> None:
    error = rejected({"traffic": {"arrival_rate_per_s": value}})
    assert "/traffic/arrival_rate_per_s" in paths_of(error)


def test_nan_weight_cannot_slip_past_the_cross_check() -> None:
    error = rejected({"passenger_weight_kg": {"mean": float("nan")}})
    assert paths_of(error) == ["/passenger_weight_kg/mean"]


def test_cross_check_waits_until_values_pass_the_schema() -> None:
    error = rejected({"passenger_weight_kg": {"min": 80}, "gui": {"speed_factor": 0}})
    assert paths_of(error) == ["/gui/speed_factor"]


def test_defaults_file_missing_a_section_is_reported_against_it(
    tmp_path: Path, default_dict: dict[str, Any]
) -> None:
    broken = {key: value for key, value in default_dict.items() if key != "gui"}
    defaults = write_json(tmp_path / "defaults.json", broken)
    with pytest.raises(RuntimeConfigError) as info:
        parse_runtime_config({"traffic": {"profile": "lunch"}}, defaults_path=defaults)
    assert info.value.path == defaults
    assert any("gui" in violation.message for violation in info.value.violations)


def test_defaults_file_with_bad_value_is_reported_against_it(
    tmp_path: Path, default_dict: dict[str, Any]
) -> None:
    broken = copy.deepcopy(default_dict)
    broken["esp32"]["port"] = 0
    defaults = write_json(tmp_path / "defaults.json", broken)
    with pytest.raises(RuntimeConfigError) as info:
        parse_runtime_config({"esp32": {"port": 6000}}, defaults_path=defaults)
    assert info.value.path == defaults
    assert paths_of(info.value) == ["/esp32/port"]


def test_defaults_path_with_a_user_file(tmp_path: Path, default_dict: dict[str, Any]) -> None:
    custom = copy.deepcopy(default_dict)
    custom["esp32"]["timeout_ms"] = 900
    defaults = write_json(tmp_path / "defaults.json", custom)
    user = write_json(tmp_path / "runtime.json", {"esp32": {"port": 6000}})
    config = load_runtime_config(user, defaults_path=defaults)
    assert config.esp32 == Esp32Params("192.168.4.1", 6000, 900)


def test_dispatcher_params_reject_a_remote_fallback() -> None:
    with pytest.raises(ValueError, match="fallback"):
        DispatcherParams(DispatcherName.REMOTE, 1.0, DispatcherName.REMOTE)


def test_invalid_schema_file_raises_config_file_error(tmp_path: Path) -> None:
    from assignment_3.model.runtime_config import _schema_validator

    schema = write_json(tmp_path / "schema.json", {"type": 5})
    with pytest.raises(ConfigFileError) as info:
        _schema_validator(str(schema))
    assert info.value.path == schema
