"""The requests.csv text and its all-or-nothing writer (T003, item 7, CONTRACT.md §11)."""

import os
from pathlib import Path

import pytest

from assignment_3.generator.csv_io import requests_csv_text, write_requests_csv
from assignment_3.model import Request

ROWS = (Request("R1", 3.1, 0, 7), Request("R2", 9.85, -2, 12))
EXPECTED = b"request_id,time_s,src,dst\nR1,3.10,0,7\nR2,9.85,-2,12\n"


def test_text_matches_the_contract_example_exactly() -> None:
    assert requests_csv_text(ROWS).encode("utf-8") == EXPECTED


def test_no_requests_gives_the_header_only() -> None:
    assert requests_csv_text(()) == "request_id,time_s,src,dst\n"


def test_times_have_exactly_two_decimals() -> None:
    text = requests_csv_text((Request("R1", 0.0, 1, 2), Request("R2", 1234.5, 2, 1)))
    assert text.splitlines()[1:] == ["R1,0.00,1,2", "R2,1234.50,2,1"]


def test_rows_keep_the_given_order() -> None:
    reversed_rows = tuple(reversed(ROWS))
    assert requests_csv_text(reversed_rows).splitlines()[1] == "R2,9.85,-2,12"


def test_write_creates_parent_folders_and_writes_exact_bytes(tmp_path: Path) -> None:
    target = tmp_path / "a" / "b" / "requests.csv"
    assert write_requests_csv(target, ROWS) == target
    assert target.read_bytes() == EXPECTED  # UTF-8, no BOM, LF only


def test_write_accepts_a_string_path(tmp_path: Path) -> None:
    target = tmp_path / "requests.csv"
    assert write_requests_csv(str(target), ROWS) == target
    assert target.read_bytes() == EXPECTED


def test_write_replaces_an_existing_file(tmp_path: Path) -> None:
    target = tmp_path / "requests.csv"
    target.write_bytes(b"old\r\n")
    write_requests_csv(target, ROWS)
    assert target.read_bytes() == EXPECTED
    assert sorted(p.name for p in tmp_path.iterdir()) == ["requests.csv"]


def test_failed_replace_keeps_the_old_file_and_no_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "requests.csv"
    target.write_bytes(b"old\n")

    def refuse(src: str, dst: str) -> None:
        raise PermissionError("locked")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(PermissionError):
        write_requests_csv(target, ROWS)
    assert target.read_bytes() == b"old\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["requests.csv"]


def test_failed_write_leaves_nothing_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(fd: int, data: bytes) -> int:
        raise OSError("disk full")

    monkeypatch.setattr(os, "write", refuse)
    with pytest.raises(OSError, match="disk full"):
        write_requests_csv(tmp_path / "requests.csv", ROWS)
    assert list(tmp_path.iterdir()) == []


def test_target_that_is_a_folder_fails_cleanly(tmp_path: Path) -> None:
    target = tmp_path / "requests.csv"
    target.mkdir()
    with pytest.raises(OSError):
        write_requests_csv(target, ROWS)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["requests.csv"]
    assert target.is_dir()


@pytest.mark.parametrize("bad_id", ["R,1", 'R"1', "R1\n", "R\r1", ""])
def test_ids_that_cannot_be_a_plain_row_are_rejected(bad_id: str) -> None:
    with pytest.raises(ValueError, match="request_id"):
        requests_csv_text((Request(bad_id, 1.0, 0, 1),))


@pytest.mark.parametrize("bad_time", [-0.01, float("nan"), float("inf"), -float("inf")])
def test_times_that_are_negative_or_not_finite_are_rejected(bad_time: float) -> None:
    with pytest.raises(ValueError, match="time_s"):
        requests_csv_text((Request("R1", bad_time, 0, 1),))


def test_minus_zero_is_written_as_zero() -> None:
    assert requests_csv_text((Request("R1", -0.0, 0, 1),)).splitlines()[1] == "R1,0.00,0,1"


def test_a_rejected_row_writes_nothing(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        write_requests_csv(tmp_path / "out" / "requests.csv", (Request("R,1", 1.0, 0, 1),))
    assert list(tmp_path.iterdir()) == []


def test_partial_writes_are_completed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real_write = os.write

    def one_byte(fd: int, data: bytes) -> int:
        return real_write(fd, bytes(data[:1]))

    monkeypatch.setattr(os, "write", one_byte)
    target = write_requests_csv(tmp_path / "requests.csv", ROWS)
    assert target.read_bytes() == EXPECTED
