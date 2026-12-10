"""Tests for strict JSON reading (research.md R4)."""

from pathlib import Path

import pytest

from assignment_3.model.errors import ConfigFileError
from assignment_3.model.jsonio import parse_json_text, read_json


def _write(tmp_path: Path, content: bytes, name: str = "c.json") -> Path:
    path = tmp_path / name
    path.write_bytes(content)
    return path


def test_reads_plain_json_into_dicts_and_lists(tmp_path: Path) -> None:
    path = _write(tmp_path, b'{"a": [1, 2.5, "x"], "b": {"c": null, "d": true}}')
    assert read_json(path) == {"a": [1, 2.5, "x"], "b": {"c": None, "d": True}}


def test_accepts_str_path(tmp_path: Path) -> None:
    path = _write(tmp_path, b"[1]")
    assert read_json(str(path)) == [1]


def test_utf8_bom_is_accepted(tmp_path: Path) -> None:
    path = _write(tmp_path, b'\xef\xbb\xbf{"name": "\xd7\x9e"}')
    assert read_json(path) == {"name": "מ"}


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ('{"id": 1, "id": 2}', "id"),
        ('{"outer": {"inner": {"id": 1, "id": 1}}}', "id"),
        ('[{"a": 1}, {"b": 1, "b": 2}]', "b"),
    ],
)
def test_duplicate_key_anywhere_is_rejected_and_named(text: str, key: str) -> None:
    with pytest.raises(ConfigFileError, match=f"duplicate key '{key}'") as excinfo:
        parse_json_text(text)
    assert excinfo.value.violations[0].source == "parse"


def test_duplicate_key_written_with_an_escape_is_rejected() -> None:
    with pytest.raises(ConfigFileError, match="duplicate key 'a'"):
        parse_json_text('{"a": 1, "\\u0061": 2}')


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_numbers_are_rejected(constant: str) -> None:
    with pytest.raises(ConfigFileError, match=constant):
        parse_json_text(f'{{"x": {constant}}}')


def test_nested_nan_is_rejected() -> None:
    with pytest.raises(ConfigFileError, match="NaN"):
        parse_json_text('{"a": [1, {"b": NaN}]}')


@pytest.mark.parametrize("literal", ["1e999", "-1e999"])
def test_overflowing_float_is_rejected(literal: str) -> None:
    with pytest.raises(ConfigFileError, match="not finite"):
        parse_json_text(f'{{"x": {literal}}}')


def test_too_long_integer_becomes_config_file_error() -> None:
    with pytest.raises(ConfigFileError, match="number"):
        parse_json_text('{"x": ' + "9" * 5000 + "}")


def test_too_deep_nesting_becomes_config_file_error() -> None:
    with pytest.raises(ConfigFileError, match="nesting too deep"):
        parse_json_text("[" * 100_000 + "]" * 100_000)


@pytest.mark.parametrize("content", [b"", b"\xef\xbb\xbf", b"   \n"])
def test_empty_or_bom_only_file_is_rejected(tmp_path: Path, content: bytes) -> None:
    with pytest.raises(ConfigFileError, match="invalid JSON"):
        read_json(_write(tmp_path, content))


def test_parse_json_text_accepts_leading_bom() -> None:
    assert parse_json_text('﻿{"a": 1}') == {"a": 1}


def test_original_error_is_kept_as_cause() -> None:
    with pytest.raises(ConfigFileError) as excinfo:
        parse_json_text("{")
    assert excinfo.value.__cause__ is not None


def test_invalid_json_reports_line_and_column(tmp_path: Path) -> None:
    path = _write(tmp_path, b'{\n  "a": 1,\n  "b": \n}')
    with pytest.raises(ConfigFileError) as excinfo:
        read_json(path)
    message = str(excinfo.value)
    assert "line 4" in message
    assert "column 1" in message
    assert excinfo.value.path == path


def test_missing_file_raises_config_file_error(tmp_path: Path) -> None:
    path = tmp_path / "missing.json"
    with pytest.raises(ConfigFileError, match="not found") as excinfo:
        read_json(path)
    assert excinfo.value.path == path


def test_directory_raises_config_file_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigFileError, match="cannot read"):
        read_json(tmp_path)


def test_non_utf8_bytes_raise_config_file_error(tmp_path: Path) -> None:
    path = _write(tmp_path, b'{"a": "\xff"}')
    with pytest.raises(ConfigFileError, match="UTF-8"):
        read_json(path)


def test_parse_json_text_records_source_path() -> None:
    with pytest.raises(ConfigFileError) as excinfo:
        parse_json_text("{", source=Path("runtime_config.json"))
    assert excinfo.value.path == Path("runtime_config.json")


def test_reading_does_not_modify_the_file(tmp_path: Path) -> None:
    content = b'{"seed": 1}'
    path = _write(tmp_path, content)
    read_json(path)
    assert path.read_bytes() == content
